"""The service record in the window: the way in, what it shows, a refresh and the way back."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from career_database_support import OWNER, career_database, change

pytest.importorskip("PySide6")
ROOT = Path(__file__).resolve().parents[1]

_CODE = """
import sqlite3, sys
from concurrent.futures import Future
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from woff.career_queries import CareerQueries
from woff.p0_desktop.claims import ClaimsBookPage
from woff.p0_desktop.service_record import ServiceRecordPage
from woff.p0_desktop.window import P0Window, _StoryWork
from woff_desktop import DatabasePresentation
from woff_query import connect_db
app = QApplication([])
w = P0Window(live=DatabasePresentation(CareerQueries(lambda: connect_db(sys.argv[1]))))
w.show()
def said():
    app.processEvents(); app.processEvents()
    return [l.text() for l in w.page.findChildren(QLabel) if l.isVisibleTo(w)]
def buttons(): return {b.text(): b for b in w.page.findChildren(QPushButton) if b.isVisibleTo(w)}
def page(): return w.page.findChild(ServiceRecordPage)
OPEN = 'Open the service record'

w.navigate('DOS-01'); buttons()[OPEN].click(); shown = said()
assert {'Service Record', '1 Mar 1917', 'Squadrons', '60 RFC', '11 RFC', '2 Apr 1917 to today', '1 Mar 1917 to 2 Apr 1917',
        'Enlisted as 2nd Lieutenant', 'Savy, Flanders', 'Joined 60 RFC', 'Nieuport 17', 'Fictional Cross',
        'Decoration'} <= set(shown), shown
assert shown.index('60 RFC') < shown.index('11 RFC')
assert 'Pilot Dossier' not in shown and w.nav_buttons['DOS-01'].isChecked()
assert w.scroll_area.verticalScrollBar().value() == 0

for width in (680, 1000, 1440):
    w.resize(width, 900); said()
    assert w.scroll_area.horizontalScrollBar().maximum() == 0, width

# A refresh keeps the page, also through a failure of the database.
db = sqlite3.connect(sys.argv[1])
db.execute("UPDATE service_records SET aircraft = '', event = 'New Personal Aircraft Allocated: Fictional Two' "
           "WHERE date = '1917-04-02' AND position = 2"); db.commit()
assert w.refresh(); assert 'Fictional Two' in said() and page() is not None
connect = w._live._queries._connect
def fail(): raise sqlite3.OperationalError('locked')
w._live._queries._connect = fail; w.refresh(); assert page() is None
w._live._queries._connect = connect; w.refresh(); assert page() is not None

buttons()['Back to the dossier'].click(); shown = said()
assert 'Pilot Dossier' in shown and page() is None and buttons()[OPEN].hasFocus()
for width in (640, 1440):
    w.resize(width, 900); said()
    assert w.scroll_area.horizontalScrollBar().maximum() == 0, width
    ways = [buttons()[name].mapTo(w.page, QPoint()) for name in (OPEN, 'Open the claims book')]
    assert (ways[0].x() == ways[1].x()) == (width == 640) and (ways[0].y() == ways[1].y()) == (width == 1440), ways

# The answer to "Begin the story" does not close a book that was opened meanwhile.
for name, book in ((OPEN, ServiceRecordPage), ('Open the claims book', ClaimsBookPage)):
    buttons()[name].click(); answer = Future(); answer.set_result(True)
    w._work[w.active_career_id] = _StoryWork(True, answer)
    w._read_answers(); said()
    assert w.page.findChild(book) is not None and w._work[w.active_career_id].worked
    buttons()['Back to the dossier'].click(); said()
w._work.clear()

buttons()[OPEN].click(); w.career.setCurrentIndex(1)
assert page() is None  # Another career begins at its dossier.
buttons()[OPEN].click(); assert 'No postings recorded.' in said()
w._live.service_record = lambda career: None
buttons()['Back to the dossier'].click(); buttons()[OPEN].click()
assert 'Could not be read. Your records were not changed.' in said()
w.close(); db.close()
"""


def test_service_record_opens_shows_each_squadron_and_returns(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    for date, squadron, name, base, event, position in (
            ("1917-03-01", "RFC-11", "11 RFC", "Savy", "Enlisted, based at Savy, rank: 2nd Lieutenant.", 0),
            ("1917-04-02", "RFC-60", "60 RFC", "Filescamp", "New Personal Aircraft Allocated: Nieuport 17", 1),
            ("1917-04-02", "RFC-60", "60 RFC", "Filescamp", "New Personal Aircraft Allocated: Nieuport 17", 2)):
        change(path, """INSERT INTO service_records (pilotId, date, time, region, aerodrome, squadron, squadronName,
                        aircraft, event, position) VALUES (?, ?, '05:00', 'Flanders', ?, ?, ?, 'X', ?, ?)""",
               OWNER, date, base, squadron, name, event, position)
    result = subprocess.run(
        [sys.executable, "-c", _CODE, str(path)], cwd=ROOT, capture_output=True, text=True, timeout=60,
        env={"QT_QPA_PLATFORM": "offscreen", **os.environ, "PYTHONPATH": str(ROOT)})
    assert result.returncode == 0, result.stderr
