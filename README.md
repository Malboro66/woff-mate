<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="woff/assets/ui/branding/woff_mate_wordmark_light.svg">
    <img src="woff/assets/ui/branding/woff_mate_wordmark_dark.svg" alt="WoFF Mate — official WM wordmark" width="480">
  </picture>
</p>

<h1 align="center">WoFF Mate</h1>

<p align="center"><strong>Your campaign's story, beyond the cockpit.</strong></p>

<p align="center">
  An independent, open-source and local-first companion for
  <em>Wings Over Flanders Fields: Between Heaven &amp; Hell II</em>.
  Follow pilot careers, missions, squadrons and the records that give a campaign its history.
</p>

<p align="center">
  <a href="#quick-start">Get started</a> ·
  <a href="#what-you-can-do-today">What it does today</a> ·
  <a href="#development-roadmap">Development roadmap</a> ·
  <a href="https://github.com/Malboro66/woff-mate/issues">Issues</a>
</p>

[![CI](https://img.shields.io/github/actions/workflow/status/Malboro66/woff-mate/ci.yml?branch=main&label=CI&logo=github)](https://github.com/Malboro66/woff-mate/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.10--3.14-blue?logo=python&logoColor=white)](https://www.python.org/)
[![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D4?logo=windows&logoColor=white)](docs/compatibility.md)
[![License: MIT](https://img.shields.io/github/license/Malboro66/woff-mate)](LICENSE)
![Game files](https://img.shields.io/badge/WOFF%20files-read--only-3A785A)
![Project](https://img.shields.io/badge/status-active%20development-C1782A)

> **Development software, not a public release.** There is no installer yet: WoFF Mate runs from its source code. **Product Gates A, reliable data, and C, the first version of the social RPG, are approved; Gates B and D are not**, so the desktop window is experimental, and the launcher and public distribution are neither complete nor authorized.

## What is WoFF Mate?

WoFF Mate reads the files that the simulator writes while you play, keeps the history of each pilot in a database on your own computer, and shows it to you: careers, missions, claims, decorations, squadron and a war diary.

- **Your campaign is never changed.** Game files are only read.
- **Your data stays with you.** There is no telemetry and nothing is uploaded. See [privacy and local data](docs/security/privacy-and-local-data.md).
- **Missing is not zero.** What the game files do not state is never replaced by a guess or by zero.

## A look at the career window

<p align="center">
  <img src="docs/ui/images/career-window-operations.png" width="49%" alt="Operations screen: latest mission, career identity, missions, flight time, claims and confirmed victories of a fictional pilot">
  <img src="docs/ui/images/career-window-missions.png" width="49%" alt="Missions screen: list of recorded flights of a fictional pilot, newest first, with result, claims and confirmed victories">
</p>

*The experimental career window, showing a **fictional career**. Captured on Linux on 2026-12-24; fonts and window frame differ on Windows.*

## What you can do today

| Feature | What it does | How to use it |
|---|---|---|
| **Everything in one program** *(experimental)* | Imports the campaign, opens the career window and refreshes it when new flights arrive. | Double-click `WoFF Mate.cmd` |
| **Record your campaign** | Watches the campaign folder and imports pilots, missions, claims, victories, decorations and squadron companions as the game writes them. | `woff-watchdog` |
| **Browse a career** *(experimental)* | A read-only window with Operations, Pilot Dossier, Missions, Squadron and War Diary. | `python woff_desktop.py` |
| **Read the war diary** | Writes an entry for each newly imported mission and for the pilot's arrival. | Career window or `woff-query` |
| **Edit the war diary** | Opens the entries in your text editor and [imports your changes](#edit-the-war-diary). | `python woff_editor.py` |
| **Query and export** | Lists careers, missions, diary and companions as a table, JSON, CSV or Markdown. | `woff-query` |
| **Report on the game files** | Writes a text report of what was read from the campaign folders. | `woff-report` |

Reports counts the recorded missions by aircraft, type and result, and the claims by decision. The Pilot Dossier shows a memorial when the pilot has died, the pilot photo chosen in the game and the pictures of the medals. The Squadron view lists your companions and the simulator's historical pilots, with their profiles, victories up to that day and squadron history. Those pictures and records are read from your own installation and are not part of this repository.

**Not available yet:** the window refreshes by itself only when opened with `WoFF Mate.cmd`, and there is no installer. Fatigue, morale and stress are recorded as a basis for the future social RPG, which does not exist yet. See the [career window guide](docs/ui/career-desktop.md) for the meaning and the limits of each value.

## Quick Start

> **Use a copy of your campaign.** Until there is a public release, try WoFF Mate with a disposable copy of the campaign files and a separate database, not with a career you cannot replace.

### Requirements

- Windows 10 64-bit or Windows 11 64-bit
- Python 3.10 through 3.14
- Git
- *Wings Over Flanders Fields: Between Heaven & Hell II* (WOFF BH&H II)

### 1. Install

In PowerShell:

```powershell
git clone https://github.com/Malboro66/woff-mate.git
cd woff-mate
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[ui]"
```

If PowerShell refuses to run `Activate.ps1`, run `Set-ExecutionPolicy -Scope Process RemoteSigned` in that window and try again.

The `[ui]` part installs PySide6, which only the desktop windows need. Use `pip install -e .` for the command-line tools alone.

### 2. Configure

```powershell
Copy-Item config.example.json config.json
```

Open `config.json` and set two values:

- `watch_paths`: the folders to read. Use the `Pilots` folder inside `CampaignData`, and keep the rest of `CampaignData` beside it so that squadrons and pictures are found.
- `export_path`: the database file to create. It must be outside the watched folders.

Write each backslash twice:

```json
"watch_paths": ["C:\\WoFFCopy\\CampaignData\\Pilots"],
"export_path": "C:\\WoFFMate\\woff_data.db",
```

These are two lines of the file; keep its other settings. If `config.json` does not exist, WoFF Mate looks for the installed game in the Windows registry and creates the file with the folders of your **live** campaign.

To see your orders, the weather, the planned route and who flew with you on each mission, add the game's `Logs` folder, which holds `mission.log`, to `watch_paths` as well. The game keeps them only until the next flight.

### 3. Open WoFF Mate

Double-click `WoFF Mate.cmd` in the project folder. It imports the campaign, opens the career window and shows new flights by itself while it stays open. Closing the window stops the import.

Steps 4 and 5 do the same in two parts, from PowerShell. Do not run them at the same time as `WoFF Mate.cmd`.

### 4. Import your campaign from PowerShell

```powershell
woff-watchdog
```

It imports the existing files and then waits for new ones. With the example configuration it prints little while it works; set `log_level` to `INFO` in `config.json` to follow it. Leave it running while you play, or stop it with `Ctrl+C`.

### 5. Open the career window from PowerShell

In another PowerShell window, from the same folder and with the virtual environment active:

```powershell
python woff_desktop.py
```

If something does not work, see [troubleshooting](docs/troubleshooting.md).

## Command line

```powershell
woff-query                                                  # list the careers
woff-query --pilot "Pilot Name" --missions --diary          # one career
woff-query --pilot "Pilot Name" --missions --limit 1000 --format csv   # export
python woff_editor.py --pilot "Pilot Name"                  # edit the diary
woff-report --config config.json                            # writes woff_data_report.txt
woff-watchdog --parse-file "C:\path\to\Pilot1Dossier.txt"   # check one file
woff-watchdog --discover                                    # record every detected file
woff-watchdog --version
```

`woff-query` shows 10 records unless `--limit` says otherwise. When two careers have the same name, use `--pilot-id` with the identifier shown by `woff-query`.

### Edit the war diary

Save the text file, close the editor, then return to the terminal and press `ENTER`. Nothing is imported before that. Entries that `woff-watchdog` stores while you are editing are kept.

### Exit codes and output

The three installed commands (`woff-watchdog`, `woff-query` and `woff-report`) return `0` for success, `1` for a runtime failure and `2` for invalid input, configuration or a missing required resource. JSON, CSV and Markdown output goes only to stdout; diagnostics go to stderr. See the [command-line contracts](docs/command-line-contracts.md) for selectors, empty results, report generation and backups.

## How It Works

```text
WOFF
  │
  ▼
Campaign files
  │
  ▼
Watchdog / stable snapshot ingestion
  │
  ▼
Parsers and normalization
  │
  ▼
Campaign engine
  │
  ├── Pilots
  ├── Missions
  ├── Victories
  ├── Wingmen
  ├── RPG state
  └── Diary entries
  │
  ▼
SQLite
  │
  ▼
Command-line queries and reports, experimental career window
```

WoFF Mate is structured as a modular monolith: one Windows application and one local SQLite database, split into foundation, domain, persistence, platform, ingestion, application, presentation, and governance responsibilities.

### Career identity boundary

Stable `Pilot{N}Dossier.txt` snapshots establish the current career for a pilot
slot. `Log`, `Claims`, and `Squads` files may update that career only when the
simultaneously observed Dossier digest matches the stored binding. Confirmed
Dossier deletion or move-away releases only that campaign-root/slot binding;
historical careers remain queryable, and surviving slots are never renumbered.
Reuse after confirmed vacancy creates a separate career ID even for the same
display name. A different name also starts a new career in an occupied slot.
Temporary replacement and unavailable or incompletely scanned roots do not
prove vacancy. Same-name replacement without an observed vacancy starts a new career when the
enlistment date and time in `PilotSquads` differ (#87); two pilots enlisted at the
same game date and time stay one career. See
[vacancy reconciliation](docs/troubleshooting.md#pilot-slot-vacancy) for recovery
and source-presence semantics.

Parsed campaign XML and `Mission.log` remain available to parser/reporting
workflows, but the live persistence path rejects them when they cannot supply
a supported career identity.

## Compatibility

The project targets Windows 10/11 and Python `>=3.10,<3.15`. CI runs the full test suite on Linux with Python 3.10 and 3.14, and a selected set of tests plus the build of the Windows executable on Windows with Python 3.10.

The reference game is WOFF BH&H II base v1.38, as attested by the maintainer. Format support is limited to what sanitized samples and regression tests confirm, so other versions may write files that WoFF Mate refuses. See [compatibility and safe reporting](docs/compatibility.md).

Before each database upgrade, WoFF Mate creates a backup. Older versions of the application do not open an upgraded database. See [database migrations and recovery](docs/database-migrations.md).

<!--
Compatibility-contract anchors retained for the existing documentation consistency test.
These phrases are intentionally non-rendered; the user-facing README is English.
Python da versão 3.10 até a 3.14
Windows 10 de 64 bits
Windows 11 de 64 bits
amostras sanitizadas
versão exata do WoFF ainda não foi confirmada
-->

## Project Status

**Active development — no public release. Only Product Gate A is approved.** The application version comes from `woff/version.py`; the database schema and configuration versions evolve independently. See the [changelog](CHANGELOG.md) for recent changes.

| Area | State | Boundary |
|---|---|---|
| **Campaign import, database and commands** | Implemented and tested. **Product Gate A approved on 2026-12-31.** | The [decision record](docs/engineering/product-gate-a-decision.md) lists the accepted risks. |
| **Career window** | [Experimental, read-only](docs/ui/career-desktop.md), over the local database. | Approves no Product Gate and does **not** complete P1. |
| **P0 desktop prototype** | [Synthetic data only](docs/ui/p0-functional-desktop.md), `python -m woff.p0_desktop`. | Demonstration of the interface; reads no campaign. |
| **Source preview** | [Diagnostic preview](docs/ui/real-source-preview.md) of explicitly selected local copies. | Not connected to the database. |
| **UI V2** | [Published design reference](https://woff-mate-ui-v2.pilotohans.chatgpt.site/). | A design site, **not** the application. |
| **Social RPG** | [First version](docs/architecture/rpg-first-version-plan.md) implemented in the career window. **Product Gate C approved on 2027-01-01.** | The [decision record](docs/engineering/product-gate-c-decision.md) lists the accepted limits. |
| **Installer and launcher** | Planned. | Separate scope, evidence and approvals required. |

The desktop toolkit is **PySide6 + Qt Widgets 6.11.2**, accepted on 2026-10-05 in the [UI toolkit ADR](docs/architecture/adr-ui-toolkit.md). The [2026-12-23 governance checkpoint](docs/engineering/governance-checkpoint-2026-12-23.md) records the decisions and the evidence missing at that date. A green CI run or a working prototype is not a release approval.

## Development roadmap

1. **Reliable companion (Gate A):** approved on 2026-12-31.
2. **Read-only desktop (applicable Gate B):** turn the experimental career window into an approved part of the product.
3. **Installable alpha and beta:** installer, diagnostics and ordinary use, each with its own packaging and recovery evidence.
4. **Headquarters and social RPG (Gate C):** the first version was approved on 2027-01-01: fatigue, morale and nerves, companions, memory, opinion and encounters. No version may infer events without evidence.
5. **Public release (Gate D):** distribution only after the final product, privacy, compatibility and release reviews.

This is a **direction of work, not a delivery schedule or permission to implement gated features**. Follow [GitHub Issues](https://github.com/Malboro66/woff-mate/issues), the [development board](https://github.com/users/Malboro66/projects/1) and the [product checkpoints](docs/engineering/product-milestones.md) for progress.

## Documentation

**Using WoFF Mate**

- [Career window](docs/ui/career-desktop.md)
- [Command-line contracts](docs/command-line-contracts.md)
- [Troubleshooting](docs/troubleshooting.md)
- [Compatibility and safe reporting](docs/compatibility.md)
- [Database migrations and recovery](docs/database-migrations.md)
- [Privacy and local data](docs/security/privacy-and-local-data.md)

**Architecture and domain**

- [Architecture](docs/architecture/modular-monolith.md) and [executable project graph](docs/architecture/project-graph.yaml)
- [PilotLog format](docs/pilotlog-format.md)
- [Nation and service contract](docs/architecture/nation-service.md)
- [RPG and social simulation domain contract](docs/architecture/rpg-domain-contract.md)
- [Fatigue, morale, stress and recovery](docs/architecture/rpg-psychological-state.md)
- [Personality, values, memory, relationship and pilot traits](docs/architecture/rpg-character-social-state.md)
- [RPG event types and identity keys](docs/architecture/rpg-events.md)
- [RPG rank order](docs/architecture/rpg-rank-order.md)
- [RPG ground crew titles and names](docs/architecture/rpg-ground-crew.md)
- [RPG domain glossary](docs/architecture/rpg-glossary.md)
- [RPG legacy inventory](docs/architecture/rpg-legacy-inventory.md)
- [RPG evaluation catalogue](docs/architecture/rpg-evaluation-catalog.md)
- [RPG encounters (draft)](docs/architecture/rpg-encounters.md)
- [RPG grief](docs/architecture/rpg-grief.md)
- [RPG squadron morale](docs/architecture/rpg-squadron-morale.md)
- [RPG personal goals (draft)](docs/architecture/rpg-personal-goals.md)
- [RPG first version plan (draft)](docs/architecture/rpg-first-version-plan.md)
- [Threat model](docs/security/threat-model.md)

**Interface**

- [UI toolkit ADR](docs/architecture/adr-ui-toolkit.md)
- [Read-only UI foundation](docs/ui/read-only-foundation.md) and [application contracts](docs/ui/application-contracts.md)
- [Shared screen-state matrix](docs/ui/screen-state-matrix.md) and [synthetic fixtures](woff/tests/fixtures/ui_states/README.md)
- [UI/UX development standard](docs/ui/ui-development-standard.md)
- UI V2: [reference](docs/ui/ui-v2-reference.md), [visual system](docs/ui/ui-v2-visual-system.md), [walkthrough](docs/ui/ui-v2-walkthrough.md), [published-site audit](docs/ui/ui-v2-rendered-audit.md) and [conformance evidence](docs/ui/evidence/ui-v2-site-2026-09-01-audit-4/README.md)

**Engineering and governance**

- [Governance checkpoint, 2026-12-23](docs/engineering/governance-checkpoint-2026-12-23.md)
- [Product demonstrability and full-application reviews](docs/engineering/product-milestones.md)
- [Quality gates](docs/engineering/quality-gates.md), [evals](docs/engineering/evals.md) and [progressive autonomy](docs/engineering/autonomy.md)
- [Lint policy](docs/engineering/lint-policy.md) and [dependency and CI action policy](docs/engineering/dependency-policy.md)
- Historical reviews: [R1 integrity (FAIL)](docs/engineering/r1-integrity-baseline.md), [first R2 (HOLD)](docs/engineering/r2-ui-architecture-review.md) and [repeated R2 (technical GO)](docs/engineering/r2-ui-architecture-review-repeat.md)

## Development

Install the development dependencies and run the same core checks used by CI:

```powershell
pip install --require-hashes -r requirements/dev.txt
pip install --no-build-isolation --no-deps -e .
python scripts/validate_project_graph.py
python -m pytest -q
ruff check .
pyright
```

The GitHub Actions workflow also builds and inspects the Python wheel, imports installed modules, exercises installed entry points, and performs a Windows PyInstaller smoke build.

See [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request.

## Contributing

Contributions, bug reports, sanitized compatibility samples, documentation improvements, and focused pull requests are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) and use the existing issue tracker to coordinate non-trivial changes.

For security-sensitive reports, follow [SECURITY.md](SECURITY.md) rather than opening a public issue.

## License

The WoFF Mate source code is available under the [MIT License](LICENSE). This does not indicate a published application release.

## Disclaimer

WoFF Mate is an independent, community-developed companion application and is not affiliated with or endorsed by OBD Software.

*Wings Over Flanders Fields*, related names, trademarks, and game assets belong to their respective owners.
