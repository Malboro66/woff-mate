"""Demonstrate on the campaign of this computer that WoFF Mate neither loses nor invents data.

    python scripts/demonstrate_recovery.py --config config.json

Product Gate A asks for this record. The game's files are only read. The database is only
copied, and every import goes to a temporary folder that is deleted at the end. The report has
counts and no name, path or text of the campaign, so it can be shared. Close the game and
WoFF Mate first: a file that changes meanwhile makes a check fail.
"""
from __future__ import annotations

import argparse
import hashlib
import logging
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Sequence
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from woff.config import WatchdogConfig, load_config  # noqa: E402
from woff.version import SCHEMA_VERSION  # noqa: E402
from woff.woff_watchdog import WoFFWatchdog  # noqa: E402

KILLED = 9
WAIT_SECONDS = 120
_PILOT_FILE = re.compile(r"pilot(\d+)(dossier|log|claims|squads)\.txt", re.I)
_WRITES = ("INSERT", "UPDATE", "DELETE", "REPLACE")
_VOLATILE = re.compile(r"id|.*Id|.*_id|.*[aA]t|content_digest|dossier_digest|last_.*")
# Tables that WoFF Mate writes again from others, or whose keys are not records of the campaign.
_DERIVED = {"meta", "pilot_rpg_stats", "rpg_states", "rpg_memories", "rpg_changes"}
_NAMES = {"pilots": "careers", "missions": "missions", "victories": "claims", "diary_entries": "diary entries",
          "rpg_events": "story events"}


def run_import(config: WatchdogConfig) -> bool:
    """One start of WoFF Mate: every file that is already there, then a normal end."""
    try:
        watchdog = WoFFWatchdog(config)
        if not watchdog.start():
            return False
        limit = time.monotonic() + WAIT_SECONDS
        while not watchdog.reconciliation_complete and time.monotonic() < limit:
            time.sleep(0.05)
        complete = watchdog.reconciliation_complete
        watchdog.stop()
        return complete
    except Exception:  # noqa: BLE001 - a refusal; its text may have a path
        return False


def import_and_die(config: WatchdogConfig, at: int) -> None:
    """The same import in this process, which ends without any cleaning at one write."""
    connect: Callable[..., sqlite3.Connection] = sqlite3.connect
    written = 0

    def count(statement: str) -> None:
        nonlocal written
        if statement.lstrip().upper().startswith(_WRITES):
            written += 1
            if written == at:
                os._exit(KILLED)

    def traced(*args: Any, **kwargs: Any) -> sqlite3.Connection:
        connection = connect(*args, **kwargs)
        connection.set_trace_callback(count)
        return connection

    sqlite3.connect = traced  # type: ignore[assignment]
    run_import(config)
    print(written)


def copy_database(source: Path, target: Path) -> None:
    """Copy the closed files, because opening the source would leave others beside it."""
    for suffix in ("", "-wal"):
        if (part := Path(f"{source}{suffix}")).is_file():
            shutil.copyfile(part, f"{target}{suffix}")


def rows(database: Path, sql: str) -> list[tuple[Any, ...]]:
    with closing(sqlite3.connect(database)) as connection:
        try:
            return [tuple(row) for row in connection.execute(sql)]
        except sqlite3.OperationalError:  # A table that an older database does not have.
            return []


def healthy(database: Path) -> bool:
    return (rows(database, "PRAGMA integrity_check") == [("ok",)]
            and not rows(database, "PRAGMA foreign_key_check"))


def contents(database: Path) -> dict[str, Counter[tuple[str, ...]]]:
    """Every table without generated identifiers and times, with each row under its career.

    ``pilot_rpg_stats`` is left out: the old formula of fatigue, morale and stress has a random part.
    """
    with closing(sqlite3.connect(database)) as connection:
        connection.row_factory = sqlite3.Row
        owners = {row["id"]: f"{row['name']}|{row['enlisted']}" for row in connection.execute("SELECT * FROM pilots")}
        tables = [name for (name,) in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' AND name NOT IN ('meta', 'pilot_rpg_stats')")]
        return {table: Counter(
            (owners.get(dict(row).get("pilotId"), ""),
             *(f"{key}={value}" for key, value in dict(row).items() if not _VOLATILE.fullmatch(key)))
            for row in connection.execute(f'SELECT * FROM "{table}"')) for table in tables}


def records(database: Path) -> dict[str, dict[tuple[Any, ...], dict[str, Any]]]:
    """Every record of the campaign by its key."""
    with closing(sqlite3.connect(database)) as connection:
        connection.row_factory = sqlite3.Row
        found: dict[str, dict[tuple[Any, ...], dict[str, Any]]] = {}
        for [table] in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'").fetchall():
            key = [row["name"] for row in connection.execute(f'PRAGMA table_info("{table}")') if row["pk"]]
            if table not in _DERIVED and key:
                found[table] = {tuple(row[name] for name in key): dict(row)
                                for row in connection.execute(f'SELECT * FROM "{table}"')}
        return found


def lost_records(had: dict[str, dict[tuple[Any, ...], dict[str, Any]]], database: Path) -> dict[str, int]:
    """By table, how many records disappeared or lost a value that they had."""
    has = records(database)

    def emptied(old: dict[str, Any], new: dict[str, Any]) -> bool:
        # The migration to schema 3.12 moves a wrong witness to its right column.
        return any(value not in (None, "") and new.get(name) in (None, "")
                   for name, value in old.items() if name != "witnesses") or (
                       bool(old.get("confirmed")) and not new.get("confirmed"))

    lost = {table: sum(key not in has.get(table, {}) or emptied(old, has[table][key]) for key, old in rows_.items())
            for table, rows_ in had.items()}
    return {table: count for table, count in lost.items() if count}


def fingerprint(folders: Sequence[str]) -> dict[str, str]:
    return {str(path): hashlib.sha256(path.read_bytes()).hexdigest()
            for folder in folders for path in sorted(Path(folder).rglob("*"))
            if path.is_file() and (_PILOT_FILE.fullmatch(path.name) or path.name.casefold() == "mission.log")}


def stated(folders: Sequence[str]) -> dict[int, dict[str, int]]:
    """How many flights and claims the game's own files list for each pilot that has a Dossier."""
    found: dict[int, dict[str, int]] = {}
    names = list(fingerprint(folders))
    for name in names:
        match = _PILOT_FILE.fullmatch(Path(name).name)
        if match is not None and match[2].casefold() == "dossier":
            found[int(match[1])] = {}
    for name in names:
        match = _PILOT_FILE.fullmatch(Path(name).name)
        if match is None or match[2].casefold() not in ("log", "claims") or int(match[1]) not in found:
            continue
        records = [line for line in Path(name).read_text(encoding="cp1252", errors="replace").splitlines()[1:]
                   if re.match(r"\s*\d", line) and "confirmation received of claim" not in line.casefold()]
        found[int(match[1])][match[2].casefold()] = len(records)
    return found


def stored(database: Path) -> dict[int, dict[str, int]]:
    return {slot: {"log": log, "claims": claims} for slot, log, claims in rows(database, """
        SELECT slot, (SELECT COUNT(*) FROM missions WHERE missions.pilotId = b.pilotId),
               (SELECT COUNT(*) FROM victories WHERE victories.pilotId = b.pilotId)
        FROM pilot_slot_bindings AS b""")}


def demonstrate(config_path: Path, config: WatchdogConfig, kills: int) -> bool:
    results: list[bool] = []

    def check(passed: bool, text: str) -> None:
        results.append(passed)
        print(f"[{'PASS' if passed else 'FAIL'}] {text}")

    before = fingerprint(config.watch_paths)
    print(f"Schema {SCHEMA_VERSION}, Python {sys.version.split()[0]}, {sys.platform}; {len(before)} campaign files")
    # On Windows a file of the database can stay open for a moment after its last connection.
    with tempfile.TemporaryDirectory(prefix="woff-mate-demo-", ignore_cleanup_errors=True) as folder:
        home = Path(folder)

        def on(name: str) -> tuple[Path, WatchdogConfig]:
            path = home / name / "campaign.sqlite"
            path.parent.mkdir()
            return path, replace(config, export_path=str(path), backup_export=False,
                                 discovery_log_path=str(path.parent / "discovery.log"))

        def child(database: Path, at: int) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [sys.executable, __file__, "--config", str(config_path), "--die", str(at), "--into", str(database)],
                capture_output=True, text=True, timeout=2 * WAIT_SECONDS)

        whole, whole_config = on("whole")
        check(run_import(whole_config) and healthy(whole), "a complete import into a new database")
        listed, kept = stated(config.watch_paths), stored(whole)
        same = [slot for slot in listed if slot in kept and all(kept.get(slot, {}).get(kind) == n for kind, n in listed[slot].items())]
        flights = sum(counts.get("log", 0) for counts in listed.values())
        claims = sum(counts.get("claims", 0) for counts in listed.values())
        check(bool(listed) and len(same) == len(listed),
              f"{len(same)} of {len(listed)} pilots have exactly the {flights} flights and {claims} claims of the files")
        reference = contents(whole)
        check(run_import(whole_config) and contents(whole) == reference, "a second import changes nothing")

        counted, _ = on("counted")
        output = child(counted, 0).stdout.split()
        writes = int(output[-1]) if output else 0
        equal = died = 0
        for number in range(1, kills + 1):
            broken, broken_config = on(f"broken-{number}")
            died += child(broken, max(1, writes * number // (kills + 1))).returncode == KILLED
            equal += run_import(broken_config) and healthy(broken) and contents(broken) == reference
        check(died == equal == kills,
              f"{died} of {kills} imports killed while writing; {equal} equal to the complete one after a restart")

        lost, lost_config = on("lost")
        copy_database(whole, home / "backup.sqlite")
        lost.write_bytes(whole.read_bytes()[:2048] + b"\xff" * 4096)
        damaged = lost.read_bytes()
        check(not run_import(lost_config) and lost.read_bytes() == damaged, "a damaged database is refused and not replaced")
        for leftover in lost.parent.glob("campaign.sqlite*"):
            leftover.unlink()
        copy_database(home / "backup.sqlite", lost)
        check(run_import(lost_config) and healthy(lost) and contents(lost) == reference,
              "the backup put in its place has everything, and goes on importing")

        own = Path(config.export_path)
        if own.is_file():
            mine, mine_config = on("mine")
            copy_database(own, mine)
            had = records(mine)
            done = run_import(mine_config)
            gone = lost_records(had, mine)
            diary = records(mine).get("diary_entries", {})
            rewritten = sum(key in diary and diary[key]["narrative"] != old["narrative"]
                            for key, old in had.get("diary_entries", {}).items())
            check(done and healthy(mine) and not gone,
                  f"a copy of your database lost nothing of its {sum(map(len, had.values()))} records: "
                  + ", ".join(f"{len(had.get(table, {}))} {name}" for table, name in _NAMES.items())
                  + "".join(f"; {count} lost in {table}" for table, count in gone.items()))
            print(f"[----] {rewritten} diary entries have another text after a correction of the import")
            kept = stored(mine)
            whole_slots = [slot for slot in listed
                           if all(kept.get(slot, {}).get(kind, -1) >= n for kind, n in listed[slot].items())
                           and slot in kept]
            check(len(whole_slots) == len(listed),
                  f"in that copy, {len(whole_slots)} of {len(listed)} pilots have all the flights and claims of the files")
            after = contents(mine)
            check(run_import(mine_config) and contents(mine) == after, "importing again into that copy changes nothing")
        else:
            print("[----] no database at the configured place, so none was copied")
    check(fingerprint(config.watch_paths) == before, "the game's files are the same as before")
    print("RESULT:", "PASS" if all(results) else "FAIL")
    return all(results)


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--kills", type=int, default=6)
    parser.add_argument("--die", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--into", help=argparse.SUPPRESS)
    options = parser.parse_args()
    if not options.config.is_file():
        parser.error("the configuration file does not exist")
    if options.kills < 1:
        parser.error("--kills needs at least 1, or no interrupted import is tested")
    logging.disable(logging.CRITICAL)
    try:
        config = load_config(str(options.config))
    except Exception as error:  # noqa: BLE001 - its text may have a path
        parser.error(f"the configuration file cannot be read ({type(error).__name__})")
    if len({Path(name).parent for name in fingerprint(config.watch_paths) if "dossier" in Path(name).name.casefold()}) != 1:
        parser.error("this needs exactly one folder with the files of the pilots")
    if options.die is not None:
        import_and_die(replace(config, export_path=options.into, backup_export=False,
                               discovery_log_path=options.into + ".log"), options.die)
        return 0
    try:
        return 0 if demonstrate(options.config, config, options.kills) else 1
    except Exception as error:  # noqa: BLE001 - its text may have a path
        print("RESULT: FAIL,", type(error).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
