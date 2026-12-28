"""The career's pilot among the historical aces: the order, the lists that count and the page."""
from __future__ import annotations

import os
import subprocess
import sys
from collections import Counter
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import pytest
from career_database_support import OWNER, career_database, change
from squadron_files_support import ace_record, period, squadron_file, victory_file

from woff import squadron_history
from woff.career_queries import CareerQueries
from woff.career_views import AcePilot, AceRow, AceStanding, SquadronPeriod
from woff.squadron_history import SquadronHistory
from woff.ui_contracts import PilotId
from woff_query import connect_db

ROOT = Path(__file__).resolve().parents[1]
ON = date(1917, 4, 3)
NATIONS = ("Britain", "France", "Germany", "USA", "Belgium")


def _ace(surname: str, *, file: str = "", died: tuple[str, str, str] | None = None) -> list[str]:
    record = ace_record(f"{surname}Ace", surname, victories=file or f"{surname}Kill.txt")
    if died:
        record[6:9] = died
    return record


def _nation(folder: Path, nation: str, aces: Sequence[list[str]]) -> None:
    (folder / f"{nation}Aces.txt").write_text(
        "\n".join([str(len(aces)), "20", *(line for ace in aces for line in ace)]), encoding="cp1252")


def _scores(folder: Path, **scores: int) -> None:
    """That many victories on 1 April, and one more after the day of the list."""
    for surname, count in scores.items():
        victory_file(folder, f"{surname}Kill.txt", [("01", "04", "1917")] * count + [("04", "04", "1917")])


@pytest.fixture
def game(tmp_path: Path) -> Path:
    for nation in NATIONS:
        _nation(tmp_path, nation, [_ace("Nobody", file="xxKill.txt")])
    _nation(tmp_path, "Britain", [
        _ace("Ash", died=("02", "04", "1917")), _ace("Birch", died=("04", "04", "1917")), _ace("Cedar"),
        _ace("Later"), _ace("Undated", file="xxKill.txt"), _ace("Elm")])
    _nation(tmp_path, "Germany", [_ace("Fichte")])
    _scores(tmp_path, Ash=5, Birch=3, Cedar=3, Later=0, Elm=1, Fichte=9)
    return tmp_path


def _standing(game: Path, victories: int | None, *, every: bool = False, nation: str = "RFC") -> AceStanding:
    pilot = AcePilot("Own Pilot", "Lieutenant", nation, victories, ON)
    found = SquadronHistory(game).ace_standing(pilot, every)
    assert found is not None
    return found


def _names(standing: AceStanding) -> list[tuple[int, str, int] | int]:
    return [(row.place, row.name, row.victories) if isinstance(row, AceRow) else row for row in standing.rows]


def test_only_victories_dated_by_that_day_count_and_equal_scores_share_a_place(game: Path) -> None:
    standing = _standing(game, 3)
    assert _names(standing) == [(1, "Fictional Ash", 5), (2, "Own Pilot", 3), (2, "Fictional Birch", 3),
                                (2, "Fictional Cedar", 3), (5, "Fictional Elm", 1)]
    assert (standing.place, standing.listed, standing.nation) == (2, 5, "British")
    assert standing.ahead is not None and standing.ahead.name == "Fictional Ash"
    ash, own, birch = standing.rows[:3]
    assert isinstance(ash, AceRow) and isinstance(own, AceRow) and isinstance(birch, AceRow)
    assert ash.died_on == date(1917, 4, 2) and birch.died_on is None  # The next day is not known yet.
    assert own.own and not ash.own


def test_all_nations_are_one_list_and_a_pilot_of_two_nations_appears_once(game: Path) -> None:
    _nation(game, "USA", [_ace("Cedar")])
    british, american = _standing(game, 3, every=True), _standing(game, 3, every=True, nation="USA")
    assert british.listed == american.listed == 6 and british.place == 3
    for standing, nation in ((british, "Britain"), (american, "United States")):
        assert [row.nation for row in standing.rows
                if isinstance(row, AceRow) and row.name == "Fictional Cedar"] == [nation]
    assert _standing(game, 3, nation="USA").listed == 2


def test_a_list_given_to_another_pilot_by_mistake_counts_for_its_owner_only(game: Path) -> None:
    _nation(game, "Britain", [_ace("Oak", file="AshKill.txt"), _ace("Ash")])
    assert _names(_standing(game, None)) == [(1, "Fictional Ash", 5)]
    _nation(game, "Britain", [_ace("As", file="AshKill.txt"), _ace("Ash")])
    assert _names(_standing(game, None)) == [(1, "Fictional Ash", 5)]


def test_the_list_of_a_namesake_abroad_counts_for_the_ace_whose_total_it_has(game: Path) -> None:
    roy, alfred = _ace("Ash"), _ace("Ash")
    roy[1], roy[11], alfred[1], alfred[11] = "Roy", "06", "Alfred", "04"  # The list has five and one later.
    _nation(game, "Britain", [roy])
    _nation(game, "Germany", [alfred, _ace("Fichte")])
    assert _names(_standing(game, None, nation="Germany")) == [(1, "Fictional Fichte", 9)]
    for nation in ("RFC", "Germany"):
        assert _names(_standing(game, None, every=True, nation=nation)) == [
            (1, "Fictional Fichte", 9), (2, "Roy Ash", 5)]


def test_the_list_of_a_namesake_is_not_shown_in_the_squadron_either(game: Path) -> None:
    roy, alfred = _ace("Ash"), _ace("Ash")
    roy[11], alfred[1], alfred[11] = "06", "Alfred", "04"
    _nation(game, "Britain", [roy])
    _nation(game, "Germany", [alfred])
    history = SquadronHistory(game)
    strangers = history._namesakes()
    assert (history._scored(roy, ON, strangers), history._scored(alfred, ON, strangers)) == (5, None)


def test_pilots_of_one_nation_who_share_a_list_are_told_apart_by_its_name_only(game: Path) -> None:
    ash, oak = _ace("Ash"), _ace("Oak", file="AshKill.txt")
    ash[11], oak[11] = "02", "06"  # As in the real files: the total that fits is the other pilot's.
    _nation(game, "Britain", [ash, oak])
    assert _names(_standing(game, None)) == [(1, "Fictional Ash", 5)]


def test_two_airmen_with_one_identifier_both_count_and_a_repeated_record_counts_once(game: Path) -> None:
    ash, birch = _ace("Ash"), _ace("Birch")
    birch[0] = ash[0]
    _nation(game, "Britain", [ash, birch, ash])
    assert _names(_standing(game, 2)) == [(1, "Fictional Ash", 5), (2, "Fictional Birch", 3), (3, "Own Pilot", 2)]


def test_a_list_that_was_busy_is_read_the_next_time(game: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    history, pilot = SquadronHistory(game), AcePilot("Own Pilot", "", "RFC", 4, ON)
    read = squadron_history._read

    def busy(path: Path, limit: int = 1 << 20) -> bytes:
        if path.name == "AshKill.txt":
            raise PermissionError
        return read(path, limit)

    monkeypatch.setattr(squadron_history, "_read", busy)
    first = history.ace_standing(pilot, False)
    monkeypatch.setattr(squadron_history, "_read", read)
    second = history.ace_standing(pilot, False)
    assert first is not None and second is not None and (first.place, second.place) == (1, 2)


@pytest.mark.parametrize("damage", ["nation-file-missing", "shared-list-empty"])
def test_a_file_that_never_reads_does_not_repeat_the_search_for_each_ace(
        game: Path, monkeypatch: pytest.MonkeyPatch, damage: str) -> None:
    if damage == "nation-file-missing":
        (game / "BelgiumAces.txt").unlink()
    else:  # Real lists with a total of 00 hold one empty record.
        roy, alfred = _ace("Oak"), _ace("Oak")
        roy[11], alfred[1], alfred[11] = "06", "Alfred", "04"
        _nation(game, "France", [roy])
        _nation(game, "USA", [alfred])
        victory_file(game, "OakKill.txt", [("", "", "")], count="00")
    read, asked = squadron_history._read, Counter[str]()

    def counted(path: Path, limit: int = 1 << 20) -> bytes:
        asked[path.name] += 1
        return read(path, limit)

    monkeypatch.setattr(squadron_history, "_read", counted)
    assert _standing(game, 3).place == 2
    assert asked["GermanyAces.txt"] == 1 and asked["BritainAces.txt"] == 2, asked


def test_the_squadron_reads_the_other_nations_once_when_one_is_missing(
        game: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (game / "BelgiumAces.txt").unlink()
    squadron_file(game, "Cedar 9.txt", [period(("01", "01", "1917"), ("31", "12", "1917"), nation="Britain",
                                               aces=("AshAce", "BirchAce", "CedarAce"))])
    read, asked = squadron_history._read, Counter[str]()

    def counted(path: Path, limit: int = 1 << 20) -> bytes:
        asked[path.name] += 1
        return read(path, limit)

    monkeypatch.setattr(squadron_history, "_read", counted)
    found = SquadronHistory(game).period("Cedar 9", ON)
    assert isinstance(found, SquadronPeriod) and [pilot.victories for pilot in found.pilots] == [5, 3, 3]
    assert asked["GermanyAces.txt"] == 1, asked


def test_a_folder_of_lists_that_is_denied_does_not_stop_the_page(
        game: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    roy, alfred = _ace("Ash"), _ace("Ash")
    roy[11], alfred[1], alfred[11] = "06", "Alfred", "04"
    _nation(game, "Britain", [roy])
    _nation(game, "Germany", [alfred])
    squadron_file(game, "Cedar 9.txt", [period(("01", "01", "1917"), ("31", "12", "1917"), nation="Britain", aces=())])
    is_file = Path.is_file

    def denied(path: Path) -> bool:
        if path.parent.name == "Aces":
            raise PermissionError
        return is_file(path)

    monkeypatch.setattr(Path, "is_file", denied)
    history = SquadronHistory(game)
    assert history.ace_standing(AcePilot("Own Pilot", "", "RFC", 3, ON), False) is None
    # A squadron without aces needs none of those lists.
    assert isinstance(history.period("Cedar 9", ON), SquadronPeriod)


@pytest.mark.parametrize("victories", [0, None])
def test_a_pilot_without_a_confirmed_victory_has_no_place(game: Path, victories: int | None) -> None:
    standing = _standing(game, victories)
    assert standing.place is None and standing.ahead is None and standing.listed == 4
    assert not any(isinstance(row, AceRow) and row.own for row in standing.rows)


def test_a_long_list_shows_the_first_places_and_those_around_the_pilot(game: Path) -> None:
    names = [f"Pine{chr(65 + index)}" for index in range(26)]
    _nation(game, "Britain", [_ace(name) for name in names])
    _scores(game, **{name: 40 - index for index, name in enumerate(names)})
    standing = _standing(game, 20)
    assert standing.place == 21 and [row for row in standing.rows if isinstance(row, int)] == [9, 4]
    assert [row.place for row in standing.rows if isinstance(row, AceRow)] == [*range(1, 11), 20, 21, 21, 23]
    first = _standing(game, 99)
    assert first.place == 1 and first.ahead is None and first.rows[-1] == 17


def test_an_unknown_nation_sees_all_and_a_missing_file_is_not_a_shorter_list(game: Path) -> None:
    assert _standing(game, 3, nation="Elsewhere").all_nations
    (game / "FranceAces.txt").unlink()
    pilot = AcePilot("Own Pilot", "", "RFC", 3, ON)
    assert SquadronHistory(game).ace_standing(pilot, True) is None
    assert SquadronHistory(game).ace_standing(pilot, False) is not None


def test_the_career_is_compared_on_the_day_of_its_squadron(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    queries, owner = CareerQueries(lambda: connect_db(str(path))), PilotId(OWNER)
    change(path, "UPDATE pilots SET startDate = '1917-04-20', rank = 'Captain', killsCount = 2")
    assert queries.ace_pilot(owner) == AcePilot("Fictional Aster", "Captain", "RFC", 2, date(1917, 4, 20))
    change(path, "UPDATE pilots SET status = 'Deceased'")
    seen = queries.ace_pilot(owner)
    assert seen is not None and seen.on == ON and seen.fallen
    assert queries.ace_pilot(PilotId("nobody")) is None


_CODE = """
import sqlite3, sys
from pathlib import Path
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from woff.p0_desktop.aces import AcesPage
from woff.p0_desktop.window import P0Window
from woff_desktop import database_presentation
app = QApplication([])
w = P0Window(live=database_presentation(sys.argv[1], Path(sys.argv[2])))
w.show(); w.activateWindow(); app.processEvents()
def said():
    app.processEvents(); app.processEvents()
    return [l.text() for l in w.page.findChildren(QLabel) if l.isVisibleTo(w)]
def buttons(): return {b.text(): b for b in w.page.findChildren(QPushButton) if b.isVisibleTo(w)}
def page(): return w.page.findChild(AcesPage)
OPEN = 'See your place among the aces'

w.navigate('RPT-01'); buttons()[OPEN].click(); shown = said()
assert {'Among the Aces', '4th', 'Fictional Aster (you)', 'Fictional Ash', 'Died 2 Apr 1917', 'British aces',
        'Fictional Cedar, 3 victories', '2 more confirmed victories and you draw level.',
        'Confirmed victories up to 3 Apr 1917, the day your campaign has reached.'} <= set(shown), shown
assert 'Reports' not in shown and 'Nation' not in shown and w.nav_buttons['RPT-01'].isChecked()
assert w.isActiveWindow() and buttons()['Back to reports'].hasFocus()  # No part of the page opened a window.

buttons()['All nations'].click(); shown = said()
assert {'5th', 'Aces of all nations', 'Fictional Fichte', 'Germany', 'Nation'} <= set(shown), shown
assert buttons()['All nations'].isChecked() and buttons()['All nations'].hasFocus()
for width in (640, 1200, 1440):
    w.resize(width, 900); shown = said()
    assert w.scroll_area.horizontalScrollBar().maximum() == 0, width
    assert ('Lieutenant · Britain · Died 2 Apr 1917' in shown) == (width == 640), (width, shown)
    assert ('Rank' in shown) == (width != 640)

# A new flight redraws the same list, also after a failure of the database.
db = sqlite3.connect(sys.argv[1])
db.execute("UPDATE pilots SET killsCount = 4"); db.commit()
assert w.refresh(); assert '3rd' in said() and page().all_nations
connect = w._live._queries._connect
def fail(): raise sqlite3.OperationalError('locked')
w._live._queries._connect = fail; w.refresh(); assert page() is None
w._live._queries._connect = connect; w.refresh(); assert page() is not None and page().all_nations

buttons()['Back to reports'].click(); shown = said()
assert 'Reports' in shown and page() is None and buttons()[OPEN].hasFocus()
buttons()[OPEN].click(); w.navigate('RPT-01'); assert page() is None
db.execute("UPDATE pilots SET killsCount = 0"); db.commit()
buttons()[OPEN].click(); assert 'You have no place yet' in said()
db.execute("UPDATE pilots SET status = 'Deceased'"); db.commit(); w.refresh(); shown = said()
assert {'No place on this list', 'Confirmed victories up to 3 Apr 1917, the day of the last flight.'} <= set(shown), shown
db.execute("UPDATE pilots SET killsCount = 1"); db.commit(); w.refresh(); shown = said()
assert 'Fictional Cedar, 3 victories' in shown and not any('draw level' in line for line in shown), shown
w._live._history = None
buttons()['Back to reports'].click(); buttons()[OPEN].click()
assert "The game's list of aces was not found on this computer." in said()
w.close(); db.close()
"""


def test_the_page_opens_from_the_reports_and_returns(tmp_path: Path, game: Path) -> None:
    pytest.importorskip("PySide6")
    folder = tmp_path / "data"
    folder.mkdir()
    path = career_database(folder)
    change(path, "UPDATE pilots SET rank = 'Lieutenant'")
    result = subprocess.run(
        [sys.executable, "-c", _CODE, str(path), str(game)], cwd=ROOT, capture_output=True, text=True, timeout=60,
        env={"QT_QPA_PLATFORM": "offscreen", **os.environ, "PYTHONPATH": str(ROOT)})
    assert result.returncode == 0, result.stderr
