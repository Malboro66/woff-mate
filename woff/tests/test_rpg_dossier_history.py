"""Step 1 of the RPG plan: each Dossier leaves a dated record."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from .. import database as database_module
from ..database import DatabaseManager
from ..models import WoFFPilot
from ..repositories.dossier import DossierRecordRepository
from ..version import SCHEMA_VERSION
from .test_issue96_observed_partial_roster import (
    _encode_dossier,
    _physical_lines,
)

pytestmark = pytest.mark.usefixtures("no_arrival_entry")


def _import(processor, path, data: bytes) -> None:
    path.write_bytes(data)
    assert processor.process(str(path), "modified").acknowledged_generation is not None


def _lines(changes: dict[int, str], **values) -> bytes:
    lines = _physical_lines(**values)
    # The real file states the status here, and "0" where the fixture has it.
    lines[34], lines[60] = "In Service", "0"
    for index, value in changes.items():
        lines[index] = value
    return _encode_dossier(lines, "Pilot1Dossier.txt")


def _query(source, sql: str) -> list[tuple]:
    if isinstance(source, DatabaseManager):
        return [tuple(row) for row in source._get_conn().execute(sql).fetchall()]
    connection = sqlite3.connect(source)
    try:
        return connection.execute(sql).fetchall()
    finally:
        connection.close()


def _records(source) -> list[tuple]:
    return _query(
        source,
        "SELECT campaign_date, missions, status, rank FROM dossier_records "
        "ORDER BY campaign_date, missions, status",
    )


def _members(source) -> list[tuple]:
    return _query(
        source,
        "SELECT r.campaign_date, s.sName, m.rank, m.status, m.missions "
        "FROM dossier_record_members m "
        "JOIN dossier_records r ON r.id = m.recordId "
        "JOIN squad_members s ON s.id = m.wingmanId ORDER BY 1, 2",
    )


def test_each_campaign_date_keeps_its_own_values(dossier_runtime) -> None:
    db, processor, path = dossier_runtime
    _import(processor, path, _lines({}, day=10))
    _import(processor, path, _lines({46: "4", 34: "Leave"}, day=12, second_status="Wounded"))
    assert _records(db) == [
        ("1915-11-10", 1, "In Service", "Flight Sub-Lieutenant"),
        ("1915-11-12", 4, "Leave", "Flight Sub-Lieutenant"),
    ]
    baker = [member for member in _members(db) if member[1] == "Baker"]
    assert [(row[0], row[2], row[3]) for row in baker] == [
        ("1915-11-10", "Flight Lieutenant", "In Service"),
        ("1915-11-12", "Flight Lieutenant", "Wounded"),
    ]


def test_the_same_dossier_adds_nothing(dossier_runtime) -> None:
    db, processor, path = dossier_runtime
    for _ in range(3):
        _import(processor, path, _lines({}, day=10))
    before = _records(db), _members(db)
    assert len(before[0]) == 1
    # Other bytes with the same kept values are the same record.
    _import(processor, path, _lines({52: "1521"}, day=10))
    assert (_records(db), _members(db)) == before
    _import(processor, path, _lines({}, day=11))
    assert len(_records(db)) == 2


def test_an_older_dossier_is_added_and_changes_no_record(dossier_runtime) -> None:
    db, processor, path = dossier_runtime
    _import(processor, path, _lines({}, day=12))
    _import(processor, path, _lines({}, day=10))
    assert [row[0] for row in _records(db)] == ["1915-11-10", "1915-11-12"]


def test_two_states_of_one_date_are_both_kept(dossier_runtime) -> None:
    db, processor, path = dossier_runtime
    _import(processor, path, _lines({46: "1"}, day=10))
    _import(processor, path, _lines({46: "2"}, day=10))
    assert [row[:2] for row in _records(db)] == [("1915-11-10", 1), ("1915-11-10", 2)]


def test_values_that_are_not_stated_stay_unknown(dossier_runtime) -> None:
    db, processor, path = dossier_runtime
    _import(processor, path, _lines({}, day=10))
    unknown = {3: "Null", 46: "Null", 34: "Null"}
    _import(processor, path, _lines(unknown, day=11, second_status="N/A"))
    assert _records(db)[1][1:] == (None, None, None)
    statuses = {row[1]: row[3] for row in _members(db) if row[0] == "1915-11-11"}
    assert statuses["Baker"] is None
    # The career itself still shows the last known status of the companion.
    assert _query(db, "SELECT status FROM squad_members WHERE sName='Baker'") == [
        ("In Service",)
    ]


def test_a_companion_that_is_not_listed_is_only_absent_from_the_record(
    dossier_runtime,
) -> None:
    db, processor, path = dossier_runtime
    _import(processor, path, _lines({}, day=10))
    _import(processor, path, _lines({}, day=11, second_pilot=False))
    names = [(row[0], row[1]) for row in _members(db)]
    assert ("1915-11-10", "Baker") in names
    assert ("1915-11-11", "Baker") not in names


def test_a_dossier_without_a_campaign_date_is_imported_without_a_record(
    dossier_runtime,
) -> None:
    db, processor, path = dossier_runtime
    _import(processor, path, _lines({6: "Null"}))
    assert _query(db, "SELECT COUNT(*) FROM pilots") == [(1,)]
    assert _records(db) == []


def test_a_failure_while_recording_saves_nothing_of_the_dossier(
    dossier_runtime, monkeypatch
) -> None:
    db, processor, path = dossier_runtime
    _import(processor, path, _lines({}, day=10))
    before = list(db._get_conn().iterdump())

    def fail(*_args: object) -> bool:
        raise sqlite3.OperationalError("injected failure")

    path.write_bytes(_lines({}, day=11, second_status="Wounded"))
    with monkeypatch.context() as patch:
        patch.setattr(DossierRecordRepository, "record", fail)
        assert processor.process(str(path), "modified").acknowledged_generation is None
    assert list(db._get_conn().iterdump()) == before
    assert processor.process(str(path), "modified").acknowledged_generation is not None
    assert len(_records(db)) == 2


@pytest.mark.parametrize("words", ["In Hospital", "Captured", "Leave"])
def test_the_status_field_keeps_its_own_words(dossier_runtime, words) -> None:
    db, processor, path = dossier_runtime
    # Another line that happens to hold a status word does not replace it.
    _import(processor, path, _lines({34: words, 95: "Retired"}, day=10))
    assert [row[2] for row in _records(db)] == [words]


@pytest.mark.parametrize("empty", ["Null", "N/A", "None", "0", "", "1/3/1916 a long text"])
def test_a_status_field_without_a_status_is_unknown(dossier_runtime, empty) -> None:
    db, processor, path = dossier_runtime
    _import(processor, path, _lines({34: empty, 3: "N/A", 95: "Retired"}, day=10))
    assert [row[2:] for row in _records(db)] == [(None, None)]


def test_a_known_dossier_is_read_again_while_another_program_writes(
    dossier_runtime, tmp_path
) -> None:
    db, processor, path = dossier_runtime
    _import(processor, path, _lines({}, day=10))
    other = sqlite3.connect(tmp_path / "dossier.sqlite")
    try:
        other.execute("BEGIN IMMEDIATE")
        assert processor.process(str(path), "modified").acknowledged_generation is not None
    finally:
        other.close()
    assert len(_records(db)) == 1


def _to_schema_36(path: Path) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.execute("DROP TABLE dossier_record_members")
        connection.execute("DROP TABLE dossier_records")
        connection.execute("UPDATE meta SET value='3.6' WHERE key='schema_version'")
        connection.commit()
    finally:
        connection.close()


def _backups(path: Path) -> list[Path]:
    return sorted((path.parent / ".woff-migration-backups").glob("*.backup.sqlite"))


def test_a_36_database_gains_the_record_of_its_unchanged_dossier(
    dossier_runtime, tmp_path
) -> None:
    from ..campaign_engine import CampaignEngine
    from ..handler import FileProcessor

    db, processor, path = dossier_runtime
    _import(processor, path, _lines({}, day=10))
    expected = _records(db), _members(db)
    db.close()
    db_path = tmp_path / "dossier.sqlite"
    _to_schema_36(db_path)
    tables = ("pilots", "squad_members", "pilot_slot_bindings", "diary_entries")
    before = {table: _query(db_path, f"SELECT * FROM {table}") for table in tables}

    migrated = DatabaseManager(str(db_path))
    try:
        assert len(_backups(db_path)) == 1
        assert _records(migrated) == []
        again = FileProcessor(
            migrated, CampaignEngine(migrated),
            stability_timeout=0.1, stability_interval=0.001,
        )
        for _ in range(2):
            assert again.process(str(path), "modified").acknowledged_generation is not None
        assert (_records(migrated), _members(migrated)) == expected
        assert {t: _query(migrated, f"SELECT * FROM {t}") for t in tables} == before
        assert _query(migrated, "PRAGMA foreign_key_check") == []
        assert _query(migrated, "PRAGMA integrity_check") == [("ok",)]
    finally:
        migrated.close()
    DatabaseManager(str(db_path)).close()
    assert len(_backups(db_path)) == 1
    assert _query(db_path, "SELECT value FROM meta WHERE key='schema_version'") == [
        (SCHEMA_VERSION,)
    ]


def test_a_failed_migration_leaves_the_36_database_as_it_was(
    tmp_path, monkeypatch
) -> None:
    path = tmp_path / "failure.sqlite"
    DatabaseManager(str(path)).close()
    _to_schema_36(path)
    before = _query(path, "SELECT name, sql FROM sqlite_master ORDER BY name")

    def fail(*_args: object) -> None:
        raise sqlite3.DatabaseError("injected failure")

    with monkeypatch.context() as patch:
        patch.setattr(DatabaseManager, "_validate_schema_contract", fail)
        with pytest.raises(sqlite3.DatabaseError, match="injected failure"):
            DatabaseManager(str(path))
    assert _query(path, "SELECT name, sql FROM sqlite_master ORDER BY name") == before
    assert _query(path, "SELECT value FROM meta WHERE key='schema_version'") == [("3.6",)]
    DatabaseManager(str(path)).close()
    assert _records(path) == []


def test_an_application_that_supports_36_refuses_the_new_database(
    tmp_path, monkeypatch
) -> None:
    path = tmp_path / "future.sqlite"
    DatabaseManager(str(path)).close()
    monkeypatch.setattr(database_module, "SCHEMA_VERSION", "3.6")
    with pytest.raises(database_module.UnsupportedSchemaVersion, match="future schema 3.10"):
        DatabaseManager(str(path))


def test_a_companion_without_a_stable_id_leaves_no_partial_record(dossier_runtime) -> None:
    from ..models import WoFFWingman

    db, processor, path = dossier_runtime
    _import(processor, path, _lines({}, day=10))
    (pilot_id,) = _query(db, "SELECT id FROM pilots")[0]
    unknown = WoFFWingman(
        rank="Captain", fName="Dana", sName="Drake", birthDate="1890-01-01",
        evidenceDate="1915-01-01", evidenceLocation="Synthetic",
        present_fields=frozenset({"rank"}),
    )
    assert not db.record_dossier(pilot_id, WoFFPilot(startDate="1915-11-20"), [unknown])
    known = db._wingmen.active_wingmen(pilot_id)[0]
    assert not db.record_dossier(
        pilot_id, WoFFPilot(startDate="1915-11-20"), [known, known]
    )
    assert len(_records(db)) == 1
