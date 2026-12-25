"""The claims book in the window: its two ways in, the chosen claim and the ways back."""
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
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from woff.career_queries import CareerQueries
from woff.p0_desktop.claims import ClaimsBookPage
from woff.p0_desktop.window import P0Window
from woff.ui_contracts import MissionId
from woff_desktop import DatabasePresentation
from woff_query import connect_db
app = QApplication([])
w = P0Window(live=DatabasePresentation(CareerQueries(lambda: connect_db(sys.argv[1]))))
w.show()
def said():
    app.processEvents(); app.processEvents()
    return [l.text() for l in w.page.findChildren(QLabel) if l.isVisibleTo(w)]
def buttons(): return {b.text(): b for b in w.page.findChildren(QPushButton) if b.isVisibleTo(w)}
def book(): return w.page.findChild(ClaimsBookPage)

w.navigate('DOS-01'); buttons()['Open the claims book'].click(); shown = said()
assert {'Claims Book', '4', 'No answer yet', 'Claimed on 3 Apr 1917 at 05:10', 'Headquarters has not answered.',
        'Aircraft not recorded', 'No account recorded.'} <= set(shown), shown
assert 'Pilot Dossier' not in shown and w.nav_buttons['DOS-01'].isChecked()
assert w.scroll_area.verticalScrollBar().value() == 0
buttons()['Fictional Roland'].click(); shown = said()
assert {'Claimed on 1 Apr 1917 at 06:30', 'On 3 Apr 1917, 2 days after the claim.', 'Lt. Sample', 'Fictional Scout',
        'Jasta 0', 'It fell beside the road.'} <= set(shown), shown
assert buttons()['Fictional Roland'].isChecked() and 'Headquarters has not answered.' not in shown
buttons()['Fictional Balloon'].click(); shown = said()
assert {'Rejected', 'Claimed on 30 Mar 1917', 'The date was not recorded.', 'Not recorded'} <= set(shown), shown
assert 'Open mission report' not in buttons()  # This claim has no recorded mission.

for width in (680, 1000, 1440):
    w.resize(width, 900); said()
    assert w.scroll_area.horizontalScrollBar().maximum() == 0, width
    assert ('Answered on' in said()) == (width == 1440), width

# A refresh keeps the claim that the reader is on, also through a failure of the database.
buttons()['Fictional Roland'].click(); assert w.refresh()
db = sqlite3.connect(sys.argv[1])
db.execute("UPDATE claim_confirmations SET date = '1917-04-02'"); db.commit()
w.refresh(); assert 'On 2 Apr 1917, the day after the claim.' in said()
connect = w._live._queries._connect
def fail(): raise sqlite3.OperationalError('locked')
w._live._queries._connect = fail; w.refresh(); assert book() is None
w._live._queries._connect = connect; w.refresh()
assert book() is not None and 'It fell beside the road.' in said()

# The chosen claim also outlasts a failure of the book alone, but not a change of career.
read, w._live.claims_book = w._live.claims_book, lambda career: None
w._redraw(speak=False); w._redraw(speak=False); assert 'It fell beside the road.' not in said()
w._live.claims_book = read; w._redraw(speak=False); assert 'It fell beside the road.' in said()
w._live._queries._connect = fail; w.refresh(); w._live._queries._connect = connect
w.career.setCurrentIndex(1); said(); assert book() is None
w.career.setCurrentIndex(0); said(); buttons()['Open the claims book'].click(); buttons()['Fictional Roland'].click(); said()

buttons()['Open mission report'].click(); shown = said()
assert w.destination == 'MIS-01' and 'Dawn Patrol' in shown and 'Claims from this mission' in shown
buttons()['Open the claims book'].click(); shown = said()
assert w.destination == 'DOS-01' and 'It fell beside the road.' in shown
buttons()['Back to the dossier'].click(); shown = said()
assert 'Pilot Dossier' in shown and book() is None and buttons()['Open the claims book'].hasFocus()

buttons()['Open the claims book'].click(); w.career.setCurrentIndex(1)
assert book() is None  # Another career begins at its dossier.
buttons()['Open the claims book'].click(); assert 'No claims recorded.' in said()
w.career.setCurrentIndex(0)
db.execute("UPDATE pilots SET killsCount = 9"); db.commit()
buttons()['Open the claims book'].click()
assert 'Some claims of this pilot are not in the record.' in said()
w._live.claims_book = lambda career: None
buttons()['Back to the dossier'].click(); buttons()['Open the claims book'].click()
assert 'Could not be read. Your records were not changed.' in said()
w.close(); db.close()
"""


def _claims(path: Path) -> None:
    change(path, """UPDATE victories SET time = '06:30', aircraft = 'Fictional Scout', enemyType = 'Fictional Roland',
                    witnesses = 'Lt. Sample', enemyUnit = 'Jasta 0', account = 'It fell beside the road.',
                    sector = 'Flanders' WHERE id = 'v-1'""")
    change(path, "UPDATE victories SET time = '05:10' WHERE id = 'v-2'")
    change(path, """INSERT INTO claim_confirmations VALUES (?, '1917-04-01', '06:30', 'Fictional Scout',
                    'Fictional Roland', 'It fell beside the road.', 0, '1917-04-03', '05:40')""", OWNER)
    change(path, """INSERT INTO victories (id, pilotId, date, enemyType, confirmed)
                    VALUES ('v-0', ?, '1917-03-30', 'Fictional Balloon', 0),
                           ('v-9', ?, '1917-03-29', 'Fictional Albatros', 1)""", OWNER, OWNER)


def test_claims_book_opens_shows_each_claim_and_returns(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    _claims(path)
    result = subprocess.run(
        [sys.executable, "-c", _CODE, str(path)], cwd=ROOT, capture_output=True, text=True, timeout=60,
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": str(ROOT)})
    assert result.returncode == 0, result.stderr
