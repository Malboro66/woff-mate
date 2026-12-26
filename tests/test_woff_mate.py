"""The single program: background import, automatic refresh and the double-click file."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.career_database_support import OWNER, career_database, change
from woff.campaign_import import CampaignImport, StoredChanges
from woff.career_views import CampaignFeed
from woff.config import InvalidConfigurationError, WatchdogConfig
from woff.tests.test_handler_integration import _encoded_dossier
from woff_query import connect_db

ROOT = Path(__file__).resolve().parents[1]
needs_qt = pytest.mark.skipif(importlib.util.find_spec("PySide6") is None, reason="Optional toolkit unavailable")


def _until(done: Callable[[], bool], seconds: float = 20.0) -> bool:
    deadline = time.monotonic() + seconds
    while not done():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.005)
    return True


def _config(folder: Path) -> WatchdogConfig:
    (folder / "Pilots").mkdir(exist_ok=True)
    return WatchdogConfig(watch_paths=[str(folder / "Pilots")], export_path=str(folder / "out" / "woff.db"),
                          discovery_log_path=str(folder / "out" / "discovery.log"))


class FakeWatchdog:
    """Starts as told, then runs until somebody asks it to stop."""

    def __init__(self, outcome: bool | Exception) -> None:
        self.outcome = outcome
        self.asked = threading.Event()
        self.ended = False
        self.reconciliation_complete = True

    def start(self) -> bool:
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome

    def request_stop(self) -> None:
        self.asked.set()

    def run_forever(self, keep_going: Callable[[], bool]) -> None:
        while not self.asked.wait(0.005) and keep_going():
            pass
        self.ended = True


def test_import_tries_again_and_backs_the_database_up_only_once(tmp_path: Path) -> None:
    made: list[tuple[bool, FakeWatchdog]] = []
    outcomes: list[bool | Exception] = [
        InvalidConfigurationError("no answer"), RuntimeError("startup recursive inventory changed"), False, True]
    feeds: list[CampaignFeed] = []

    def build(config: WatchdogConfig) -> FakeWatchdog:
        feeds.append(importing.feed)
        outcome = outcomes[len(made)]
        made.append((config.backup_export, FakeWatchdog(outcome)))
        if isinstance(outcome, InvalidConfigurationError):
            raise outcome  # Before the database is opened, so its backup is still due.
        return made[-1][1]

    importing = CampaignImport(_config(tmp_path), build, pause=0.01)  # type: ignore[arg-type]
    importing.start()
    assert _until(lambda: importing.feed is CampaignFeed.WATCHING)
    assert feeds == [CampaignFeed.READING] + 3 * [CampaignFeed.RETRYING]
    assert [backup for backup, _ in made] == [True, True, False, False]
    assert importing.stop() and made[-1][1].ended and len(made) == 4


def test_refused_files_and_folders_that_come_or_go_are_noticed(tmp_path: Path) -> None:
    made: list[FakeWatchdog] = []

    def build(config: WatchdogConfig) -> FakeWatchdog:
        made.append(FakeWatchdog(True))
        return made[-1]

    config = _config(tmp_path)
    later = tmp_path / "Logs"
    config.watch_paths.append(str(later))
    importing = CampaignImport(config, build, pause=0.01)  # type: ignore[arg-type]
    importing.start()
    assert _until(lambda: importing.feed is CampaignFeed.WATCHING)
    made[0].reconciliation_complete = False
    assert _until(lambda: importing.feed is CampaignFeed.RETRYING)
    made[0].reconciliation_complete = True
    assert _until(lambda: importing.feed is CampaignFeed.WATCHING) and len(made) == 1
    later.mkdir()
    assert _until(lambda: len(made) == 2) and made[0].ended
    assert _until(lambda: importing.feed is CampaignFeed.WATCHING) and importing.stop()


def test_database_that_cannot_be_opened_is_not_tried_again(tmp_path: Path) -> None:
    calls = []

    def build(config: WatchdogConfig) -> FakeWatchdog:
        calls.append(config)
        raise RuntimeError("migration failed")

    importing = CampaignImport(_config(tmp_path), build, pause=0.01)  # type: ignore[arg-type]
    importing.start()
    assert importing.database_ready.wait(20) and _until(lambda: not importing._thread.is_alive())
    assert importing.feed is CampaignFeed.FAILED and len(calls) == 1 and importing.stop()


def test_stop_during_the_first_reading_ends_the_watchdog(tmp_path: Path) -> None:
    reading, release = threading.Event(), threading.Event()

    class Slow(FakeWatchdog):
        def start(self) -> bool:
            reading.set()
            return release.wait(20)

    slow = Slow(True)
    importing = CampaignImport(_config(tmp_path), lambda config: slow)  # type: ignore[arg-type,return-value]
    importing.start()
    assert reading.wait(20) and not importing.stop(timeout=0.01)
    release.set()
    assert _until(lambda: not importing._thread.is_alive()) and slow.ended


def test_real_import_reads_the_campaign_without_changing_it(tmp_path: Path) -> None:
    config = _config(tmp_path)
    source = tmp_path / "Pilots" / "Pilot1Dossier.txt"
    source.write_bytes(_encoded_dossier("Fictional", "Aster", "Captain", "Cedar Squadron"))
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    importing = CampaignImport(config)
    importing.start()
    assert _until(lambda: importing.feed is not CampaignFeed.READING, 40)
    assert importing.feed is CampaignFeed.WATCHING and importing.stop()
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before
    assert [entry.name for entry in (tmp_path / "Pilots").iterdir()] == ["Pilot1Dossier.txt"]


def test_changes_of_others_are_seen_once_and_reading_is_no_change(tmp_path: Path) -> None:
    missing = StoredChanges(lambda: connect_db(str(tmp_path / "absent.db")))
    assert not missing.seen()
    path = career_database(tmp_path)
    changes = StoredChanges(lambda: connect_db(str(path)))
    assert changes.seen() and not changes.seen()
    reader = connect_db(str(path))
    reader.execute("SELECT * FROM pilots").fetchall()
    reader.close()
    assert not changes.seen()
    change(path, "UPDATE pilots SET missions = 9 WHERE id = ?", OWNER)
    assert changes.seen() and not changes.seen()
    changes.close()


def _python(code: str, *arguments: str, cwd: Path = ROOT) -> None:
    result = subprocess.run([sys.executable, "-c", code, *arguments], cwd=cwd, capture_output=True, text=True,
                            timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr


@needs_qt
def test_open_window_shows_what_was_stored_and_keeps_the_place(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    _python('''
import sys
from pathlib import Path
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from tests.career_database_support import OWNER, change
from woff.career_views import CampaignFeed, Decoration
from woff.p0_desktop.missions import MissionTable
from woff.p0_desktop.window import P0Window
from woff.ui_contracts import FieldValue, MissionId, UnavailableReason
from woff_desktop import database_presentation
path = Path(sys.argv[1])
app = QApplication([])
source = database_presentation(str(path), None)
w = P0Window(live=source); w.show()
def said():
    app.processEvents()
    return [l.text() for l in w.findChildren(QLabel) if l.isVisibleTo(w)]
def store(number, day):
    change(path, """INSERT INTO missions (id, pilotId, date, time, missionType, aircraft, duration, result)
                    VALUES (?, ?, ?, '07:00', 'Fictional Sweep', 'Fictional Scout', '9', 'Completed')""",
           f'n-{number}', OWNER, day)
def refresh(): return source.read_careers() and w.refresh()

# A new flight arrives; the selected mission, the focus and the page stay.
w.navigate('MIS-01'); said()
table = w.page.findChild(MissionTable); table.selectRow(1); table.setFocus(); chosen = w._mission_id
store(1, '1917-04-05'); assert table.model().rowCount() == 3
assert refresh(); said(); table = w.page.findChild(MissionTable)
assert table.model().rowCount() == 4 and w._mission_id == chosen and table.selected_row() == 2 and table.hasFocus()
w.resize(800, 520); w.navigate('DOS-01'); said()
bar = w.scroll_area.verticalScrollBar(); bar.setValue(150); assert bar.value() == 150
store(2, '1917-04-06'); assert refresh(); said(); assert bar.value() == 150
w.resize(1440, 900)
def focused(): one = app.focusWidget(); return type(one).__name__, one.accessibleName() or one.text()
def button(screen, caption):
    w.navigate(screen); said()
    next(b for b in w.page.findChildren(QPushButton) if caption in b.text()).setFocus(); return focused()
for number, (screen, caption) in enumerate((('OPR-01', 'Open mission'), ('DOS-01', 'Open mission'),
                                            ('MIS-01', 'Open diary entry')), start=3):
    if screen == 'MIS-01': w._open_mission(MissionId('m-3'))
    place = button(screen, caption); store(number, f'1917-05-0{number}'); assert refresh(); said()
    assert focused() == place, (screen, place, focused())
# In a long log, the first mission shown stays at the top; at its start, new flights appear.
for number in range(10, 70): store(number, f'1917-{6 + number // 28:02}-{number % 28 + 1:02}')
assert refresh(); w.navigate('MIS-01'); said(); table = w.page.findChild(MissionTable)
table.scrollToTop(); said(); assert table.first_shown() is None
table.verticalScrollBar().setValue(30); said(); top = table.first_shown(); assert top is not None
store(80, '1917-12-01'); assert refresh(); said(); table = w.page.findChild(MissionTable)
assert table.first_shown() == top and table.verticalScrollBar().value() == 31
table.scrollToTop(); store(81, '1917-12-02'); assert refresh(); said()
assert w.page.findChild(MissionTable).verticalScrollBar().value() == 0
# Storing the same record again does not rebuild the page, except where its date is told.
page = w.heading; change(path, "UPDATE pilots SET last_updated = '2026-02-02T10:00:00' WHERE id = ?", OWNER)
assert refresh() and w.heading is page
w.navigate('SYS-01'); change(path, "UPDATE pilots SET last_updated = '2026-03-04T10:00:00' WHERE id = ?", OWNER)
assert refresh() and any('4 Mar 2026' in line for line in said()), said()
# Reports and the memorial follow what only they tell.
w.navigate('RPT-01'); change(path, "UPDATE missions SET aircraft = 'Fictional Bomber' WHERE id = 'm-1'")
assert 'Fictional Bomber' not in said() and refresh() and 'Fictional Bomber' in said(), said()
w.navigate('DOS-01'); change(path, "UPDATE pilots SET status = 'Deceased' WHERE id = ?", OWNER)
assert refresh() and 'In memoriam' in said(), said()
# A memorial that cannot be read says so, in its place, and can be asked for again.
gone = 'The memorial could not be read. Your records were not changed.'
assert gone not in said(); read = source.memorial; source.memorial = lambda career: None
w.navigate('DOS-01'); shown = said(); assert 'In memoriam' in shown and gone in shown, shown
source.memorial = read
next(b for b in w.page.findChildren(QPushButton) if b.text() == 'Try again').click()
assert 'In memoriam' in said() and gone not in said() and w.heading.hasFocus()
change(path, "UPDATE pilots SET status = 'Active' WHERE id = ?", OWNER)
assert refresh() and 'In memoriam' not in said()
source.memorial = lambda career: None; w.navigate('DOS-01'); assert gone not in said(); source.memorial = read

# A new career joins the list; the one on screen stays, and an open list is left alone.
w.career.setCurrentIndex(1); active = w.active_career_id
change(path, "INSERT INTO pilots (id, name, nation, squadron, status, missions, last_updated) "
             "VALUES ('career-new', 'Fictional Alder', 'France', 'Elm Squadron', 'Active', 0, '2026-01-03T09:30:00')")
w.career.showPopup(); app.processEvents(); assert not refresh() and w.career.count() == 2
w.career.hidePopup(); app.processEvents(); assert refresh()
names = [w.career.itemText(i) for i in range(w.career.count())]
assert w.career.count() == 3 and sum('Fictional Alder' in name for name in names) == 1, names
assert all(name and 'ynthetic' not in name for name in names)
assert w.active_career_id == active and w.career.currentData() == active.value
assert w.career.toolTip() == w.career.currentText()
w.career.setCurrentIndex(names.index(next(n for n in names if 'Fictional Alder' in n)))
assert w.active_career_id.value == 'career-new' and w.career.toolTip() == w.career.currentText()

# A medal or a historical pilot stays open; the way back shows the new record.
w.career.setCurrentIndex(names.index(next(n for n in names if 'Cedar' in n))); w.navigate('DOS-01')
w._open_card(Decoration('Fictional Cross', FieldValue.unavailable(UnavailableReason.UNKNOWN)))
assert 'Back to the dossier' in [b.text() for b in w.page.findChildren(type(w.skip))]
store(90, '1917-12-03'); assert refresh(); assert 'Decorations' not in said()
w.navigate('DOS-01'); assert 'Decorations' in said()

# An open mission report follows its record; the scroll position and the focused control stay.
w.resize(800, 520); w.navigate('MIS-01'); w._open_report(MissionId('m-1')); said()
next(b for b in w.page.findChildren(QPushButton) if b.text() == 'Later mission').setFocus(); place = focused()
bar = w.scroll_area.verticalScrollBar(); bar.setValue(60); assert bar.value() == 60
change(path, "UPDATE missions SET targetName = 'Fictional Bridge' WHERE id = 'm-1'")
assert 'Fictional Bridge' not in said() and refresh() and 'Fictional Bridge' in said()
assert focused() == place and bar.value() == 60 and w._mission_table() is None
change(path, "UPDATE diary_entries SET narrative = 'Written after the landing.' WHERE missionId = 'm-1'")
assert refresh() and 'Written after the landing.' in said()
change(path, "INSERT INTO mission_companions "
             "VALUES ('1917-04-01', '06:30', 'Fictional Bomber', '', 0, 'Fictional Cedar', NULL)")
assert refresh() and {'Flew with you', 'Fictional Cedar'} <= set(said())
change(path, "INSERT INTO mission_plans VALUES ('1917-04-01', '06:30', 'Fictional Bomber', '', 'Fictional orders.', NULL)")
assert refresh() and {'Your orders', 'Fictional orders.'} <= set(said())
away = path.rename(path.with_name('away.db')); w.show_feed(CampaignFeed.RETRYING)
assert 'Written after the landing.' not in said()
away.rename(path); w.show_feed(CampaignFeed.WATCHING)
assert 'Flew with you' in said() and w._mission_table() is None
change(path, "UPDATE missions SET pilotId = 'career-new' WHERE id = 'm-1'")
assert refresh(); shown = said()
assert any('Mission not found' in line for line in shown) and w._mission_table() is not None, shown
change(path, "UPDATE missions SET pilotId = ? WHERE id = 'm-1'", OWNER); assert refresh()

# Only a problem shows on every page; Data & System Status always tells where flights come from.
calm = 'New flights appear here by themselves. WoFF Mate only reads your campaign files and never changes them.'
trouble = 'New flights cannot be read right now. WoFF Mate tries again by itself.'
w.resize(1440, 900)
w.show_feed(CampaignFeed.READING); assert 'Reading your campaign…' in said()
w.show_feed(CampaignFeed.WATCHING); assert 'Reading your campaign…' not in said() and calm not in said()
w.show_feed(CampaignFeed.RETRYING)
for screen in w.nav_buttons:
    w.navigate(screen); assert trouble in said(), screen
w.show_feed(CampaignFeed.WATCHING); shown = said(); assert trouble not in shown and calm in shown, shown
w.show_feed(CampaignFeed.FAILED); assert 'New flights are not being read. Close WoFF Mate and open it again.' in said()
''', str(path))


@needs_qt
def test_the_report_of_the_flight_just_landed_opens_by_itself(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    _python('''
import sqlite3, sys
from pathlib import Path
from PySide6.QtWidgets import QApplication, QLabel
from tests.career_database_support import HOMONYM, OWNER, change
from woff.career_views import CampaignFeed
from woff.p0_desktop.mission_report import MissionReportPage
from woff.p0_desktop.window import P0Window
from woff_desktop import database_presentation
path = Path(sys.argv[1])
app = QApplication([])
source = database_presentation(str(path), None)
w = P0Window(live=source); w.show()
active = False; w.isActiveWindow = lambda: active
def fly(name, day, owner=OWNER, time='07:00'):
    change(path, "INSERT INTO missions (id, pilotId, date, time, missionType, aircraft, result) "
                 "VALUES (?, ?, ?, ?, 'Fictional Sweep', 'Fictional Scout', 'Completed')", name, owner, day, time)
def refresh(): assert source.read_careers() and w.refresh(); app.processEvents()
def opened():
    page = w.page.findChild(MissionReportPage); return page.mission_id.value if page is not None else None
place = lambda: (w.destination, w.active_career_id.value, opened())

# The first reading may bring one mission too: it was flown before.
w.show_feed(CampaignFeed.READING); fly('early', '1917-05-01'); refresh(); assert place() == ('OPR-01', OWNER, None)
fly('late', '1917-05-02'); w.show_feed(CampaignFeed.WATCHING); refresh(); assert place() == ('OPR-01', OWNER, None)
fly('landed', '1917-05-03'); refresh(); assert place() == ('MIS-01', OWNER, 'landed')
w.navigate('DOS-01'); refresh(); assert place() == ('DOS-01', OWNER, None)  # Only once.
fly('other', '1917-05-04', HOMONYM); refresh(); assert place() == ('MIS-01', HOMONYM, 'other')
assert w.career.currentData() == HOMONYM
w.navigate('JRN-01')
fly('two-a', '1917-05-05'); fly('two-b', '1917-05-06'); refresh(); assert place() == ('JRN-01', HOMONYM, None)
fly('older', '1917-01-01'); refresh(); assert place() == ('JRN-01', HOMONYM, None)
fly('undated', '1917-06-01', time=''); refresh(); assert place() == ('JRN-01', HOMONYM, None)
active = True; fly('reading', '1917-06-02'); refresh(); assert place() == ('JRN-01', HOMONYM, None)
active = False; refresh(); assert place() == ('JRN-01', HOMONYM, None)
fly('again', '1917-06-03'); w.career.showPopup(); app.processEvents()
assert not w.refresh(); w.career.hidePopup(); refresh(); assert place() == ('MIS-01', OWNER, 'again')
# One failed reading only delays it.
w.navigate('DOS-01'); fly('delayed', '1917-06-04'); read = source.flights
source.flights = lambda: None; assert not w.refresh(); assert place()[2] is None
source.flights = read; whole = source.snapshot
def broken(screen, career, state='ready'):
    if screen != 'MIS-01': return whole(screen, career, state)
    change(path, 'ALTER TABLE missions RENAME TO gone')
    try: return whole(screen, career, state)
    finally: change(path, 'ALTER TABLE gone RENAME TO missions')
source.snapshot = broken; assert not w.refresh(); assert place()[2] is None
source.snapshot = whole; refresh(); assert place() == ('MIS-01', OWNER, 'delayed')
# The same with a database that is out of reach, or that stops answering while the report opens.
queries = source._queries; connect = queries._connect
def lost(): raise FileNotFoundError
def locked(): raise sqlite3.OperationalError('locked')
def absent(screen, career, state='ready'):
    queries._connect = lost
    try: return whole(screen, career, state)
    finally: queries._connect = connect
w.navigate('DOS-01'); fly('absent', '1917-06-04', time='08:00')
source.snapshot = absent; assert not w.refresh(); assert place() == ('DOS-01', OWNER, None)
source.snapshot = whole; refresh(); assert place() == ('MIS-01', OWNER, 'absent')
unread = 'The report could not be read. Your records were not changed.'
def said(): return [label.text() for label in w.page.findChildren(QLabel)]
report = source.mission_report
def failing(name, good):
    # Every reading fails except the first ones, as many as asked for.
    left = [good]
    def read(*asked):
        left[0] -= 1
        queries._connect = connect if left[0] >= 0 else locked
        try: return (report if name == 'mission_report' else whole)(*asked)
        finally: queries._connect = connect
    setattr(source, name, read)
for hour, (name, good) in enumerate((('mission_report', 0), ('mission_report', 1), ('snapshot', 1), ('snapshot', 2)), 9):
    w.navigate('DOS-01'); fly(f'busy-{hour}', '1917-06-04', time=f'{hour:02}:00')
    assert source.read_careers(); source.facts = lambda career: 'the same'; w._facts = (w.active_career_id, 'the same')
    failing(name, good); assert not w.refresh(), (name, good)
    source.mission_report, source.snapshot = report, whole; del source.facts
    refresh(); assert place() == ('MIS-01', OWNER, f'busy-{hour}') and unread not in said(), (name, good)
w._flights = None; fly('unnoticed', '1917-06-05'); refresh(); fly('noticed', '1917-06-06'); refresh()
assert place() == ('MIS-01', OWNER, 'noticed')
''', str(path))


@needs_qt
def test_program_waits_for_a_pilot_then_follows_the_campaign(tmp_path: Path) -> None:
    config = tmp_path / "config.json"
    config.write_text(json.dumps(_config(tmp_path).to_dict()), encoding="utf-8")
    (tmp_path / "new.txt").write_bytes(_encoded_dossier("Fictional", "Aster", "Captain", "Cedar Squadron"))
    (tmp_path / "later.txt").write_bytes(_encoded_dossier("Fictional", "Aster", "Captain", "Birch Squadron"))
    (tmp_path / "refused.txt").write_bytes(b"not a Dossier")
    _python('''
import shutil, sys, time
from pathlib import Path
from PySide6.QtWidgets import QApplication, QLabel
import woff_mate
from woff.config import load_config
woff_mate._TICK_MS = 50
folder = Path(sys.argv[1]); app = QApplication([])
config = load_config(str(folder / 'config.json'))
importing = woff_mate.CampaignImport(config)
program = woff_mate.Program(importing, config.export_path, None, config, folder / 'config.json')
def until(done):
    end = time.monotonic() + 40
    while not done():
        assert time.monotonic() < end; app.processEvents(); time.sleep(0.01)
def shown(phrase): return any(phrase in l.text() for l in program.window.findChildren(QLabel) if l.isVisibleTo(program.window))
importing.start()
until(lambda: 'No pilot yet' in program.waiting.text()); assert program.window is None and program.waiting.isVisible()
assert str(folder / 'Pilots') in program.waiting.text() and str(folder / 'config.json') in program.waiting.text()
source = folder / 'Pilots' / 'Pilot1Dossier.txt'
shutil.copy(folder / 'refused.txt', source)
until(lambda: 'could not be read' in program.waiting.text()); assert 'watch_paths' not in program.waiting.text()
shutil.copy(folder / 'new.txt', source)
until(lambda: program.window is not None); assert program.window.isVisible() and not program.waiting.isVisible()
program.window.navigate('DOS-01'); assert shown('Cedar Squadron')
shutil.copy(folder / 'later.txt', source); until(lambda: shown('Birch Squadron'))
program.close(); assert importing.stop()
''', str(tmp_path))


@needs_qt
def test_command_opens_once_and_explains_what_is_missing(tmp_path: Path) -> None:
    config = _config(tmp_path)
    source = tmp_path / "Pilots" / "Pilot1Dossier.txt"
    source.write_bytes(_encoded_dossier("Fictional", "Aster", "Captain", "Cedar Squadron"))
    good, lost, broken = (tmp_path / name for name in ("good.json", "lost.json", "broken.json"))
    good.write_text(json.dumps(config.to_dict()), encoding="utf-8")
    lost.write_text(json.dumps({**config.to_dict(), "watch_paths": [str(tmp_path / "gone")]}), encoding="utf-8")
    broken.write_text("{", encoding="utf-8")

    def run(path: Path) -> tuple[int, str]:
        result = subprocess.run([sys.executable, "woff_mate.py", "--smoke", "--config", str(path)], cwd=ROOT,
                                capture_output=True, text=True, timeout=120)
        return result.returncode, result.stderr

    code, said = run(good)
    assert code == 0, said
    assert "Fictional" not in (tmp_path / "out" / "woff_mate.log").read_text(encoding="utf-8")
    code, said = run(lost)
    assert code == 2 and "campaign folder was not found" in said and "lost.json" in said
    assert "config.example.json" not in said
    code, said = run(tmp_path / "absent.json")
    assert code == 2 and "Copy config.example.json" in said and "absent.json" in said
    code, said = run(broken)
    assert code == 2 and "configuration cannot be used" in said
    from PySide6.QtCore import QLockFile
    lock = QLockFile(f"{Path(config.export_path).resolve()}.lock")
    assert lock.tryLock(0)
    try:
        code, said = run(good)
        assert code == 2 and "already open" in said
    finally:
        lock.unlock()


def test_double_click_file_is_plain_windows_text() -> None:
    data = (ROOT / "WoFF Mate.cmd").read_bytes()
    assert data.isascii() and b"woff_mate.py" in data
    assert "*.cmd text eol=crlf" in (ROOT / ".gitattributes").read_text(encoding="utf-8")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows command file")
def test_double_click_file_says_what_to_do_before_the_installation(tmp_path: Path) -> None:
    folder = tmp_path / "with a space"
    folder.mkdir()
    shutil.copy(ROOT / "WoFF Mate.cmd", folder)
    result = subprocess.run(["cmd", "/d", "/c", "WoFF Mate.cmd"], cwd=folder, capture_output=True, text=True,
                            stdin=subprocess.DEVNULL, timeout=60)
    assert result.returncode == 2 and "not installed yet" in result.stdout


@pytest.mark.skipif(sys.platform != "win32" or importlib.util.find_spec("PySide6") is None,
                    reason="Windows command file and optional toolkit")
def test_double_click_file_starts_the_program_of_its_own_folder(tmp_path: Path) -> None:
    folder = tmp_path / "with a space (1)"
    folder.mkdir()
    shutil.copy(ROOT / "WoFF Mate.cmd", folder)
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", "--system-site-packages", str(folder / ".venv")],
                   check=True, timeout=120)
    (folder / "woff_mate.py").write_text(
        "import os, pathlib, sys\n"
        "pathlib.Path('part').write_text(repr((sys.argv[1:], sys.stderr is None)))\n"
        "os.replace('part', 'started')\n", encoding="utf-8")
    result = subprocess.run('cmd /d /c ""WoFF Mate.cmd" --config "a b.json""', cwd=folder, capture_output=True,
                            text=True, stdin=subprocess.DEVNULL, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    assert _until((folder / "started").exists)
    assert (folder / "started").read_text() == repr((["--config", "a b.json"], True))
