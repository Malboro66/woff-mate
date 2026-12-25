"""Who flew with the player: read from mission.log, stored by flight, migrated, never a new career."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from ..config import WatchdogConfig
from ..database import DatabaseManager
from ..handler import WoFFEventHandler
from ..parsers.mission_log_parser import WoFFMissionLogParser
from ..version import SCHEMA_VERSION
from ..woff_watchdog import WoFFWatchdog

WINGMEN = ('<Unit Type="Scout A" PilotFirstName="Fictional" PilotLastName="Birch"/>'
           '<Unit Type="Scout B" PilotFirstName=" Fictional " PilotLastName="Cedar"/>'
           '<Unit Type="Scout B"/><Unit/>')
EXPECTED = [("Fictional Birch", "Scout A"), ("Fictional Cedar", "Scout B"), (None, "Scout B")]


def _file(units: str = WINGMEN, time: str = ' Time="9:05"') -> bytes:
    return (f'2026/01/01 10:00:00 SIM MAIN\n<Mission><Params Date="9/21/1916"{time}/>'
            '<AirFormation><Unit Type="Bomber" PilotFirstName="Fictional" PilotLastName="Stranger"/></AirFormation>'
            f'<AirFormation SquadName="Sample Squadron"><Unit Type="Scout A" IsPlayer="y"/>{units}</AirFormation>'
            "</Mission>\n").encode()


def _record(db: DatabaseManager, data: bytes) -> bool:
    parser = WoFFMissionLogParser()
    assert parser.parse_bytes(data, "mission.log") and parser.mission is not None
    return db.record_flight(parser.mission, parser.companions, parser.plan())


def _query(path: Path, sql: str) -> list[tuple]:
    with closing(sqlite3.connect(path)) as connection:
        return connection.execute(sql).fetchall()


def _rows(path: Path) -> list[tuple]:
    return _query(path, "SELECT name, companionAircraft FROM mission_companions ORDER BY date, time, position")


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "careers.db"


def test_only_the_formation_of_the_player_is_kept_by_flight(path: Path) -> None:
    db = DatabaseManager(str(path))
    assert _record(db, _file())
    assert _rows(path) == EXPECTED
    assert _query(path, "SELECT DISTINCT date, time, aircraft FROM mission_companions") == [
        ("1916-09-21", "09:05", "Scout A")]
    assert _query(path, "SELECT (SELECT COUNT(*) FROM pilots) + (SELECT COUNT(*) FROM missions)") == [(0,)]
    db.close()


def test_a_known_flight_needs_no_write_and_a_new_statement_replaces_it(path: Path) -> None:
    db = DatabaseManager(str(path))
    assert _record(db, _file())
    with closing(sqlite3.connect(path)) as other:
        other.execute("BEGIN IMMEDIATE")
        assert _record(db, _file())
        other.rollback()
    assert _record(db, _file(time=' Time="14:30"'))
    assert len(_rows(path)) == 6
    assert _record(db, _file(units=""))
    assert _rows(path) == EXPECTED  # Only the later flight is left.
    db.close()


def test_accents_survive_and_the_case_of_the_aircraft_makes_no_new_flight(path: Path) -> None:
    db = DatabaseManager(str(path))
    unit = '<Unit Type="Scout B" PilotFirstName="Jürgen" PilotLastName="Probe"/>'
    text = _file(units=unit).decode()
    assert _record(db, text.encode("cp1252"))
    assert _record(db, text.replace("Scout A", "SCOUT A").encode("utf-8"))
    assert _rows(path) == [("Jürgen Probe", "Scout B")]
    # A line in another encoding, before or after the mission, leaves the names alone.
    assert _record(db, "Pfad Köln\n".encode("cp1252") + text.encode("utf-8") + "Müller\n".encode("cp1252"))
    assert _rows(path) == [("Jürgen Probe", "Scout B")]
    db.close()


def test_the_file_of_another_squadron_does_not_replace_the_flight(path: Path) -> None:
    db = DatabaseManager(str(path))
    assert _record(db, _file())
    assert _record(db, _file().replace(b"Sample Squadron", b"Other Squadron"))
    assert len(_rows(path)) == 6
    db.close()


def test_a_flight_without_a_start_time_is_not_kept(path: Path) -> None:
    db = DatabaseManager(str(path))
    assert not _record(db, _file(time=""))
    assert _rows(path) == []
    db.close()


@pytest.mark.parametrize(("extensions", "watched"), [
    ([".txt", ".log"], "Logs"), ([".txt", ".log"], ""), ([".log"], "Logs"), ([".txt"], "Logs")])
def test_the_last_flight_is_read_when_the_program_starts(
    tmp_path: Path, extensions: list[str], watched: str
) -> None:
    logs = tmp_path / "game" / "Logs"
    logs.mkdir(parents=True)
    (logs / "mission.log").write_bytes(_file())
    config = WatchdogConfig(
        watch_paths=[str(tmp_path / "game" / watched)], export_path=str(tmp_path / "export" / "careers.db"),
        watched_extensions=extensions, stability_timeout_sec=2, stability_check_interval_sec=0.01)
    watchdog = WoFFWatchdog(config)
    try:
        assert watchdog.start()
        handler = watchdog._handler
        assert handler is not None and handler.wait_initial([str(logs / "mission.log")], 20)
        assert _rows(Path(config.export_path)) == (EXPECTED if ".log" in extensions else [])
        assert ".txt" not in extensions or watchdog.reconciliation_complete
    finally:
        watchdog._cleanup(suppress_errors=True)


@pytest.mark.parametrize("queue_fails", [False, True])
def test_an_unreadable_last_flight_does_not_stop_the_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, queue_fails: bool
) -> None:
    logs = tmp_path / "Logs"
    logs.mkdir()
    (logs / "mission.log").write_bytes(b"not a mission")
    watchdog = WoFFWatchdog(WatchdogConfig(
        watch_paths=[str(logs)], export_path=str(tmp_path / "export" / "careers.db"),
        stability_timeout_sec=2, stability_check_interval_sec=0.01))
    if queue_fails:
        def fail(*_args: object) -> bool:
            raise RuntimeError("can't start new thread")
        monkeypatch.setattr(WoFFEventHandler, "submit_initial", fail)
    try:
        assert watchdog.start() and watchdog.reconciliation_complete
    finally:
        watchdog._cleanup(suppress_errors=True)


def test_migration_from_38_adds_the_table_and_a_failure_changes_nothing(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    DatabaseManager(str(path)).close()
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("DROP TABLE mission_companions")
        connection.execute("UPDATE meta SET value = '3.8' WHERE key = 'schema_version'")
    before = _query(path, "SELECT name, sql FROM sqlite_master ORDER BY name")

    def fail(*_args: object) -> None:
        raise sqlite3.DatabaseError("injected failure")

    with monkeypatch.context() as patch:
        patch.setattr(DatabaseManager, "_validate_schema_contract", fail)
        with pytest.raises(sqlite3.DatabaseError, match="injected failure"):
            DatabaseManager(str(path))
    assert _query(path, "SELECT name, sql FROM sqlite_master ORDER BY name") == before
    db = DatabaseManager(str(path))
    assert _record(db, _file())
    db.close()
    assert _query(path, "SELECT value FROM meta WHERE key = 'schema_version'") == [(SCHEMA_VERSION,)]
    assert list((path.parent / ".woff-migration-backups").glob("*.backup.sqlite"))
