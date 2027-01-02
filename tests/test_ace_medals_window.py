"""The medals of a historical ace on his portrait and in his profile, over an invented squadron."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from career_database_support import career_database
from squadron_files_support import ace_record, period, picture_file, squadron_file

ROOT = Path(__file__).resolve().parents[1]


def test_the_profile_of_an_ace_shows_his_medals_with_their_days(tmp_path: Path) -> None:
    pytest.importorskip("PySide6")
    path = career_database(tmp_path)
    picture_file(tmp_path, "Medals/(Britain) Victoria Cross.bmp", 82, 137)
    squadron_file(tmp_path, "Cedar Squadron.txt", [period(
        ("01", "04", "1917"), ("05", "04", "1917"), short="Cedar Squadron", nation="Britain",
        aces=("BritishAce251", "BritishAce9"))])
    (tmp_path / "BritainAces.txt").write_text("\n".join(
        ["2", "20", *ace_record("BritishAce251", "Hawker"), *ace_record("BritishAce9", "Alder")]), encoding="cp1252")
    script = """
import sys
from pathlib import Path
from PySide6.QtWidgets import QApplication, QLabel
from woff.career_queries import CareerQueries
from woff.p0_desktop.squadron import SquadronRoster
from woff.p0_desktop.widgets import GamePicture
from woff.p0_desktop.window import P0Window
from woff.pilot_pictures import PilotPictures
from woff.squadron_history import SquadronHistory
from woff_desktop import DatabasePresentation
from woff_query import connect_db
app = QApplication([]); folder = Path(sys.argv[1]).parent
w = P0Window(live=DatabasePresentation(CareerQueries(lambda: connect_db(sys.argv[1])), SquadronHistory(folder), PilotPictures(folder)))
w.show(); w.career.setCurrentIndex(0); w.navigate('SQD-01'); app.processEvents()
def said(): app.processEvents(); return [l.text() for l in w.page.findChildren(QLabel) if l.isVisibleTo(w)]
def pictures(): return [p.accessibleName() for p in w.page.findChildren(GamePicture) if p.isVisibleTo(w) and 'Insignia' not in p.accessibleName()]
assert pictures() == ['Victoria Cross'] and 'Distinguished Service Order' in said(), (pictures(), said())
w._open_profile('BritishAce251'); shown = said()
assert pictures() == ['Victoria Cross']
assert {'Medals', 'Medals whose date is not known are not listed.', 'Distinguished Service Order, 8 May 1915', 'Victoria Cross, 24 Aug 1915'} <= set(shown), shown
w.navigate('SQD-01'); w._open_profile('BritishAce9'); assert 'Medals' not in said()
"""
    done = subprocess.run([sys.executable, "-c", script, str(path)], cwd=ROOT, capture_output=True, text=True,
                          timeout=120, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    assert done.returncode == 0, done.stdout + done.stderr
