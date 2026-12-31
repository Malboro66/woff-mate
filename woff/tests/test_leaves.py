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
from ..parsers.campaign_log import campaign_steps
from ..parsers.dossier_parser import WoFFDossierParser
from ..version import SCHEMA_VERSION
from ..woff_watchdog import WatchdogConfig, WoFFWatchdog
from .test_dossier_parser import _encode_dossier
from .test_issue96_observed_partial_roster import _physical_lines

ENLISTED = 3  # November 1915, as the Dossier of the other tests states it.


def _dossier(day: int, counted: object, enlisted: int = ENLISTED) -> bytes:
    lines = _physical_lines(day=day)
    lines[2], lines[153] = "Esc 999", str(counted)
    lines[12:15] = [str(enlisted), "11", "1915"]
    return _encode_dossier(lines, "Pilot1Dossier.txt")


def _stands(day: int, squadron: str = "Esc 999", month: str = "Nov.", where: str = "") -> str:
    return f"--Campaign Player Stats: {squadron}{where} Date: {day} {month} 1915 Time: 05h40\r\n"


class Game:
    def __init__(self, root: Path) -> None:
        self.pilots = root / "Game/campaigns/CampaignData/Pilots"
        self.log = root / "Logs/OFFLog.txt"
        for folder in (self.pilots, self.log.parent):
            folder.mkdir(parents=True)
        self.database = DatabaseManager(str(root / "careers.db"))
        self.processor = FileProcessor(self.database, CampaignEngine(self.database),
                                       stability_timeout=0.1, stability_interval=0.001)

    def dossier(self, day: int, counted: object) -> None:
        path = self.pilots / "Pilot1Dossier.txt"
        path.write_bytes(_dossier(day, counted))
        assert self.processor.process(str(path), "modified").acknowledged_generation is not None

    def write_log(self, *lines: str) -> None:
        self.log.write_bytes(("Other line\r\n" + "".join(lines)).encode("cp1252"))

    def leaves(self) -> list[tuple[str, str | None]]:
        rows = self.database._get_conn().execute("SELECT firstDay, back FROM leaves ORDER BY firstDay")
        return [(first, back) for first, back in rows.fetchall()]


@pytest.fixture
def game(tmp_path: Path):
    played = Game(tmp_path)
    yield played
    played.database.close()


@pytest.mark.parametrize(("day", "counted", "began"), [
    (24, 2, "1915-11-22"),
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


def test_the_log_tells_where_the_campaign_went_from_each_day() -> None:
    text = (_stands(20, where=" in Verdun") + _stands(22) + _stands(22) + _stands(1, "RFC-9", "Dec.")
            + _stands(24) + _stands(22) + _stands(23) + _stands(31) + _stands(25, month="Foo"))
    assert campaign_steps(text.encode("cp1252")) == {
        ("esc 999", "1915-11-20"): {"1915-11-22"}, ("esc 999", "1915-11-22"): {"1915-11-23", "1915-11-24"}}
    assert campaign_steps(b"\xff\x00") == {}


def test_a_leave_is_stored_with_its_end_when_the_log_tells_it(game: Game) -> None:
    game.write_log(_stands(22), _stands(24))
    game.dossier(24, 2)
    assert game.leaves() == [("1915-11-22", "1915-11-24")]
    game.write_log(_stands(24), _stands(26))  # The game started again.
    game.dossier(26, 4)
    assert game.leaves() == [("1915-11-22", "1915-11-24")]


def test_a_log_written_after_the_dossier_completes_the_leave(game: Game) -> None:
    game.dossier(24, 2)
    assert game.leaves() == [("1915-11-22", None)]
    game.write_log(_stands(22, "Esc 998"), _stands(23, "Esc 998"))
    assert game.processor.process(str(game.log), "modified").acknowledged_generation is not None
    assert game.leaves() == [("1915-11-22", None)]
    game.write_log(_stands(22), _stands(24))
    game.processor.process(str(game.log), "modified")
    assert game.leaves() == [("1915-11-22", "1915-11-24")]


def test_the_log_is_read_at_the_start_and_while_playing_without_disturbing_the_inventory(tmp_path: Path) -> None:
    played = Game(tmp_path)
    played.dossier(8, 2)
    played.dossier(24, 2)
    played.database.close()
    played.write_log(_stands(6), _stands(8))
    watchdog = WoFFWatchdog(WatchdogConfig(
        watch_paths=[str(played.log.parent)], export_path=str(tmp_path / "careers.db"),
        stability_timeout_sec=2, stability_check_interval_sec=0.01))

    def leaves() -> list[tuple[str, str | None]]:
        with closing(sqlite3.connect(tmp_path / "careers.db")) as connection:
            return connection.execute("SELECT firstDay, back FROM leaves ORDER BY firstDay").fetchall()

    try:
        assert watchdog.start()
        handler = watchdog._handler
        assert handler is not None and handler.wait_initial([str(played.log)], 20)
        assert leaves() == [("1915-11-06", "1915-11-08"), ("1915-11-22", None)]
        played.write_log(_stands(20), _stands(22), _stands(24))
        handler._handle(str(played.log), "modified")
        assert handler.wait_initial([str(played.log)], 20)
        assert leaves() == [("1915-11-06", "1915-11-08"), ("1915-11-22", "1915-11-24")]
        assert not handler._handle(str(played.log), "deleted")
        assert watchdog.reconciliation_complete
    finally:
        watchdog._cleanup(suppress_errors=True)


@pytest.mark.parametrize("lines", [
    (_stands(22), _stands(24), _stands(22), _stands(23)),  # Two careers in one squadron.
    (_stands(22), _stands(22, month="Dec.")),
    (_stands(23), _stands(24)),
])
def test_a_doubtful_end_stays_unknown(game: Game, lines: tuple[str, ...]) -> None:
    game.write_log(*lines)
    game.dossier(24, 2)
    assert game.leaves() == [("1915-11-22", None)]


def test_leaves_are_added_and_a_near_day_is_the_same_leave(game: Game) -> None:
    game.dossier(8, 2)
    game.dossier(9, 2)
    assert game.leaves() == [("1915-11-06", None)]
    game.dossier(25, 1)
    assert game.leaves() == [("1915-11-06", None), ("1915-11-24", None)]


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
