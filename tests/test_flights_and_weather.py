"""The other flight of the squadron in the mission report, and the days without flying in the log."""
from __future__ import annotations

import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from career_database_support import OWNER, career_database, change

from woff.career_queries import CareerQueries
from woff.career_views import DaysWithoutFlying
from woff.ui_contracts import MissionId, PilotId
from woff.weather_calendar import WeatherCalendar
from woff_query import connect_db

ROOT = Path(__file__).resolve().parents[1]
RAIN, SNOW = "Invented rain. No operations", "Invented snow"


def _record(first: date, last: date, words: str, activity: str = "0") -> list[str]:
    return [*(str(part) for day in (first, last) for part in (day.day, day.month, day.year)),
            "6", words, activity, "Heavy", "None", "EOR"]


def _calendar(*records: list[str]) -> str:
    return "\n".join([str(len(records)), "12", *(line for record in records for line in record)]) + "\n"


def _write(game: Path, year: int, text: str) -> None:
    (game / "Weather" / f"OFFHistoricalWeather{year}.txt").write_text(text, encoding="cp1252")


@pytest.fixture
def game(tmp_path: Path) -> Path:
    """CampaignData of an installed game, with invented weather."""
    data = tmp_path / "game/campaigns/CampaignData"
    for name in ("Squadrons", "Weather"):
        (data / name).mkdir(parents=True)
    _write(data, 1917, _calendar(
        _record(date(1917, 3, 30), date(1917, 3, 31), SNOW),
        _record(date(1917, 4, 1), date(1917, 4, 1), "Clear", "3"),
        _record(date(1917, 4, 2), date(1917, 4, 2), RAIN),
        _record(date(1917, 4, 10), date(1917, 4, 13), SNOW)))
    return data


def _days(first: int, last: int, words: str) -> DaysWithoutFlying:
    return DaysWithoutFlying(date(1917, 4, first), date(1917, 4, last), words)


def _april(*days: int) -> list[date]:
    return [date(1917, 4, day) for day in days]


def test_only_cancelled_days_between_flights_are_told_newest_first(game: Path) -> None:
    calendar = WeatherCalendar(game)
    assert calendar.without_flying(_april(1, 3, 20)) == (_days(10, 13, SNOW), _days(2, 2, RAIN))
    assert calendar.without_flying(_april(1, 3)) == (_days(2, 2, RAIN),)
    assert calendar.without_flying(_april(3)) == calendar.without_flying([]) == ()


def test_cancelled_days_before_the_first_and_after_the_last_flight_are_told(game: Path) -> None:
    calendar = WeatherCalendar(game)
    assert calendar.without_flying(_april(3), begins=date(1917, 3, 31)) == (
        _days(2, 2, RAIN), DaysWithoutFlying(date(1917, 3, 31), date(1917, 3, 31), SNOW))
    assert calendar.without_flying(_april(3), ends=date(1917, 4, 11)) == (_days(10, 11, SNOW),)
    # Dates that disagree with the flights never hide a day between them.
    assert calendar.without_flying(_april(1, 3), begins=date(1917, 4, 3), ends=date(1917, 4, 1)) == (
        _days(2, 2, RAIN),)
    assert calendar.without_flying([], begins=date(1917, 4, 1), ends=date(1917, 4, 20)) == ()


def test_the_service_runs_from_enlistment_to_the_day_before_the_campaign_date(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    assert _queries(path).days_of_service(PilotId(OWNER)) == (None, None)
    change(path, "UPDATE pilots SET enlisted = '1917-03-30', startDate = '1917-04-12' WHERE id = ?", OWNER)
    assert _queries(path).days_of_service(PilotId(OWNER)) == (date(1917, 3, 30), date(1917, 4, 11))
    change(path, "UPDATE pilots SET status = 'In Service' WHERE id = ?", OWNER)
    assert _queries(path).days_of_service(PilotId(OWNER)) == (date(1917, 3, 30), date(1917, 4, 11))
    # A flight that the log lost may be on any day outside the stored ones.
    change(path, "UPDATE pilots SET missions = 4 WHERE id = ?", OWNER)
    assert _queries(path).days_of_service(PilotId(OWNER)) == (None, None)
    change(path, "UPDATE pilots SET missions = 3 WHERE id = ?", OWNER)
    for status in ("Deceased", "In Hospital", "Prisoner"):  # He could not have flown.
        change(path, "UPDATE pilots SET status = ? WHERE id = ?", status, OWNER)
        assert _queries(path).days_of_service(PilotId(OWNER)) == (date(1917, 3, 30), None)


def test_a_day_with_a_flight_is_never_told_and_splits_the_others(game: Path) -> None:
    calendar = WeatherCalendar(game)
    assert calendar.without_flying(_april(1, 2, 11, 20)) == (_days(12, 13, SNOW), _days(10, 10, SNOW))
    assert calendar.without_flying(_april(9, 12)) == (_days(10, 11, SNOW),)


def test_a_period_over_the_new_year_is_told_once(game: Path) -> None:
    _write(game, 1916, _calendar(_record(date(1916, 12, 30), date(1917, 1, 2), RAIN)))
    told = WeatherCalendar(game).without_flying([date(1916, 12, 1), date(1917, 1, 20)])
    assert told == (DaysWithoutFlying(date(1916, 12, 30), date(1917, 1, 2), RAIN),)


def test_a_period_that_begins_before_the_year_of_the_first_flight_is_told(game: Path) -> None:
    _write(game, 1916, _calendar(_record(date(1916, 12, 30), date(1917, 1, 5), RAIN)))
    told = WeatherCalendar(game).without_flying([date(1917, 1, 1), date(1917, 1, 20)])
    assert told == (DaysWithoutFlying(date(1917, 1, 2), date(1917, 1, 5), RAIN),)


@pytest.mark.parametrize("damage", [
    lambda text: text.replace("EOR", "XYZ", 1),
    lambda text: text[:-40],
    lambda text: text.replace("4\n12\n", "9" * 5000 + "\n12\n", 1),
    lambda text: text.replace("4\n12\n", "4\n11\n", 1),
    lambda text: text.replace("\n30\n3\n1917", "\n31\n2\n1917", 1),
    lambda text: "",
])
def test_a_damaged_calendar_tells_nothing_of_its_year(game: Path, damage) -> None:
    file = game / "Weather/OFFHistoricalWeather1917.txt"
    original = file.read_text(encoding="cp1252")
    calendar = WeatherCalendar(game)
    file.write_text(damage(original), encoding="cp1252")
    assert file.read_text(encoding="cp1252") != original
    assert calendar.without_flying(_april(1, 20)) == ()
    file.write_text(original, encoding="cp1252")
    assert calendar.without_flying(_april(1, 3)) == (_days(2, 2, RAIN),)  # A busy file is asked again.


def _queries(path: Path) -> CareerQueries:
    return CareerQueries(lambda: connect_db(str(path)))


def test_the_days_flown_are_unknown_while_one_mission_has_no_date(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    both = {date(1917, 4, 1), date(1917, 4, 3)}
    assert _queries(path).days_flown(PilotId(OWNER)) == (both, both)
    change(path, "UPDATE missions SET time = '' WHERE id = 'm-1'")
    assert _queries(path).days_flown(PilotId(OWNER)) == ({date(1917, 4, 3)}, both)
    change(path, "UPDATE missions SET date = '' WHERE id = 'm-1'")
    assert _queries(path).days_flown(PilotId(OWNER)) == (set(), set())


OTHER = "INSERT INTO mission_other_airmen VALUES ('1917-04-01', '06:30', 'Scout_Sqd', 'RFC-99-B', ?, ?, ?, 'Two_Seater_SQ1')"


def _both_flights(path: Path) -> None:
    change(path, "UPDATE missions SET squadron = 'RFC-99' WHERE id = 'm-1'")
    change(path, "INSERT INTO mission_companions VALUES "
                 "('1917-04-01', '06:30', 'Scout_Sqd', 'RFC-99-B', 0, 'Fictional Cedar', 'Scout_SQ1')")
    change(path, OTHER, 0, "RFC-99-A", "Fictional Alder")
    change(path, OTHER, 1, "RFC-99-A", None)


def test_the_report_tells_both_flights(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    _both_flights(path)
    report = _queries(path).mission_report(PilotId(OWNER), MissionId("m-1"))
    assert report is not None and report.flight == "B"
    assert [airman.name.value for airman in report.companions] == ["Fictional Cedar"]
    [other] = report.other_flights
    assert other.letter == "A"
    assert [(airman.name.value, airman.aircraft.value) for airman in other.airmen] == [
        ("Fictional Alder", "Two Seater"), (None, "Two Seater")]
    second = _queries(path).mission_report(PilotId(OWNER), MissionId("m-2"))
    assert second is not None and (second.flight, second.other_flights) == ("", ())
    change(path, "DROP TABLE mission_other_airmen")  # A database that was not migrated yet.
    report = _queries(path).mission_report(PilotId(OWNER), MissionId("m-1"))
    assert report is not None and (report.flight, report.other_flights) == ("B", ())


_PAGE = '''
import sys
from pathlib import Path
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from woff.p0_desktop.missions import MissionTable
from woff.p0_desktop.window import P0Window
from woff.ui_contracts import MissionId
from woff_desktop import database_presentation
app = QApplication([])
w = P0Window(live=database_presentation(sys.argv[1], Path(sys.argv[2]) if sys.argv[2] else None))
w.resize(1440, 1000); w.show()
w.career.setCurrentIndex([w.career.itemData(i) for i in range(w.career.count())].index('career-aster-1'))
w.navigate('MIS-01'); app.processEvents()
def table(): return w.page.findChild(MissionTable)
def picked(): return w._mission_id.value
def said(): app.processEvents(); return [l.text() for l in w.page.findChildren(QLabel) if l.isVisibleTo(w)]
def row(number): return [table().model().index(number, c).data() for c in range(6)]
'''


def _run(path: Path, game: Path | str, script: str) -> None:
    pytest.importorskip("PySide6")
    done = subprocess.run([sys.executable, "-c", _PAGE + script, str(path), str(game)], cwd=ROOT, text=True,
                          capture_output=True, timeout=90, env={"QT_QPA_PLATFORM": "offscreen", **os.environ})
    assert done.returncode == 0, done.stderr


def test_the_log_tells_the_first_and_the_last_mission_that_he_did_not_fly(tmp_path: Path, game: Path) -> None:
    path = career_database(tmp_path)
    change(path, "UPDATE pilots SET enlisted = '1917-03-31', startDate = '1917-04-11' WHERE id = ?", OWNER)
    _run(path, game, '''
days = [row(n)[0] for n in range(table().model().rowCount())]
assert days[0] == '10 Apr 1917' and days[-1] == '31 Mar 1917', days
assert picked() == 'm-3' and table().accessibleName() == 'Mission log, 3 missions'
table().setFocus()
def press(key): QTest.keyClick(table(), key); return picked()
keys = Qt.Key
assert press(keys.Key_Up) == press(keys.Key_Home) == press(keys.Key_PageUp) == 'm-3'
assert press(keys.Key_End) == press(keys.Key_Down) == press(keys.Key_PageDown) == 'm-1'
assert press(keys.Key_Home) == 'm-3'
''')


def test_the_keys_show_the_days_outside_the_flights(tmp_path: Path, game: Path) -> None:
    path = career_database(tmp_path)
    change(path, "UPDATE pilots SET enlisted = '1917-03-31', startDate = '1917-04-11' WHERE id = ?", OWNER)
    for day in range(4, 10):
        change(path, "INSERT INTO missions (id, pilotId, date, time, missionType, aircraft) "
                     "VALUES (?, ?, ?, '08:00', 'Patrol', 'Fictional Scout')", f"x-{day}", OWNER, f"1917-04-{day:02}")
    _run(path, game, '''
w.resize(1440, 600); app.processEvents(); table().setFocus()
bar = table().verticalScrollBar(); assert bar.maximum() > 0
QTest.keyClick(table(), Qt.Key.Key_End); assert picked() == 'm-1' and bar.value() == bar.maximum()
QTest.keyClick(table(), Qt.Key.Key_Home); assert picked() == 'x-9' and bar.value() == 0
''')


def test_the_keys_show_the_days_around_a_single_flight(tmp_path: Path, game: Path) -> None:
    path = career_database(tmp_path)
    change(path, "DELETE FROM missions WHERE id <> 'm-1'")
    change(path, "UPDATE pilots SET enlisted = '1917-03-01', startDate = '1917-05-01', missions = 1 WHERE id = ?", OWNER)
    _write(game, 1917, _calendar(*(_record(date(1917, month, day), date(1917, month, day), RAIN)
                                   for month in (3, 4) for day in range(2, 30, 2))))
    _run(path, game, '''
w.resize(1440, 600); app.processEvents(); table().setFocus()
bar = table().verticalScrollBar(); assert bar.maximum() > 0
def at(key):
    QTest.keyClick(table(), key); assert picked() == 'm-1'
    return bar.value()
keys = Qt.Key
low, high = at(keys.Key_End), at(keys.Key_Home)
assert low > high and [at(key) for key in (keys.Key_Down, keys.Key_Up, keys.Key_PageDown, keys.Key_PageUp)] == [
    low, high, low, high]
''')


LEAVE = "INSERT INTO leaves (pilotId, firstDay, back) VALUES (?, ?, ?)"


def test_a_leave_is_a_row_with_its_length(tmp_path: Path, game: Path) -> None:
    path = career_database(tmp_path)
    change(path, "UPDATE pilots SET enlisted = '1917-03-01', startDate = '1917-05-20' WHERE id = ?", OWNER)
    change(path, LEAVE, OWNER, "1917-04-03", "1917-04-05")  # After the flights of that day.
    change(path, LEAVE, OWNER, "1917-04-12", "1917-04-17")
    change(path, LEAVE, OWNER, "1917-05-05", None)
    script = '''
rows = [row(n)[:2] for n in range(table().model().rowCount())]
quiet = [line for line in rows if line[1][:1] in 'NOW']
assert picked() == 'm-3' and table().accessibleName() == 'Mission log, 3 missions'
'''
    leaves = [["5 May 1917", "Went on leave."],
              ["12 to 16 Apr 1917", "On leave for 5 days. Back on 17 Apr 1917."],
              ["3 to 4 Apr 1917", "On leave for 48 hours. Back on 5 Apr 1917."]]
    snow = ["10 to 11 Apr 1917", f"No flight. {SNOW}"]
    _run(path, game, script + f"assert rows[:4] == {[*leaves[:2], snow, leaves[2]]!r}, rows")
    _run(path, "", script + f"assert quiet == {leaves!r}, quiet")
    change(path, "DROP TABLE leaves")  # A database that was not migrated yet.
    _run(path, "", script + "assert not quiet")


def test_a_day_on_which_he_joined_another_squadron_is_not_a_leave(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    change(path, LEAVE, OWNER, "1917-04-12", None)
    for position, (day, squadron) in enumerate((("1917-04-01", "RFC-99"), ("1917-04-12", "RFC-98"))):
        change(path, "INSERT INTO service_records VALUES (?, ?, '08:00', '', '', ?, ?, '', '', ?)",
               OWNER, day, squadron, squadron, position)
    assert _queries(path).leaves(PilotId(OWNER)) == ()
    change(path, "UPDATE service_records SET squadron = 'RFC-99'")
    assert _queries(path).leaves(PilotId(OWNER)) == (
        DaysWithoutFlying(date(1917, 4, 12), date(1917, 4, 12), on_leave=True),)


def test_a_flight_contradicts_the_deduced_leave(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    flown = max(m.occurred_at.value for m in _queries(path).missions(PilotId(OWNER)).missions
                if m.occurred_at.value is not None).date()
    for first, back, shown in ((flown, None, 1), (flown - timedelta(days=1), None, 0),
                               (flown - timedelta(days=2), flown, 1),
                               (flown - timedelta(days=2), flown + timedelta(days=1), 0)):
        change(path, "DELETE FROM leaves")
        change(path, "DELETE FROM missions WHERE pilotId = ? AND date < ?", OWNER, flown.isoformat())
        change(path, LEAVE, OWNER, first.isoformat(), back.isoformat() if back else None)
        assert len(_queries(path).leaves(PilotId(OWNER))) == shown


def test_a_day_without_flying_is_a_row_that_is_not_a_mission(tmp_path: Path, game: Path) -> None:
    path = career_database(tmp_path)
    _run(path, game, f'''
assert table().model().rowCount() == 4 and picked() == 'm-3'
assert table().accessibleName() == 'Mission log, 3 missions'
assert row(2)[:2] == ['2 Apr 1917', 'No flight. {RAIN}'] and row(3)[0] == '1 Apr 1917'
table().setFocus()
def press(key): QTest.keyClick(table(), key); return picked()
keys = Qt.Key
assert [press(keys.Key_Down) for _ in range(3)] == ['m-2', 'm-1', 'm-1']
assert [press(keys.Key_Up) for _ in range(3)] == ['m-2', 'm-3', 'm-3']
assert press(keys.Key_End) == 'm-1' and press(keys.Key_Home) == 'm-3'
place = table().visualRect(table().model().index(2, 0))
for x in (10, 300, table().viewport().width() - 10):
    QTest.mouseClick(table().viewport(), Qt.MouseButton.LeftButton, pos=QPoint(x, place.center().y()))
    assert picked() == 'm-3' and table().selected_row() == 0, x
sheet = table().parentWidget(); image = sheet.grab().toImage(); ratio = image.devicePixelRatio()
def paper(y):
    at = table().viewport().mapTo(sheet, QPoint(table().viewport().width() - 4, y))
    return image.pixelColor(int(at.x() * ratio), int(at.y() * ratio)).lightness()
row = table().visualRect(table().model().index(0, 0))
assert row.height() == 48 + 44 and paper(row.top() + 8) < paper(place.top() + 8)  # The band of the month.
for width in (680, 1000, 1440):
    w.resize(width, 700); app.processEvents(); app.processEvents()
    assert w.scroll_area.horizontalScrollBar().maximum() == 0, width
''')


def test_page_keys_and_a_refresh_pass_over_the_rows_without_a_mission(tmp_path: Path, game: Path) -> None:
    path = career_database(tmp_path)
    _write(game, 1917, _calendar(*(
        _record(date(1917, month, day), date(1917, month, day), RAIN)
        for month in range(5, 9) for day in range(2, 29, 2))))
    for month in range(5, 9):
        for day in range(1, 30, 2):
            change(path, "INSERT INTO missions (id, pilotId, date, time, missionType, aircraft) "
                         "VALUES (?, ?, ?, '08:00', 'Patrol', 'Fictional Scout')",
                   f"x-{month}-{day}", OWNER, f"1917-{month:02}-{day:02}")
    _run(path, game, '''
w.resize(1440, 600); app.processEvents(); table().setFocus()
seen = [picked()]
for key in [Qt.Key.Key_PageDown] * 30 + [Qt.Key.Key_PageUp] * 30:
    QTest.keyClick(table(), key); seen.append(picked()); assert table().selected_row() is not None
assert seen[30] == 'm-1' and seen[60] == seen[0] and len(set(seen)) > 5, seen
bar = table().verticalScrollBar()
for place in (bar.maximum() // 2, bar.maximum() // 2 + 1):
    bar.setValue(place); w._redraw(speak=False); app.processEvents()
    bar = table().verticalScrollBar(); assert bar.value() == place, (bar.value(), place)
''')


def test_a_flight_without_a_time_is_no_limit_but_keeps_its_day(tmp_path: Path, game: Path) -> None:
    path = career_database(tmp_path)
    change(path, "UPDATE missions SET time = '' WHERE id <> 'm-1'")  # Not listed, because nothing orders them.
    change(path, "INSERT INTO missions (id, pilotId, date, time, missionType, aircraft) "
                 "VALUES ('old', ?, '1917-03-01', '08:00', 'Patrol', 'Fictional Scout')", OWNER)
    _run(path, game, '''
assert [row(n)[0] for n in range(table().model().rowCount())] == ['1 Apr 1917', '30 to 31 Mar 1917', '1 Mar 1917']
table().setFocus(); QTest.keyClick(table(), Qt.Key.Key_End); assert picked() == 'old'
QTest.keyClick(table(), Qt.Key.Key_Home); assert picked() == 'm-1'
''')
    change(path, "UPDATE missions SET date = '1917-03-30' WHERE id = 'm-3'")
    _run(path, game, "assert row(1)[0] == '31 Mar 1917'")


def test_a_refresh_stays_near_a_row_whose_days_changed(tmp_path: Path, game: Path) -> None:
    path = career_database(tmp_path)
    _write(game, 1917, _calendar(_record(date(1917, 6, 10), date(1917, 6, 14), RAIN)))
    for month in (5, 7):
        for day in range(1, 29):
            change(path, "INSERT INTO missions (id, pilotId, date, time, missionType, aircraft) "
                         "VALUES (?, ?, ?, '08:00', 'Patrol', 'Fictional Scout')",
                   f"x-{month}-{day}", OWNER, f"1917-{month:02}-{day:02}")
    _run(path, game, '''
import sqlite3
w.resize(1440, 600); app.processEvents(); table().verticalScrollBar().setValue(28); assert row(28)[0] == '10 to 14 Jun 1917'
db = sqlite3.connect(sys.argv[1]); db.execute("INSERT INTO missions (id, pilotId, date, time, missionType, aircraft) "
    "VALUES ('late', 'career-aster-1', '1917-06-12', '08:00', 'Patrol', 'Fictional Scout')"); db.commit()
w._redraw(speak=False); app.processEvents()
assert row(table().rowAt(0))[0] == '13 to 14 Jun 1917', row(table().rowAt(0))
''')


def test_the_log_has_only_missions_without_the_game(tmp_path: Path) -> None:
    _run(career_database(tmp_path), "", "assert table().model().rowCount() == 3")


def test_the_report_shows_the_other_flight_below_the_own_one(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    _run(path, "", "w._open_report(MissionId('m-1')); assert 'Also flying from your squadron' not in said()")
    _both_flights(path)
    _run(path, "", '''
w._open_report(MissionId('m-1')); shown = said()
start = shown.index('Flew with you')
assert shown[start:start + 9] == ['Flew with you', 'B Flight', 'Fictional Cedar', 'Fictional Scout',
    'Also flying from your squadron', 'A Flight, on the same mission', 'Fictional Alder', 'Two Seater',
    'Not recorded'], shown
for width in (680, 1440):
    w.resize(width, 900); said(); said(); assert w.scroll_area.horizontalScrollBar().maximum() == 0, width
''')
