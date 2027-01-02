# Threat model

Issue #154. This document says what can go wrong with WoFF Mate, what already
prevents it, and who owns what is left. It feeds
[`SEC-GATE`](../engineering/quality-gates.md#sec-gate-security-and-data-safety-evidence)
and does not replace the
[privacy contract](privacy-and-local-data.md) or gates Q0-Q6.

Owner: the maintainer (`Malboro66` on GitHub). Written on 2026-12-23 against
`main` at `6a5adef86abfeaaa9ebae9f48ce5e4d3efd60cf3`. Reviewed on 2026-12-31 against `main` at
`47f6c9fb38ed9f5edc4be3f4d629f3d95e2a15cf`, for the [Gate A record](../engineering/product-gate-a-decision.md), and at
`91574d932210fb4b9e81bafc29a9f29b4806073c`, for the [Gate C record](../engineering/product-gate-c-decision.md). Reviewed on 2027-01-01 at
`1068ff009ec78ea241d1494b753006f6539938c8`, for the [grief part of that record](../engineering/product-gate-c-decision.md#grief-check-of-2027-01-01), and on
2027-01-02 at `7b8730a153ccd9ddb5854c523fc4a352651341c1`, for the [squadron part](../engineering/product-gate-c-decision.md#squadron-morale-check-of-2027-01-02).

## What is protected

WoFF Mate is a local Windows program. It reads files that the game writes, stores
in a local SQLite database what it derives from them and what the player writes, and has no server, account or network
client. That leaves four things to protect:

- the original game files, which must never be changed;
- the campaign database, diaries and their backups. The diary text, the biography and the papers that the player
  writes exist nowhere else, so no import can bring them back. The same is true of what the squadron story drew and of the player's answers in it;
- private data: campaign content, the player's own texts, local paths, and any WoFF activation credential;
- the source code, the CI and, once one exists, the distributed program.

Game files include those that the window reads since December 2026: `Logs\OFFLog.txt` and
`mission.log`, the weather, the newspaper, the lists of aces and squadrons, the maps and the pictures. They are
read, never written, and a missing or unreadable one only hides its part of the screen.

The player's texts also go into the backups. The diary and the biography go into the career book that the player saves
as a PDF. `woff_editor.py` puts the diary in a text file in the user's temporary folder, and keeps the file when it could not
import what the player changed.
`scripts/demonstrate_recovery.py` and `scripts/demonstrate_story.py` put copies of the database in the user's temporary folder and delete them at the end;
on Windows one can stay there if a file is still open.

Data crosses a trust boundary when WoFF Mate reads a game file, `config.json`, an
edited diary file or the registry; when CI installs a package or runs code from a
pull request; and when a user downloads a build.

## Two kinds of finding

| Kind | Meaning | Report |
|---|---|---|
| Adversarial security | Someone can cause harm on purpose, for example with a crafted file, a pull request or a replaced download | Privately, as described in `SECURITY.md` |
| Data safety | A bug, crash or normal game behavior loses, mixes, invents or exposes data, with no attacker | A public issue with sanitized evidence |

If a data-safety defect can also be triggered on purpose, treat it as adversarial.
Both kinds use the same `priority:P0` to `priority:P3` labels.

An **evidence gap** is something nobody has verified. Record it as a gap. It
becomes a finding only when a reproduction or structural evidence supports it.

## Threats

| ID | Threat | Kind | Current controls | Left open |
|---|---|---|---|---|
| T1 | A malformed or hostile local file stops the program, uses its resources or corrupts the import | Both | Stable snapshots with a size limit, bounded queues and retries, strict parsers, XML entity expansion refused: `woff/tests/test_stable_snapshot.py`, `woff/tests/test_issue147_snapshot_bounds.py`, `woff/tests/test_ingestion_scheduler.py`, `woff/tests/test_numeric_parser.py`, `woff/tests/test_issue44_xml_boundary.py`, `woff/tests/test_security_governance.py` | The limit covers source bytes, not what a parser builds from them |
| T2 | WoFF Mate loses, mixes or overwrites campaign data, or changes a game file | Data safety | Transactions, backups before migration, output kept away from game folders: `woff/tests/test_composable_transactions.py`, `woff/tests/test_database_manager.py`, `woff/tests/test_output_path_isolation.py`, `woff/tests/test_career_selection.py`. A failure of the story's rules keeps the import: `woff/tests/test_rpg_gate_c.py` | Two same-name pilots in one slot, enlisted at the same game date and time, stay one career. A leave, and the day of a companion's death, are deduced from dated Dossiers |
| T3 | A compromised package or GitHub Action runs in CI or enters a build | Adversarial | Hashed locks, actions fixed by commit, weekly audit: `docs/engineering/dependency-policy.md`, `woff/tests/test_dependency_policy.py`, `.github/workflows/dependency-audit.yml` | The inputs listed as not fixed in the dependency policy |
| T4 | A pull request adds harmful code or uses CI to reach a secret | Adversarial | `main` accepts only pull requests with passing checks; workflows have read-only permission, no secret and no privileged trigger: `docs/engineering/main-protection-2026-09-27.md`, `woff/tests/test_security_governance.py` | No approving review is required, so the control is the maintainer's own review or, for [reviewed issue fixes](../engineering/autonomy.md#reviewed-issue-fixes), the `woff-reviewer` agent's |
| T5 | A credential is committed, collected or logged | Both | Known credential formats and local data files are rejected in the repository; activation data is never read: `woff/tests/test_security_governance.py`, `woff/tests/test_privacy_contracts.py` | The check knows only common formats and only current files, not the Git history |
| T6 | A user runs a program that was altered or is not official | Adversarial | No public release exists. CI artifacts are short-lived test builds, not releases: `.github/workflows/ci.yml` | Checksums, provenance and the signing decision: #155, before the first public binary |
| T7 | Private data leaves the computer or appears in a log | Both | Offline operation, preview allowlist and log limit: `docs/security/privacy-and-local-data.md`, `woff/tests/test_privacy_contracts.py`, `woff/tests/test_discovery_retention.py` | Files that the user chooses to share |

`PRIV-001`, `LIC-001` and `NET-001` stay defined in the privacy contract and
enforced by the project graph. This table only points to them.

## Evidence gaps

| Gap | How to close it |
|---|---|
| The state of GitHub secret scanning and push protection could not be read | The maintainer checks it in the repository's security settings |
| No credential scan covers the whole Git history | Run one before the first public release, with #155 |
| Entity-expansion protection comes from the Expat version bundled with Python, and was tested only with the versions CI uses | Keep the regression test in every supported Python job |

## When to review again

Review this document, and record the new date and revision, when a change:

- adds a network feature, a telemetry path, an account or a new credential;
- adds a new kind of input, or reads game data in a new way;
- writes outside WoFF Mate's own files, starts the game or controls another program;
- changes how builds are produced, distributed or updated;
- gives a workflow a secret, write permission or a privileged trigger;
- weakens `PRIV-001`, `LIC-001`, `NET-001` or the database recovery rules.

Review it also after a confirmed P0 or P1 finding, and for every Product Gate
decision. Other changes need no new review.
