"""The other flights of the player's squadron: read from mission.log, stored apart, migrated."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from ..database import DatabaseManager
from ..parsers.mission_log_parser import WoFFMissionLogParser
from ..version import SCHEMA_VERSION


def _formation(squadron: str, *names: str, country: str = "Britain", player: bool = False) -> str:
    units = '<Unit Type="Scout_A_Sqd" IsPlayer="y"/>' if player else ""
    units += "".join(f'<Unit Type="Scout_B_SQ1" PilotFirstName="Fictional" PilotLastName="{name}"/>' for name in names)
    return f'<AirFormation Country="{country}" SquadName="{squadron}">{units}</AirFormation>'


def _file(*formations: str) -> bytes:
    return ('<Mission><Params Date="2/14/1916" Time="9:02"/>' + "".join(formations) + "</Mission>\n").encode()


BOTH = _file(_formation("RFC-99-A", "Alder", "Birch"), _formation("RFC-99-B", "Cedar", player=True),
             _formation("RFC-9-A", "Stranger"))


def _parse(data: bytes) -> WoFFMissionLogParser:
    parser = WoFFMissionLogParser()
    assert parser.parse_bytes(data, "mission.log") and parser.mission is not None
    return parser


def _others(data: bytes) -> list[tuple[str, str]]:
    return [(airman.formation, airman.name) for airman in _parse(data).other_flights]


def _record(db: DatabaseManager, data: bytes) -> bool:
    parser = _parse(data)
    assert parser.mission is not None
    return db.record_flight(parser.mission, parser.companions, parser.plan(), parser.other_flights)


def _query(path: Path, sql: str) -> list[tuple]:
    with closing(sqlite3.connect(path)) as connection:
        return connection.execute(sql).fetchall()


STORED = "SELECT squadron, formation, position, name, companionAircraft FROM mission_other_airmen ORDER BY date, position"
ROWS = [("RFC-99-B", "RFC-99-A", 0, "Fictional Alder", "Scout_B_SQ1"),
        ("RFC-99-B", "RFC-99-A", 1, "Fictional Birch", "Scout_B_SQ1")]


def test_the_other_flight_of_the_squadron_is_read_wherever_it_stands() -> None:
    expected = [("RFC-99-A", "Fictional Alder"), ("RFC-99-A", "Fictional Birch")]
    assert _others(BOTH) == expected
    assert _others(_file(_formation("RFC-99-B", player=True), _formation("RFC-99-A", "Alder", "Birch"))) == expected
    assert [airman.name for airman in _parse(BOTH).companions] == ["Fictional Cedar"]


@pytest.mark.parametrize("player, other, country", [
    ("RFC-99-B", "RFC-9-A", "Britain"),  # Another squadron.
    ("RFC-99-B", "RFC-99-A", "Germany"),
    ("RFC-99-B", "RFC-99-B", "Britain"),  # Nothing tells two flights of one letter apart.
    ("RFC-99", "RFC-99-A", "Britain"),
    ("", "-A", "Britain"),
])
def test_a_formation_that_is_not_certainly_of_the_squadron_is_left_out(player: str, other: str, country: str) -> None:
    assert _others(_file(_formation(player, player=True), _formation(other, "Alder", country=country))) == []


def test_a_file_without_the_player_names_no_flight() -> None:
    assert _others(_file(_formation("RFC-99-A", "Alder"), _formation("RFC-99-B", "Birch"))) == []


def test_the_other_flight_is_stored_apart_and_follows_the_newest_statement(tmp_path: Path) -> None:
    path = tmp_path / "careers.db"
    db = DatabaseManager(str(path))
    assert _record(db, BOTH)
    assert _query(path, STORED) == ROWS
    assert _query(path, "SELECT name FROM mission_companions") == [("Fictional Cedar",)]
    with closing(sqlite3.connect(path)) as other:
        other.execute("BEGIN IMMEDIATE")
        assert _record(db, BOTH)  # A known flight needs no write.
        other.rollback()
    assert _record(db, _file(_formation("RFC-99-B", "Cedar", player=True)))
    assert _query(path, STORED) == []
    db.close()


def test_migration_from_315_adds_the_table_and_the_last_flight_can_be_read_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "careers.db"
    db = DatabaseManager(str(path))
    assert _record(db, BOTH)
    db.close()
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("DROP TABLE mission_other_airmen")
        connection.execute("UPDATE meta SET value = '3.15' WHERE key = 'schema_version'")
    before = _query(path, "SELECT name, sql FROM sqlite_master ORDER BY name")

    def fail(*_args: object) -> None:
        raise sqlite3.DatabaseError("injected failure")

    with monkeypatch.context() as patch:
        patch.setattr(DatabaseManager, "_validate_schema_contract", fail)
        with pytest.raises(sqlite3.DatabaseError, match="injected failure"):
            DatabaseManager(str(path))
    assert _query(path, "SELECT name, sql FROM sqlite_master ORDER BY name") == before
    db = DatabaseManager(str(path))
    assert _query(path, "SELECT name FROM mission_companions") == [("Fictional Cedar",)]
    assert _record(db, BOTH)
    db.close()
    DatabaseManager(str(path)).close()
    assert _query(path, STORED) == ROWS
    assert _query(path, "SELECT value FROM meta WHERE key = 'schema_version'") == [(SCHEMA_VERSION,)]
    assert list((tmp_path / ".woff-migration-backups").glob("*.backup.sqlite"))
