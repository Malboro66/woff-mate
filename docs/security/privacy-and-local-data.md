# Privacy and local-data security contract

## Purpose

WoFF Mate is a local, read-only companion for Wings Over Flanders Fields: Between Heaven & Hell II. Its core function is to read game-generated data from a legitimate local WoFF installation, derive companion information, persist that information locally, and present it locally.

This document defines the security boundary for user data, WoFF data, activation credentials, registry access, discovery logs, local monitoring, and network communication.

## Local monitoring is permitted and required

WoFF Mate may remain running while WoFF is in use so its watchdog can observe approved game-generated files, detect local changes, process those changes, persist derived state in the local SQLite database, and refresh the local interface.

This local file observation is part of the companion's core function. It is local monitoring, not external telemetry. The monitored data does not leave the user's computer as part of this process.

Closing WoFF Mate stops its live watchdog activity. Data that still exists in supported WoFF files may be processed when WoFF Mate runs again, subject to the application's normal ingestion rules.

## PRIV-001: Local Data Only

WoFF-derived data and user-local data remain on the user's machine by default.

Core WoFF Mate must not transmit any of the following to WoFF Mate infrastructure or third parties:

- pilot or campaign data
- mission, claim, squadron, dossier, diary, RPG, or statistic data
- WoFF-derived identifiers
- local configuration values
- local filesystem paths
- discovery or diagnostic log content
- SQLite data
- installation metadata beyond what is processed locally

WoFF Mate has no external telemetry, analytics, tracking, automatic upload, or automatic crash-report transmission in the core runtime.

For this contract, external telemetry means automatic collection followed by transmission of usage, device, diagnostic, WoFF-derived, or user-local data outside the user's computer. Local watchdog observation and local processing of WoFF-generated files are explicitly permitted and are not external telemetry.

Local files created by WoFF Mate, including its SQLite database and logs, remain local artifacts. A user explicitly copying or sharing one of those files is outside automatic application behavior.

## LIC-001: Activation Credentials Are Forbidden Data

WoFF Mate does not need the WoFF activation key, serial, product key, license credential, token, or equivalent secret to provide companion functionality.

Those values are forbidden data. WoFF Mate must not intentionally:

- read them
- search for them
- enumerate registry values to locate them
- store them
- copy them
- hash or transform them for identification
- display them
- write them to logs
- include them in diagnostics or backups
- export them
- transmit them

This rule applies even to temporary collection performed only for diagnostics.

### Registry boundary

WoFF auto-discovery probes a fixed two-key HKCU allowlist, in deterministic order:

```text
HKCU\Software\VB and VBA Program Settings\OFFManager5\Settings
HKCU\Software\VB and VBA Program Settings\OFFManager4\Settings
value: CFS3Path
```

`CFS3Path` is used only to locate the local WoFF installation. Registry access remains read-only.

The OFFManager4 key is historically observed. OFFManager5 is an explicitly approved synthetic forward-compatibility candidate, not confirmation that any released game build uses it. Only the approved installation-path value is read. Existing candidate directories containing expected Pilots and Logs folders take precedence in the listed order. An existing root without those generated folders remains a fallback, preserving the config loader's established first-run behavior. Nonexistent or malformed candidates are skipped and manual configuration remains available. Missing keys do not establish that the game is uninstalled. Arbitrary registry enumeration remains forbidden.

## NET-001: Offline Core Operation and No External Telemetry

Core WoFF Mate functionality must operate without Internet access. Local watchdog monitoring of approved WoFF-generated files remains permitted and is part of normal offline operation.

The core runtime must not introduce network-client imports for external telemetry, analytics, upload, synchronization, tracking, or remote diagnostics.

A future network feature requires a separate tracked decision that explicitly defines:

1. the user-visible purpose
2. the exact data involved
3. whether any WoFF-derived or user data leaves the machine
4. explicit consent behavior where applicable
5. retention and deletion behavior
6. security controls
7. updated project-graph invariants and evals
8. maintainer approval before release

A future network feature must not silently weaken `LIC-001`.

## Discovery-mode privacy

Discovery mode exists to help maintainers understand supported WoFF-generated file formats. It is not permission to copy arbitrary text-like files into `woff_discovery.log`.

Raw previews use an explicit filename allowlist. Current approved preview patterns are:

```text
mission.log
Pilot{N}Log.txt
Pilot{N}Claims.txt
Pilot{N}Squads.txt
Pilot{N}Dossier.txt
```

Unknown `.txt`, `.log`, `.xml`, `.ini`, `.cfg`, `.csv`, or other files receive metadata-only handling. A supported extension by itself never authorizes raw preview.

Files of 1,000,000 bytes or more remain preview-disabled. Approved previews remain capped at 12,000 characters.

### Discovery log size and retention

The log is limited to 10 MiB across all sessions: the active file at `discovery_log_path` plus up to four rotated segments beside it, `.1` (newest) to `.4` (oldest), of at most 2 MiB each. Trimming an older log briefly uses a `.tmp` file beside it. The active limits are shown when discovery mode starts and in each session header.

- Event records are never split between segments. When all segments are full, the oldest is deleted, a warning is shown and the new segment records the removal. To keep a segment, stop discovery mode and copy it elsewhere.
- Every event keeps its metadata. If the preview is identical to the last one recorded for the same file, the record refers to that earlier preview instead. The full preview is written again in each new segment and session, so removing an old segment never removes the only copy that a newer record refers to.
- If rotation is blocked, for example because another program holds the file, events are omitted instead of exceeding the limit. A warning is shown and the next record written in the same session states how many events were omitted. If the session ends first, the warning is the only notice.
- A larger log left by an earlier version is trimmed to its newest complete records the first time discovery mode runs. Copy it first if older records matter.
- If a file at any of these paths is not a discovery log, it is left untouched and discovery logging stays off, with an error that names the file. The same happens if one of these files cannot be read at startup, or if a numbered segment or the `.tmp` file is a symbolic link. `discovery_log_path` itself may be a link. A file that holds only the beginning of a session header, left by an interrupted write, is reused. Ingestion continues either way.
- On POSIX systems, a new segment gets the permissions of the previous one. On Windows, the previous file's access list is not copied: a new segment inherits the permissions of its folder. To restrict who can read the log on Windows, restrict the folder, not only the file.

Run only one discovery session per log path; the limit is not coordinated between processes.

Discovery fixtures and repository evidence must be synthetic or sanitized.

## Read-only WoFF boundary

WoFF Mate must not modify WoFF or CFS3 executables, DLLs, activation systems, DRM, or license state. The companion reads the game data required for its features and maintains its own local state separately.

## Verification

The executable evidence for this contract lives in:

- `woff/tests/test_privacy_contracts.py`
- `woff/tests/test_discovery_retention.py`
- `woff/tests/test_architecture_contracts.py`
- `docs/architecture/project-graph.yaml`

The privacy/security tests verify the registry-value allowlist, absence of network-client imports in core source, absence of credential-like persistence fields, and discovery preview restrictions.

Public-release evidence must include these checks. A green build that violates these invariants is not release-ready.
