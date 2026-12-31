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
    assert claim_words(_flight("a", 1, 2, 0), {MissionId("a"): rejected}) == "1 rejected, 1 without an answer"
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
