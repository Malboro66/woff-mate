# Contributing to WoFF Mate

Thank you for your interest in improving WoFF Mate.

## Before You Start

For non-trivial changes, check the existing [issues](https://github.com/Malboro66/woff-mate/issues) and the [WoFF Mate Development Project](https://github.com/users/Malboro66/projects/1) first. This helps avoid duplicate work and keeps implementation aligned with the project's dependency and quality-gate model.

## Development Setup

Requirements:

- Windows 10/11 for full platform validation
- Python 3.10 through 3.14
- Git

Create an environment and install the project with development dependencies:

```powershell
git clone https://github.com/Malboro66/woff-mate.git
cd woff-mate
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --require-hashes -r requirements/dev.txt
pip install --no-build-isolation --no-deps -e .
```

`requirements/dev.txt` holds the exact versions that CI installs. To change a
dependency, follow the [dependency policy](docs/engineering/dependency-policy.md).

## Making Changes

- Keep changes focused on one issue or clearly defined concern.
- Preserve Python 3.10 compatibility unless the supported range is intentionally changed.
- Avoid unrelated refactors in bug-fix or narrowly scoped feature work.
- Treat WOFF campaign files as read-only inputs.
- Do not commit personal `config.json` files, real player data, databases, logs, build outputs, or other local artifacts.
- Use sanitized samples when regression fixtures are required.
- Update tests and documentation when behavior or public contracts change.

## Validation

On native Windows, run the canonical validation recipe from the repository root.
It uses only repository-local Python tooling and does not require UTF-8 mode to
be set globally:

Existing clones first created under the former automatic EOL policy may retain
stale CRLF bytes in immutable text evidence after pulling the current
`.gitattributes`. Refresh those manifest-derived payloads once from their clean,
approved Git index content, then validate them:

```powershell
.\.venv\Scripts\python.exe scripts\validate_ui_v2_evidence.py --refresh-checkout
.\.venv\Scripts\python.exe scripts\validate_ui_v2_evidence.py
```

The refresh aborts if an affected payload or manifest has staged or
working-tree changes. It does not delete or regenerate evidence, change
manifests or hashes, alter unrelated files, enable `PYTHONUTF8`, or modify Git
configuration.

```powershell
Remove-Item Env:PYTHONUTF8 -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe scripts\validate_project_graph.py
.\.venv\Scripts\python.exe scripts\validate_ui_v2_evidence.py
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\pyright.exe
git diff --check
```

The CI workflow additionally validates packaging, installed entry points, module imports, and a Windows PyInstaller smoke build.

## Pull Requests

A good pull request should:

1. Explain the problem being solved.
2. Keep the implementation scoped and reviewable.
3. Reference the relevant issue when one exists.
4. Include or update tests for behavior changes.
5. Keep CI and Pyright green.
6. Update documentation and engineering contracts when required.

Use `Closes #<issue>` in the pull request description when the change fully resolves an issue.

## Bug Reports

When reporting a bug, include:

- WoFF Mate version or commit
- Python version
- Windows version
- Reproduction steps
- Expected and observed behavior
- Relevant sanitized logs or samples

Never publish personal campaign data, user-specific paths, or other sensitive information in an issue.

## Security Reports

Do not use public issues for vulnerabilities or other security-sensitive reports. Follow [SECURITY.md](SECURITY.md).

## License

By contributing to this repository, you agree that your contribution will be licensed under the project's [MIT License](LICENSE).
