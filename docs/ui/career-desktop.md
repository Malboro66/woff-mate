# Experimental career window

`woff_desktop.py` opens the desktop window over the local WoFF Mate database instead of the synthetic catalog.

**Status:** experimental. The maintainer asked on 2026-12-23 to start connecting the new window to real data. That request approves no Product Gate, does not complete P1 and authorizes no release, launcher or installer. The P0 command (`python -m woff.p0_desktop`) and its bundle stay synthetic.

## Run it

From the source folder, in the project's virtual environment:

```powershell
pip install -e ".[ui]"
woff-watchdog --config config.json
python woff_desktop.py --config config.json
```

`woff-watchdog` imports the campaign files and keeps running. It can stay open in another terminal or be closed with Ctrl+C. `--db` opens a database file directly. The window needs at least one imported career.

## Data path

`window -> CareerQueries -> CareerReader -> SQLite (mode=ro)`

- `woff/repositories/career_reader.py` holds the SQL. It only reads.
- `woff/career_queries.py` turns rows into the snapshots of `woff/ui_contracts.py`. Each request opens the database, reads one consistent generation and closes it.
- `woff/career_views.py` carries decorations and member status, which the closed contracts have no field for.
- The window never reads game files. Opening a view again shows what the watchdog imported since. The list of careers is read once, when the window opens. The War Diary shows 50 entries at a time.

SQLite may create its own `-shm` and `-wal` files beside the database while it is read. The database file is not changed.

## What each value means

| Value | Source |
|---|---|
| Observed | When the career was last updated in the database. Whether the game has moved on since is unknown. |
| Flight time | Sum of the stored mission durations. Unknown unless every mission counted by the Dossier is stored with a duration. |
| Claims | Number of stored claim records. Unknown while the Dossier counts more claims or victories than the records hold. |
| Claims and confirmed, per mission | Claim records linked to the mission. Zero needs evidence: both are unknown when the records do not cover the Dossier counters, the mission reports more claims, or a claim without a mission may belong to it. An undecided claim leaves the confirmations unknown. |
| Missions without a complete date and time | Not listed, because the closed contract orders by time. Operations and Missions say how many. No latest mission is named while one of them may be newer. |
| Decorations | Awards imported from the Dossier. |
| Squadron | Imported members that are not retired. A notice appears when the Dossier listed only part of the squadron. |

`pilots.flminutes` is not shown. In the one real Dossier examined, the field it comes from (index 11) followed the hour and minute of the campaign clock and held 28 for a career whose eight flights add up to 104 minutes.

## Not included

Reports have no stored source, so that view says so. The pilot photo and medal pictures belong to #235. Mission detail, automatic refresh, editing and any control of the game or the watchdog are outside this window.

## Checks

`tests/test_career_queries.py` covers the queries with a fictional database: homonyms, unknown values, failures, and an unchanged database file. `tests/test_p0_desktop.py` opens the window over the same database.
