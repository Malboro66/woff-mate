"""The document that a pilot of each nation received, and what the player writes about him. Data is invented."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

import pytest

from ..database import DatabaseManager
from ..pilot_papers import SERIES, Document, suggested_document
from ..story_service import StoryService
from ..version import SCHEMA_VERSION
from .test_leaves import Game


def _number(document: Document | None) -> int:
    assert document is not None and document.number
    return int(document.number)


@pytest.mark.parametrize("points", SERIES.values(), ids=list(SERIES))
def test_the_numbers_of_a_series_only_grow(points: tuple[tuple[date, int], ...]) -> None:
    assert list(points) == sorted(points, key=lambda point: point[1])
    assert len({day for day, _ in points}) == len(points)


def test_a_french_pilot_gets_a_number_of_the_days_before_he_joined() -> None:
    document = suggested_document("French", "Caporal", date(1917, 8, 26), "career-1")
    assert document is not None and document.name == "Military pilot's brevet"
    # Between the brevets known for 9 May and 9 July 1917.
    assert 6294 < _number(document) < 7370
    assert document.date.endswith("1917") and len(document.date.split()) == 3


def test_the_same_career_always_gets_the_same_paper_and_two_careers_differ() -> None:
    papers = [suggested_document("French", "Caporal", date(1917, 8, 26), career) for career in ("a", "a", "b", "c")]
    assert papers[0] == papers[1]
    assert len({_number(paper) for paper in papers}) > 1


@pytest.mark.parametrize(("nation", "rank", "joined", "name", "numbered"), [
    ("RFC", "2nd Lieutenant", date(1915, 11, 20), "Royal Aero Club certificate", True),
    ("RFC", "2nd Lieutenant", date(1917, 4, 20), "RFC graduation certificate", True),
    ("RFC", "2nd Lieutenant", date(1917, 11, 20), "RFC graduation certificate", False),  # No number known so late.
    ("RFC", "Sergeant", date(1917, 4, 20), "RFC flying certificate", False),
    ("RAF", "2nd Lieutenant", date(1918, 7, 20), "RAF graduation certificate", False),
    ("RNAS", "Flight Sub-Lieutenant", date(1916, 9, 20), "Royal Aero Club certificate", True),
    ("RNAS", "Flight Sub-Lieutenant", date(1917, 9, 20), "Royal Aero Club certificate", False),
    ("German", "Leutnant", date(1917, 8, 20), "Military pilot's badge", False),
    ("German", "Flugmaat", date(1917, 8, 20), "Naval pilot's badge", False),
    ("Belgian", "Sergent", date(1917, 6, 10), "Military pilot's brevet", False),
    ("American", "1st Lieutenant", date(1918, 5, 12), "Reserve Military Aviator", False),
    ("French", "Caporal", date(1914, 2, 1), "Military pilot's brevet", False),
])
def test_each_nation_has_its_own_document(nation: str, rank: str, joined: date, name: str, numbered: bool) -> None:
    document = suggested_document(nation, rank, joined, "career-1")
    assert document is not None
    assert (document.name, bool(document.number)) == (name, numbered)
    assert document.word and document.date


def test_only_a_dated_register_gives_a_day() -> None:
    german = suggested_document("German", "Leutnant", date(1917, 8, 20), "career-1")
    assert german is not None and german.date == "May 1917"


@pytest.mark.parametrize(("nation", "joined"), [
    ("Atlantis", date(1917, 8, 20)), ("", date(1917, 8, 20)),
    ("American", date(1917, 7, 1)),  # The rating did not exist yet.
])
def test_nothing_is_invented_without_a_known_document(nation: str, joined: date) -> None:
    assert suggested_document(nation, "", joined, "career-1") is None


def test_without_the_day_he_joined_only_the_name_is_known() -> None:
    assert suggested_document("French", "Caporal", None, "career-1") == Document(
        "Military pilot's brevet", "Granted", "", "", "France")


@pytest.fixture
def path(tmp_path: Path) -> Path:
    path = tmp_path / "careers.db"
    DatabaseManager(str(path)).close()
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("INSERT INTO pilots (id, name, nation) VALUES ('p', 'Fictional Ash', 'French')")
    return path


def _stored(path: Path) -> list[tuple[object, ...]]:
    with closing(sqlite3.connect(path)) as connection:
        return connection.execute("SELECT pilotId, number, date, biography FROM pilot_papers").fetchall()


def _keep(path: Path, career: str, *words: str | None) -> bool:
    service = StoryService(path)
    try:
        number, day, biography = words
        return service.keep_papers(career, number, day, biography or "").result(timeout=20)
    finally:
        service.close()


def test_the_words_of_the_player_are_kept_and_replaced(path: Path) -> None:
    words = "Primeira linha.\n\nSegunda, com 'aspas' e ção."
    assert _keep(path, "p", None, "24 May 1917", words)
    assert _stored(path) == [("p", None, "24 May 1917", words)]
    assert _keep(path, "p", "", None, "")
    assert _stored(path) == [("p", "", None, "")]


def test_an_import_never_touches_them(tmp_path: Path) -> None:
    game, path = Game(tmp_path), tmp_path / "careers.db"
    game.dossier(24, 2)
    with closing(sqlite3.connect(path)) as connection:
        [(career,)] = connection.execute("SELECT id FROM pilots").fetchall()
    assert _keep(path, career, "7000", None, "Mine.")
    game.dossier(26, 4)
    assert _stored(path) == [(career, "7000", None, "Mine.")]
    game.database.close()


def test_papers_of_an_unknown_career_are_refused(path: Path) -> None:
    assert not _keep(path, "nobody", None, None, "Mine.")
    assert _stored(path) == []


def test_a_database_of_schema_319_gains_the_empty_table(path: Path) -> None:
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("DROP TABLE pilot_papers")
        connection.execute("UPDATE meta SET value = '3.19' WHERE key = 'schema_version'")
    for _ in range(2):  # Migrated, then opened again.
        DatabaseManager(str(path)).close()
    assert SCHEMA_VERSION == "3.23" and _stored(path) == []
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute("SELECT name FROM pilots").fetchall() == [("Fictional Ash",)]
        assert connection.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone() == ("3.23",)


def test_a_database_of_schema_321_gains_the_kingdom_and_keeps_the_papers(path: Path) -> None:
    assert _keep(path, "p", "7000", None, "Mine.")
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("ALTER TABLE pilot_papers DROP COLUMN kingdom")
        connection.execute("UPDATE meta SET value = '3.21' WHERE key = 'schema_version'")
    for _ in range(2):  # Migrated, then opened again.
        DatabaseManager(str(path)).close()
    assert _stored(path) == [("p", "7000", None, "Mine.")]
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute("SELECT kingdom FROM pilot_papers").fetchall() == [(None,)]
        assert connection.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone() == ("3.23",)
        assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
