# Database migrations and recovery

This guide describes the existing migration safeguards and an offline manual recovery procedure.

## Schema compatibility

Current schema: `3.23`, sourced from `woff.version.SCHEMA_VERSION`.

Schema versions use `MAJOR.MINOR`:

- schema versions identify stored database formats;
- future schema versions are rejected;
- an automatic migration is supported only when the installed application has a compatible migration path and the resulting schema passes certification;
- `2.2` to `3.2` and `3.1` to `3.2` remain tested historical migration paths, with a synthetic `2.2` layout: a real
  database of `3.0` or earlier is refused and left as it was, as [explained below](#issue-96-wingman-identity-and-roster-state);
- `3.1`, `3.2`, `3.3`, `3.4`, `3.5`, `3.6`, `3.7`, `3.8`, `3.9`, `3.10`, `3.11`, `3.12`, `3.13`, `3.15`, `3.16`, `3.17`, `3.18`, `3.19`, `3.20`, `3.21`, and `3.22` to `3.23` are tested current migration paths; and
- the **MAJOR** component alone does not determine whether migration is automatic.

The application persists the new schema version in the same transaction as the schema and data changes. A database declaring a future schema is rejected before application DDL, a migration backup, or any downgrade. During the read-only compatibility probe, SQLite may open or create WAL coordination sidecars such as `-shm`; this is SQLite coordination rather than application DDL or migration. Use a compatible newer version instead.

## Schema 3.23 medals in the Dossier history

Schema **3.23** adds `medals` to `dossier_records`, text, and changes no existing column.

- It holds the names of the medals that the Dossier stated for the pilot on that date, one on each line, and is
  empty when it stated none. It has no value in the records made before this schema.
- The records are never changed. So the current Dossier of a career gives one more record when it is read again,
  with the same date and its medals.
- The [personal goals](architecture/rpg-personal-goals.md) of the squadron story read it.

A validated backup is made before the change. A binary that supports only an
earlier schema rejects a 3.23 database before any write.

## Schema 3.22 kingdom of a German pilot

Schema **3.22** adds `kingdom` to `pilot_papers`, text, and changes no existing column.

- It holds `Prussian` or `Bavarian` when the player chose the badge himself, and has no value when WoFF
  Mate chooses it from the pilot's first squadron. It has no value after the migration.
- Only the player writes it, with the other papers.

A validated backup is made before the change. A binary that supports only an
earlier schema rejects a 3.22 database before any write.

## Schema 3.21 medals of the squadron

Schema **3.21** adds `medals` to `squad_members`, text, and changes no existing column.

- It holds the names of the medals that the Dossier states for the man, one on each line, and is empty
  for a man without any. The Dossier gives them no date.
- It has no value after the migration. It is filled when the Dossier is read again, which happens when
  the application starts.

A validated backup is made before the change. A binary that supports only an
earlier schema rejects a 3.21 database before any write.

## Schema 3.20 papers of the pilot

Schema **3.20** adds the table `pilot_papers` and changes no existing one.

- It has at most one row for each career: the number and the date of the pilot's document and the
  biography, all written by the player. An absent number or date means that the application's
  suggestion is shown; an empty one was cleared by the player.
- It is empty after the migration, and no import reads or writes it.

A validated backup is made before the change. A binary that supports only an
earlier schema rejects a 3.20 database before any write.

## Schema 3.19 leaves of the pilot

Schema **3.19** adds the table `leaves` and changes no existing one.

- It has one row for each leave of a career: its first day and the day the pilot was back, which is
  empty while it is not known.
- The first day is the campaign date of the Dossier less its count of days since the last leave. The Dossier states
  only the last leave, so earlier ones cannot be recovered. A day less than 15 days from a stored one is the same leave,
  and a day less than 15 days after the enlistment is not taken for one.
- The day of return comes from `Logs\OFFLog.txt`, read together with the Dossier. The simulator begins that log again
  each time it starts. The day stays empty when no Dossier was read in that session, when the career in the log
  never stood on the day of the Dossier, or when the log tells more than one answer.

A validated backup is made before the change. A binary that supports only an
earlier schema rejects a 3.19 database before any write.

## Schema 3.18 observers of the squadron

Schema **3.18** adds `role` to `squad_members`, text, and changes no existing column.

- It holds `observer` for a man whom the Dossier lists in its observer records, and is empty for a pilot.
- It has no value after the migration. It is filled when the Dossier is read again, which happens when
  the application starts.

A validated backup is made before the change. A binary that supports only an
earlier schema rejects a 3.18 database before any write.

## Schema 3.17 other flights of the squadron

Schema **3.17** adds the table `mission_other_airmen` and changes no existing one. Schemas 3.14 and
3.16 belong to the social RPG.

- It holds the airmen of the other flights of the player's squadron, from the same `mission.log` as
  `mission_companions` and with the same key, which is that of the player's own flight. `formation` is the
  squadron with the letter of the other flight, such as `RFC-11-A`.
- A formation counts only when it has the country and the squadron of the player's, and both names end
  with a flight letter. The rows stay out of `mission_companions`, because these airmen did not fly in the
  player's formation.
- Flights older than the last one cannot be recovered.

A validated backup is made before the change. A binary that supports only an
earlier schema rejects a 3.17 database before any write.

## Schema 3.16 formations of the social RPG

Schema **3.16** adds the table `rpg_flight_records` and changes no existing one.

- It has one row for each airman of the pilot's formation, for careers with a squadron story: the mission, his
  squadron, his name, and whether the game's files of real pilots have that name.
- It is filled from `mission_companions` when the career is read again. A formation waits while the files of the
  real pilots cannot be read. The terminal command `woff-watchdog` does not read them, so there formations wait too.
- A story that began before keeps its rules until the player accepts the new ones in the window.

A validated backup is made before the change. A binary that supports only an
earlier schema rejects a 3.16 database before any write.

## Schema 3.15 places of the targets

Schema **3.15** adds `targetLatitude` and `targetLongitude` to `missions`, both text, and changes no
existing column. No schema 3.14 was released.

- They hold the coordinates of the target as PilotLog writes them, such as `N49*53'43.7182`. A record
  with only one readable coordinate stores neither, and neither does one with exchanged axes. Free and test flights have no target.
- Both are empty after the migration. They are filled when PilotLog is read again, which happens when
  the application starts. That completes a mission and never counts as a correction of it.

A validated backup is made before the change. A binary that supports only an
earlier schema rejects a 3.15 database before any write.

## Schema 3.13 service record

Schema **3.13** adds the table `service_records` and changes no existing one.

- It has one row for each record of `Pilot{N}Squads.txt`: date, time, region, base, squadron, aircraft and
  the game's own sentence. Until 3.12 only the last record was kept, in `pilots`.
- `position` is the place in the file. Each file repeats the whole career, so a complete new file replaces
  the rows of that career. A file with fewer records than its first line states is refused.
  So is one whose `Enlisted` record has another date than the enlistment of the Dossier: it belongs to another
  pilot of the same slot.
- The table is empty after the migration. It is filled when the Squads file is read again, which happens
  when the application starts.

A validated backup is made before the change. A binary that supports only an
earlier schema rejects a 3.13 database before any write.

## Schema 3.12 claims book

Schema **3.12** adds the columns `account`, `enemyUnit` and `enemyAirman` to `victories`,
and the table `claim_confirmations`.

- `account` holds the player's own words. The game stores them in one text with the witness and
  the decision. `witnesses` now holds that witness.
- Until 3.11, `witnesses` of a PilotClaims row held the enemy's unit and airman by mistake. The
  migration moves them to the new columns, and takes the words and the witness from the stored text when
  it is there. Rows of other sources are not changed.
- A semicolon in the player's words had moved the fields that 3.11 read. The migration keeps what was
  stored, and the next reading of the claims file recognizes that old text and replaces it.
  A victory of another file that had received the enemy as its witness is corrected the same way.
- `claim_confirmations` has one row for each confirmation that PilotLog reports, with its date.
  PilotLog may be read before PilotClaims, so a row repeats the claim instead of naming its ID;
  `position` counts equal claims of one mission. A reader gives a date to equal claims only
  when all of them were confirmed on the same day. The game's files examined do not date a rejection.

A validated backup is made before the change. A binary that supports only an
earlier schema rejects a 3.12 database before any write.

## Schema 3.11 social RPG tables

Schema **3.11** adds eight tables and changes no existing one. They stay empty until a
career is activated, which the player does in `woff_mate.py`. They are step 9 of
the [RPG first version plan](architecture/rpg-first-version-plan.md).

| Table | One row for | Kind |
|---|---|---|
| `rpg_worlds` | One career with a story: activation date, nation and ruleset | World |
| `rpg_mission_records`, `rpg_claim_records`, `rpg_confirmation_records` | One record that the pilot's files stated | Evidence |
| `rpg_events` | One revision of one event, with its draws | Ledger |
| `rpg_states` | One current value of one person, or of one person toward another | Projection |
| `rpg_memories` | One memory of one companion | Projection |
| `rpg_changes` | One line of the trace: what changed a value, by how much and why | Projection |

- Every row belongs to one world. The Dossiers of the career stay in `dossier_records`.
- Rows of `rpg_events` are only added. A correction is a new revision.
- The projections can be deleted. They are calculated again from `rpg_events`.
- Evidence, events and projections of one update are saved in one transaction.
- The draws, the names of the ground crew and the encounters exist only here. The game files
  cannot restore them, so keep the backups.
- The tables are described once, in `woff/repositories/rpg_tables.py`, for their creation and
  for the certification of the schema.

A validated backup is made before the change. A binary that supports only an
earlier schema rejects a 3.11 database before any write.

## Schema 3.10 flight plans

Schema **3.10** adds the tables `mission_plans` (orders and weather) and
`mission_route_points` (the planned route of the player's formation), and changes
no existing one. Both come from the same `mission.log` as the companions, with the
same key and the same limits as in schema 3.9.

- Altitudes are metres and `minutes` is the stay at a patrol point. Latitude and
  longitude are decimal degrees; no screen uses them yet.
- `mission.log` only names the weather file, `weather\OFFDynamicMissionWeather.xml`
  in the installed game, which the game rewrites before each flight. WoFF Mate reads
  it only when it is not newer than `mission.log`, and keeps one short text for the
  place where the formation lands. `NULL` means that it could not be read for certain.
- Reading the same flight again never erases a stored weather. Another plan with the same
  key is another flight, and does not inherit it.

A validated backup is made before the change. A binary that supports only an
earlier schema rejects a 3.10 database before any write.

## Schema 3.9 mission companions

Schema **3.9** adds the table `mission_companions` and changes no existing one.
The game overwrites `mission.log` at each flight, so the names and aircraft of
the other airmen in the player's formation are kept from it.

- The key is the date, the start time, the player's aircraft and squadron, plus
  the place in the formation. `mission.log` names no career and may be read before the
  pilot's log, so a row has no career or mission ID.
- A reader matches the date and the start time with the stored missions, and then the
  aircraft or the squadron. The two files of the game name them differently: PilotLog
  has `Airco DH.2` and `RFC-11` where `mission.log` has `DH2_Sqd` and `RFC-11-B`, the
  squadron with the letter of the flight. It gives nothing when more than one mission,
  or more than one flight of `mission.log`, matches. If two careers
  flew the same aircraft, or for the same squadron, at the same minute and only one of the two files and the
  other's mission were read, the match can still be wrong.
- `NULL` means that the file did not state the value. A flight without a start
  time is not kept. Reading the same flight again replaces its rows.
- The file creates no pilot, mission or diary entry.
- Flights older than the last one cannot be recovered.

A validated backup is made before the change. A binary that supports only an
earlier schema rejects a 3.9 database before any write.

## Schema 3.8 mission report columns

Schema **3.8** adds `aerodrome`, `targetType` and `targetName` to `missions`, all
nullable text. Existing rows keep every value and get `NULL` in the new columns.
The columns, and the end of a mission report that earlier versions cut after 500
characters, are filled when the pilot's log is read again. That alone never
rewrites a diary entry or the pilot's state. A binary that supports only an
earlier schema rejects a 3.8 database before any write.

## Schema 3.7 Dossier history

Schema **3.7** adds two tables and changes no existing one. WoFF overwrites the
Dossier, so each import now keeps what it stated, in the same transaction:

| Table | One row for | Values |
|---|---|---|
| `dossier_records` | One career, campaign date and content | Mission count, status and rank of the pilot, and his medals since [3.23](#schema-323-medals-in-the-dossier-history) |
| `dossier_record_members` | One companion of one record | Rank, status and mission count |

- Rows are only added, never changed. The same values on the same campaign date
  give no second row; the same values on another date do.
- `NULL` means that the Dossier did not state the value in a readable form.
- The pilot's status keeps the words of its own field, at index 34 of the one
  real Dossier examined, even when `pilots.status` does not accept them. It
  accepts only a short run of letters, spaces and hyphens.
- The tables hold no file path, name or biography. Companions are named by their stable ID.
- A Dossier without a campaign date is imported as before, without a record.
- Earlier Dossiers cannot be recovered. A career that already exists gets its
  first record when its current Dossier is read again, even if it did not change.
- Nothing in the application shows these tables yet. They are step 1 of the
  [RPG first version plan](architecture/rpg-first-version-plan.md).

A validated backup is made before the change. A binary that supports only 3.6
rejects a 3.7 database before any write.

## Schema 3.6 squadron payload bytes

Schema **3.6** stores `squadrons.raw_data` as a BLOB with the exact decoded
bytes. Schema 3.5 stored the same payload as hexadecimal text, two characters
for each byte (Issue #46). The table is rebuilt in the migration transaction,
after the usual validated backup, and other columns, indexes and triggers are
kept. A binary that supports only 3.5 rejects a 3.6 database before any write.

| Stored value in 3.5 | Value in 3.6 |
|---|---|
| Hexadecimal text with an even length, in either case | The bytes it describes |
| `NULL` | `NULL` |
| Empty text | Empty BLOB |
| BLOB | Unchanged |
| Any other text | Unchanged text; the number of such rows is logged |

Text that is not hexadecimal is never guessed or discarded, and it does not
prevent the database from opening. The cataloger does not overwrite it: a batch
that contains that squadron is rejected as `unsupported-stored`.

SQLite keeps the released pages for reuse, so the file does not shrink by itself.
The migration backup needs as much free space as the database.

## Issue #96 wingman identity and roster state

Schema **3.5** advances the previous **3.4** contract for the incompatible
wingman layout. A binary supporting only 3.4 rejects a 3.5 database through the
future-schema guard, before DDL or writes; the application release version is
unchanged. The migration removes `UNIQUE(pilotId, fName, sName)` in any column
order (including equivalent non-partial unique indexes). Table-level constraint
names and key terms use the existing SQL identifier parser, including supported
quoted/punctuated names, optional `COLLATE` identifiers and ASC/DESC terms;
unrelated constraints remain intact. `BINARY`, `NOCASE` and `RTRIM` name keys
are removed: each built-in collation still forbids two identical name tuples,
even if it also equates case or trailing-space variants. Other collations on
this exact key fail closed as unsupported without committing schema changes;
they are neither silently retained nor interpreted as identity evidence.
The shared SQL lexer handles double-quoted/backtick/single-quoted delimiters
escaped by doubling them. Square brackets close at the first `]`, matching
SQLite (no doubled-bracket escape). Single-quoted identifiers remain supported
in identifier positions for compatibility with SQLite's historical syntax.
Parenthesis matching, CSV splitting, identifier reading and UNIQUE classification
share these quote/comment rules across wingman, pilot, victory and numeric rebuilds.
`/* ... */` and `-- ...` comments are trivia outside quotes; literal/comment-looking
text inside identifiers or values stays unchanged. Unremoved definitions and table
prefix/suffix comments are preserved. Comments belonging to a removed UNIQUE may
be removed with it; comments inside a replaced numeric type move before INTEGER.
For the already-supported CHAR(n)/VARCHAR(n) types, whitespace and comments
between the type name and `(n)` belong to the type, including line comments.
Trivia after the complete type stays with the column-constraint tail. Thus
`VARCHAR /* note */ (12) NOT NULL` becomes `/* note */` followed by
`INTEGER NOT NULL`, while `TEXT /* note */ NOT NULL` keeps its trailing comment
in place. This does not add new accepted type families or absorb constraints.

Reserved squad-index ownership is checked under the migration lock before backup
or DDL and again by certification. An existing same-name object on another table,
or a non-index object, raises `SchemaCompatibilityError` without mutation or a
new backup. Repeated opening preserves the original object and schema version.
Only a malformed index owned by `squad_members` can be replaced transactionally.

The migration adds nullable `birthDate`, `evidenceDate`, and `evidenceLocation` reconciliation
evidence, and creates the non-unique, non-partial `idx_squad_members_pilot`
index keyed exactly on ascending `pilotId` with `BINARY` collation. Shared
`index_xinfo` key semantics exclude auxiliary rows and reject expressions,
extra keys, noncanonical collation or descending direction. A malformed reserved
index schedules a backed-up transactional repair even when the database already
declares 3.5. Initial creation and repair share explicit
`ON squad_members(pilotId COLLATE BINARY ASC)` SQL; the historical column's own
collation (including `TEXT COLLATE NOCASE`) is preserved.
Layout certification checks both index semantics and removal of name uniqueness.
It preserves every existing `squad_members.id`, column value, compatible
index/trigger, and personality/memory foreign key. Legacy evidence remains
NULL; migration never invents identities or deduplicates historical rows.
The 3.4-to-3.5 change creates a consistent SQLite backup before modification;
transactional rollback, integrity/FK certification, and reopen remain mandatory.
Use the retained backup for recovery; do not downgrade by rebuilding
name uniqueness over the migrated data.

Versions from 2026-07-30 to 2026-08-04 declared schema `3.1` without
`squad_members.pilotId REFERENCES pilots(id)`. The same rebuild adds that link,
preserving IDs, values, compatible indexes/triggers and dependent rows. If a
wingman references a pilot that does not exist, migration aborts and the
original database is restored; the row is neither removed nor reassigned.

Two older layouts still fail certification, with the original restored:

- databases written before 2026-07-30 (schema `3.0` or earlier), whose
  `diary_entries.pilotId` was created without `NOT NULL`; and
- databases created up to 2026-08-02 and then opened by the versions of
  2026-08-02 (`beee509`) to 2026-08-04, whose numeric conversion left other
  tables referencing dropped `*__text_backup` tables.

Dossier roster metadata now uses payload version 2. Each trusted or candidate
member is `[wingman_id, first_name, last_name, status]`, sorted by persistent ID
for serialization. IDs must be nonempty, unique within each roster, and owned
by the same pilot. Names are presentation only. The importer loads the previous
snapshot, merges/reconciles the incoming members, then reads this generation's
resolved IDs and effective stored statuses before deriving events. All these
operations, the binding digest, roster state, and diary writes share one
transaction. A missing source status therefore cannot erase a trusted status
or cause a duplicate transition when that status reappears.

Comparison, candidate confirmation, and wounded/KIA/missing/new derivation use
persistent IDs. Disappearances still require a matching roster in a different
Dossier generation. Replaying the same digest cannot confirm a candidate or
repeat diary events. Transfers establish a fresh baseline (or a pending one
when the roster is absent), retaining historical member rows and relationships.

Companions stored before schema 3.5 have no personal evidence. The first Dossier that lists only
part of the squadron, as those of the simulator do, sets all of them apart in `retired_wingman_ids` and
starts a pending baseline. Their rows, personalities and memories are kept and never joined by name, and
the companions of the Dossier enter as new rows. Until 3.19 such a row refused every later Dossier
with a companion of the same name, which stopped the whole career without a notice.

The rest of this section describes a Dossier with the complete squadron, which no observed file is.
Legacy list and version-1 payloads remain readable with unknown member IDs.
No name-based upgrade is attempted, even when a name currently looks unique:
a historical occurrence cannot be proven from that name. A trusted legacy
baseline without IDs rejects same-squadron comparison and rolls back the
incoming generation, preserving its previous snapshot and diary. An explicit
squadron transfer may establish a fresh resolved baseline without comparing
legacy members. Previous-squadron precedence is the roster metadata squadron,
then the persisted pilot squadron **only when no `dossier_roster:*` metadata
exists**, then unknown. Present v1/v2 metadata (including an empty squadron or
pending baseline) is never overridden by the pilot row; unknown or unchanged
previous squadron cannot authorize retirement of identity-less candidates.
Before reconciliation, an explicit transfer boundary records the
persistent IDs of historical rows with wholly absent personal evidence in the
version-2 payload's optional `retired_wingman_ids` list. These rows are excluded
from subsequent candidate searches, including across a pending baseline,
candidate confirmation, and reopen. No row or relationship is removed, no name
is used to infer continuity, and partially populated evidence is not bypassed.
Absent retirement metadata defaults to an empty set; IDs must remain unique,
owned by the career, evidence-less, and outside the active/candidate roster.
An old untrusted list, or an empty pending baseline, can also
establish a new baseline without attributing historical events by name. Invalid
version-2 IDs (including duplicates or another pilot's IDs) reject the import.
Resolving a blocked trusted legacy baseline requires independent identity
evidence; automatic historical repair is outside this slice.

The public `get_wingmen_by_pilot()` contract stays exactly `{fName, sName, status}`.
The separate `get_wingmen_with_identity_by_pilot()` projection adds only `id` and
serves roster ownership checks, legacy state loading, resolved-roster loading and
the identity-aware event compatibility entry point. Both use one repository query.

The compatibility `process_wingmen_changes` entry point accepts programmatic
persistent IDs only. Parsed Dossier members must use the atomic Dossier importer
so generation-local IDs cannot become comparison keys before reconciliation.

### Invalid Dossier roster generations

Roster recognition is separate from rank validation. In the variable region
after the fixed pilot fields, a complete layout through evidence location identifies
a roster occurrence independently of field validity. The supported short base
form has exactly six semicolon-separated positional fields in this same region:
rank, first name, surname, skill, morale, status. Its arity recognizes it before
any value is validated, even when all six fields are malformed or empty. Fixed
decoration slots are outside this region; unrelated variable prose records do
not acquire roster semantics merely by containing semicolons. This is not a
generic `len(parts) >= 6` rule. Other partial extended forms retain their existing
positional recognition; this correction adds no new Dossier format inference.
Unrelated semicolon records (such as decorations) are not roster members.
Unknown/empty ranks, invalid required names, malformed supported numeric fields
or a recognized truncated record reject the entire Dossier as `invalid-roster`. FileProcessor
returns permanent `PARSER_REJECTED` before the Dossier transaction, without a
successful digest, core updates, diary effects or trusted/candidate roster changes.
Repeated malformed generations cannot confirm disappearance. Optional missing
numeric fields remain unavailable; malformed values are never fabricated as zero.
A corrected generation resumes the normal identity-aware baseline/candidate flow.

## Schema 3.4 victory occurrence migration

Issue #136 retains this schema unchanged. `pilots.nation` is the recoverable
source evidence; `NationService` derives the closed playable nation, separate
service and known/missing/unsupported state on read. Existing rows are not
rewritten, and no migration backup is created for this semantic interpretation.
Legacy compatibility, transaction rollback and reopen are tested. See
[the nation/service storage decision](architecture/nation-service.md).

Schema 3.4 removes the lossy victory uniqueness rule on
`(pilotId, date, time, enemyType)`. Those values describe a visible claim but
cannot identify one occurrence: two valid claims may share every value in that
tuple. The replacement `victory_source_records` table maps a privacy-safe,
versioned source-position digest to one stable victory ID. A second verified
position in the same source therefore remains a distinct row, while replaying
the same position resolves the existing row. Compatible records from another
source may become aliases of that row only when the match is unambiguous;
ambiguous records are left unchanged and reported as unresolved instead of
being guessed or silently discarded.

The canonical non-unique `idx_victories_pilot` index keeps first-import and
cross-source candidate lookups bounded to one pilot after the legacy composite
index is removed. New databases create it directly; migration detects and
repairs its absence after taking a backup, and schema certification verifies
its non-unique `pilotId` key semantics.

Existing victory IDs, pilot ownership, mission associations, and every victory
column are copied unchanged during the table rebuild. Existing rows begin with
no fabricated source alias. Their first deterministic replay may attach a
verified alias when exactly one compatible row exists. Decoration rows are not
rebuilt: their stable `(pilotId, name)` row is enriched in place under the same
non-destructive source-authority policy.

The 3.3-to-3.4 transformation is performed inside one migration transaction
after a validated SQLite backup. Failure rolls back and restores that backup.
Success requires `PRAGMA foreign_key_check`, `PRAGMA integrity_check`, complete
schema certification, and a successful close and reopen. The retained backup
continues to use the recovery procedure below.

## Schema 3.3 campaign namespace migration

Schema 3.3 replaces the global `pilot_slot_bindings.slot` primary key with the
composite key `(campaign_namespace, slot)`. A slot is now reusable across
configured campaign roots without allowing one root to replace another root's
active binding. Dossier, Log, Claims, and Squads processing carries the same
namespace to the persistence boundary, so a dependent file can resolve only the
career bound inside its own root.

The namespace is `root-v1:` plus the SHA-256 digest of the canonical configured
root. Canonicalization uses Windows path identity rules for drive-letter case,
separator aliases, `.`/`..`, UNC paths, and Win32 extended-length spellings.
The database and diagnostics retain only the versioned digest, never the raw
configured path. Duplicate or overlapping configured roots are rejected before
database or worker startup because a file would not have one unambiguous owner.

Existing 3.2 bindings require an explicit legacy decision:

- with exactly one configured root, every legacy binding is assigned to that
  root's namespace;
- with more than one configured root and any legacy binding, migration aborts
  and restores the verified backup instead of guessing ownership;
- when no root context is available, bindings use the documented reserved
  namespace `legacy-v3.2`; a later startup may assign it to exactly one
  configured root, while multi-root startup still aborts safely.

Pilot IDs and every existing mission, victory, decoration, squad member, RPG
state, and diary relationship remain unchanged. The 3.2-to-3.3 rebuild uses the
pre-migration SQLite backup and one transaction, then requires
`PRAGMA foreign_key_check`, `PRAGMA integrity_check`, schema certification, and
a successful reopen. The migration backup is retained after success or recovery.

## Schema 3.2 career identity migration

Schema 3.2 removes the uniqueness constraint from `pilots.name`. A display name
is presentation data and may belong to more than one career. The migration
rebuilds the table without changing existing pilot IDs, then preserves the
foreign-key ownership of missions, victories, decorations, squad members, RPG
state, and diary entries. A non-unique `idx_pilots_name` remains available for
lookup.

The new `pilot_slot_bindings` table records one current `pilotId` for each
positive WoFF pilot slot together with the verified Dossier digest. Migration
seeds a binding only when legacy source filenames identify exactly one pilot for
that slot. Ambiguous slots remain unbound. Every migrated binding starts with a
NULL digest and therefore rejects `Log`, `Claims`, and `Squads` writes until a
stable `Pilot{N}Dossier.txt` snapshot refreshes it.

Legacy career recovery is confined to those migration-seeded bindings. During
normal Dossier processing, an unbound `(campaign_namespace, slot)` always keeps
the incoming career ID; it never searches globally by display name and slot.
This prevents an unbound career retired in one campaign namespace from being
claimed by another namespace while preserving IDs and relationships whenever
migration established unambiguous ownership.

A Dossier whose display name changes in an already bound slot creates a new
career and rotates only the current binding. The prior pilot row, relationships,
RPG state, and diary remain attached to the prior ID. A matching-name Dossier in
the same slot is treated as a replay only while that binding remains current.
Confirmed vacancy releases the binding, so even a same-name arrival starts a new
career.

A replacement that nobody observed is recognized by the enlistment (#87). The
first record of `PilotSquads` keeps its date and time for the whole career, and
a new pilot has another one. When a new Dossier arrives for a bound slot with
the same name, and `PilotSquads` states another time than the one stored in
`service_records`, a new career starts and the binding rotates, as for a new
name. The enlistment day must agree with the Dossier. `Log`, `Claims` and
`Squads` of the new pilot wait for that Dossier. Without a stored enlistment or
a readable file, and for two pilots with the same name, slot, enlistment date
and time, the current career goes on. Careers already joined by an earlier
version are not separated.

Live XML and `Mission.log` ingestion cannot establish a supported career
identity and performs no persistent write. Slot-dependent files require both a
current binding and an exact match with the stable sibling Dossier digest.

The 3.1-to-3.2 transformation uses the same pre-migration SQLite backup and
transactional rollback procedure described below. Certification requires
`PRAGMA foreign_key_check` to return no rows, `PRAGMA integrity_check` to return
`ok`, and the migrated database to reopen under the current schema contract.
The migration backup is retained after both successful migration and recovery.

## Pilot-slot vacancy without a schema migration

Issue #122 keeps schema 3.4 unchanged. After a complete, stable absence
observation, one transaction compares the exact observed binding, deletes only
that `(campaign_namespace, slot)` binding, and advances its lifecycle counter in
the existing `meta` table under
`pilot_slot_vacancy:<campaign_namespace>:<slot>`. Missing counters mean zero.
This counter is not a pilot ID or military status; it prevents already retained
pre-vacancy snapshots from writing into a later career in the same slot.

The pilot, career namespace ownership, missions, victories, decorations, RPG,
diary, and squadron history are not rewritten or deleted. Existing databases
need no reseeding, DDL, or version change. A failed transaction rolls back both
the binding release and counter increment; a committed boundary survives reopen.
`woff/tests/test_pilot_vacancy.py` enforces rollback, historical preservation,
same-name reuse, reopen, integrity, and foreign-key checks. Normal export-backup
configuration remains applicable; this operation does not alter WoFF files.

## Automatic migration protection

Before changing a supported existing database, WoFF Mate creates a consistent SQLite backup under `.woff-migration-backups/`, beside the active database. Its filename follows `<database>.YYYYMMDDHHMMSS[.<counter>].backup.sqlite`; for example, `.woff-migration-backups/woff.sqlite.20260812120000.backup.sqlite`. A numeric counter is added on collision, ensuring unique names without overwriting an earlier backup.

The backup uses SQLite `Connection.backup()`, not a live-file copy. The success message is emitted only after `Connection.backup()` completes, `PRAGMA integrity_check` succeeds, and both SQLite connections close. Directory synchronization is requested through `_fsync_directory()` only on platforms supported by that implementation. Windows does not receive the same directory-`fsync` guarantee. The message confirms a validated backup; it does not guarantee that the file will survive a sudden power loss.

```text
Migration backup created: <sanitized backup path>
```

WoFF Mate never deletes migration backups automatically. All valid backups remain until manual removal, including after successful or failed restoration.

If migration fails and automatic restoration succeeds, the original migration error is raised after:

```text
Migration failed. Automatic restore completed from: <sanitized backup path>
```

If both migration and restoration fail, the restoration error remains visible and the backup remains available:

```text
Migration failed and the automatic restore failed too. Backup kept at: <sanitized backup path>
```

If a recorded backup disappears before restoration, restoration fails without claiming that the backup was preserved:

```text
Migration failed and the recorded migration backup is unavailable at: <sanitized backup path>
```

## Offline manual restoration on Windows

Use this only after automatic recovery failed or under support guidance. These neutral PowerShell examples use `C:\WoFFMate\data\woff.sqlite`.

1. **Close every WoFF Mate process**, terminal, watchdog, and SQLite viewer. Restoration must be offline.
2. Create a uniquely named safety directory and preserve the active database plus SQLite `-wal`, `-shm`, and `-journal` files:

   ```powershell
   $ErrorActionPreference = 'Stop'
   $Data = 'C:\WoFFMate\data'
   $Database = Join-Path $Data 'woff.sqlite'
   $Safety = Join-Path $Data ('recovery-safety-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
   if (-not (Test-Path -LiteralPath $Database -PathType Leaf)) {
     throw 'Active database not found'
   }
   New-Item -ItemType Directory -Path $Safety -ErrorAction Stop | Out-Null
   $Sources = @($Database, "$Database-wal", "$Database-shm", "$Database-journal") |
     Where-Object { Test-Path -LiteralPath $_ -PathType Leaf }
   foreach ($Source in $Sources) {
     Copy-Item -LiteralPath $Source -Destination $Safety -ErrorAction Stop
     $Destination = Join-Path $Safety (Split-Path -Leaf $Source)
     if (-not (Test-Path -LiteralPath $Destination -PathType Leaf)) {
       throw "Safety copy missing: $Destination"
     }
     if ((Get-FileHash -LiteralPath $Source -Algorithm SHA256).Hash -ne
         (Get-FileHash -LiteralPath $Destination -Algorithm SHA256).Hash) {
       throw "Safety copy hash mismatch: $Destination"
     }
   }
   ```

3. Restore the preserved backup into a uniquely named temporary database in the same directory as the active database. The Python command opens and validates the backup source first through an absolute, read-only URI, keeps that source connection open throughout restoration, and validates the temporary database. Both `PRAGMA integrity_check` calls must return exactly `ok`, and `PRAGMA foreign_key_check` must return no rows. It exits nonzero if opening, copying, or validation fails, without opening or changing the active database or its sidecars:

   ```powershell
   $Backup = Join-Path $Data '.woff-migration-backups\woff.sqlite.20260812120000.backup.sqlite'
   $Staging = Join-Path $Data ('.woff-restore-' + [guid]::NewGuid().ToString('N') + '.sqlite')
   $RestoreScript = @'
   import sqlite3, sys
   from pathlib import Path

   source_uri = Path(sys.argv[1]).resolve().as_uri() + '?mode=ro'
   source = sqlite3.connect(source_uri, uri=True)
   try:
       if source.execute('PRAGMA integrity_check').fetchone() != ('ok',):
           raise RuntimeError('Migration backup integrity check failed')
       staging = sqlite3.connect(sys.argv[2])
       try:
           source.backup(staging)
           integrity = staging.execute('PRAGMA integrity_check').fetchone()
           foreign_keys = staging.execute('PRAGMA foreign_key_check').fetchall()
           if integrity != ('ok',) or foreign_keys != []:
               raise RuntimeError('Staging database validation failed')
       finally:
           staging.close()
   finally:
       source.close()
   '@
   python -c $RestoreScript $Backup $Staging
   if ($LASTEXITCODE -ne 0) {
     if (Test-Path -LiteralPath $Staging -PathType Leaf) {
       Remove-Item -LiteralPath $Staging -ErrorAction Stop
     }
     throw 'Backup staging or validation failed; active database was not changed'
   }
   ```

4. Only after the safety copy and staging validation succeed, remove the offline active database and sidecars, then move the validated staging database into place:

   ```powershell
   @($Database, "$Database-wal", "$Database-shm", "$Database-journal") |
     Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } |
     ForEach-Object { Remove-Item -LiteralPath $_ -ErrorAction Stop }
   Move-Item -LiteralPath $Staging -Destination $Database -ErrorAction Stop
   ```

5. Validate the installed database again through an absolute, read-only URI. The command cannot create a missing database and exits nonzero if the database is missing, unreadable, invalid, or does not return exactly `ok` with no foreign-key rows:

   ```powershell
   if (-not (Test-Path -LiteralPath $Database -PathType Leaf)) {
     throw 'Installed database not found'
   }
   $ValidationScript = @'
   import sqlite3, sys
   from pathlib import Path

   database_uri = Path(sys.argv[1]).resolve().as_uri() + '?mode=ro'
   database = sqlite3.connect(database_uri, uri=True)
   try:
       integrity = database.execute('PRAGMA integrity_check').fetchone()
       foreign_keys = database.execute('PRAGMA foreign_key_check').fetchall()
       if integrity != ('ok',) or foreign_keys != []:
           raise RuntimeError('Installed database validation failed')
   finally:
       database.close()
   '@
   python -c $ValidationScript $Database
   if ($LASTEXITCODE -ne 0) {
     throw 'Installed database validation failed'
   }
   ```

6. Reopen WoFF Mate and verify the expected campaign information. Keep both the migration backup and safety copy until validation and successful reopening are complete.

If any recovery step fails, close every process again, preserve the failed result separately, and restore the original files (database, WAL, SHM, and journal) from the safety directory. Keep both the backup and safety copy until recovery and reopening succeed.
