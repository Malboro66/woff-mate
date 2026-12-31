"""The war week by week: the game's stories, the dead of the pilot's side and the page."""
from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import pytest
from career_database_support import OWNER, career_database, change
from squadron_files_support import ace_record, picture_file

from woff.career_queries import CareerQueries
from woff.career_views import AcePilot, FallenAirman, WarWeek
from woff.nation import NationCode
from woff.squadron_history import SquadronHistory
from woff.ui_contracts import PilotId
from woff.war_news import WarNews
from woff_query import connect_db

ROOT = Path(__file__).resolve().parents[1]
ON = date(1917, 4, 3)  # A Tuesday.
MONDAY = date(1917, 4, 2)
NATIONS = ("Britain", "France", "Germany", "USA", "Belgium")
Day = tuple[str, str, str]


def _news(folder: Path, year: int, stories: Sequence[tuple[Day, str, str]]) -> None:
    lines = [str(len(stories)), "9"]
    for day, headline, picture in stories:
        lines += [*day, "War", headline, f"Fictional  text of {headline}.", picture, "Spare", "EOR"]
    (folder / "News").mkdir(exist_ok=True)
    (folder / "News" / f"News{year}.txt").write_text("\n".join([*lines, "EOF"]), encoding="cp1252")


def _dead(surname: str, day: Day, total: str = "05", first: str = "Fictional") -> list[str]:
    record = ace_record(f"{surname}Ace", surname, total=total)
    record[1], record[6:9] = first, day
    return record


def _nation(folder: Path, nation: str, aces: Sequence[list[str]]) -> None:
    (folder / f"{nation}Aces.txt").write_text(
        "\n".join([str(len(aces)), "20", *(line for ace in aces for line in ace)]), encoding="cp1252")


@pytest.fixture
def game(tmp_path: Path) -> Path:
    for nation in NATIONS:
        _nation(tmp_path, nation, [_dead("Survivor", ("01", "01", "1980"))])
    _nation(tmp_path, "Britain", [
        _dead("Ash", ("02", "04", "1917")), _dead("Birch", ("04", "04", "1917")),
        _dead("Cedar", ("01", "04", "1917"), "01")])
    _nation(tmp_path, "France", [_dead("Orme", ("02", "04", "1917"), "09")])
    _nation(tmp_path, "Germany", [_dead("Fichte", ("03", "04", "1917"))])
    _news(tmp_path, 1917, [
        (("28", "03", "1917"), "EARLIER WEEK", "Null"), (("02", "04", "1917"), "DEATH OF ASH", "first.bmp"),
        (("03", "04", "1917"), "NEWS OF THE DAY", "Null"), (("04", "04", "1917"), "NEWS OF TOMORROW", "Null")])
    picture_file(tmp_path / "News" / "Pictures", "first.bmp", 60, 40)
    return tmp_path


def _week(game: Path, starts_on: date | None = None, *, nation: str = "RFC", on: date = ON,
          companions: Sequence[FallenAirman] = ()) -> WarWeek:
    pilot = AcePilot("Own Pilot", "Lieutenant", nation, 0, on)
    return WarNews(game).week(pilot, companions, SquadronHistory(game), starts_on)


def _names(airmen: Sequence[FallenAirman] | None) -> list[str]:
    assert airmen is not None
    return [airman.name.split()[-1] for airman in airmen]


def _headlines(week: WarWeek) -> list[str]:
    assert week.stories is not None
    return [story.headline for story in week.stories]


def test_the_newest_week_stops_on_the_day_of_the_career(game: Path) -> None:
    late = FallenAirman("Fictional Late", "", "", None, date(1917, 4, 4))
    lost = FallenAirman("Fictional Lost", "", "", None, ON)
    week = _week(game, companions=(lost, late))
    assert (week.starts_on, week.known_until, week.has_earlier, week.has_later) == (MONDAY, ON, True, False)
    assert _headlines(week) == ["DEATH OF ASH", "NEWS OF THE DAY"]
    assert _names(week.fallen) == ["Orme", "Ash"] and week.companions == (lost,)
    assert week.stories is not None and week.stories[0].text == "Fictional text of DEATH OF ASH."
    assert week.stories[0].picture and week.stories[1].picture is None
    # A later week cannot be asked for either.
    assert _week(game, date(1917, 4, 9)) == _week(game)


def test_an_earlier_week_is_whole_and_the_first_one_has_none_before(game: Path) -> None:
    week = _week(game, date(1917, 3, 26))
    assert (week.known_until, week.has_later) == (date(1917, 4, 1), True)
    assert _headlines(week) == ["EARLIER WEEK"] and _names(week.fallen) == ["Cedar"]
    _news(game, 1914, [(("01", "06", "1914"), "THE FIRST", "Null")])
    first = _week(game, date(1914, 6, 1))
    assert _headlines(first) == ["THE FIRST"] and not first.has_earlier


def test_a_week_over_new_year_reads_both_files(game: Path) -> None:
    _news(game, 1916, [(("31", "12", "1916"), "OLD YEAR", "Null")])
    _news(game, 1917, [(("01", "01", "1917"), "NEW YEAR", "Null")])
    assert _headlines(_week(game, on=date(1917, 1, 1))) == ["NEW YEAR"]
    assert _headlines(_week(game, date(1916, 12, 25))) == ["OLD YEAR"]
    stories = WarNews(game).stories(date(1916, 12, 31), date(1917, 1, 1))
    assert stories is not None and [story.headline for story in stories] == ["OLD YEAR", "NEW YEAR"]


@pytest.mark.parametrize(("nation", "side", "names"), [
    ("RFC", "Allied", ["Orme", "Ash"]), ("USA", "Allied", ["Orme", "Ash"]), ("Germany", "German", ["Fichte"]),
    ("Elsewhere", "", [])])
def test_only_the_dead_of_the_pilot_side_are_listed_and_the_news_is_the_same(
        game: Path, nation: str, side: str, names: list[str]) -> None:
    week = _week(game, nation=nation)
    assert week.side == side and _names(week.fallen) == names
    assert _headlines(week) == ["DEATH OF ASH", "NEWS OF THE DAY"]


def test_an_airman_of_two_nations_counts_once_for_the_nation_of_the_career(game: Path) -> None:
    _nation(game, "USA", [_dead("Ash", ("02", "04", "1917"))])
    for code, nation in ((NationCode.GB, "British"), (NationCode.US, "American")):
        fallen = SquadronHistory(game).fallen(code, MONDAY, ON)
        assert fallen is not None
        assert [airman.nation for airman in fallen if airman.name.endswith("Ash")] == [nation]


def test_two_airmen_with_one_surname_lost_on_one_day_in_two_nations_are_both_listed(game: Path) -> None:
    _nation(game, "USA", [_dead("Ash", ("02", "04", "1917"), first="Other")])
    fallen = _week(game).fallen
    assert fallen is not None and {(airman.name, airman.nation) for airman in fallen} >= {
        ("Fictional Ash", "British"), ("Other Ash", "American")}


def test_two_brothers_lost_on_one_day_are_both_listed(game: Path) -> None:
    _nation(game, "Germany", [_dead("Fichte", ("03", "04", "1917")),
                              _dead("Fichte", ("03", "04", "1917"), first="Other")])
    assert _names(_week(game, nation="Germany").fallen) == ["Fichte", "Fichte"]


def test_a_file_that_cannot_be_read_is_not_an_empty_week(game: Path) -> None:
    (game / "FranceAces.txt").unlink()
    (game / "News" / "News1917.txt").write_text("not a count", encoding="cp1252")
    week = _week(game)
    assert week.fallen is None and week.stories is None and week.masthead is None
    assert _names(_week(game, nation="Germany").fallen) == ["Fichte"]


def test_a_story_with_a_bad_date_or_picture_hides_only_that(game: Path) -> None:
    (game / "secret.bmp").write_bytes((game / "News" / "Pictures" / "first.bmp").read_bytes())
    _news(game, 1917, [(("31", "02", "1917"), "BAD DATE", "Null"), (("02", "04", "1917"), "OUTSIDE", "../../secret.bmp"),
                       (("03", "04", "1917"), "MISSING", "missing.jpg")])
    week = _week(game)
    assert _headlines(week) == ["OUTSIDE", "MISSING"]
    assert week.stories is not None and not any(story.picture for story in week.stories)


def test_the_companions_who_died_come_from_the_record_of_the_career(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    queries, owner = CareerQueries(lambda: connect_db(str(path))), PilotId(OWNER)
    assert queries.fallen_companions(owner) == ()
    change(path, "INSERT INTO meta VALUES ('companion_death:w-1', '1917-04-03')")
    assert [(airman.name, airman.died_on) for airman in queries.fallen_companions(owner)] == [("Fictional Birch", ON)]
    assert queries.fallen_companions(PilotId("nobody")) == ()
    # The dated Dossiers correct a day that an earlier version took from the flight before.
    for day, status in (("1917-04-03", "In Service"), ("1917-04-06", "Killed In Action"), ("1917-04-09", "Killed In Action")):
        change(path, "INSERT INTO dossier_records (id, pilotId, campaign_date, content_digest) VALUES (?, ?, ?, '')",
               day, OWNER, day)
        change(path, "INSERT INTO dossier_record_members (recordId, wingmanId, status) VALUES (?, 'w-1', ?)", day, status)
    assert [airman.died_on for airman in queries.fallen_companions(owner)] == [date(1917, 4, 6)]


_CODE = """
import sqlite3, sys
from datetime import date
from pathlib import Path
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from woff.p0_desktop.war_week import WarWeekPage, week_text
from woff.p0_desktop.widgets import GamePicture
from woff.p0_desktop.window import P0Window
from woff_desktop import database_presentation
app = QApplication([])
game = Path(sys.argv[2])
sheet = QImage(600, 400, QImage.Format.Format_RGB32); sheet.fill(QColor(200, 192, 176))
(game / 'News' / 'Britain').mkdir(); assert sheet.save(str(game / 'News' / 'Britain' / 'Britain.jpg'))
w = P0Window(live=database_presentation(sys.argv[1], game))
w.show(); w.activateWindow(); app.processEvents()
def said():
    for _ in range(8): app.processEvents()
    return [l.text() for l in w.page.findChildren(QLabel) if l.isVisibleTo(w)]
def buttons(): return {b.text(): b for b in w.page.findChildren(QPushButton) if b.isVisibleTo(w)}
def page(): return w.page.findChild(WarWeekPage)
def named(): return [x for x in page().findChildren(object) if getattr(x, 'accessibleName', str)() == "Newspaper of the pilot's country"]
OPEN = 'Read the news of the week'

assert week_text(date(1917, 4, 2)) == '2 to 8 Apr 1917' and week_text(date(1917, 3, 26)) == '26 Mar to 1 Apr 1917'
assert week_text(date(1916, 12, 31)) == '31 Dec 1916 to 6 Jan 1917'

w.navigate('RPT-01'); buttons()[OPEN].click(); shown = said()
assert {'The War This Week', 'DEATH OF ASH', 'NEWS OF THE DAY', 'Fallen this week', 'Allied airmen', 'Your squadron',
        'Lieutenant Fictional Ash', 'British, 5 victories', 'French, 9 victories', '2 Apr',
        '2 to 8 Apr 1917. News up to 3 Apr 1917, the day your campaign has reached.'} <= set(shown), shown
assert not {'NEWS OF TOMORROW', 'Reports'} & set(shown) and not any('Fichte' in line for line in shown), shown
assert shown.index('DEATH OF ASH') < shown.index('NEWS OF THE DAY')  # It names one of the fallen.
assert w.nav_buttons['RPT-01'].isChecked() and w.isActiveWindow() and buttons()['Back to reports'].hasFocus()
assert not buttons()['Next week'].isEnabled() and len(page().findChildren(GamePicture)) == 1 and len(named()) == 1
for width in (640, 1200, 1440):
    w.resize(width, 900); said()
    assert w.scroll_area.horizontalScrollBar().maximum() == 0, width

buttons()['Previous week'].click(); shown = said()
assert {'26 Mar to 1 Apr 1917.', 'EARLIER WEEK', 'British, 1 victory'} <= set(shown), shown
assert 'Your squadron' not in shown and buttons()['Previous week'].hasFocus()
# A new flight keeps the week that is being read, also after a failure of the database.
db = sqlite3.connect(sys.argv[1])
connect = w._live._queries._connect
def fail(): raise sqlite3.OperationalError('locked')
w._live._queries._connect = fail; w.refresh(); assert page() is None
w._live._queries._connect = connect; w.refresh(); assert 'EARLIER WEEK' in said()
buttons()['Previous week'].click(); shown = said()
assert 'No news this week.' in shown and 'Fallen this week' not in shown, shown
buttons()['Next week'].click(); assert buttons()['Next week'].hasFocus()
buttons()['Next week'].click(); assert 'DEATH OF ASH' in said() and buttons()['Previous week'].hasFocus()
# The newest week follows the campaign.
db.execute("UPDATE pilots SET startDate = '1917-04-10'"); db.commit(); w.refresh()
assert '9 to 15 Apr 1917. News up to 10 Apr 1917, the day your campaign has reached.' in said()

buttons()['Back to reports'].click(); shown = said()
assert 'Reports' in shown and page() is None and buttons()[OPEN].hasFocus()
db.execute("UPDATE pilots SET status = 'Deceased'"); db.commit(); w.refresh(); buttons()[OPEN].click()
def again(): buttons()['Back to reports'].click(); buttons()[OPEN].click()
assert '2 to 8 Apr 1917. News up to 3 Apr 1917, the day of the last flight.' in said()
(game / 'FranceAces.txt').unlink(); (game / 'News' / 'News1917.txt').unlink(); w._live._news._years.clear(); again()
assert {"The game's list of Allied airmen could not be read.", 'The news of this week could not be read.',
        'Your squadron'} <= set(shown := said()), shown
w._live._news = None; again()
assert "The game's newspaper was not found on this computer." in said()
w.close(); db.close()
"""


def test_the_page_opens_from_the_reports_and_turns_the_weeks(tmp_path: Path, game: Path) -> None:
    pytest.importorskip("PySide6")
    folder = tmp_path / "data"
    folder.mkdir()
    path = career_database(folder)
    change(path, "INSERT INTO meta VALUES ('companion_death:w-1', '1917-04-03')")
    result = subprocess.run(
        [sys.executable, "-c", _CODE, str(path), str(game)], cwd=ROOT, capture_output=True, text=True, timeout=60,
        env={"QT_QPA_PLATFORM": "offscreen", **os.environ, "PYTHONPATH": str(ROOT)})
    assert result.returncode == 0, result.stderr
