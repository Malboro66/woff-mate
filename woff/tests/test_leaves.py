"""The leaves of the pilot: their first day from the Dossier, their end from the simulator's log.

Synthetic data only.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from ..campaign_engine import CampaignEngine
from ..database import DatabaseManager
from ..handler import FileProcessor
from ..parsers.campaign_log import CampaignRun, campaign_runs
from ..parsers.dossier_parser import WoFFDossierParser
from ..version import SCHEMA_VERSION
from .test_dossier_parser import _encode_dossier
from .test_issue96_observed_partial_roster import _physical_lines

ENLISTED = 3  # November 1915, as the Dossier of the other tests states it.


def _dossier(day: int, counted: object, slot: int = 1, month: int = 11, name: str = "Tester") -> bytes:
    lines = _physical_lines(day=day)
    lines[5], lines[7] = name, str(month)
    lines[2], lines[153] = "Esc 999", str(counted)
    lines[12:15] = [str(ENLISTED), "11", "1915"]
    return _encode_dossier(lines, f"Pilot{slot}Dossier.txt")


def _stands(day: int, squadron: str = "Esc 999", month: str = "Nov.", where: str = "") -> str:
    return f"--Campaign Player Stats: {squadron}{where} Date: {day} {month} 1915 Time: 05h40\r\n"


ENTERING = "--Campaign: Entering State\r\n"


class Game:
    def __init__(self, root: Path) -> None:
        self.pilots = root / "Game/campaigns/CampaignData/Pilots"
        self.log = root / "Logs/OFFLog.txt"
        for folder in (self.pilots, self.log.parent):
            folder.mkdir(parents=True)
        self.database = DatabaseManager(str(root / "careers.db"))
        self.processor = FileProcessor(self.database, CampaignEngine(self.database),
                                       stability_timeout=0.1, stability_interval=0.001)

    def dossier(self, day: int, counted: object, slot: int = 1, month: int = 11, name: str = "Tester") -> None:
        path = self.pilots / f"Pilot{slot}Dossier.txt"
        path.write_bytes(_dossier(day, counted, slot, month, name))
        assert self.processor.process(str(path), "modified").acknowledged_generation is not None

    def write_log(self, *lines: str) -> None:
        self.log.write_bytes(("Other line\r\n" + "".join(lines)).encode("cp1252"))

    def leaves(self) -> list[tuple[str, str | None]]:
        rows = self.database._get_conn().execute("SELECT firstDay, back FROM leaves ORDER BY firstDay, back")
        return [(first, back) for first, back in rows.fetchall()]


@pytest.fixture
def game(tmp_path: Path):
    played = Game(tmp_path)
    yield played
    played.database.close()


@pytest.mark.parametrize(("day", "counted", "began"), [
    (24, 2, "1915-11-22"),
    (24, 6, "1915-11-18"),
    (24, 7, ""),  # Too soon after the enlistment for a leave.
    (24, 21, ""),  # Counted from the enlistment: no leave.
    (24, 0, ""),
    (24, 40, ""),
    (24, "Null", ""),
    (24, "-2", ""),
])
def test_the_dossier_states_the_day_the_last_leave_began(day: int, counted: object, began: str) -> None:
    parser = WoFFDossierParser()
    assert parser.parse_bytes(_dossier(day, counted), "Pilot1Dossier.txt")
    assert parser.pilot is not None
    assert (parser.pilot.leaveStarted, parser.pilot.unit) == (began, "Esc 999")


def test_the_log_tells_the_days_of_each_time_a_career_was_played() -> None:
    text = (_stands(20, where=" in Verdun") + _stands(22) + _stands(22) + _stands(1, "RFC-9", "Dec.") + ENTERING
            + _stands(24) + _stands(22) + _stands(23) + _stands(31) + _stands(25, month="Foo") + ENTERING
            + _stands(27))
    assert campaign_runs(text.encode("cp1252")) == (
        CampaignRun("Esc 999", ("1915-11-20", "1915-11-22")), CampaignRun("RFC-9", ("1915-12-01",)),
        CampaignRun("Esc 999", ("1915-11-24",)), CampaignRun("Esc 999", ("1915-11-22", "1915-11-23")),
        CampaignRun("Esc 999", ("1915-11-27",)))
    assert campaign_runs(b"\xff\x00") == ()


def test_a_leave_is_stored_with_its_end_when_the_log_tells_it(game: Game) -> None:
    game.write_log(_stands(22), _stands(24))
    game.dossier(24, 2)
    assert game.leaves() == [("1915-11-22", "1915-11-24")]
    game.write_log(_stands(24), _stands(26))  # The game started again.
    game.dossier(26, 4)
    assert game.leaves() == [("1915-11-22", "1915-11-24")]


def test_the_next_dossier_completes_the_leave_from_a_log_written_later(game: Game) -> None:
    game.dossier(24, 2)
    game.write_log(_stands(22, "Esc 998"), _stands(23, "Esc 998"), _stands(25, "Esc 998"))
    game.dossier(25, 3)
    assert game.leaves() == [("1915-11-22", None)]
    game.write_log(_stands(22), _stands(24), _stands(26))
    game.dossier(26, 4)
    assert game.leaves() == [("1915-11-22", "1915-11-24")]


def test_a_career_played_in_another_session_does_not_complete_the_leave_of_this_one(game: Game) -> None:
    game.dossier(24, 2)
    game.write_log(_stands(22), _stands(23))  # Another career in the same squadron.
    game.dossier(23, 1, slot=2, name="Fictional Birch")
    game.dossier(24, 2)  # As at each start of the application.
    assert game.leaves() == [("1915-11-22", None), ("1915-11-22", "1915-11-23")]


def test_each_of_two_careers_of_one_session_keeps_its_own_end(game: Game) -> None:
    game.write_log(ENTERING, _stands(22), _stands(24), ENTERING, _stands(22), _stands(23))
    game.dossier(24, 2)
    game.dossier(23, 1, slot=2, name="Fictional Birch")
    assert game.leaves() == [("1915-11-22", "1915-11-23"), ("1915-11-22", "1915-11-24")]


@pytest.mark.parametrize("lines", [
    (_stands(22), _stands(24), _stands(22), _stands(23), _stands(24)),  # Two careers passed the same days.
    (_stands(22), _stands(23)),  # It never stood on the day of his Dossier.
    (_stands(22), _stands(22, month="Dec.")),
    (_stands(23), _stands(24)),
    (_stands(22), ENTERING, _stands(24)),
])
def test_a_doubtful_end_stays_unknown(game: Game, lines: tuple[str, ...]) -> None:
    game.write_log(*lines)
    game.dossier(24, 2)
    assert game.leaves() == [("1915-11-22", None)]


def test_leaves_are_added_and_a_near_day_is_the_same_leave(game: Game) -> None:
    game.dossier(20, 2)
    game.dossier(21, 2)
    assert game.leaves() == [("1915-11-18", None)]
    game.dossier(5, 2, month=12)
    assert game.leaves() == [("1915-11-18", None), ("1915-12-03", None)]


def test_a_database_of_schema_318_gains_the_empty_table(tmp_path: Path) -> None:
    path = tmp_path / "careers.db"
    DatabaseManager(str(path)).close()
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("INSERT INTO pilots (id, name) VALUES ('p', 'Fictional Ash')")
        connection.execute("DROP TABLE leaves")
        connection.execute("UPDATE meta SET value = '3.18' WHERE key = 'schema_version'")
    for _ in range(2):  # Migrated, then opened again.
        DatabaseManager(str(path)).close()
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM leaves").fetchone() == (0,)
        assert connection.execute("SELECT name FROM pilots").fetchall() == [("Fictional Ash",)]
        assert connection.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone() == (SCHEMA_VERSION,)
