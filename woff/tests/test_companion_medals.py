"""The medals that a Dossier states for the other airmen of the squadron. Data is invented."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from ..career_queries import CareerQueries
from ..database import DatabaseManager
from ..parsers.dossier_parser import WoFFDossierParser
from ..ui_contracts import PilotId
from ..version import SCHEMA_VERSION
from .test_dossier_parser import _encode_dossier
from .test_issue96_observed_partial_roster import _physical_lines
from .test_rpg_import import Game, rows

NAME = "Pilot1Dossier.txt"
MEDALS = "SELECT fName, medals FROM squad_members ORDER BY fName"


def _with(record: str, *medals: str) -> str:
    fields = record.split(";")
    fields[28:28 + len(medals)] = medals
    return ";".join(fields)


def _dossier(*medals: str, observer: tuple[str, ...] = (), day: int = 10) -> bytes:
    lines = _physical_lines(day=day)
    lines[63], lines[113] = _with(lines[63], *medals), _with(lines[113], *observer)
    return _encode_dossier(lines, NAME)


@pytest.mark.parametrize("stated, read", [
    ((), ""),
    (("Fictional Cross",), "Fictional Cross"),
    (("Fictional Cross", "Null", "Fictional Star"), "Fictional Cross\nFictional Star"),
    (tuple("ABCDEF"), "A\nB\nC\nD\nE\nF"),
    (("", "0", "N/A", "Spare"), ""),
])
def test_the_medal_slots_of_a_pilot(stated: tuple[str, ...], read: str) -> None:
    parser = WoFFDossierParser()
    parser.parse_bytes(_dossier(*stated), NAME, require_verified_layout=True)
    assert [man.medals for man in parser.wingmen] == [read, "", ""]


def test_an_observer_has_four_slots() -> None:
    parser = WoFFDossierParser()
    parser.parse_bytes(_dossier(observer=tuple("ABCD")), NAME, require_verified_layout=True)
    assert [man.medals for man in parser.wingmen] == ["", "", "A\nB\nC\nD"]


def test_each_dossier_states_the_medals_anew(tmp_path: Path) -> None:
    game = Game(tmp_path)
    game.read(NAME, _dossier("Fictional Cross"))
    assert rows(game.db, MEDALS) == [("Alex", "Fictional Cross"), ("Blair", ""), ("Casey", "")]
    game.read(NAME, _dossier("Fictional Cross", "Fictional Star", day=12))
    assert rows(game.db, MEDALS)[0] == ("Alex", "Fictional Cross\nFictional Star")
    game.db.close()


def test_a_database_of_schema_320_learns_the_medals_from_the_same_dossier(tmp_path: Path) -> None:
    game = Game(tmp_path)
    game.read(NAME, _dossier("Fictional Cross"))
    before = rows(game.db, "SELECT id, rank, fName, sName, status, missions, role FROM squad_members ORDER BY id")
    game.db.close()
    with closing(sqlite3.connect(game.database_path)) as connection, connection:
        connection.execute("ALTER TABLE squad_members DROP COLUMN medals")
        connection.execute("UPDATE meta SET value = '3.20' WHERE key = 'schema_version'")
    for _ in range(2):  # Migrated, then opened again.
        DatabaseManager(game.database_path).close()
    game.open()
    assert SCHEMA_VERSION == "3.21"
    assert rows(game.db, "SELECT value FROM meta WHERE key = 'schema_version'") == [("3.21",)]
    assert rows(game.db, "PRAGMA integrity_check") == [("ok",)] and rows(game.db, "PRAGMA foreign_key_check") == []
    assert rows(game.db, MEDALS) == [("Alex", None), ("Blair", None), ("Casey", None)]
    game.read(NAME)
    assert rows(game.db, MEDALS) == [("Alex", "Fictional Cross"), ("Blair", ""), ("Casey", "")]
    assert rows(game.db, "SELECT id, rank, fName, sName, status, missions, role "
                         "FROM squad_members ORDER BY id") == before
    game.db.close()


def test_an_invalid_roster_leaves_the_pictures_of_the_pilot(tmp_path: Path) -> None:
    game = Game(tmp_path)
    game.read(NAME, _dossier("Fictional Cross"))
    [(owner,)] = rows(game.db, "SELECT id FROM pilots")
    game.db.close()
    queries = CareerQueries(lambda: sqlite3.connect(game.database_path))
    stated = queries.picture_keys(PilotId(str(owner)))
    assert stated is not None and "Fictional Cross" in stated[2]
    with closing(sqlite3.connect(game.database_path)) as connection, connection:
        connection.execute("UPDATE meta SET value = 'broken' WHERE key LIKE 'dossier_roster:%'")
    left = queries.picture_keys(PilotId(str(owner)))
    assert left == (*stated[:2], tuple(name for name in stated[2] if name != "Fictional Cross"))
