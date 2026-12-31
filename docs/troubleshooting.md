# Troubleshooting

Collect only the minimum sanitized evidence needed to diagnose a problem.

## Collect diagnostics in PowerShell

Run these commands from the project directory and review the output before sharing:

```powershell
woff-watchdog --version
python --version
Get-ComputerInfo -Property WindowsProductName, WindowsVersion, OsArchitecture
```

Include the exact failed command and smallest relevant error excerpt. Replace user names, installation directories, and local paths with neutral placeholders such as `<installation>`. Do not upload an entire log.

## Command exit status and output streams

`woff-watchdog`, `woff-query`, and `woff-report` expose stable process statuses:

- `0`: the requested operation completed successfully;
- `1`: parsing, SQLite, startup, report generation, or backup failed at runtime;
- `2`: the command input or configuration is invalid, or a required path or
  database is missing.

For `woff-query --format json|csv|md`, stdout contains only the selected data
format. Redirect stderr separately when automating the command. An empty result
is still a valid document: JSON emits `[]`, CSV emits its header, and Markdown
emits its header and separator. A selected pilot in a machine-readable format
must request exactly one of `--missions`, `--diary`, or `--wingmen`; use the
unselected form to list pilots and their stable IDs.

`woff-report` accepts `--config <path>`. If no configured watch root is a valid
directory, it exits with status `2` and does not create a report. A parse or
write failure exits with status `1`; the final report is replaced only after the
complete temporary artifact has been written successfully. Numeric zero and
Boolean false are preserved and are not labelled `Empty`.

## Invalid configuration

WoFF Mate validates `config.json` before opening the database or starting file
watchers and worker threads. Strings and paths must not be blank, workers and
stability values must be positive, the stability interval must be less than its
timeout, and watched extensions must be a supported subset of `.xml`, `.txt`,
and `.log`. Extension filtering applies both to initial synchronization and to
runtime file events. Supported log levels are
`DEBUG`, `INFO`, `WARNING`, `ERROR`, and `CRITICAL` (case-insensitive).

Configured watch roots must be distinct and non-overlapping. Equivalent Windows
spellings of one root—such as drive-letter case, slash direction, or a Win32
extended-length prefix—resolve to one namespace and therefore must not be listed
twice. A `duplicate or overlapping campaign roots` error contains no local path;
remove the duplicate or nested entry from `watch_paths`.

An existing malformed or invalid configuration is never replaced or repaired
automatically. Auto-detection and defaults apply only when the file is missing.

## Filesystem event saturation

`max_pending_events` limits the total number of unique filesystem paths admitted
for processing. Each admitted path has at most one active execution and one
latest pending generation; repeated events for that path are coalesced. The
scheduler never waits for capacity. It emits a warning and increments its local
`rejected` metric when a new path arrives at capacity or after shutdown begins.

If `Filesystem event rejected: scheduler saturated` repeats, first verify that
processing is not blocked by an inaccessible file or database. Then increase
`max_pending_events` only within the machine's memory budget. The diagnostic
intentionally omits campaign content and local paths. During an orderly stop,
new work is rejected and already accepted work is drained before exit.

## Snapshot acquisition messages

Before parsing, WoFF Mate reads each watched file into an immutable snapshot and
verifies its size, identity, timestamps, and complete bytes. A final
`Snapshot rejected` warning reports one of these sanitized states:

- `timeout`: the file remained empty or could not produce two identical verified
  observations within the configured time budget;
- `inaccessible`: the file disappeared or Windows temporarily denied access,
  including sharing violations;
- `changed-generation`: the file was rewritten, truncated, or replaced while it
  was being observed;
- `oversized`: the file is above the size limit below. It is refused at once,
  without retries and without reading its content.

### Size limits

| Data held in memory | Limit |
|---|---|
| One watched source of any kind (Dossier, Log, Claims, Squads, `mission.log`, XML) | 32 MiB |
| One batch of squadron files | 256 MiB |
| Snapshots that wait for a Dossier, all together | 64 MiB |

The largest real source measured so far is a 62 KB squadron file, so a normal
WoFF file does not reach these limits. A worker holds at most four sources at
a time: the file being imported, the Dossier that identifies its pilot, an older
version of the file that waited for that Dossier, and another whose retries just
ended. With the default four workers, that is at most 4 × 4 × 32 + 64 = 576 MiB
of source bytes. Outside the
workers, startup and the folder observer can each read one more source to
compare it, and startup also reads the squadron batch. The limits cover source
bytes, not the text and records that a parser builds from them.

Stopping the program waits for a read that is in progress. The size limit and
the attempt budget bound how much is read, but a disk or network folder that
does not answer can still delay the stop. `--parse-file` is a manual diagnostic
command and has no size limit.

Acquisition retries use deterministic exponential backoff. Both the number of
attempts and the sum of delays are bounded by `stability_timeout_sec`, starting
from `stability_check_interval_sec`; no separate retry queue is created. If these
warnings recur, prefer increasing the timeout for files that take longer to
finish. The interval controls the initial retry delay and must remain less than
the timeout.

Snapshot failures occur before parsing. XML syntax errors, missing mission-log
blocks, unsupported filenames, and other format diagnostics instead mean that a
stable snapshot was acquired but its format could not be parsed. Share only the
state and a synthetic reproduction—never campaign contents, personal paths, or
complete records.

## Incomplete pilot sources

For `Pilot{N}Log.txt`, `Pilot{N}Claims.txt`, and `Pilot{N}Squads.txt`, a stable
byte snapshot can still be semantically incomplete. A declared Log or Claims
count that does not match the observed physical records, or any record rejected
by the supported parser, produces the permanent reason `incomplete-source`.
The live path makes this decision before persistence, so the rejected
generation cannot replace or extend the last authoritative database state.

This outcome is distinct from `parser-rejected` (stable bytes that do not form
a supported source) and `snapshot-rejected` (bytes that could not be verified
as one stable generation). It does not enter SQLite retry. A later filesystem
event with a complete generation is processed normally, and an unchanged
success is suppressed by the existing generation identity. Numeric zero-count
Log and Claims sources remain valid and are acknowledged without clearing
historical data. Diagnostics contain only the source filename, sanitized
category, and bounded parser counters; do not share raw source records or
personal paths.

## Deferred pilot identity

`Pilot{N}Log.txt`, `Pilot{N}Claims.txt`, and `Pilot{N}Squads.txt` depend on the
matching Dossier to establish a persistent pilot identity. If a dependent file
finishes first, WoFF Mate retains its exact verified snapshot inside the existing
path-keyed scheduler. A successfully persisted Dossier releases only work with
the same campaign-root namespace and pilot slot. No placeholder pilot is
created, and a replay does not reopen mutable source bytes.

Dependency processing is bounded to four total attempts, five minutes from the
first attempt, and 64 MiB of retained snapshot bytes across the scheduler. It
also consumes the existing `max_pending_events` path capacity. Repeated events
for an already deferred path are coalesced as its latest pending event. If the
older snapshot expires, exhausts its budget, or reaches the memory bound, that
newer accepted generation starts with a fresh attempt budget instead of being
discarded. Snapshot bytes remain charged against the 64 MiB bound while work is
deferred, queued, executing a dependency replay, or continuing through the
separate bounded persistence retry policy.

Startup reconciliation treats a retained dependency as settled for its current
phase, so a missing Dossier does not block watchdog startup for five minutes.
The retained state remains admitted and the dependency monitor continues to
enforce its original expiry deadline. Each admitted dependent path keeps only
the latest epoch for its own campaign-root and pilot-slot key, including across
dependency replay and persistence backoff. This closes the Log/Dossier race
with O(`max_pending_events`) metadata and without another work queue. An
exhausted persistence generation is cached only as a generation marker; source
bytes are not retained after their byte charge is released.

The scheduler exposes `dependency_pending`, `dependency_deferred`,
`dependency_replays`, `dependency_expired`, `dependency_exhausted`,
`dependency_saturated`, `dependency_shutdown`, and
`dependency_retained_bytes`. Final diagnostics include only the filename,
sanitized category, slot, and applicable bounded counters:

- `Deferred dependency expired` means no matching Dossier persisted within
  five minutes;
- `Deferred dependency exhausted` means all four dependency attempts still
  lacked a usable identity;
- `Deferred dependency memory limit reached` means retaining another snapshot
  would exceed 64 MiB;
- `Deferred dependency submission failed` means a resolved replay could not be
  scheduled; a newer coalesced generation is still attempted when present,
  otherwise the admitted state is released;
- `Deferred dependency monitor unavailable` means the expiry worker could not
  start, so the retained snapshot is released and a newer coalesced generation
  proceeds when present;
- `Coalesced event fallback submission failed` means that newer generation also
  could not be scheduled, so its admitted state was released;
- `Deferred dependency cancelled at shutdown` records the defined stop policy.

These internal scheduling failures also increment `submission_failures`.

The source files remain on disk after any terminal outcome. Preserve them and
allow startup reconciliation or a later filesystem notification to reconsider
the current generation. If memory or scheduler saturation repeats, first check
for missing or invalid Dossiers before changing `max_pending_events`.

## Pilot-slot vacancy

`Pilot{N}` is a persistent simulator slot, not a list position or career ID.
Only a Dossier establishes occupancy. Deleting or moving its last copy out of
a configured campaign root submits a bounded, coalesced reconciliation event.
The slot must remain absent in complete recursive inventories throughout the
configured file-stability window. A present but empty or unreadable Dossier,
temporary replacement, inaccessible directory, changing/incomplete scan, or
unverified symlink/junction tree does not prove vacancy.

When `.txt` monitoring is enabled, startup compares persisted bindings against
each available root's complete Dossier inventory before importing current
sources. It confirms each missing slot through the same stability policy.
The negative-inventory wait covers both vacancy persistence and a new Dossier
arriving during that transaction, including both bounded persistence budgets.
Missing roots are not empty roots. Sparse sets such as `{Pilot2, Pilot3}` keep
their slot numbers and bindings unchanged when slot 1 becomes vacant.

A committed vacancy releases only the exact namespace/slot binding. It never
deletes historical careers, missions, victories, diary, RPG, or squadron data.
A later Dossier creates a new career ID, including same-name reuse, without
inheriting the old career's history. Retained pre-vacancy source snapshots are
rejected at the persisted lifecycle boundary. A same-name
replacement without an observed vacancy is told apart by the enlistment date and time
in `PilotSquads` (#87).

Deleting Log, Claims, or Squads files does not change occupancy. A complete Log
or Claims file declaring zero entries is accepted as valid empty input, distinct
from a missing or incomplete file; it neither erases accumulated history nor
creates a pilot binding.

### Presence read contract

`DatabaseManager.list_slot_bindings(namespace)` returns the last known occupied
slots in their original numeric order; `get_slot_binding(namespace, slot)`
returns one immutable binding or `None`. The binding contains namespace, slot,
career ID (`pilot_id`), verified Dossier digest, and last update time. These are
persisted observations, not a fresh filesystem availability check. An unavailable
root retains its last known binding. `list_careers` and `resolve_career` still
return historical careers by stable ID, with `slot=None` after vacancy.
Source presence is independent of Active, Wounded, KIA, or retired status.
Consumers must not infer live occupancy from a career's stored source filename,
military status, dependent-file counts, or list position.

### Deferred vacancy and recovery

Sanitized diagnostics distinguish `Dossier vacancy confirmed`,
`Dossier vacancy deferred`, `Startup vacancy deferred`, and
`New career allocated after vacancy`. They report only a shortened campaign
namespace, slot, category, and applicable attempt count, not paths or pilot data.

Vacancy persistence uses four attempts with 0.1, 0.2, and 0.4 seconds of backoff
for recognized transient SQLite errors. Failure rolls back the binding and
lifecycle counter together. Once absence is confirmed, a Dossier reappearing
during those attempts does not cancel that boundary. Sources for the same
logical slot are serialized, while other slots and roots may continue.

After persistence exhaustion, the uncommitted proof reserves scheduler path
capacity and is not evicted to admit unrelated work. A later admitted event for
that slot can retry persistence; dependent bytes cannot write into its old
career. Resolve database locking or write failures before reusing the slot or
stopping WoFF Mate. An uncommitted proof exists only in memory: after a process
restart, startup can confirm continued absence, but cannot reconstruct a gap
if a same-name Dossier already replaced it. Keep normal backups and preserve
source files; do not delete SQLite sidecars or manually edit slot bindings.

## Common database messages

### Victory merge outcomes

`Victory merge outcomes` and `Decoration merge outcomes` report separate
`inserted`, `updated`, `unchanged`, and `unresolved` counts. An
`ambiguous-occurrence` warning means that a record from another source could
match more than one stored same-minute victory. WoFF Mate leaves the stable rows
unchanged instead of guessing. An `equal-authority-conflict` similarly preserves
the existing value until a higher-authority or same-source correction arrives.
`count-mismatch` means the mission's source claim count differs from the number
of currently associated victory rows; neither record is deleted or rewritten.
Report only the category and counters, never the claim text or database.

### Mission and diary commit boundary

New missions, their diary entries, and the pilot's RPG state commit in one
transaction. If any of them fails permanently, or WoFF Mate stops before the
commit, nothing from that source generation is stored. The next change to the
file, or the next start, imports it again without duplicates. While a diary
entry keeps failing, newer missions in the same file also stay out, and the log
reports `Mission import rolled back`, `Persistence rejected`, or
`Processing pipeline error` for that attempt.

Missions stored without a diary by earlier versions are not filled in, except
that the latest mission in the file still receives a missing diary entry.

### Future schema

A **future schema** error means the database was created by a newer, incompatible application version. WoFF Mate rejects it before migration or backup. Do not edit its version or attempt a downgrade. Install a compatible newer application and keep the database unchanged.

### `database is locked`

The live ingestion path classifies verified SQLite busy, locked, locking-
protocol, and blocked-I/O results as transient persistence failures. It retains
at most one exact verified generation per already bounded scheduler path,
including the Dossier-backed identity used to route dependent pilot files. It
does not reopen mutable source bytes for a persistence replay.

Persistence retry is fixed and bounded: four total processing attempts with
0.1, 0.2, and 0.4 seconds of scheduler backoff. Each attempt uses the fixed
five-second SQLite busy timeout, so every individual lock wait is bounded and
the scheduler adds at most 0.7 seconds. Total processing time also depends on
the finite persistence work in the verified file. The latest newer event for
the same canonical path remains coalesced while the retained generation retries.
It runs only after the retained generation succeeds, exhausts its budget, or is
cancelled during shutdown. Replays remain subject to the existing natural-key
and transactional idempotence boundaries.

Startup reconciliation budgets each phase for every source snapshot, the
additional Dossier snapshot used by each dependent pilot file, all four SQLite
busy windows, the full 0.7 seconds of backoff, and a bounded phase margin. A
default five-second busy wait therefore cannot outlast a three-second
file-stability budget and silently cancel retained startup work.

The scheduler exposes separate `transient_failures`, `transient_retries`,
`successful_replays`, `permanent_rejections`, `saturated`, `retry_exhausted`,
`retry_shutdown`, and `superseded_retries` metrics. The last counter remains for
metric compatibility and stays zero because pending events no longer supersede
retained transient work. Parser, identity, snapshot, and other permanent
rejections do not enter the SQLite retry policy.

`Persistence retry exhausted` means all four attempts failed. Duplicate
notifications for the same unchanged generation do not start a fresh budget.
The final diagnostic contains only the source filename, sanitized SQLite
category, and attempt count. The active path is released, while its terminal
generation remains in a cache bounded by scheduler capacity. A late unchanged
notification is rejected without new persistence attempts. Changed bytes
receive their own bounded processing budget and replace the terminal marker if
they also exhaust retries. Only the recovery of an incomplete pilot
inventory reconsiders an unchanged generation.

During orderly shutdown, an active attempt finishes, each retained retry is
cancelled with a diagnostic, and an already accepted latest event receives one
drained attempt. If that event is also transient, it receives its own shutdown
diagnostic without starting backoff. The source remains recoverable on disk and
can be reconsidered by a later filesystem event or startup reconciliation.

If either final diagnostic recurs, close SQLite viewers, backup programs, and
every other writer before generating a new file event or restarting WoFF Mate.
Do not delete SQLite sidecars or copy a live database. Preserve the files and
report only a sanitized diagnostic excerpt.

### Migration and restoration

When upgrading a schema 3.2 database that already contains pilot-slot bindings,
configure exactly one watch root for the first current-schema startup. Multiple roots
make the legacy owner unknowable, so WoFF Mate aborts and restores the database
instead of assigning careers speculatively. After the single-root migration and
successful reopen, additional distinct roots can be configured normally.

A validated backup was created when you see the following message. On Windows,
this does not include a directory-`fsync` guarantee and does not guarantee survival after sudden power loss:

```text
Migration backup created: <sanitized backup path>
```

When migration fails but automatic restoration succeeds, the original error is raised and recovery is confirmed by:

```text
Migration failed. Automatic restore completed from: <sanitized backup path>
```

If restoration also fails, stop using the database. The named backup is preserved:

```text
Migration failed and the automatic restore failed too. Backup kept at: <sanitized backup path>
```

If a recorded backup is missing, restoration fails and this dedicated message does not claim preservation:

```text
Migration failed and the recorded migration backup is unavailable at: <sanitized backup path>
```

Keep every backup and follow the offline procedure in [Database migrations and recovery](database-migrations.md).

### Optional export snapshot

When `backup_export` is `true` and the configured export database already
exists, watchdog startup creates a verified SQLite snapshot immediately before
normal campaign processing. The snapshot is stored beside the database as
`<database-name>.backup.sqlite`. A replacement becomes visible only after
`PRAGMA integrity_check` succeeds; a failed attempt preserves the previous
verified snapshot, removes its temporary file, reports the failure on stderr,
and exits with status `1`.

No optional snapshot is created when `backup_export` is `false` or when the
watchdog is creating its first database. These export snapshots do not replace
the mandatory, uniquely named backups used by schema migrations.

## Report an unknown WoFF format safely

An **unknown WoFF format** does not establish whether an entire build is supported. Report field names, ordering, delimiters, encoding, and the smallest synthetic example that reproduces the issue. State the WoFF Mate version and whether it repeats. Replace identities and values with synthetic placeholders.

Never share:

- `config.json` or configuration values;
- SQLite databases, database contents, or migration backups;
- complete PilotLog records;
- pilot notes or mission narratives; or
- personal paths, user names, or other personal information.

See [Compatibility](compatibility.md) for the full safe-reporting contract.

## Incomplete pilot reconciliation

`Pilot reconciliation incomplete: category=...` means that live pilot `.txt`
imports are paused and the last accepted careers stay published. The usual cause
is two copies of the same `Pilot{N}` source under one watched root, for example
a backup folder inside `CampaignData/Pilots`. Move the extra copy outside every
watched path.

While running, WoFF Mate rechecks the watched roots about once per second. When
the inventory is unambiguous again it replays the current sources and vacancies,
then logs `Pilot reconciliation recovered from a verified inventory`. No restart
is needed. `recovery-database-error` and `recovery-not-persisted` mean that the
database could not be read or written during that recheck, for example because
another program had locked it; the recheck is repeated until it succeeds. An ambiguity that already exists at launch still makes startup fail.

A file that is merely rewritten during an import is not an ambiguity. That
attempt is rolled back and the file is read again, at most three times.

During startup, Windows may report a source as modified only because WoFF Mate
read it and its last-access time was refreshed. When the file's metadata and
content are still identical to those recorded before the import, startup
continues and the file is read once more as soon as startup completes. Any other change during startup still makes startup fail.

### Commit boundary

SQLite cannot lock the campaign directory. WoFF Mate verifies that the source is
unique and unchanged immediately before `COMMIT`. A duplicate created by another
program after that check, but before `COMMIT` returns, has the same result as one
created just after the commit: the published career is the source that was
verified as unique, the duplicate is never imported, and its event pauses live
imports as described above.

The maintainer accepted this boundary for Issue #142 on 2026-12-22, in place of the
strict writer-exclusion rule proposed in PR #203. It does not approve any
Product Gate.
