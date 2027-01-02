"""The real history of the escadrille 112 in Squadron, over an invented career."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from career_database_support import OWNER, career_database, change
from squadron_files_support import period, picture_file, squadron_file

ROOT = Path(__file__).resolve().parents[1]
_START = """
import sys
from pathlib import Path
from PySide6.QtWidgets import QApplication, QFrame, QLabel
from woff.career_queries import CareerQueries
from woff.p0_desktop.squadron import SquadronHistory as Card
from woff.p0_desktop.widgets import GamePicture
from woff.p0_desktop.window import P0Window
from woff.squadron_history import SquadronHistory
from woff_desktop import DatabasePresentation
from woff_query import connect_db
app = QApplication([])
w = P0Window(live=DatabasePresentation(CareerQueries(lambda: connect_db(sys.argv[1])), SquadronHistory(Path(sys.argv[1]).parent)))
w.show(); w.career.setCurrentIndex(0); w.navigate('SQD-01'); app.processEvents()
def card(): return w.page.findChild(Card)
def said(): app.processEvents(); return [l.text() for l in card().findChildren(QLabel) if l.isVisibleTo(w)]
def chapters(): return [f for f in card().findChildren(QFrame) if f.objectName() == 'chapter']
def emblem(): return card().findChildren(GamePicture)[0]
"""


def _run(tmp_path: Path, squadron: str, script: str) -> None:
    pytest.importorskip("PySide6")
    path = career_database(tmp_path)
    change(path, "UPDATE pilots SET squadron = ? WHERE id = ?", squadron, OWNER)
    change(path, "UPDATE missions SET squadron = ? WHERE pilotId = ?", squadron, OWNER)
    picture_file(tmp_path, f"Squadrons/{squadron}.bmp", 60, 80)
    squadron_file(tmp_path, f"{squadron}.txt", [period(("01", "04", "1917"), ("05", "04", "1917"), short=squadron)])
    done = subprocess.run([sys.executable, "-c", _START + script, str(path)], cwd=ROOT, capture_output=True,
                          text=True, timeout=120, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    assert done.returncode == 0, done.stdout + done.stderr


def test_the_escadrille_112_tells_its_real_war_up_to_the_day(tmp_path: Path) -> None:
    _run(tmp_path, "Esc N 112", """
closed = said()
assert 'In your campaign: Cedar Field, Test Sector. Aircraft: Scout A, Scout B.' in closed, closed
assert not any('real war' in line or 'Source' in line or 'Emblem' in line for line in closed), closed
assert emblem().pixmap().width() > emblem().pixmap().height()  # The project's drawing, not the game's picture.
card().read.click(); shown = said()
assert 'In the real war, up to 3 Apr 1917' in shown and any('Albin Denis' in line for line in shown), shown
assert {'V 29', 'VB 112', 'N 112', 'Since 11 Jun 1916', 'La Cheppe', '5 Mar 1917', 'Role: Fighter \\u00b7 Quality: Good'} <= set(shown), shown
assert not {'La Noblette', 'SPA 112', 'Cne Pierre M\\u00e9rat'} & set(shown)
assert [c.property('now') for c in chapters()] == ['false', 'false', 'true']
for width, rows in ((1440, 1), (640, 3)):
    w.resize(width, 900); [said() for _ in range(6)]  # The page settles after the scroll area.
    assert len({c.y() for c in chapters()}) == rows, width
    assert w.scroll_area.horizontalScrollBar().maximum() == 0, width
card().read.click(); assert 'N 112' not in said()
# Without the project's drawing, the game's picture stays.
import woff.p0_desktop.squadron as module
module._DRAWINGS = Path('absent'); w._render(False); app.processEvents()
assert emblem().pixmap().height() > emblem().pixmap().width()
""")


@pytest.mark.parametrize(("day", "cards"), [("1917-11-30", 3), ("1918-10-10", 4)])
def test_the_page_never_scrolls_sideways(tmp_path: Path, day: str, cards: int) -> None:
    _run(tmp_path, "Esc N 112", f"""
from dataclasses import replace
from datetime import date
later = replace(w._period, seen_on=date.fromisoformat({day!r}))
w._live.squadron_period = lambda career_id: later
card().read.click(); w._render(False); app.processEvents()
assert len(chapters()) == {cards}, said()
seen = set()
for width in range(680, 1700, 40):
    w.resize(width, 900); [app.processEvents() for _ in range(6)]
    seen.add(len({{c.y() for c in chapters()}}))
    assert w.scroll_area.horizontalScrollBar().maximum() == 0, width
assert seen == {{1, {cards}}}, seen
""")


def test_another_squadron_keeps_its_card(tmp_path: Path) -> None:
    _run(tmp_path, "Esc N 57", """
card().read.click(); shown = said()
assert 'Base: Cedar Field, Test Sector. Aircraft: Scout A, Scout B.' in shown, shown
assert not any('real war' in line or 'Source' in line for line in shown) and chapters() == []
assert emblem().pixmap().height() > emblem().pixmap().width()
""")
