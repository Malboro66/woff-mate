"""The campaign map: what is stored, what the game's files add, and the page."""
from __future__ import annotations

import os
import struct
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest
from career_database_support import OWNER, career_database, change

from woff import campaign_map
from woff.campaign_map import CampaignGeography
from woff.career_queries import CareerQueries
from woff.career_views import CampaignMap, MapFlight, MapPlace
from woff.ui_contracts import FieldValue, MissionId, PilotId
from woff_query import connect_db

ROOT = Path(__file__).resolve().parents[1]
HOME, TARGET = MapPlace(50.0, 2.5), MapPlace(50.25, 3.0)


def _airfields(*records: tuple[str, str, str]) -> str:
    lines = [str(len(records)), "5"]
    for name, north, east in records:
        lines += [name, name, north, east, "EOR"]
    return "\n".join(lines) + "\n"


def _front(*points: tuple[str, str]) -> str:
    return "<FrontLine>" + "".join(
        f'<Point Lat="{north}&quot;" Lon="{east}&quot;"/>\n' for north, east in points) + "</FrontLine>"


def _bitmap(side: int) -> bytes:
    pixels = b"\x90\xb0\xa0" * side
    rows = (pixels + b"\0" * (-len(pixels) % 4)) * side
    return struct.pack("<2sIHHIIiiHHIIiiII", b"BM", 54 + len(rows), 0, 0, 54, 40, side, side, 1, 24, 0,
                       len(rows), 0, 0, 0, 0) + rows


@pytest.fixture
def game(tmp_path: Path) -> Path:
    """The folders of an installed game, with invented places; returns CampaignData."""
    root = tmp_path / "game"
    data, fronts, pictures = root / "campaigns/CampaignData", root / "missions/frontlineperiod", root / "uires/map"
    for folder in (data / "Squadrons", data / "Targets", fronts, pictures):
        folder.mkdir(parents=True)
    (data / "Targets/EntenteAirfieldsFlanders.txt").write_text(_airfields(
        ("Fictional Field", "N50*0'0.0000", "E2*30'0"), ("Twice", "N50*0'0", "E2*0'0")), encoding="cp1252")
    (data / "Targets/CentralPowersAirfieldsMarne.txt").write_text(_airfields(
        ("Twice", "N49*0'0", "E4*0'0")), encoding="cp1252")
    for name, north in (("1916+6Months", "50"), ("1917", "51"), ("1917+3Months", "52")):
        (fronts / f"FrontlinesP4_{name}.txt").write_text(
            _front((f"N{north}*0'0.0", "E03*0'0.0"), ("N48*0'0.0", "E05*0'0.0")), encoding="cp1252")
    (fronts / "readme.txt").write_text("not a front line")
    (pictures / "Map_Background.bmp").write_bytes(_bitmap(512))
    return data


def _flight(on: date, *, field: str = "Fictional Field", sector: str = "Flanders",
            route: tuple[MapPlace, ...] = ()) -> MapFlight:
    return MapFlight(MissionId("m"), on, FieldValue.known("Fictional Bridge"), TARGET, FieldValue.known(40),
                     field, sector, route)


def _completed(game: Path, flight: MapFlight) -> MapFlight:
    [done] = CampaignGeography(game).complete(CampaignMap((flight,), 1)).flights
    return done


@pytest.mark.parametrize(("on", "since"), [
    (date(1916, 6, 30), None), (date(1916, 7, 1), date(1916, 7, 1)), (date(1916, 12, 31), date(1916, 7, 1)),
    (date(1917, 1, 1), date(1917, 1, 1)), (date(1918, 5, 1), date(1917, 4, 1))])
def test_the_front_is_the_one_of_the_day(game: Path, on: date, since: date | None) -> None:
    front = _completed(game, _flight(on)).front
    assert (front.since if front is not None else None) == since


def test_a_damaged_front_line_is_not_replaced_by_an_older_one(game: Path) -> None:
    path = game.parent.parent / "missions/frontlineperiod/FrontlinesP4_1917.txt"
    path.write_text(_front(("N51*0'0.0", "E03*0'0.0"), ("somewhere", "E05*0'0.0")))
    assert _completed(game, _flight(date(1917, 2, 1))).front is None


@pytest.mark.parametrize(("field", "sector", "place"), [
    ("fictional field", "Flanders", HOME), ("Unknown", "Flanders", None), ("", "", None),
    ("Twice", "Marne", MapPlace(49.0, 4.0)), ("Twice", "Flanders", MapPlace(50.0, 2.0)), ("Twice", "", None)])
def test_an_airfield_is_found_by_name_and_region(game: Path, field: str, sector: str, place: MapPlace | None) -> None:
    assert _completed(game, _flight(date(1917, 2, 1), field=field, sector=sector)).airfield == place


def test_a_damaged_list_of_airfields_hides_only_its_own_and_is_asked_again(game: Path) -> None:
    path = game / "Targets/EntenteAirfieldsFlanders.txt"
    good = path.read_text()
    path.write_text(good.replace("EOR", "???"))
    geography = CampaignGeography(game)
    career = CampaignMap((_flight(date(1917, 2, 1)), _flight(date(1917, 2, 1), field="Twice", sector="Marne")), 2)
    assert [flight.airfield for flight in geography.complete(career).flights] == [None, MapPlace(49.0, 4.0)]
    path.write_text(good)
    assert geography.complete(career).flights[0].airfield == HOME


@pytest.mark.parametrize("damage", ["cut", "unlike", "missing"])
def test_an_airfield_of_the_same_name_in_another_region_never_takes_its_place(game: Path, damage: str) -> None:
    path = game / "Targets/EntenteAirfieldsFlanders.txt"
    text = path.read_text()
    path.write_text(text[:-12] if damage == "cut" else text.replace("EOR", "???"))
    if damage == "missing":
        path.unlink()
    assert _completed(game, _flight(date(1917, 2, 1), field="Twice", sector="Flanders")).airfield is None


@pytest.mark.parametrize("points", [
    _front(("N51*0'0.0", "E03*0'0.0"), ("N50*0'0.0", "E03*0'0.0"), ("N49*0'0.0", "E03*0'0.0"))[:-20],
    _front(("N51*0'0.0", "E03*0'0.0"), ("N50*0'0.0", "E03*0'0.0")).replace("</F", "<Point Lat='x'/></F"),
    _front(("E03*0'0.0", "N51*0'0.0"), ("E03*0'0.0", "N50*0'0.0"))])
def test_a_front_line_with_a_gap_or_changed_axes_is_not_shown(game: Path, points: str) -> None:
    (game.parent.parent / "missions/frontlineperiod/FrontlinesP4_1917.txt").write_text(points)
    assert _completed(game, _flight(date(1917, 2, 1))).front is None


def test_a_route_that_comes_home_also_starts_there(game: Path) -> None:
    near, day = MapPlace(50.05, 2.55), date(1917, 2, 1)
    assert _completed(game, _flight(day, route=(near, TARGET, HOME))).route == (HOME, near, TARGET, HOME)
    for route in ((HOME, near, TARGET, HOME), (near, TARGET), ()):
        assert _completed(game, _flight(day, route=route)).route == route


def test_a_game_without_these_files_gives_only_the_stored_places(tmp_path: Path) -> None:
    geography, flight = CampaignGeography(tmp_path / "a/b"), _flight(date(1917, 2, 1))
    assert geography.complete(CampaignMap((flight,), 1)).flights == (flight,)
    assert geography.picture() is None


def test_the_picture_must_be_whole_and_not_too_large(game: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = game.parent.parent / "uires/map/Map_Background.bmp"
    whole = path.read_bytes()
    assert CampaignGeography(game).picture() == whole
    path.write_bytes(whole[:-100])
    assert CampaignGeography(game).picture() is None
    path.write_bytes(whole)
    monkeypatch.setattr(campaign_map, "_MAX_PICTURE_BYTES", 1000)
    assert CampaignGeography(game).picture() is None


def _targets(path: Path) -> None:
    """Two of the three flights have a target; the first also has a route."""
    change(path, """UPDATE missions SET targetName = 'Fictional Bridge', aerodrome = 'Fictional Field', sector = 'Flanders',
                    squadron = 'Cedar', targetLatitude = 'N50*15''0.0', targetLongitude = 'E3*0''0.0'
                    WHERE id IN ('m-1', 'm-2')""")
    for position, (north, east) in enumerate(((50.05, 2.55), (50.25, 3.0), (None, None), (50.0, 2.5))):
        change(path, "INSERT INTO mission_route_points VALUES ('1917-04-01', '06:30', 'Fictional Scout', 'Cedar', "
                     "?, 'Turn', 900, NULL, ?, ?)", position, north, east)
    change(path, "INSERT INTO mission_plans VALUES ('1917-04-01', '06:30', 'Fictional Scout', 'Cedar', '', '')")


def test_only_flights_with_a_recorded_target_are_on_the_map(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    queries = CareerQueries(lambda: connect_db(str(path)))
    assert queries.campaign_map(PilotId(OWNER)) == CampaignMap((), 3)
    _targets(path)
    career = queries.campaign_map(PilotId(OWNER))
    assert career is not None and career.missions == 3
    first, second = career.flights
    assert (first.mission_id.value, first.place, first.on) == ("m-1", TARGET, date(1917, 4, 1))
    assert first.route == (MapPlace(50.05, 2.55), TARGET, HOME) and second.route == ()


def test_a_database_not_migrated_yet_has_no_places(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    for column in ("targetLatitude", "targetLongitude"):
        change(path, f"ALTER TABLE missions DROP COLUMN {column}")
    change(path, "DROP TABLE mission_route_points")
    assert CareerQueries(lambda: connect_db(str(path))).campaign_map(PilotId(OWNER)) == CampaignMap((), 3)


_PAGE = '''
import sys
from pathlib import Path
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from woff.p0_desktop.campaign_map import CampaignMapPage, position
from woff.p0_desktop.mission_report import MissionReportPage
from woff.p0_desktop.window import P0Window
from woff_desktop import database_presentation
app = QApplication([])
w = P0Window(live=database_presentation(sys.argv[1], Path(sys.argv[2]) if sys.argv[2] else None))
w.resize(1440, 1000); w.show()
w.career.setCurrentIndex([w.career.itemData(i) for i in range(w.career.count())].index('career-aster-1'))
w.navigate('MIS-01'); app.processEvents()
def press(caption):
    next(b for b in w.page.findChildren(QPushButton) if b.text() == caption).click(); app.processEvents()
def page(): return w.page.findChild(CampaignMapPage)
def said(): return [l.text() for l in w.page.findChildren(QLabel) if l.isVisibleTo(w)]
'''


def _run(path: Path, game: Path | str, script: str) -> None:
    done = subprocess.run([sys.executable, "-c", _PAGE + script, str(path), str(game)], cwd=ROOT, text=True,
                          capture_output=True, timeout=90, env={"QT_QPA_PLATFORM": "offscreen", **os.environ})
    assert done.returncode == 0, done.stderr


def test_the_page_opens_from_the_log_and_returns(tmp_path: Path, game: Path) -> None:
    pytest.importorskip("PySide6")
    path = career_database(tmp_path)
    _targets(path)
    _run(path, game, '''
assert w._mission_id.value == 'm-3'
press('See your flights on the map')
assert w.heading.text() == 'Campaign Map' and page().list.count() == 2
assert page().list.currentRow() == 1 and w._mission_id.value == 'm-3'  # Not on the map: nothing is selected for it.
shown = said()
assert {'Your airfield', 'Target', 'Front line, from April 1917', 'Target: Fictional Bridge',
        '2 of 3 missions are shown. The other has no recorded target position.'} <= set(shown), shown
assert 'Planned route' not in shown and page()._picture
page().choose(0); app.processEvents()
assert 'Planned route' in said() and w._mission_id.value == 'm-1'
canvas = page().canvas
at = canvas.on_screen(position(page().flights[0].place)).toPoint()
QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=at)
assert page().list.currentRow() == 1  # Both flights had this target, so the click takes the other one.
QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=at)
assert page().list.currentRow() == 0
before = canvas.view
canvas.zoom(1, QPointF(at)); assert canvas.view.scale > before.scale
assert (canvas.on_screen(position(page().flights[0].place)) - QPointF(at)).manhattanLength() < 2
QTest.keyClick(canvas, Qt.Key.Key_Left); assert canvas.view.x < before.x + 100
moved, picture = canvas.view, page()._picture
w._redraw(speak=False); app.processEvents()
assert page().canvas is not canvas and page().canvas.view == moved and page()._picture is picture
assert page().list.currentRow() == 0
for _ in range(40): page().canvas.zoom(-1)
view = page().canvas.view
assert view.x - page().canvas.width() / view.scale / 2 >= -0.01  # Never beyond the edge of the map.
press('Show all'); assert page().canvas.view != view
press('Open mission report')
assert w.page.findChild(MissionReportPage).mission_id.value == 'm-1'
w.navigate('MIS-01'); press('See your flights on the map')
assert page().list.currentRow() == 0
press('Back to missions')
assert page() is None and w.focusWidget().text() == 'See your flights on the map'
for width in (680, 1000):
    w.resize(width, 700); w._open_map(); app.processEvents()
    assert w.page.minimumSizeHint().width() <= w.scroll_area.viewport().width(), width
''')


def test_a_refresh_moves_neither_the_map_nor_the_list(tmp_path: Path, game: Path) -> None:
    pytest.importorskip("PySide6")
    path = career_database(tmp_path)
    _targets(path)
    for number in range(40):
        change(path, "INSERT INTO missions (id, pilotId, date, time, missionType, aircraft, targetLatitude, "
                     "targetLongitude) SELECT ?, pilotId, date, ?, missionType, aircraft, targetLatitude, "
                     "targetLongitude FROM missions WHERE id = 'm-1'", f"more-{number}", f"08:{number:02}")
    _run(path, game, '''
press('See your flights on the map'); page().choose(0); app.processEvents()
def again():
    view, row = page().canvas.view, page().list.verticalScrollBar().value()
    w._redraw(speak=False); app.processEvents()
    assert page().canvas.view == view, (view, page().canvas.view)
    assert page().list.verticalScrollBar().value() == row
page().list.verticalScrollBar().setValue(900); assert page().list.verticalScrollBar().value() == 900
again()
at, view = position(page().flights[0].place), page().canvas.view
for away in (page().canvas.width() / 2 - 60, 3000):  # Near the edge, and out of sight.
    page().canvas._show(view._replace(x=at.x() - away / view.scale, y=at.y())); again()
''')


def test_the_map_works_without_the_game_and_without_targets(tmp_path: Path) -> None:
    pytest.importorskip("PySide6")
    path = career_database(tmp_path)
    _run(path, "", '''
press('See your flights on the map')
assert page().canvas is None and any('has a recorded target position yet' in line for line in said()), said()
w._redraw(speak=False); assert page() is not None
press('Back to missions'); assert page() is None
''')
    _targets(path)
    _run(path, "", '''
press('See your flights on the map')
assert page().canvas is not None and any('shown without it' in line for line in said()), said()
assert not {'Your airfield', 'Front line'} & set(said())
''')
