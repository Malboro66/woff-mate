"""The redesigned screens of a stored career: frame, Operations, Missions and Squadron."""
from __future__ import annotations

import os
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from career_database_support import OWNER, career_database, change  # noqa: E402

from woff.ui_contracts import (  # noqa: E402
    FieldValue,
    MissionId,
    MissionSummary,
    PilotId,
    UnavailableReason,
)

pytest.importorskip("PySide6.QtWidgets")


def _flight(name: str, day: int, claims: int | None = 0, confirmed: int | None = 0) -> MissionSummary:
    def count(value: int | None) -> FieldValue[int]:
        return FieldValue.unavailable(UnavailableReason.UNKNOWN) if value is None else FieldValue.known(value)
    return MissionSummary(MissionId(name), PilotId("p"), FieldValue.known(datetime(1917, 4, day, 6, tzinfo=timezone.utc)),
                          FieldValue.known("Patrol"), FieldValue.known("Completed"), count(claims), count(confirmed))


def test_claims_never_guess_an_answer() -> None:
    from woff.p0_desktop.claims import claim_words
    rejected = (("Claim rejected", "rejected"),)
    assert claim_words(_flight("a", 1), {}) == "None"
    assert claim_words(_flight("a", 1, 2, 0), {}) == "2 claims"  # Nobody knows whether they were answered.
    assert claim_words(_flight("a", 1, 2, 1), {}) == "1 confirmed, 1 claim"
    assert claim_words(_flight("a", 1, 2, 0), {MissionId("a"): rejected}) == "1 rejected, 1 waiting"
    assert claim_words(_flight("a", 1, None, None), {}) == "Unknown"


def test_a_month_states_its_time_only_when_every_flight_does() -> None:
    from woff.career_views import DaysWithoutFlying
    from woff.p0_desktop.missions import _months
    from woff.p0_desktop.operations import Flights
    rows = (_flight("a", 9), DaysWithoutFlying(date(1917, 4, 5), date(1917, 4, 6), "Rain"), _flight("b", 2),
            DaysWithoutFlying(date(1917, 3, 30), date(1917, 3, 31), "Rain"))
    known = {MissionId("a"): FieldValue.known(70), MissionId("b"): FieldValue.known(60)}
    assert _months(rows, Flights(known)) == {0: ("April 1917", "2 flights, 2 h 10 min"), 3: ("March 1917", "No flights")}
    known[MissionId("b")] = FieldValue.unavailable(UnavailableReason.UNKNOWN)
    assert _months(rows, Flights(known))[0].flown == "2 flights"


def test_the_screens_of_a_stored_career_fit_every_window(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    for number in range(8):
        change(path, "INSERT INTO missions (id, pilotId, date, time, missionType, aircraft, duration, result) "
                     "VALUES (?, ?, ?, '08:00', 'Reconnaissance of the Enemy Front Lines', 'Fictional Scout', '70', "
                     "'Force-Landed (Friendly Lines)')", f"x-{number}", OWNER, f"1917-04-{10 + number}")
    code = '''
import sys
from datetime import date
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from woff.career_views import CampaignPlace
from woff.p0_desktop.missions import MissionPanel, MissionTable
from woff.p0_desktop.operations import LastFlights, LatestFlight
from woff.p0_desktop.window import CampaignFeed, P0Window
from woff_desktop import database_presentation
app = QApplication([]); live = database_presentation(sys.argv[1], None)
w = P0Window(live=live); w.show()
w.career.setCurrentIndex([w.career.itemData(i) for i in range(w.career.count())].index('career-aster-1'))
def settle():
    for _ in range(4): app.processEvents()
def said(part): settle(); return [l.text() for l in part.findChildren(QLabel) if l.isVisibleTo(w) and l.text()]
for width in (680, 900, 1000, 1100, 1240, 1280, 1366, 1440, 1920):
    w.resize(width, 900)
    for screen in ('OPR-01', 'MIS-01', 'SQD-01', 'JRN-01'):
        w.navigate(screen); settle()
        assert w.page.minimumSizeHint().width() <= w.scroll_area.viewport().width(), (width, screen)
        for label in w.page.findChildren(QLabel):
            if label.isVisible() and label.text() and label.wordWrap():
                assert label.height() >= label.heightForWidth(label.width()), (width, screen, label.text())
# The plate: a base and a day, only the day, or nothing.
w.resize(1440, 900); w.navigate('OPR-01')
assert w.plate.isVisible() and w.plate.accessibleName().endswith('17 April 1917'), w.plate.accessibleName()
for place, name in ((CampaignPlace('Cedar Field', date(1917, 5, 1)), 'Cedar Field, 1 May 1917'),
                    (CampaignPlace('', date(1917, 5, 1)), '1 May 1917'), (None, None)):
    live.campaign_place = lambda career, place=place: place
    w.navigate('OPR-01'); settle(); assert w.plate.isVisible() == (place is not None)
    assert name is None or w.plate.accessibleName() == name
w.show_feed(CampaignFeed.READING); assert w._data_class.isVisible()
w.show_feed(CampaignFeed.WATCHING); assert not w._data_class.isVisible()
# Operations: what the newest flight was, and the five newest; a name opens its report.
latest = said(w.page.findChild(LatestFlight))
assert {'17 April 1917, 08:00. Force-Landed (Friendly Lines).', '1 h 10 min', 'None'} <= set(latest), latest
assert 'Flew with you' not in latest  # No file named anybody, which is not the same as nobody.
board = w.page.findChild(LastFlights); assert said(board).count('08:00') == 5
bad = [l for l in board.findChildren(QLabel) if l.property('bad') == 'true']; assert len(bad) == 5
next(b for b in board.findChildren(QPushButton) if '14 Apr' in b.accessibleName()).click(); settle()
assert w.destination == 'MIS-01' and app.focusWidget().accessibleName().endswith('14 Apr 1917 at 08:00')
# Missions: durations beside the table only while the table has no room for them.
w.navigate('MIS-01'); settle(); table = w.page.findChild(MissionTable); model = table.model()
assert [model.index(0, c).data() for c in (0, 4, 5)] == ['17 Apr 1917', '1 h 10 min', 'None']
assert 'In the air' not in said(w.page.findChild(MissionPanel))
w.resize(680, 900); assert 'In the air' in said(w.page.findChild(MissionPanel))
w.close()
'''
    done = subprocess.run([sys.executable, "-c", code, str(path)], cwd=ROOT, capture_output=True, text=True,
                          timeout=90, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    assert done.returncode == 0, done.stderr


def test_what_the_review_of_the_screens_found(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    for number in range(52):
        day = f"{1915 + (number // 2) // 12}-{(number // 2) % 12 + 1:02}-{10 + number % 2}"
        change(path, "INSERT INTO diary_entries VALUES (?, ?, NULL, ?, 'A quiet day.')",
               f"q-{number}", OWNER, day)
    code = '''
import sys
from datetime import date
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from woff.career_views import CampaignPlace
from woff.p0_desktop.campaign_map import MapPicture
from woff.p0_desktop.diary import DiaryPage
from woff.p0_desktop.formatting import RosterRow
from woff.p0_desktop.squadron import ManCard
from woff.p0_desktop.window import CampaignFeed, P0Window
from woff_desktop import database_presentation
app = QApplication([]); live = database_presentation(sys.argv[1], None)
w = P0Window(live=live); w.resize(1440, 900); w.show()
w.career.setCurrentIndex([w.career.itemData(i) for i in range(w.career.count())].index('career-aster-1'))
def settle():
    for _ in range(6): app.processEvents()
view, bar = w.scroll_area.viewport(), w.scroll_area.verticalScrollBar()
def months(): settle(); return [b for b in w.page.findChildren(QPushButton) if b.objectName() == 'month']
def seen(part):
    """Inside the window and inside the list that holds it."""
    listed = w.page.findChild(DiaryPage)._index.viewport()
    return all(box.rect().contains(part.mapTo(box, QPoint(0, 0))) and
               box.rect().contains(part.mapTo(box, part.rect().bottomRight())) for box in (listed, view))
# More months than the window holds: the one being read is always in sight, on every page of the diary.
w.navigate('JRN-01'); assert len(months()) > 20
for value in (0, 1500, 3000, bar.maximum()):
    bar.setValue(value); [here] = [b for b in months() if b.property('here') == 'true']; assert seen(here), value
last = months()[-1].text(); months()[-1].click(); settle()
[here] = [b for b in months() if b.property('here') == 'true']; assert here.text() == last and seen(here), (here.text(), last, seen(here), bar.value(), bar.maximum())
# Every month near the end is marked when it is picked, though the page cannot bring it to the top.
for back in (2, 3, 4):
    name = months()[-back].text(); months()[-back].click(); settle()
    [here] = [b for b in months() if b.property('here') == 'true']; assert here.text() == name and seen(here), name
# The keyboard enters the list in a month that is in sight, and the page stays where it is.
for value in (0, bar.maximum()):
    for month in (0, len(months()) // 2, -1):
        w.heading.setFocus(); bar.setValue(value); settle(); button = months()[month]
        button.setFocus(Qt.FocusReason.TabFocusReason); w.scroll_area.ensureWidgetVisible(button, 0, 0); settle()
        assert seen(button) and bar.value() == value, (value, month, bar.value())
# A new entry changes how many a month has, not which control has the focus.
here.setFocus(); kept = w._control(here); here.setAccessibleName('Go to it, 99 entries'); assert w._control(here) == kept
# The plate is whole or leaves the base out; the career keeps its room, also while the campaign is read.
for feed in (CampaignFeed.READING, CampaignFeed.WATCHING):
    for base in ('Bailleul', 'Sainte-Marie-Cappel', 'Bertangles North Aerodrome of the Somme'):
        live.campaign_place = lambda career, base=base: CampaignPlace(base, date(1917, 9, 15))
        w.show_feed(feed)
        for width in (1000, 1040, 1100, 1200, 1440):
            w.resize(width, 900); w.navigate('OPR-01'); settle()
            assert w.plate.width() >= w.plate.sizeHint().width(), (width, base)
            assert w.plate.accessibleName() == f'{base}, 15 September 1917'
            assert w.career.width() >= w.career.minimumWidth() and w.career.geometry().right() < w.career.parent().width()
# The whole card of a man opens it, his rank included.
opened = []
man = ManCard(RosterRow('Fictional Aster', 'Captain', '1', '', 'id', lines=('1 victory',)), lambda: opened.append(1))
man.fit(180); man.show(); settle()
for label in man.findChildren(QLabel): QTest.mouseClick(label, Qt.MouseButton.LeftButton)
assert len(opened) == 3, len(opened)
# A picture that could not be read once is read again.
w._picture = MapPicture(b''); w._render = lambda **_: None; w._open_map(); assert w._map.picture is None
w.close()
'''
    done = subprocess.run([sys.executable, "-c", code, str(path)], cwd=ROOT, capture_output=True, text=True,
                          timeout=90, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    assert done.returncode == 0, done.stderr


def test_an_unknown_count_of_claims_is_no_answer(tmp_path: Path) -> None:
    code = '''
from datetime import datetime, timezone
from PySide6.QtWidgets import QApplication
from woff.p0_desktop.missions import MissionTable, _RowPainter
from woff.p0_desktop.operations import Flights
from woff.ui_contracts import *
app = QApplication([]); painted = []
_RowPainter._paint_stamp = lambda self, painter, area, words, answer: painted.append(words) or True
missing = FieldValue.unavailable(UnavailableReason.UNKNOWN)
def flight(name, claims):
    return MissionSummary(MissionId(name), PilotId('p'), FieldValue.known(datetime(1917, 4, 9, 6, tzinfo=timezone.utc)),
                          FieldValue.known('Patrol'), FieldValue.known('Completed'), claims, missing)
answer = (('Claim confirmed', 'confirmed'),)
table = MissionTable((flight('a', missing), flight('b', FieldValue.known(1))), (),
                     Flights(stamps={MissionId('a'): answer, MissionId('b'): answer}))
table.resize(900, 400); table.show(); app.processEvents(); table.grab()
assert set(painted) == {'1 confirmed'}, painted
'''
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                          timeout=60, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    assert done.returncode == 0, done.stderr
