# Dependency and CI action policy

Issue #153. This policy makes a change to a third-party package or GitHub Action
visible in a pull request. It adds no release-only artifact such as an SBOM or a
signature; those belong to #155.

## What is fixed

| Input | Where it is fixed |
|---|---|
| Runtime package and build backend | `requirements/runtime.txt` |
| CI and local development tools | `requirements/dev.txt` |
| Optional UI candidate and its packaging tools | `requirements/ui.txt` |
| Vulnerability audit tool | `requirements/audit.txt` |
| GitHub Actions | Full commit SHA in each workflow, with the version in a comment |

Each `.txt` file is a generated lock with exact versions and SHA-256 hashes. One
file covers Windows and Linux on Python 3.10 through 3.14. Do not edit it by hand.
`pyproject.toml` and `requirements.txt` keep the compatible ranges for people who
install the application; `pyproject.toml` is the source of the locks.

CI installs a lock with `--require-hashes`, then installs WoFF Mate itself with
`--no-build-isolation --no-deps`, so nothing else is resolved at that moment.
`pip check` then confirms that the locked versions satisfy `pyproject.toml`.

`ui.txt` keeps `pyinstaller-hooks-contrib` 2026.8, the version fixed for the UI
candidate in #177. `dev.txt` uses the version the Windows build already used. Any
other package present in more than one lock must have the same version in each.

## Changing a dependency

1. Edit `pyproject.toml` or the matching `requirements/*.in` file.
2. Install the uv version named in `scripts/update_dependency_locks.py`.
3. Run `python scripts/update_dependency_locks.py`. Pins that still fit are kept.
4. Commit the lock in the same pull request, and say why the change is needed.

## Updates

- **GitHub Actions:** Dependabot opens one grouped pull request a month. Before
  merging, check that the SHA belongs to the release named in the comment.
- **Python packages:** once a quarter, and before release-oriented work, run
  `python scripts/update_dependency_locks.py --upgrade` in its own pull request.
  Dependabot does not manage these locks, because each one covers several
  platforms and Python versions.

An update needs the same evidence as any other change: the full test suite,
Pyright and the packaging jobs. Do not accept an update only to silence the audit.

## Vulnerability audit

The `Dependency audit` workflow runs every Monday, on demand, and when a lock or
the audit itself changes. It checks every pinned version, including those for
other platforms. It is not one of the required checks on `main`, so an advisory
published overnight does not block unrelated work.

The audit fails on any known vulnerability, whatever its severity, because the
data source does not give a reliable severity. The maintainer then classifies it:

| Situation | Action |
|---|---|
| Affects `runtime.txt`, or lets CI run untrusted code | Fix before any other dependency work |
| Affects only a development tool | Fix in the next planned update |
| No fixed version, or the vulnerable code is not used | Record an exception |

An exception is an ID in `EXCEPTIONS` in `scripts/audit_dependency_locks.py` and
a row below, with the reason and the same review date, at most 90 days ahead. After
that date the audit reports the finding again.

| ID | Package | Reason | Review by |
|---|---|---|---|
| None | | | |

## What is not fixed

These inputs can still change between two runs of the same revision:

- the runner images, the Python patch version and the pip that comes with it;
- `libegl1`, installed from the Ubuntu repository;
- the Pyright npm package and, where the runner has none, Node.js. The Pyright
  version is fixed, but it is downloaded without a hash from this repository.

## Declaration reconciled

`pywin32` was declared in a `windows` extra, but no module imports it. Windows
registry access uses `winreg` from the standard library. The extra was removed.
