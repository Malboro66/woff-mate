"""Target, airfield and the whole report of a mission: read, stored, migrated, never at the diary's cost."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from ..campaign_engine import CampaignEngine
from ..database import DatabaseManager
from ..models import WoFFPilot
from ..parsers.pilot_data_parser import WoFFPilotDataParser
from ..repositories.mission import _mission_merge_updates
from ..version import SCHEMA_VERSION
from .identity_support import dossier_evidence

TAIL = "The formation returned together. " * 30
LINE = ("10/;10/;1917;8h;18;Flanders;SampleBase;Railyard Attack;Sopwith Camel;;13;100;camel;Sample Squadron;"
        "railyards;Sample Junction;N50*00'00.0000;E2*00'00.0000;;"
        f"Final Status: You landed at your home field. {TAIL}The crash was elsewhere.;")
NEW_COLUMNS = ("aerodrome", "targetType", "targetName", "targetLatitude", "targetLongitude")


def _parsed() -> WoFFPilotDataParser:
    parser = WoFFPilotDataParser()
    assert parser.parse_bytes(f"1\n{LINE}\n".encode("cp1252"), "Pilot1Log.txt")
    return parser


def _import(db: DatabaseManager) -> tuple[str, frozenset[str]]:
    parser = _parsed()
    outcome = db.merge_and_write(
        pilot=WoFFPilot(name="Fictional Aster", source_file="Pilot1Dossier.txt"), missions=parser.missions, victories=[], decorations=[],
        identity=dossier_evidence(1), return_outcome=True)
    assert outcome
    return outcome.pilot_id, outcome.updated_mission_ids


def _row(path: Path) -> tuple[object, ...]:
    with closing(sqlite3.connect(path)) as connection:
        [row] = connection.execute(
            "SELECT aerodrome, targetType, targetName, notes, result FROM missions").fetchall()
    return row


def _as_earlier_schema(path: Path, version: str = "3.6") -> None:
    """What an earlier version stored about the same flight."""
    with closing(sqlite3.connect(path)) as connection, connection:
        for column in NEW_COLUMNS:
            connection.execute(f"ALTER TABLE missions DROP COLUMN {column}")
        connection.execute("UPDATE missions SET notes = substr(notes, 1, 500)")
        if version == "3.6":
            connection.execute("DROP TABLE dossier_record_members")
            connection.execute("DROP TABLE dossier_records")
        connection.execute("UPDATE meta SET value = ? WHERE key = 'schema_version'", (version,))


def test_the_log_gives_target_airfield_and_the_whole_report() -> None:
    [mission] = _parsed().missions
    assert (mission.aerodrome, mission.targetType, mission.targetName) == (
        "SampleBase", "railyards", "Sample Junction")
    assert len(mission.notes) > 900 and "The crash was elsewhere." in mission.notes
    assert mission.result == "Completed"


@pytest.mark.parametrize(("line", "place"), [
    (LINE, ("N50*00'00.0000", "E2*00'00.0000")),
    (LINE.replace("E2*00'00.0000", ""), ("", "")),
    (LINE.replace("N50*00'00.0000", "somewhere"), ("", "")),
    (LINE.replace("N50*00'00.0000", "E50*00'00.0000"), ("", "")),
    (LINE.replace("N50*00'00.0000", "N95*00'00.0000"), ("", "")),
])
def test_the_log_gives_both_coordinates_of_the_target_or_neither(
        tmp_path: Path, line: str, place: tuple[str, str]) -> None:
    parser = WoFFPilotDataParser()
    assert parser.parse_bytes(f"1\n{line}\n".encode("cp1252"), "Pilot1Log.txt")
    [mission] = parser.missions
    assert (mission.targetLatitude, mission.targetLongitude) == place


def test_a_flight_of_schema_3_13_gets_its_place_and_is_not_corrected(tmp_path: Path) -> None:
    path = tmp_path / "careers.db"
    db = DatabaseManager(str(path))
    _import(db)
    db.close()
    with closing(sqlite3.connect(path)) as connection, connection:
        for column in NEW_COLUMNS[3:]:
            connection.execute(f"ALTER TABLE missions DROP COLUMN {column}")
        connection.execute("UPDATE meta SET value = '3.13' WHERE key = 'schema_version'")
    db = DatabaseManager(str(path))
    assert _import(db)[1] == frozenset()
    db.close()
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute("SELECT targetLatitude, targetLongitude FROM missions").fetchall() == [
            ("N50*00'00.0000", "E2*00'00.0000")]


def test_reading_an_earlier_mission_again_completes_it_and_keeps_the_diary(tmp_path: Path) -> None:
    path = tmp_path / "careers.db"
    db = DatabaseManager(str(path))
    pilot, _ = _import(db)
    with closing(sqlite3.connect(path)) as connection:
        [(mission,)] = connection.execute("SELECT id FROM missions").fetchall()
    assert CampaignEngine(db).process_mission_end(pilot, mission)
    db.close()
    _as_earlier_schema(path)
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("UPDATE diary_entries SET narrative = 'My own words.'")

    db = DatabaseManager(str(path))
    assert _row(path)[:3] == (None, None, None)
    _, updated = _import(db)
    db.close()
    assert updated == frozenset()  # An updated mission would have its diary entry written again.
    row = _row(path)
    assert row[:3] == ("SampleBase", "railyards", "Sample Junction") and row[4] == "Completed"
    assert "The crash was elsewhere." in str(row[3])
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute("SELECT narrative FROM diary_entries").fetchall() == [("My own words.",)]


def test_a_position_never_stays_with_another_target(tmp_path: Path) -> None:
    path = tmp_path / "careers.db"
    db = DatabaseManager(str(path))
    _import(db)
    db.close()
    with closing(sqlite3.connect(path)) as connection:
        connection.row_factory = sqlite3.Row
        stored = dict(connection.execute("SELECT * FROM missions").fetchone())
    [mission] = _parsed().missions
    assert not {"targetName", *NEW_COLUMNS[3:]} & _mission_merge_updates(stored, mission).keys()
    mission.targetName, mission.targetLatitude, mission.targetLongitude = "Other Junction", "", ""
    updates = _mission_merge_updates(stored, mission)
    assert (updates["targetName"], updates["targetLatitude"], updates["targetLongitude"]) == ("Other Junction", "", "")
    stored.update(updates)
    assert not _mission_merge_updates(stored, mission)
    # Without a name there is nothing to say that the position is of the stored target.
    mission.targetName, mission.targetLatitude, mission.targetLongitude = "", "N51*00'00.0000", "E3*00'00.0000"
    assert not _mission_merge_updates(stored, mission)


def test_a_new_result_still_counts_as_an_update(tmp_path: Path) -> None:
    path = tmp_path / "careers.db"
    db = DatabaseManager(str(path))
    _import(db)
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("UPDATE missions SET result = '', targetName = NULL")
    assert len(_import(db)[1]) == 1
    db.close()


@pytest.mark.parametrize("notes", ["", "first 500"])
def test_the_log_completes_a_mission_that_an_export_took_over(tmp_path: Path, notes: str) -> None:
    path = tmp_path / "careers.db"
    db = DatabaseManager(str(path))
    _import(db)
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("UPDATE missions SET source_file = 'campaign.xml', targetName = NULL, "
                           "notes = CASE ? WHEN '' THEN '' ELSE substr(notes, 1, 500) END", (notes,))
    assert _import(db)[1] == frozenset()
    db.close()
    assert "The crash was elsewhere." in str(_row(path)[3]) and _row(path)[2] == "Sample Junction"


@pytest.mark.parametrize("version", ["3.6", "3.7"])
def test_migration_keeps_the_missions_and_a_failure_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, version: str
) -> None:
    path = tmp_path / "careers.db"
    db = DatabaseManager(str(path))
    _import(db)
    db.close()
    _as_earlier_schema(path, version)
    with closing(sqlite3.connect(path)) as connection:
        before = list(connection.iterdump())

    def fail(*_args: object) -> None:
        raise sqlite3.DatabaseError("injected failure")

    with monkeypatch.context() as patch:
        patch.setattr(DatabaseManager, "_validate_schema_contract", fail)
        with pytest.raises(sqlite3.DatabaseError, match="injected failure"):
            DatabaseManager(str(path))
    with closing(sqlite3.connect(path)) as connection:
        assert list(connection.iterdump()) == before

    for _ in range(2):  # The second opening finds nothing left to do.
        DatabaseManager(str(path)).close()
        with closing(sqlite3.connect(path)) as connection:
            assert connection.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone() == (
                SCHEMA_VERSION,)
            assert connection.execute("SELECT COUNT(*), MAX(length(notes)) FROM missions").fetchone() == (1, 500)
