"""Behavioral and structural checks for the synthetic desktop milestone."""
from __future__ import annotations

import ast
import os
import subprocess
import sys
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from woff.p0_desktop.fixtures import SCREENS, FixturePresentation, ReportsView
from woff.ui_contracts import (
    MissionsSnapshot,
    OperationsSnapshot,
    PilotDossierSnapshot,
    PilotId,
    ScreenState,
    UnavailableReason,
)

ROOT = Path(__file__).resolve().parents[1]
if sys.platform == 'win32':
    # Qt's offscreen platform finds no system font on Windows and draws every
    # glyph as a square box, so text would be measured at a width nobody sees.
    os.environ.setdefault('QT_QPA_FONTDIR', os.path.join(os.environ['SystemRoot'], 'Fonts'))
STATES = ("ready", "loading", "empty", "missing", "stale/unavailable", "error")


def test_all_routes_and_six_states_use_closed_fixture_snapshots() -> None:
    demo = FixturePresentation()
    first, second = (career.pilot_id for career in demo.careers)
    assert first != second
    assert demo.careers[0].display_name == demo.careers[1].display_name
    assert len(SCREENS) == 7
    for screen, _, _ in SCREENS:
        for state in STATES:
            fixture_id, snapshot = demo.snapshot(screen, first, state)
            assert fixture_id and snapshot.envelope.contract_version.value == 'synthetic-ui-v1'
            assert snapshot.envelope.state is ScreenState(state)
            if screen == 'RPT-01':
                assert isinstance(snapshot, ReportsView)
            if screen == 'SYS-01':
                continue
            assert getattr(snapshot, 'pilot_id') == first
            if isinstance(snapshot, MissionsSnapshot):
                assert all(item.pilot_id == first for item in snapshot.missions)
    assert isinstance(demo.snapshot('OPR-01', first)[1], OperationsSnapshot)
    assert isinstance(demo.snapshot('MIS-01', first)[1], MissionsSnapshot)


def test_second_homonym_never_borrows_first_career_payload() -> None:
    demo = FixturePresentation()
    first, second = (career.pilot_id for career in demo.careers)
    for screen, _, _ in SCREENS[:6]:
        before = demo.snapshot(screen, first)[1]
        after = demo.snapshot(screen, second)[1]
        assert before.envelope.state is ScreenState.READY
        assert after.envelope.state is ScreenState.MISSING
        assert getattr(after, 'pilot_id') == second
        assert after.envelope.observed_at.value is None
        for key in ('pilot', 'statistics', 'missions', 'members', 'entries', 'reports'):
            assert not getattr(after, key, None)
    with pytest.raises(ValueError):
        demo.snapshot('OPR-01', PilotId('foreign-career'))
    with pytest.raises((FrozenInstanceError, AttributeError)):
        setattr(demo.snapshot('OPR-01', first)[1], 'pilot_id', second)


@pytest.mark.parametrize('screen', ('OPR-01', 'DOS-01'))
def test_empty_pilot_views_preserve_only_supplied_subject_identity(screen: str) -> None:
    demo = FixturePresentation()
    first, second = (career.pilot_id for career in demo.careers)
    case_id, snapshot = demo.snapshot(screen, first, 'empty')
    assert isinstance(snapshot, (OperationsSnapshot, PilotDossierSnapshot))
    assert case_id == 'empty-records'
    assert snapshot.envelope.state is ScreenState.EMPTY
    assert snapshot.pilot_id == first
    pilot = snapshot.pilot
    assert pilot is not None
    assert pilot.pilot_id == first
    assert pilot.display_name == demo.careers[0].display_name
    for field in (
        pilot.source_slot,
        pilot.affiliation,
        pilot.squadron_id,
        pilot.squadron_label,
        pilot.status,
    ):
        assert field.value is None
        assert field.reason is UnavailableReason.NOT_SUPPLIED
    assert snapshot.statistics is None

    _, isolated = demo.snapshot(screen, second, 'empty')
    assert isinstance(isolated, (OperationsSnapshot, PilotDossierSnapshot))
    assert isolated.envelope.state is ScreenState.MISSING
    assert isolated.pilot_id == second
    assert isolated.pilot is None
    assert isolated.statistics is None


def test_fixture_selection_and_asset_inventory_are_deterministic() -> None:
    demo = FixturePresentation()
    for screen, _, _ in SCREENS:
        assert demo.snapshot(screen, demo.careers[0].pilot_id)[0] == demo.snapshot(screen, demo.careers[0].pilot_id)[0]
    assets = ROOT / 'woff/assets/ui'
    for path in (assets / 'branding/woff_mate_app.ico',
                 assets / 'branding/woff_mate_symbol_light.svg',
                 assets / 'portraits/ui_portrait_synthetic_aster_master.png',
                 assets / 'portraits/ui_portrait_unavailable.svg'):
        assert path.is_file()
    for _, _, icon in SCREENS:
        assert (assets / f'icons/ui_nav_{icon}_20_regular.svg').is_file()
        assert (assets / f'icons/ui_nav_{icon}_20_filled.svg').is_file()


def test_qt_and_forbidden_live_modules_do_not_cross_boundary() -> None:
    forbidden = ('sqlite3', 'socket', 'urllib', 'requests', 'watchdog', 'woff.database',
                 'woff.parsers', 'woff.repositories', 'woff.woff_watchdog')
    for path in (ROOT / 'woff/p0_desktop').glob('*.py'):
        tree = ast.parse(path.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                modules = [node.module or '']
            else:
                continue
            assert not any(module == item or module.startswith(item + '.')
                           for module in modules for item in forbidden), path
            if path.name == 'fixtures.py':
                assert not any(module.startswith('PySide6') for module in modules)
    for path in (ROOT / 'woff').glob('*.py'):
        assert 'PySide6' not in path.read_text(encoding='utf-8')
    assert 'PySide6' not in (ROOT / 'build.spec').read_text(encoding='utf-8')
    # #177 permits the pinned optional UI extra, never a base Qt dependency.
    project = (ROOT / 'pyproject.toml').read_text()
    base = project.split('dependencies = [', 1)[1].split(']', 1)[0]
    assert 'PySide' not in base and 'PyQt' not in base
    assert '"woff.p0_desktop"' in (ROOT / 'pyproject.toml').read_text()


@pytest.mark.skipif(__import__('importlib').util.find_spec('PySide6') is None,
                    reason='Optional P0 toolkit unavailable')
def test_offscreen_shell_navigation_switch_focus_and_retry() -> None:
    # Subprocess isolates QApplication and proves clean exit/reopen without a display.
    code = '''
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from woff.p0_desktop.window import P0Window
from woff.ui_contracts import ScreenState
app = QApplication([])
for _ in range(2):
 w = P0Window(); w.show(); app.processEvents()
 assert w.current_case_id == 'pilot-ready'
 assert w.rail.width() == 256
 assert all(button.text() and button.accessibleName() for button in w.nav_buttons.values())
 for screen in w.nav_buttons:
  w.navigate(screen); app.processEvents()
  assert w.destination == screen and w.heading.hasFocus()
 w.navigate('DOS-01'); app.processEvents()
 w.career.setCurrentIndex(1); app.processEvents()
 assert w.active_career_id.value == 'synthetic-career-03'
 assert w.current_snapshot.envelope.state is ScreenState.MISSING
 assert w.current_snapshot.pilot is None and w.heading.hasFocus()
 assert all('Portrait of' not in label.accessibleName() for label in w.findChildren(__import__('PySide6').QtWidgets.QLabel))
 w.career.setCurrentIndex(0); w.set_fixture_state('error'); app.processEvents()
 assert w.current_snapshot.envelope.state is ScreenState.ERROR
 w.resize(680, 520); app.processEvents()
 QTest.qWait(100); app.processEvents()
 assert w.rail.width() >= 184 and '\\n' in w.nav_buttons['SYS-01'].text()
 assert all(button.text() and button.accessibleName() for button in w.nav_buttons.values())
 assert w.brand_name.fontMetrics().horizontalAdvance(w.brand_name.text()) <= w.brand_name.width(), (w.brand_name.fontMetrics().horizontalAdvance(w.brand_name.text()), w.brand_name.width(), w.brand_name.font().family())
 w.close()
'''
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', QT_SCALE_FACTOR='2')
    result = subprocess.run([sys.executable, '-c', code], cwd=ROOT, env=env,
                            capture_output=True, text=True, timeout=25)
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(__import__('importlib').util.find_spec('PySide6') is None,
                    reason='Optional P0 toolkit unavailable')
def test_offscreen_operations_stale_retry_and_payload_guard() -> None:
    code = '''
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from woff.p0_desktop.window import P0Window
from woff.ui_contracts import ScreenState
app = QApplication([])
w = P0Window(); w.show(); app.processEvents()
assert any(label.text() == 'Latest mission' for label in w.findChildren(QLabel))
w.set_fixture_state('stale/unavailable'); app.processEvents()
assert w.current_snapshot.envelope.state is ScreenState.STALE_OR_UNAVAILABLE
assert not any(label.text() == 'Latest mission' for label in w.findChildren(QLabel))
retry = next(button for button in w.findChildren(QPushButton)
             if button.text() == 'Retry view')
retry.click(); app.processEvents()
assert w.current_snapshot.envelope.state is ScreenState.READY
assert any(label.text() == 'Latest mission' for label in w.findChildren(QLabel))
w.close()
'''
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen')
    result = subprocess.run([sys.executable, '-c', code], cwd=ROOT, env=env,
                            capture_output=True, text=True, timeout=25)
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(__import__('importlib').util.find_spec('PySide6') is None,
                    reason='Optional P0 toolkit unavailable')
def test_offscreen_state_messages_and_context_label_semantics() -> None:
    code = '''
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QPushButton
from woff.p0_desktop.window import P0Window
from woff.ui_contracts import ScreenState
app = QApplication([])
w = P0Window(); w.show(); app.processEvents()
career_label = next(label for label in w.findChildren(QLabel) if label.text() == 'Career')
assert career_label.objectName() == 'muted'
w.set_fixture_state('error'); app.processEvents()
failure_message = w.current_snapshot.envelope.failure.message
notice = next(frame for frame in w.findChildren(QFrame) if frame.objectName() == 'notice')
assert [label.text() for label in notice.findChildren(QLabel)].count(failure_message) == 1
retry = next(button for button in w.findChildren(QPushButton)
             if button.text() == 'Retry view')
retry.click(); app.processEvents()
assert w.current_snapshot.envelope.state is ScreenState.READY
empty_messages = {
 'OPR-01': 'No operations recorded in this synthetic view.',
 'DOS-01': 'No pilot dossier entries recorded in this synthetic view.',
 'MIS-01': 'No missions recorded in this synthetic view.',
 'SQD-01': 'No squadron members recorded in this synthetic view.',
 'JRN-01': 'No diary entries recorded in this synthetic view.',
 'RPT-01': 'No reports recorded in this synthetic view.',
 'SYS-01': 'No diagnostics recorded in this synthetic view.',
}
assert len(set(empty_messages.values())) == len(w.nav_buttons) == 7
for screen, expected in empty_messages.items():
 w.navigate(screen); w.set_fixture_state('empty'); app.processEvents()
 notice = next(frame for frame in w.findChildren(QFrame) if frame.objectName() == 'notice')
 assert [label.text() for label in notice.findChildren(QLabel)].count(expected) == 1
 if screen in {'OPR-01', 'DOS-01'}:
  labels = [label.text() for label in w.findChildren(QLabel)]
  assert 'Career identity' in labels
  assert any(label.startswith('Synthetic Pilot Aster') for label in labels)
  assert 'Service record' not in labels
w.close()
'''
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen')
    result = subprocess.run([sys.executable, '-c', code], cwd=ROOT, env=env,
                            capture_output=True, text=True, timeout=25)
    assert result.returncode == 0, result.stderr


def _run_offscreen(body: str, scale: str = '1') -> None:
    """Run a window scenario in a clean process so one QApplication never leaks."""
    prelude = '''
from dataclasses import replace
from datetime import datetime, timezone
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QAccessible, QFontInfo
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QPushButton, QScrollArea, QWidget
import woff.p0_desktop.window as module
from woff.nation import NationService
from woff.p0_desktop.fixtures import FixturePresentation
from woff.p0_desktop.window import P0Window
from woff.ui_contracts import (FieldValue, MissionId, MissionSummary,
                               OperationsSnapshot, ScreenState, UnavailableReason)
app = QApplication([])
def labels(w): return [item.text() for item in w.findChildren(QLabel)]
def notice(w): return next(f for f in w.findChildren(QFrame) if f.objectName() == 'notice')
def button(w, text): return next(b for b in w.findChildren(QPushButton) if b.text() == text)
def settle(): QTest.qWait(40)
def on_screen(w, widget):
    """True when the whole widget is inside the scrolled viewport."""
    view = w.findChild(QScrollArea).viewport()
    return view.rect().contains(widget.rect().translated(widget.mapTo(view, QPoint(0, 0))))
def listen():
    """Collect what Qt sends to assistive technology, whoever sends it."""
    heard = []
    def record(event):
        if event.type() == QAccessible.Event.Announcement:
            heard.append((event.message(), QApplication.focusWidget()))
    QAccessible.updateAccessibility = record
    return heard
class Altered(FixturePresentation):
    """Fictional variations of the ready pilot, without touching the catalog."""
    def __init__(self, change):
        super().__init__(); self.change = change
    def snapshot(self, screen, career_id, state='ready'):
        case, value = super().snapshot(screen, career_id, state)
        if screen in ('OPR-01', 'DOS-01') and value.pilot and value.statistics:
            value = self.change(value)
        return case, value
'''
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', QT_SCALE_FACTOR=scale)
    result = subprocess.run([sys.executable, '-c', prelude + body], cwd=ROOT, env=env,
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr


needs_qt = pytest.mark.skipif(__import__('importlib').util.find_spec('PySide6') is None,
                              reason='Optional P0 toolkit unavailable')


@needs_qt
@pytest.mark.parametrize('scale', ('1', '1.5', '2'))
def test_offscreen_type_tokens_reach_every_control_without_clipping(scale: str) -> None:
    _run_offscreen('''
w = P0Window(); w.show(); w.resize(680, 520); settle()
assert w.size().toTuple() == (680, 520)
def size(widget): return QFontInfo(widget.font()).pixelSize()
for control in (w.skip, w.career, w.state_picker, *w.nav_buttons.values()):
    assert size(control) == 16, (control.objectName(), size(control))
    assert control.font().families()[:2] == ['Segoe UI', 'Inter']
serif = w.heading.font().families()
assert serif[0] == 'Source Serif 4' and serif[-2:] == ['Georgia', 'serif'], serif
for screen in w.nav_buttons:
    for state in ('ready', 'loading', 'empty', 'missing', 'stale/unavailable', 'error'):
        w.navigate(screen); w.set_fixture_state(state); settle()
        for label in w.findChildren(QLabel):
            if label.objectName() == 'paper': assert size(label) == 16
            if label.objectName() == 'muted': assert size(label) == 14
            # A hidden label keeps the geometry of its last layout, which nobody sees.
            if not label.text() or not label.isVisible(): continue
            needed = label.heightForWidth(label.width()) if label.wordWrap() else label.sizeHint().height()
            assert label.height() >= needed, (screen, state, label.text(), label.height(), needed)
            if not label.wordWrap(): assert label.width() >= label.sizeHint().width(), label.text()
        for item in w.findChildren(QPushButton):
            assert item.width() >= item.sizeHint().width(), (item.text(), item.size(), item.sizeHint())
            assert item.height() >= item.minimumSizeHint().height(), (item.text(), item.size())
        assert w.page.width() <= w.findChild(QScrollArea).viewport().width()
previous = None
for child in [w.skip, *w.nav_buttons.values()]:
    if previous is not None: assert not child.geometry().intersects(previous.geometry())
    previous = child
assert previous.geometry().bottom() < w.rail.height()
# The compact bar hides the data class; the wide one must show it whole.
data_class = next(l for l in w.findChildren(QLabel) if l.text() == 'Synthetic data, read-only')
assert not data_class.isVisible()
w.resize(1280, 720); settle()
assert data_class.isVisible() and data_class.width() >= data_class.sizeHint().width()
w.close()
''', scale)


@needs_qt
def test_offscreen_state_change_keeps_focus_and_retry_moves_to_heading() -> None:
    _run_offscreen('''
w = P0Window(); w.show(); w.activateWindow(); settle()
seen = []
app.focusChanged.connect(lambda old, new: seen.append(new))
w.heading.setFocus(); seen.clear()
w.set_fixture_state('loading'); settle()
assert w.heading.hasFocus()
assert all(item in (None, w.heading) for item in seen), seen
w.state_picker.setFocus(); w.set_fixture_state('error'); settle()
assert w.state_picker.hasFocus()
retry = button(w, 'Retry view'); retry.setFocus(); seen.clear()
QTest.keyClick(retry, Qt.Key.Key_Space); settle()
assert w.current_snapshot.envelope.state is ScreenState.READY
assert w.heading.hasFocus(), app.focusWidget()
assert all(item in (None, w.heading) for item in seen), seen
w.set_fixture_state('error'); settle()
w.skip.setFocus(); button(w, 'Retry view').click(); settle()
assert w.heading.hasFocus()
for screen in w.nav_buttons:
    w.nav_buttons[screen].setFocus(); seen.clear()
    w.navigate(screen); settle()
    assert seen.count(w.heading) == 1 and w.heading.hasFocus()
w.close()
''')


@needs_qt
def test_offscreen_scroll_returns_per_screen_and_never_crosses_careers() -> None:
    _run_offscreen('''
w = P0Window(); w.show(); w.resize(680, 520); settle()
bar = w.findChild(QScrollArea).verticalScrollBar()
assert bar.maximum() > 60
bar.setValue(60)
w.navigate('DOS-01'); settle(); assert bar.value() == 0
bar.setValue(35)
w.navigate('OPR-01'); settle(); assert bar.value() == 60
w.navigate('DOS-01'); settle(); assert bar.value() == 35
# No event loop between two navigations: the pending position is not lost.
w.navigate('OPR-01'); w.navigate('DOS-01'); w.navigate('OPR-01'); settle()
assert bar.value() == 60
w.set_fixture_state('error'); settle(); w.set_fixture_state('ready'); settle()
assert bar.value() == 60
w.set_fixture_state('error'); settle(); button(w, 'Retry view').click(); settle()
assert bar.value() == 0 and w.heading.hasFocus()  # The focused heading is on screen.
bar.setValue(60)
w.career.setCurrentIndex(1); settle(); assert bar.value() == 0
w.navigate('DOS-01'); settle(); assert bar.value() == 0
w.career.setCurrentIndex(0); settle(); assert bar.value() == 0
w.navigate('OPR-01'); settle(); assert bar.value() == 0
w.close()
''')


@needs_qt
def test_offscreen_focus_stays_on_screen_when_a_scrolled_page_returns() -> None:
    _run_offscreen('''
w = P0Window(); w.show(); w.resize(680, 520); w.activateWindow(); settle()
area = w.findChild(QScrollArea); bar = area.verticalScrollBar(); seen = []
app.focusChanged.connect(lambda old, new: seen.append(new))
def go(screen):
    w.nav_buttons[screen].setFocus(); seen.clear(); w.nav_buttons[screen].click(); settle()
bar.setValue(bar.maximum()); offset = bar.value(); assert offset > 100
go('DOS-01'); assert bar.value() == 0 and w.heading.hasFocus() and on_screen(w, w.heading)
go('OPR-01')
assert bar.value() == offset and not on_screen(w, w.heading)
assert area.hasFocus() and seen == [area], seen  # One move, straight to a visible ring.
assert area.accessibleName() == 'Operations content'
go('DOS-01'); assert w.heading.hasFocus() and area.accessibleName() == 'Pilot Dossier content'
# A partly hidden heading has no complete ring; a fully visible one keeps the focus.
go('OPR-01'); bar.setValue(w.heading.y() + 1); go('DOS-01'); go('OPR-01'); assert area.hasFocus()
bar.setValue(w.heading.y()); go('DOS-01'); go('OPR-01')
assert bar.value() == w.heading.y() and w.heading.hasFocus() and on_screen(w, w.heading)
# State change with the focus inside the page.
bar.setValue(offset); w.heading.setFocus()
w.set_fixture_state('error'); settle()
assert bar.value() == 0 and w.heading.hasFocus() and on_screen(w, w.heading)
seen.clear(); w.set_fixture_state('ready'); settle()
assert bar.value() == offset and area.hasFocus() and set(seen) <= {None, area}, seen
# Retry returns to the top without passing through the scroll area.
w.set_fixture_state('error'); settle()
retry = button(w, 'Retry view'); retry.setFocus(); seen.clear(); retry.click(); settle()
assert bar.value() == 0 and w.heading.hasFocus() and on_screen(w, w.heading)
assert area not in seen, seen
# A career change also starts at the top, on the heading.
bar.setValue(offset); w.career.setFocus(); w.career.setCurrentIndex(1); settle()
assert bar.value() == 0 and w.heading.hasFocus() and on_screen(w, w.heading)
w.close()
''')


@needs_qt
def test_offscreen_skip_to_content_returns_to_a_visible_heading() -> None:
    _run_offscreen('''
w = P0Window(); w.show(); w.resize(680, 520); w.activateWindow(); settle()
bar = w.findChild(QScrollArea).verticalScrollBar()
for screen in ('OPR-01', 'DOS-01'):
    w.navigate(screen); settle(); bar.setValue(bar.maximum()); assert bar.value() > 60
    w.skip.setFocus(); QTest.keyClick(w.skip, Qt.Key.Key_Space); settle()
    assert w.heading.hasFocus() and bar.value() == 0 and on_screen(w, w.heading), bar.value()
w.close()
''')


@needs_qt
def test_offscreen_heading_and_scroll_area_show_focus_with_the_token() -> None:
    _run_offscreen('''
w = P0Window(); w.show(); w.activateWindow(); settle()
def ring(widget):
    image = w.grab().toImage()
    origin = widget.mapTo(w, QPoint(0, 0))
    points = [(origin.x() + edge, origin.y() + widget.height() // 2) for edge in (0, 1)]
    return [image.pixelColor(*point).name() for point in points]
for widget in (w.heading, w.findChild(QScrollArea)):
    w.skip.setFocus(); settle(); before = widget.contentsRect()
    assert '#f7f2e6' not in ring(widget)
    widget.setFocus(); settle()
    assert widget.hasFocus() and ring(widget) == ['#f7f2e6'] * 2, ring(widget)
    assert widget.contentsRect() == before  # Focus never shifts the layout.
w.close()
''')


@needs_qt
def test_offscreen_exceptional_states_are_announced_once_and_ready_is_silent() -> None:
    _run_offscreen('''
spoken = listen()
w = P0Window(); w.show(); w.activateWindow(); settle()
for screen in w.nav_buttons: w.navigate(screen); settle()
assert spoken == []
w.navigate('MIS-01')
for state, title in (('loading', 'Loading mission log.'), ('empty', 'No missions recorded in this synthetic view.'),
                     ('missing', 'No source for mission log.'), ('stale/unavailable', 'Mission log not available.'),
                     ('error', 'The mission log could not be loaded.')):
    spoken.clear(); w.set_fixture_state(state); settle()
    assert len(spoken) == 1, (state, spoken)
    message = spoken[0][0]
    assert message.startswith(title), message
    box = notice(w)
    assert box.accessibleName() == message
    for label in box.findChildren(QLabel):
        if label.objectName() == 'noticeText': assert message.count(label.text()) == 1
spoken.clear(); button(w, 'Retry view').click(); settle(); assert spoken == []
w.career.setCurrentIndex(1); settle()  # A missing career speaks after focus arrives.
assert len(spoken) == 1 and 'No source for mission log.' in spoken[0][0] and spoken[0][1] is w.heading
w.close()
''')


@needs_qt
def test_offscreen_images_follow_the_device_pixel_ratio() -> None:
    _run_offscreen('''
w = P0Window(); w.show(); w.resize(680, 520); w.navigate('DOS-01'); settle()
def portrait(): return next(l for l in w.findChildren(QLabel) if l.accessibleName().startswith('Portrait'))
def check(ratio):
    for label, box in ((w.brand_symbol, (24, 24)), (portrait(), (104, 130))):
        pixmap = label.pixmap()
        assert pixmap.devicePixelRatio() == ratio, (label.accessibleName(), pixmap.devicePixelRatio())
        assert pixmap.size().toTuple() == tuple(int(side * ratio) for side in box)
    for item in w.nav_buttons.values():
        assert item.icon().availableSizes()[0].width() == int(20 * ratio)
check(2.0)
spoken = listen()
bar = w.findChild(QScrollArea).verticalScrollBar(); bar.setValue(40); heading = w.heading
w.devicePixelRatioF = lambda: 1.5  # Simulates moving to a monitor at 150%.
app.sendEvent(w, QEvent(QEvent.Type.DevicePixelRatioChange))
check(1.5)
assert w.heading is heading and heading.hasFocus() and bar.value() == 40 and not spoken
w.set_fixture_state('error'); settle()
icon = notice(w).findChild(QLabel, 'noticeIcon')
assert icon.pixmap().devicePixelRatio() == 1.5
assert button(w, 'Retry view').icon().availableSizes()[0].width() == 30
w.devicePixelRatioF = lambda: 1.0
app.sendEvent(w, QEvent(QEvent.Type.ScreenChangeInternal))
assert icon.pixmap().devicePixelRatio() == 1.0 and icon.pixmap().width() == 24
w.close()
''', '2')


@needs_qt
def test_offscreen_notice_uses_state_color_icon_and_words() -> None:
    _run_offscreen('''
from pathlib import Path
from PySide6.QtCore import QByteArray
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
def drawn(icon, color):
    """Render the committed icon here, independently of the window."""
    source = Path(f'woff/assets/ui/icons/ui_state_{icon}_24_regular.svg').read_text(encoding='utf-8')
    image = QImage(24, 24, QImage.Format.Format_ARGB32_Premultiplied); image.fill(0)
    painter = QPainter(image)
    QSvgRenderer(QByteArray(source.replace('currentColor', color).encode())).render(painter)
    painter.end()
    return image
w = P0Window(); w.show(); settle(); w.navigate('MIS-01')
for state, color, icon, word in (
    ('loading', '#77afc2', 'information', 'Loading mission log.'),
    ('empty', '#77afc2', 'information', 'No missions recorded in this synthetic view.'),
    ('missing', '#e0b65c', 'information', 'No source for mission log'),
    ('stale/unavailable', '#e0b65c', 'stale', 'Mission log not available'),
    ('error', '#d97872', 'error', 'The mission log could not be loaded')):
    w.set_fixture_state(state); settle()
    box = notice(w); w.findChild(QScrollArea).ensureWidgetVisible(box); settle()
    edge = box.grab().toImage().pixelColor(1, box.height() // 2).name()
    assert edge == color, (state, edge)
    assert word in [label.text() for label in box.findChildren(QLabel)], (state, word)
    images = [label.pixmap().toImage().convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
              for label in box.findChildren(QLabel) if not label.pixmap().isNull()]
    assert images == [drawn(icon, color)], (state, icon)
w.close()
''')


@needs_qt
def test_offscreen_missing_service_shows_nation_without_inventing_one() -> None:
    _run_offscreen('''
for raw, expected in (('Germany', 'Country: Germany'), ('France', 'Country: France'),
                      ('RFC', 'Service: Royal Flying Corps (RFC)'),
                      ('RNAS', 'Service: Royal Naval Air Service (RNAS)'),
                      ('RAF', 'Service: Royal Air Force (RAF)'), ('', 'Service: Unknown'),
                      ('Atlantis', 'Service: Not available — unsupported')):
    def change(value, raw=raw):
        return replace(value, pilot=replace(value.pilot,
            affiliation=FieldValue.known(NationService(raw).presentation())))
    w = P0Window(Altered(change)); w.show(); w.navigate('DOS-01'); settle()
    spoken = [label.accessibleName() for label in w.page.findChildren(QLabel)]
    assert expected in spoken, (raw, spoken)
    assert not any('None' in text or 'service unknown' in text for text in labels(w) + spoken)
    w.close()
''')


@needs_qt
def test_offscreen_flight_time_is_readable_and_keeps_zero_and_unavailable() -> None:
    _run_offscreen('''
for value, expected in ((FieldValue.known(90), '1 h 30 min'), (FieldValue.known(0), '0 min'),
                        (FieldValue.known(45), '45 min'), (FieldValue.known(65), '1 h 5 min'),
                        (FieldValue.known(6000), '100 h 0 min'),
                        (FieldValue.unavailable(UnavailableReason.UNKNOWN), 'Unknown'),
                        (FieldValue.unavailable(UnavailableReason.NOT_SUPPLIED), 'Not available')):
    w = P0Window(Altered(lambda s, value=value: replace(s, statistics=replace(s.statistics, flight_minutes=value))))
    spoken = [item.accessibleName() for item in w.findChildren(QLabel)]
    assert f'Flight time: {expected}' in spoken and expected in labels(w), (expected, spoken)
    assert w.current_snapshot.statistics.flight_minutes == value
''')


@needs_qt
def test_offscreen_operations_shows_the_supplied_latest_mission() -> None:
    _run_offscreen('''
absent = 'No recent mission in this overview'
def mission(owner, number, day):
    return MissionSummary(MissionId(f'synthetic-mission-{number}'), owner,
        FieldValue.known(datetime(1917, 4, day, 6, tzinfo=timezone.utc)),
        FieldValue.known(f'Synthetic patrol {number}'), FieldValue.known('Returned'),
        FieldValue.known(number), FieldValue.unavailable(UnavailableReason.UNKNOWN))
w = P0Window(Altered(lambda s: replace(s, recent_missions=(
    mission(s.pilot_id, 1, 2), mission(s.pilot_id, 3, 9), mission(s.pilot_id, 2, 9)))))
text = labels(w)
assert absent not in text and 'Latest mission' in text
assert 'Synthetic patrol 2' in text and 'Synthetic patrol 3' not in text  # Stable-ID tie.
assert '9 Apr 1917 at 06:00. Returned. Claims: 2. Confirmed: Unknown.' in text
assert absent in labels(P0Window())
''')


@needs_qt
def test_offscreen_selector_distinguishes_homonyms_and_keeps_stable_ids() -> None:
    _run_offscreen('''
w = P0Window(); w.show(); w.resize(680, 520); settle()
assert w.size().toTuple() == (680, 520)
texts = [w.career.itemText(index) for index in range(w.career.count())]
assert texts == ['Synthetic Pilot Aster, RFC, Synthetic Squadron Cedar (WoFF Pilot 2)',
                 'Synthetic Pilot Aster, RAF, Synthetic Squadron Cedar (WoFF Pilot 3)']
assert [w.career.itemData(i) for i in range(2)] == [c.pilot_id.value for c in w.fixtures.careers]
assert w.career.toolTip() == texts[0]
w.career.setCurrentIndex(1); assert w.career.toolTip() == texts[1]
w.close()
fixtures = FixturePresentation()
unknown = FieldValue.unavailable(UnavailableReason.UNKNOWN)
hidden = FieldValue.unavailable(UnavailableReason.REDACTED)
# An absent detail is omitted here; without a slot, the stable ID separates the namesakes.
fixtures.careers = (replace(fixtures.careers[0], service=unknown, squadron=hidden),
                    replace(fixtures.careers[1], source_slot=unknown))
w = P0Window(fixtures)
assert [w.career.itemText(index) for index in range(2)] == [
    'Synthetic Pilot Aster (WoFF Pilot 2)',
    'Synthetic Pilot Aster, RAF, Synthetic Squadron Cedar (career synthetic-career-03)']
''')


@needs_qt
def test_offscreen_selector_names_the_simulator_slot_only_for_namesakes() -> None:
    _run_offscreen('''
fixtures = FixturePresentation()
unknown = FieldValue.unavailable(UnavailableReason.UNKNOWN)
first, second = fixtures.careers
def shown(*careers):
    fixtures.careers = careers
    w = P0Window(fixtures); w.show(); settle()
    texts = [w.career.itemText(index) for index in range(w.career.count())]
    assert w.career.toolTip() == texts[0]
    w.close()
    return texts
other = replace(second, display_name=FieldValue.known('Synthetic Pilot Birch'))
assert shown(first, replace(other, source_slot=unknown)) == [
    'Synthetic Pilot Aster, RFC, Synthetic Squadron Cedar',
    'Synthetic Pilot Birch, RAF, Synthetic Squadron Cedar']
third = replace(other, display_name=FieldValue.known('synthetic pilot aster'))
assert shown(first, third) == [
    'Synthetic Pilot Aster, RFC, Synthetic Squadron Cedar (WoFF Pilot 2)',
    'synthetic pilot aster, RAF, Synthetic Squadron Cedar (WoFF Pilot 3)']
''')


@needs_qt
def test_offscreen_selector_keeps_names_with_the_same_start_apart() -> None:
    _run_offscreen('''
from PySide6.QtWidgets import QStylePainter
painted = []
class Recorder(QStylePainter):
    def drawControl(self, element, option):
        painted.append(option.currentText); super().drawControl(element, option)
module.QStylePainter = Recorder
fixtures = FixturePresentation()
names = ('Fictional Friedrich von Altmann', 'Fictional Friedrich von Altdorf')
fixtures.careers = tuple(replace(career, display_name=FieldValue.known(name), service=FieldValue.known('RFC'),
                                 squadron=FieldValue.known('Synthetic Royal Prussian Squadron Cedar 11'))
                         for career, name in zip(fixtures.careers, names))
w = P0Window(fixtures); w.show()
for width in range(1000, 1200, 40):
    w.resize(width, 520); settle()
    for index, name in enumerate(names):
        w.career.setCurrentIndex(index); settle()
        painted.clear(); w.career.grab()
        assert painted[-1].startswith(name + ', RFC'), (width, painted[-1])
w.close()
''')


@needs_qt
@pytest.mark.parametrize('width', (680, 760, 1000))
@pytest.mark.parametrize('length', (21, 32, 48))
@pytest.mark.parametrize('style', ('Fusion', 'Windows'))
def test_offscreen_long_homonyms_keep_their_slot_in_the_selector(style: str, length: int, width: int) -> None:
    _run_offscreen(f'length, width = {length}, {width}; QApplication.setStyle({style!r})' + '''
from PySide6.QtWidgets import QStyle, QStyleOptionComboBox, QStylePainter
painted = []
class Recorder(QStylePainter):
    def drawControl(self, element, option):
        painted.append(option.currentText); super().drawControl(element, option)
module.QStylePainter = Recorder
name = 'Synthetic Pilot Aster Of The Long Fictional Name'[:length]
assert len(name) == length
fixtures = FixturePresentation()
fixtures.careers = tuple(replace(career, display_name=FieldValue.known(name), service=FieldValue.known('RFC'))
                         for career in fixtures.careers)
w = P0Window(fixtures); w.show(); w.resize(width, 520); settle()
assert w.width() == width
selector = w.career; closed = []
for index, slot in enumerate(('WoFF Pilot 2', 'WoFF Pilot 3')):
    selector.setCurrentIndex(index); w.skip.setFocus(); settle()
    painted.clear(); image = selector.grab().toImage(); shown = painted[-1]
    closed.append((shown, image))
    full = f'{name}, RFC, Synthetic Squadron Cedar ({slot})'
    assert shown.endswith(f'({slot})'), shown
    assert ('RFC' in shown) is (width >= 1000), shown  # A narrow bar keeps name and slot only.
    assert shown.startswith('Synthetic '), shown  # The name shortens but never disappears.
    option = QStyleOptionComboBox(); selector.initStyleOption(option)
    room = selector.style().subControlRect(QStyle.ComplexControl.CC_ComboBox, option,
        QStyle.SubControl.SC_ComboBoxEditField, selector).width()
    assert selector.fontMetrics().horizontalAdvance(shown) <= room, (shown, room)
    assert selector.itemText(index) == selector.toolTip() == full
    spoken = QAccessible.queryAccessibleInterface(selector)
    assert selector.accessibleName() == 'Select synthetic career'
    assert spoken.text(QAccessible.Text.Value) == full
assert closed[0][0] != closed[1][0] and closed[0][1] != closed[1][1]
# The open list grows beyond the field, so it paints every identity in full.
selector.setCurrentIndex(0); selector.showPopup(); settle()
view = selector.view(); row = view.visualRect(view.model().index(1, 0))
needed = view.fontMetrics().horizontalAdvance(selector.itemText(1))
assert view.viewport().width() >= needed
# With Segoe UI the shortest name can fit the field, so only the others prove the growth.
assert length < 32 or needed > selector.width(), (needed, selector.width())
image = view.viewport().grab().toImage(); middle = range(row.top() + 4, row.bottom() - 4)
back = image.pixelColor(2, row.center().y())
ink = [x for x in range(image.width()) if any(image.pixelColor(x, y) != back for y in middle)]
assert ink[-1] - ink[0] >= needed - 6, (ink[0], ink[-1], needed)
assert ink[-1] < image.width() - 1
def luminance(color):
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in color.getRgbF()[:3]]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
for index in (0, 1):  # Current and other rows are both legible, not only painted.
    row = view.visualRect(view.model().index(index, 0))
    levels = [luminance(image.pixelColor(x, y)) for x in range(image.width())
              for y in range(row.top() + 4, row.bottom() - 4)]
    contrast = (max(levels) + 0.05) / (min(levels) + 0.05)
    assert contrast >= 4.5, (index, contrast)
fills = [luminance(image.pixelColor(2, view.visualRect(view.model().index(index, 0)).center().y()))
         for index in (0, 1)]
assert (max(fills) + 0.05) / (min(fills) + 0.05) >= 3, fills  # The keyboard position stands out.
selector.hidePopup(); w.close()
''')


# Operations Room: docs/ui/operations-room-screens.md, criteria A, O, D and M.

def test_theme_holds_every_documented_token_without_loading_a_toolkit() -> None:
    import re

    from woff import ui_theme
    documented = (ROOT / 'docs/ui/ui-v2-visual-system.md').read_text(encoding='utf-8')
    added = (ROOT / 'docs/ui/operations-room-screens.md').read_text(encoding='utf-8')
    colors = dict(re.findall(r'^\| `(color\.[a-z.-]+)` \| `(#[0-9A-F]{6})`', documented + added, re.M))
    assert len(colors) == 32 and dict(ui_theme.COLORS) == colors
    sizes = {name: int(value) for name, value in
             re.findall(r'`((?:space|radius|border|elevation)\.[a-z0-9.]+)=(\d+)`', documented)}
    assert len(sizes) == 16
    assert sizes.items() <= ui_theme.SIZES.items()
    assert {'size.control': 40, 'size.nav': 44, 'size.row': 48, 'size.rule': 28,
            'border.marker': 3}.items() <= ui_theme.SIZES.items()
    kinds = {name: tuple(map(int, rest)) for name, *rest in
             re.findall(r'^\| `(type\.[a-z0-9-]+)` \| (\d+) / (\d+) \| (\d+)', documented + added, re.M)}
    assert len(kinds) == 12
    assert {name: (style.size, style.line_height, style.weight)
            for name, style in ui_theme.TYPE.items()} == kinds
    code = "import sys, woff.ui_theme; assert not [n for n in sys.modules if n.startswith('PySide')]"
    subprocess.run([sys.executable, '-c', code], cwd=ROOT, check=True)


@needs_qt
def test_offscreen_paper_tile_is_seamless_and_stays_inside_the_material_limit() -> None:
    _run_offscreen('''
from PySide6.QtGui import QColor
from woff.p0_desktop.painting import paper_image
from woff.ui_theme import COLORS
def luminance(color):
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in color.getRgbF()[:3]]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
image = paper_image(); assert image.size().toTuple() == (256, 256)
base = luminance(QColor(COLORS['color.surface.paper']))
cells = [[luminance(image.pixelColor(x, y)) for x in range(256)] for y in range(256)]
shades = {value for row in cells for value in row}
assert len(shades) >= 4  # Grain and fibers are really there.
assert max(abs(value - base) for value in shades) <= 0.04 * base
def step(first, second): return sum(abs(a - b) for a, b in zip(first, second)) / 256
columns = list(zip(*cells))
for lines in (cells, columns):  # Joining opposite edges is no rougher than the paper itself.
    inside = [step(lines[i], lines[i + 1]) for i in range(255)]
    assert step(lines[255], lines[0]) <= max(inside)
assert image == paper_image()  # The same paper on every run.
''')


@needs_qt
def test_offscreen_heading_font_uses_the_bundled_file_and_survives_its_absence(tmp_path: Path) -> None:
    (tmp_path / 'damaged').mkdir()
    (tmp_path / 'damaged/SourceSerif4-SemiBold.ttf').write_bytes(b'not a font')
    _run_offscreen(f'folder = {str(tmp_path)!r}' + '''
from pathlib import Path
from PySide6.QtGui import QFontDatabase
from woff.p0_desktop import painting
expected = ['Georgia', 'serif']
if QFontDatabase.hasFamily('Source Serif 4'): expected.insert(0, 'Source Serif 4')
for name in ('absent', 'damaged'):
    assert painting.heading_families(Path(folder, name)) == expected
painting.FONTS = Path(folder, 'absent')
w = P0Window(); w.show(); settle(); assert w.isVisible() and w.heading.font().families() == expected; w.close()
# A bundled file wins, under whichever family name the upstream release registers.
painting._loaded[Path(folder)] = ('Source Serif 4 SemiBold',)
assert 'Source Serif 4 SemiBold' in painting.heading_families(Path(folder))[:2]
''')
def test_window_modules_take_colors_type_and_spacing_from_the_theme() -> None:
    import re
    spacing = {'setSpacing', 'addSpacing', 'setContentsMargins', 'setHorizontalSpacing',
               'setVerticalSpacing', 'setPixelSize', 'setPointSize'}
    for path in sorted((ROOT / 'woff/p0_desktop').glob('*.py')):
        source = path.read_text(encoding='utf-8')
        assert not re.search(r'#[0-9A-Fa-f]{6}\b|font-(?:size|family)', source), path.name
        for node in ast.walk(ast.parse(source)):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr in spacing):
                literals = [arg.value for arg in node.args if isinstance(arg, ast.Constant)]
                assert not any(literals), (path.name, node.lineno, literals)


_STATE_CASES = '''
from woff.ui_contracts import (Completeness, FailureCode, Freshness, SanitizedFailure, SnapshotReason,
                               SourceAuthority, Warning, WarningCode)
class Forced(FixturePresentation):
    """Any contract state on any screen, built from the closed catalog in memory."""
    case = 'ready'
    def snapshot(self, screen, career_id, state='ready'):
        kind, reason, codes = self.case
        source = {'ready': 'ready', 'empty': 'empty', 'loading': 'loading', 'missing': 'missing',
                  'stale': 'stale/unavailable', 'error': 'error'}[kind]
        case, value = super().snapshot(screen, career_id, source)
        failure = SanitizedFailure(FailureCode(reason)) if kind == 'error' else None
        aged = reason == 'snapshot_expired'
        observed = FieldValue.known(datetime(2025, 12, 31, 12, tzinfo=timezone.utc))
        value = replace(value, envelope=replace(value.envelope,
            reason=SnapshotReason(reason) if reason else None, failure=failure,
            warnings=tuple(Warning(WarningCode(code)) for code in codes),
            **({'freshness': Freshness.STALE, 'observed_at': observed,
                'source_authority': SourceAuthority.SYNTHETIC_RECORDS} if aged else {})))
        return case, value
'''


@needs_qt
def test_offscreen_every_state_reason_shows_its_title_messages_and_actions() -> None:
    _run_offscreen(_STATE_CASES + '''
from PySide6.QtWidgets import QComboBox
from woff.ui_theme import COLORS
views = {'OPR-01': 'operations overview', 'DOS-01': 'pilot dossier', 'MIS-01': 'mission log',
         'SQD-01': 'squadron roster', 'JRN-01': 'war diary', 'RPT-01': 'report library', 'SYS-01': 'data status'}
retry, status = 'Retry view', 'View data status'
rows = (  # state, reason, warning codes, tone, title, extra line, actions
    ('loading', 'request_pending', (), 'info', 'Loading {view}.', None, ()),
    ('ready', None, ('source_conflict', 'partial_record'), 'warning', 'Sources disagree', None, (status,)),
    ('ready', None, ('partial_record', 'redacted_fields'), 'warning', 'Partial record', None, (status,)),
    ('ready', None, ('redacted_fields', 'freshness_unknown'), 'info', 'Some details are hidden', None, ()),
    ('ready', None, ('freshness_unknown',), 'warning', 'Age of this record unknown', None, ()),
    ('missing', 'source_missing', (), 'warning', 'No source for {view}', 'missing', (status,)),
    ('stale', 'source_unavailable', ('source_unavailable',), 'warning', '{View} not available',
     'No current value is inferred.', ('overview', status)),
    ('stale', 'source_truncated', ('source_truncated',), 'warning', '{View} incomplete', None, ('overview', status)),
    ('stale', 'source_unsupported', ('source_unsupported',), 'warning', '{View} format not supported', None, ('overview', status)),
    ('stale', 'source_unreadable', ('source_unreadable',), 'error', '{View} could not be read', None, ('overview', status)),
    ('stale', 'snapshot_expired', ('snapshot_expired',), 'warning', 'This is an older record',
     'Observed 31 Dec 2025, 12:00 UTC.', ('overview', status)),
    ('error', 'query_failed', ('query_failed',), 'error', 'The {view} could not be loaded',
     'Your records were not changed.', (retry, status)),
    ('error', 'request_timeout', ('request_timeout',), 'error', 'The {view} took too long to load',
     'Your records were not changed.', (retry, status)),
    ('error', 'request_cancelled', (), 'info', 'Loading was cancelled', None, (status,)),
)
fixtures = Forced(); fixtures.case = rows[0][:3]
w = P0Window(fixtures); w.show(); settle()
for screen, view in views.items():
    for row in rows:
        kind, reason, codes, tone, title, extra, actions = row
        fixtures.case = row[:3]; w.navigate(screen); app.processEvents()
        frames = [f for f in w.findChildren(QFrame) if f.objectName() == 'notice']
        assert len(frames) == 1, (screen, row)
        box = frames[0]; texts = [label.text() for label in box.findChildren(QLabel) if label.text()]
        envelope = w.current_snapshot.envelope
        messages = [warning.message for warning in envelope.warnings]
        if envelope.failure and envelope.failure.message not in messages: messages.append(envelope.failure.message)
        assert len(messages) >= len(codes)
        if extra == 'missing':
            extra = ('This synthetic view has no source.' if screen == 'SYS-01'
                     else 'This synthetic career has no source for this view.')
        expected = [title.format(view=view, View=view[0].upper() + view[1:]), *messages, *([extra] if extra else [])]
        assert texts == expected, (screen, texts, expected)
        assert all(label.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse
                   for label in box.findChildren(QLabel) if label.text())
        color = {'info': 'info', 'warning': 'warning', 'error': 'error'}[tone]
        w.scroll_area.ensureWidgetVisible(box)
        assert box.grab().toImage().pixelColor(1, box.height() // 2).name() == COLORS[f'color.state.{color}'].lower()
        wanted = [retry if action == 'overview' else action for action in actions
                  if (action != 'overview' or screen == 'OPR-01') and (action != status or screen != 'SYS-01')]
        assert [b.text() for b in w.page.findChildren(QPushButton) if b.text() in (retry, status)] == wanted, (screen, row)
# A clean ready view stays quiet, and an empty one says that the source was read.
fixtures.case = ('ready', None, ()); w.navigate('MIS-01'); settle()
assert not [f for f in w.findChildren(QFrame) if f.objectName() == 'notice']
fixtures.case = ('empty', None, ()); w.navigate('MIS-01'); settle()
assert [l.text() for l in notice(w).findChildren(QLabel) if l.text()] == [
    'No missions recorded in this synthetic view.', 'The source was read and returned no records.']
w.close()
''')


@needs_qt
def test_offscreen_unselected_career_points_to_the_selector() -> None:
    _run_offscreen('''
w = P0Window(); w.show(); w.activateWindow(); settle()
w.active_career_id = None; w.navigate('DOS-01'); settle()
assert [l.text() for l in notice(w).findChildren(QLabel) if l.text()] == [
    'Select a career', 'Choose a career above to open this view.']
assert not [b for b in w.findChildren(QPushButton) if b.text() == 'View data status']
button(w, 'Select career').click(); settle(); assert w.career.hasFocus()
w.close()
''')


@needs_qt
def test_offscreen_retained_record_dates_the_notice_and_keeps_actions_after_content() -> None:
    _run_offscreen(_STATE_CASES + '''
class Retained(FixturePresentation):
    """A last safe overview whose source is currently unavailable."""
    def snapshot(self, screen, career_id, state='ready'):
        case, value = super().snapshot(screen, career_id, 'ready')
        return case, replace(value, envelope=replace(value.envelope, state=ScreenState.STALE_OR_UNAVAILABLE,
            reason=SnapshotReason.SOURCE_UNAVAILABLE, freshness=Freshness.UNKNOWN))
w = P0Window(Retained()); w.show(); settle()
assert 'Observed 1 Jan 2026, 11:59 UTC.' in [l.text() for l in notice(w).findChildren(QLabel)]
assert 'Synthetic Pilot Aster' in labels(w)
def top(widget): return widget.mapTo(w.page, QPoint(0, 0)).y()
content = next(l for l in w.page.findChildren(QLabel) if l.text() == 'Synthetic Pilot Aster')
assert w.heading.y() < top(notice(w)) < top(content) < top(button(w, 'Retry view'))
assert top(button(w, 'Retry view')) == top(button(w, 'View data status'))
w.close()
''')


@needs_qt
def test_offscreen_strip_names_the_scenario_in_every_state() -> None:
    _run_offscreen('''
w = P0Window(); w.show(); settle()
strip = w.findChild(QWidget, 'strip')
for size in ((680, 520), (1440, 900)):
    w.resize(*size); settle()
    for screen in w.nav_buttons:
        for state in ('ready', 'loading', 'empty', 'missing', 'stale/unavailable', 'error'):
            w.navigate(screen); w.set_fixture_state(state); app.processEvents()
            envelope = w.current_snapshot.envelope
            line = ' · '.join((screen, 'Synthetic', w.current_case_id, state, envelope.freshness.value))
            shown = [l for l in strip.findChildren(QLabel) if l.text() == line]
            assert len(shown) == 1 and shown[0].visibleRegion().boundingRect() == shown[0].rect(), line
            assert w.state_picker.isVisible() and strip.width() == w.width()
            assert line not in [l.text() for l in w.page.findChildren(QLabel)]
w.close()
''')


@needs_qt
def test_offscreen_skip_control_is_painted_over_the_brand_only_while_focused() -> None:
    _run_offscreen('''
w = P0Window(); w.show(); w.activateWindow(); settle()
def brand_row(): return w.rail.grab(w.skip.geometry()).toImage()
w.career.setFocus(); settle(); resting = brand_row(); positions = [b.y() for b in w.nav_buttons.values()]
assert w.skip.geometry().intersects(w.brand_name.geometry())
assert w.skip.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
w.skip.setFocus(); settle()
assert brand_row() != resting and not w.skip.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
assert [b.y() for b in w.nav_buttons.values()] == positions
w.career.setFocus(); settle(); assert brand_row() == resting
w.skip.hide(); settle(); assert brand_row() == resting  # At rest it paints nothing at all.
w.close()
''')


@needs_qt
@pytest.mark.parametrize('scale', ('1', '1.25', '1.5', '2'))
def test_offscreen_no_page_scrolls_sideways_or_clips_a_label(scale: str) -> None:
    _run_offscreen('''
w = P0Window(); w.show(); settle()
for size in ((680, 520), (1000, 700), (1200, 850), (1440, 900)):
    w.resize(*size); settle(); assert w.size().toTuple() == size
    for screen in w.nav_buttons:
        for state in ('ready', 'loading', 'empty', 'missing', 'stale/unavailable', 'error'):
            w.navigate(screen); w.set_fixture_state(state); app.processEvents()
            view = w.scroll_area.viewport().width()
            assert w.page.width() <= view and w.page.minimumSizeHint().width() <= view, (size, screen, state)
            for label in w.findChildren(QLabel):
                if not label.text() or not label.isVisible(): continue
                where = (size, screen, state, label.text())
                needed = label.heightForWidth(label.width()) if label.wordWrap() else label.sizeHint().height()
                assert label.height() >= needed, (where, label.height(), needed)
                if not label.wordWrap(): assert label.width() >= label.sizeHint().width(), where
                assert label.width() >= label.minimumSizeHint().width(), where
w.close()
''', scale)


@needs_qt
def test_offscreen_biplane_is_decoration_that_yields_to_content() -> None:
    _run_offscreen('''
def nodes(widget):
    """Every accessible node of the page, with its name."""
    found = []
    def walk(interface):
        found.append((interface.role(), interface.text(QAccessible.Text.Name)))
        for index in range(interface.childCount()): walk(interface.child(index))
    walk(QAccessible.queryAccessibleInterface(widget)); return found
w = P0Window(); w.show(); w.resize(1440, 900); settle()
for screen in w.nav_buttons:
    for state in ('ready', 'loading', 'empty', 'missing', 'stale/unavailable', 'error'):
        w.navigate(screen); w.set_fixture_state(state); settle()
        allowed = state == 'error' or (screen == 'OPR-01' and state == 'ready')
        area = w.page.drawing_area()
        assert (area is not None) == allowed, (screen, state, area)
        if allowed:
            assert area.width() >= 360 and area.height() >= 220
            assert w.scroll_area.verticalScrollBar().maximum() == 0
            before = nodes(w.page); children = len(w.page.findChildren(QWidget)); drawn = w.page.grab().toImage()
            w.page.drawing = None; w.page.update(); settle()
            assert nodes(w.page) == before and len(w.page.findChildren(QWidget)) == children
            assert w.page.grab().toImage() != drawn
w.resize(680, 520); settle()
for screen, state in (('OPR-01', 'ready'), ('OPR-01', 'error'), ('MIS-01', 'error')):
    w.navigate(screen); w.set_fixture_state(state); settle(); assert w.page.drawing_area() is None
w.close()
''')


_WITH_MISSIONS = '''
from woff.ui_contracts import MissionsSnapshot, PilotId, WarDiarySnapshot
def flight(owner, name, day, clock, title='Dawn patrol', claims=1, confirmed=0, result='Returned', month=4):
    def count(value): return value if isinstance(value, FieldValue) else FieldValue.known(value)
    return MissionSummary(MissionId(name), owner,
        FieldValue.known(datetime(1917, month, day, *clock, tzinfo=timezone.utc)),
        FieldValue.known(title), count(result), count(claims), count(confirmed))
class Demo(FixturePresentation):
    """In-memory contracts with fictional missions; the catalog stays untouched."""
    recent = log = None
    def snapshot(self, screen, career_id, state='ready'):
        case, value = super().snapshot(screen, career_id, state)
        if value.envelope.state is ScreenState.READY:
            if screen == 'OPR-01' and self.recent is not None:
                return 'in-memory-demo', replace(value, recent_missions=tuple(self.recent))
            if screen == 'MIS-01' and self.log is not None:
                return 'in-memory-demo', replace(value, missions=tuple(self.log))
        return case, value
owner = PilotId('synthetic-career-02')
'''


@needs_qt
def test_offscreen_operations_card_states_the_latest_mission_and_identity() -> None:
    _run_offscreen(_WITH_MISSIONS + '''
fixtures = Demo(); fixtures.recent = (flight(owner, 'm-1', 17, (6, 10)), flight(owner, 'm-2', 16, (15, 40), 'Line patrol'))
w = P0Window(fixtures); w.show(); w.resize(1440, 900); settle()
shown = {l.text(): l for l in w.page.findChildren(QLabel)}
for expected in ('Latest mission', 'Dawn patrol', '17 Apr 1917 at 06:10. Returned. 1 claim, 0 confirmed.',
                 'Career identity', 'Synthetic Pilot Aster', 'Synthetic Squadron Cedar', 'Active',
                 'Where this career stands.'):
    assert expected in shown, expected
assert 'Line patrol' not in shown and 'No recent mission in this overview' not in shown
assert QFontInfo(shown['Dawn patrol'].font()).pixelSize() == 32
spoken = [l.accessibleName() for l in w.page.findChildren(QLabel)]
for phrase in ('Pilot: Synthetic Pilot Aster', 'Squadron: Synthetic Squadron Cedar', 'Status: Active',
               'Missions: 2', 'Flight time: 1 h 30 min', 'Claims: 1', 'Confirmed victories: 0'):
    assert spoken.count(phrase) == 1, phrase
def x(name): return shown[name].mapTo(w.page, QPoint(0, 0)).x()
def y(name): return shown[name].mapTo(w.page, QPoint(0, 0)).y()
assert x('Career identity') > x('Latest mission') and y('Career identity') == y('Latest mission')
w.resize(680, 520); settle()
assert x('Career identity') == x('Latest mission') and y('Career identity') > y('Latest mission')
button(w, 'Open mission')
two = flight(owner, 'm-1', 17, (6, 10), claims=2)
gap = flight(owner, 'm-1', 17, (6, 10), claims=FieldValue.unavailable(UnavailableReason.REDACTED))
for mission, phrase in ((two, '2 claims, 0 confirmed.'), (gap, 'Claims: Hidden. Confirmed: 0.')):
    fixtures.recent = (mission,); w.navigate('OPR-01')
    assert f'17 Apr 1917 at 06:10. Returned. {phrase}' in labels(w)
w.close()
''')


@needs_qt
def test_offscreen_operations_without_a_recent_mission_links_to_the_log() -> None:
    _run_offscreen('''
w = P0Window(); w.show(); settle()
for expected in ('No recent mission in this overview', 'The mission log may still list earlier flights.'):
    assert expected in labels(w)
button(w, 'Open mission log').click(); settle(); assert w.destination == 'MIS-01' and w.heading.hasFocus()
w.navigate('OPR-01'); w.set_fixture_state('empty'); settle()
assert 'Career identity' in labels(w) and 'Latest mission' not in labels(w)
assert not w.page.findChildren(QFrame, 'panel') and w.page.drawing_area() is None
w.close()
''')


@needs_qt
def test_offscreen_dossier_statistics_keep_zero_and_unknown_apart() -> None:
    _run_offscreen('''
unknown = FieldValue.unavailable(UnavailableReason.UNKNOWN)
names = ['Missions', 'Flight time', 'Claims', 'Confirmed victories', 'Skill', 'Reputation']
def statistics(value):
    def change(snapshot):
        fields = ('missions', 'flight_minutes', 'claims', 'confirmed_victories', 'skill', 'reputation')
        return replace(snapshot, statistics=replace(snapshot.statistics, **{field: value for field in fields}))
    w = P0Window(Altered(change)); w.show(); w.resize(1440, 900); w.navigate('DOS-01'); settle(); return w
for value, shown, size in ((FieldValue.known(0), '0', 28), (unknown, 'Unknown', 16)):
    w = statistics(value)
    panel = w.page.findChildren(QFrame, 'panel')[0]
    cells = [l for l in panel.findChildren(QLabel) if l.accessibleName()]
    expected = [f"{name}: {'0 min' if name == 'Flight time' and shown == '0' else shown}" for name in names]
    assert [l.accessibleName() for l in cells] == expected
    assert {QFontInfo(l.font()).pixelSize() for l in cells} == {size}
    for width, columns in ((1440, 6), (1200, 3), (680, 2)):
        w.resize(width, 900); settle()
        assert len({l.mapTo(panel, QPoint(0, 0)).x() for l in cells}) == columns, width
    w.close()
''')


@needs_qt
def test_offscreen_dossier_explains_decorations_once_and_guards_the_latest_mission() -> None:
    _run_offscreen(_WITH_MISSIONS + '''
class Foreign(Demo):
    """An overview that wrongly answers for another career."""
    def snapshot(self, screen, career_id, state='ready'):
        case, value = super().snapshot(screen, career_id, state)
        if screen == 'OPR-01' and value.envelope.state is ScreenState.READY:
            other = PilotId('synthetic-career-03')
            value = replace(value, pilot_id=other, pilot=None,
                            recent_missions=(flight(other, 'm-9', 20, (9, 0), 'Foreign patrol'),))
        return case, value
line = 'Dawn patrol, 17 Apr 1917 at 06:10. Returned. 1 claim, 0 confirmed.'
fixtures = Demo(); fixtures.recent = (flight(owner, 'm-1', 17, (6, 10)),)
absent = 'Not available. The current source does not provide this record.'
for source, latest in ((fixtures, True), (FixturePresentation(), False), (Foreign(), False)):
    w = P0Window(source); w.show(); w.resize(1440, 900); w.navigate('DOS-01'); settle()
    text = labels(w)
    assert text.count('Decorations') == 1 and text.count(absent) == 1 and 'None recorded' not in text
    assert (line in text) is latest and ('Latest mission' in text) is latest
    assert not any('Foreign' in item for item in text)
    panel = w.page.findChildren(QFrame, 'panel')[-1]
    assert (panel.width() > w.page.width() * 0.9) is (not latest)
    for screen in w.nav_buttons:
        for state in ('ready', 'loading', 'empty', 'missing', 'stale/unavailable', 'error'):
            w.navigate(screen); w.set_fixture_state(state)
            expected = 1 if (screen, state) == ('DOS-01', 'ready') else 0
            assert labels(w).count('Decorations') == expected, (screen, state)
    w.close()
''')


@needs_qt
def test_offscreen_dossier_identity_and_namesake_isolation() -> None:
    _run_offscreen('''
w = P0Window(); w.show(); w.resize(1440, 900); w.navigate('DOS-01'); settle()
def spoken(): return [l.accessibleName() for l in w.page.findChildren(QLabel)]
for phrase in ('Service: Royal Flying Corps (RFC)', 'Squadron: Synthetic Squadron Cedar', 'Status: Active',
               'Portrait of Synthetic Pilot Aster'):
    assert spoken().count(phrase) == 1, phrase
assert not any('Simulator slot' in t or 'WoFF Pilot' in t for t in spoken() + labels(w))
assert any(t.endswith('record. Observed 1 Jan 2026, 11:59 UTC.') for t in labels(w))
portrait = next(l for l in w.page.findChildren(QLabel) if l.accessibleName().startswith('Portrait'))
assert portrait.size().toTuple() == (200, 250) and portrait.focusPolicy() == Qt.FocusPolicy.NoFocus
w.resize(680, 520); settle(); assert portrait.size().toTuple() == (104, 130)
w.set_fixture_state('empty'); settle()
assert 'Portrait unavailable' in spoken() and 'Portrait unavailable' in labels(w)
assert not w.page.findChildren(QFrame, 'panel')
w.set_fixture_state('ready'); w.career.setCurrentIndex(1); settle()
assert not any('Portrait' in name or 'Synthetic' in name for name in spoken())
assert 'Synthetic Pilot Aster' not in [l.text() for l in w.page.findChildren(QLabel)]
assert not w.page.findChildren(QFrame, 'field') and not w.page.findChildren(QFrame, 'panel')
w.close()
''')


_MISSION_LOG = _WITH_MISSIONS + '''
from woff.p0_desktop.missions import MissionLog, MissionTable
def table(w): return w.page.findChild(MissionTable)
def picked(w):
    rows = table(w).selectionModel().selectedRows()
    return table(w).mission(rows[0].row()).mission_id.value if rows else None
def panel(w): return [l.text() for l in w.page.findChild(MissionLog).panel.findChildren(QLabel) if l.isVisibleTo(w)]
def row_on_screen(w):
    view = w.scroll_area.viewport(); row = table(w).selected_rect()
    return view.rect().contains(row.translated(table(w).mapTo(view, QPoint(0, 0))))
'''


@needs_qt
@pytest.mark.parametrize('size', ('1440, 900', '680, 520'))
def test_offscreen_open_mission_follows_the_id_among_identical_flights(size: str) -> None:
    _run_offscreen(_MISSION_LOG + f'size = ({size})' + '''
twins = [flight(owner, f'm-{number:02}', 17, (6, 10), claims=number) for number in range(1, 41)]
fixtures = Demo(); fixtures.log = twins; fixtures.recent = (twins[29],)
w = P0Window(fixtures); w.show(); w.resize(*size); w.activateWindow(); settle()
seen = []; app.focusChanged.connect(lambda old, new: seen.append(new))
for screen in ('OPR-01', 'DOS-01'):
    w.navigate(screen); settle(); seen.clear()
    button(w, 'Open mission').click(); settle()
    assert w.destination == 'MIS-01' and picked(w) == 'm-30' and table(w).hasFocus()
    assert w.heading not in seen and row_on_screen(w), (screen, seen)
    assert 'Dawn patrol' in panel(w) and table(w).model().index(table(w).selected_row(), 5).data() == '30 claims'
w.close()
''')


@needs_qt
def test_offscreen_open_mission_reports_an_id_that_the_log_lacks() -> None:
    _run_offscreen(_MISSION_LOG + '''
spoken = listen()
fixtures = Demo(); fixtures.recent = (flight(owner, 'm-9', 17, (6, 10)),)
fixtures.log = [flight(owner, 'm-1', 17, (6, 10)), flight(owner, 'm-2', 17, (6, 10))]
w = P0Window(fixtures); w.show(); w.activateWindow(); settle()
button(w, 'Open mission').click(); settle()
assert [l.text() for l in notice(w).findChildren(QLabel) if l.text()] == [
    'Mission not found in the log', 'The overview lists it, but this log does not.']
assert notice(w).property('tone') == 'warning' and w.heading.hasFocus() and len(spoken) == 1
button(w, 'View data status')
assert picked(w) is None and panel(w) == ['Select a mission to see its details.']
# Focus alone is not a choice; the first key press takes the first row.
table(w).setFocus(); settle(); assert picked(w) is None
QTest.keyClick(table(w), Qt.Key.Key_Down); settle(); assert picked(w) == 'm-1'
# The request was used once: a later visit opens normally.
w.navigate('OPR-01'); w.navigate('MIS-01'); settle()
assert picked(w) == 'm-1' and not w.page.findChildren(QFrame, 'notice')
w.close()
''')


@needs_qt
def test_offscreen_two_thousand_missions_cost_the_same_as_twenty() -> None:
    _run_offscreen(_MISSION_LOG + '''
from woff.p0_desktop import missions as log_module
asked = set(); original = log_module.MissionModel.data
def data(self, index, role=Qt.ItemDataRole.DisplayRole):
    if role == Qt.ItemDataRole.DisplayRole: asked.add(index.row())
    return original(self, index, role)
log_module.MissionModel.data = data
counts = {}
for amount in (20, 2000):
    fixtures = Demo()
    fixtures.log = [flight(owner, f'm-{n:04}', 1 + n % 28, (n % 24, n % 60)) for n in range(amount)]
    w = P0Window(fixtures); w.show(); w.resize(1440, 900); settle(); asked.clear()
    w.navigate('MIS-01'); settle()
    view = table(w); visible = view.viewport().height() // 48 + 1
    assert view.accessibleName() == f'Mission log, {amount} missions'
    assert 6 <= len(asked) <= visible + 4, (amount, len(asked), visible)
    counts[amount] = len(w.page.findChildren(QWidget))
    w.close()
assert counts[20] == counts[2000], counts
''')


@needs_qt
def test_offscreen_mission_rows_keep_order_wording_and_identity() -> None:
    _run_offscreen(_MISSION_LOG + '''
def gap(name): return FieldValue.unavailable(UnavailableReason(name))
long = 'Reconnaissance escort far beyond the fictional lines near the synthetic river ' * 2
fixtures = Demo(); fixtures.log = [
    flight(owner, 'm-1', 1, (6, 30)), flight(owner, 'm-2', 1, (6, 0)), flight(owner, 'm-3', 1, (6, 0), claims=7),
    flight(owner, 'm-4', 9, (9, 5), long, gap('source_conflict'), gap('redacted'), gap('unknown')),
    flight(owner, 'm-5', 2, (0, 0), claims=gap('not_supplied'), confirmed=gap('truncated'), month=5)]
w = P0Window(fixtures); w.show(); w.resize(1440, 900); w.navigate('MIS-01'); settle()
view = table(w); model = view.model()
def cells(row, role=Qt.ItemDataRole.DisplayRole): return [model.index(row, c).data(role) for c in range(6)]
assert [model.headerData(c, Qt.Orientation.Horizontal) for c in range(6)] == [
    'Date', 'Time', 'Mission', 'Result', 'In the air', 'Claims']
assert [view.mission(row).mission_id.value for row in range(5)] == ['m-5', 'm-4', 'm-1', 'm-2', 'm-3']
assert cells(0) == ['2 May 1917', '00:00', 'Dawn patrol', 'Returned', 'Not available', 'N/A']
assert cells(1)[3:] == ['Unknown', 'Not available', 'Unknown'], cells(1)
assert cells(2)[:2] == ['1 Apr 1917', '06:30']
assert cells(1, Qt.ItemDataRole.ToolTipRole)[2:] == [
    long, 'Unknown', 'Not available', 'Unknown — source conflict'], cells(1, Qt.ItemDataRole.ToolTipRole)
assert cells(1, Qt.ItemDataRole.AccessibleTextRole)[5] == 'Claims: Unknown — source conflict'
assert cells(0, Qt.ItemDataRole.AccessibleTextRole)[5] == 'Claims: Not available'
widths = [view.columnWidth(c) for c in range(6)]
assert [widths[c] for c in (0, 1, 3, 4, 5)] == [84, 60, 122, 0, 126] and widths[2] >= 200
assert picked(w) == 'm-5' and w.heading.hasFocus()  # Selected without taking the focus.
view.selectRow(3); assert picked(w) == 'm-2' and cells(3)[5] == '1 claim'
view.selectRow(4); assert picked(w) == 'm-3' and cells(4)[5] == '7 claims'
view.selectRow(1); assert long in panel(w) and 'Unknown' in panel(w)
assert w.page.findChild(MissionLog).panel.accessibleName() == f'Selected mission: {long}, 9 Apr 1917 at 09:05'
# The same career keeps the ID across pages; another career forgets it.
view.selectRow(3); w.navigate('DOS-01'); w.navigate('MIS-01'); settle(); assert picked(w) == 'm-2'
fixtures.log = [flight(owner, 'm-0', 28, (5, 0)), *fixtures.log]
w.navigate('MIS-01'); settle(); assert picked(w) == 'm-2'
fixtures.log = [item for item in fixtures.log if item.mission_id.value != 'm-2']
w.navigate('MIS-01'); settle(); assert picked(w) == 'm-5'
table(w).selectRow(3); w.career.setCurrentIndex(1); settle()
assert table(w) is None and w.page.findChild(MissionLog) is None
w.career.setCurrentIndex(0); settle(); assert picked(w) == 'm-5'
w.close()
''')


@needs_qt
def test_offscreen_mission_keys_move_the_selection_and_tab_leaves_once() -> None:
    _run_offscreen(_MISSION_LOG + '''
fixtures = Demo(); fixtures.log = [flight(owner, f'm-{n:02}', 28, (6, 0)) for n in range(40)]
w = P0Window(fixtures); w.show(); w.resize(1440, 900); w.activateWindow(); w.navigate('MIS-01'); settle()
w.state_picker.setFocus(); view = table(w); steps = 0
while not view.hasFocus():
    QTest.keyClick(app.focusWidget(), Qt.Key.Key_Tab); steps += 1; assert steps < 5
assert picked(w) == 'm-00'
def press(key): QTest.keyClick(view, key); return int(picked(w)[2:])
keys = Qt.Key
assert press(keys.Key_Down) == 1 and press(keys.Key_Down) == 2 and press(keys.Key_Up) == 1
page = press(keys.Key_PageDown); assert page > 5
assert press(keys.Key_PageUp) < page and press(keys.Key_End) == 39 and row_on_screen(w)
assert press(keys.Key_Home) == 0 and row_on_screen(w)
before = w.destination, picked(w), panel(w)
QTest.keyClick(view, keys.Key_Return); settle(); assert (w.destination, picked(w), panel(w)) == before
QTest.keyClick(view, keys.Key_Tab); assert not view.hasFocus()
QTest.keyClick(app.focusWidget(), keys.Key_Backtab); assert view.hasFocus() and picked(w) == 'm-00'
QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier,
                 view.visualRect(view.model().index(0, 2)).center())
assert picked(w) == 'm-00'
w.close()
''')


@needs_qt
def test_offscreen_panel_quotes_only_the_diary_entry_linked_by_id() -> None:
    _run_offscreen(_MISSION_LOG + '''
from woff.ui_contracts import DiaryEntryId, DiaryEntryView
def entry(name, mission, narrative, who=owner):
    said = narrative if isinstance(narrative, FieldValue) else FieldValue.known(narrative)
    return DiaryEntryView(DiaryEntryId(name), who, FieldValue.known(MissionId(mission)),
                          FieldValue.known(datetime(1917, 4, 17, 6, 10, tzinfo=timezone.utc)), said)
class Diary(Demo):
    entries = (); diary_owner = owner; diary_state = 'ready'; reads = 0
    def snapshot(self, screen, career_id, state='ready'):
        if screen != 'JRN-01': return super().snapshot(screen, career_id, state)
        self.reads += 1
        case, value = super().snapshot(screen, career_id, self.diary_state)
        if self.diary_state == 'ready': value = replace(value, pilot_id=self.diary_owner, entries=self.entries)
        return case, value
words = ('synthetic cloud ' * 30).strip()
fixtures = Diary(); fixtures.log = [flight(owner, f'm-{n}', 17, (6, 10)) for n in range(1, 5)]
fixtures.entries = (entry('d-9', 'm-1', 'A later note.'), entry('d-1', 'm-1', words),
                    entry('d-2', 'm-2', FieldValue.unavailable(UnavailableReason.REDACTED)),
                    entry('d-3', 'm-4', 'A short fictional note.'), *(entry(f'e-{n}', f'x-{n}', 'Filler.') for n in range(20)))
w = P0Window(fixtures); w.show(); w.resize(1440, 900); w.activateWindow(); w.navigate('MIS-01'); settle()
assert fixtures.reads == 1
def links(): return [b.text() for b in w.page.findChildren(QPushButton) if b.isVisible()]
def said(row): table(w).selectRow(row); settle(); return panel(w)[-1]
quote = said(0); assert 260 < len(quote) <= 281 and quote.endswith(('cloud…', 'synthetic…')) and words.startswith(quote[:-1])
assert links() == ['Open diary entry']
assert said(1) == 'Hidden' and links() == ['Open diary entry']
assert said(2) == 'No diary entry is linked to this mission.' and links() == []
assert said(3) == 'A short fictional note.' and fixtures.reads == 1  # Same date and title, own entry.
button(w, 'Open diary entry').click(); settle()
target = app.focusWidget()
assert w.destination == 'JRN-01' and 'A short fictional note.' in [l.text() for l in target.findChildren(QLabel)]
assert on_screen(w, target)
other = PilotId('synthetic-career-03')
fixtures.diary_owner, fixtures.entries = other, (entry('d-1', 'm-1', 'A foreign secret.', other),)
w.navigate('MIS-01'); assert said(0) == 'The war diary is not available.' and links() == []
assert not any('foreign' in text for text in labels(w))
fixtures.diary_owner = owner
for state, expected in (('error', 'The war diary is not available.'), ('missing', 'The war diary is not available.'),
                        ('empty', 'No diary entry is linked to this mission.')):
    fixtures.diary_state = state; w.navigate('MIS-01'); assert said(0) == expected and links() == []
w.close()
''')


@needs_qt
def test_offscreen_narrow_mission_log_moves_the_counts_to_the_panel() -> None:
    _run_offscreen(_MISSION_LOG + '''
fixtures = Demo(); fixtures.log = [flight(owner, f'm-{n:02}', 28, (6, 0)) for n in range(9)]
hint = 'Claims are shown below for the selected mission.'
w = P0Window(fixtures); w.show(); w.navigate('MIS-01')
for width, hidden, beside in ((1440, False, True), (1200, False, False), (680, True, False)):
    w.resize(width, 700); settle(); view = table(w); log = w.page.findChild(MissionLog)
    assert [view.isColumnHidden(c) for c in range(6)] == [False] * 4 + [True, hidden]  # No durations here.
    assert next(l for l in w.page.findChildren(QLabel) if l.text() == hint).isVisible() is hidden
    left = view.mapTo(log, QPoint(0, 0)); right = log.panel.pos()
    assert (right.x() > left.x() + view.width() if beside else right.y() > left.y() + view.height())
    if beside: assert log.panel.width() == 350
    else: assert view.viewport().height() == 6 * 48 + 44  # With the band of the month.
    assert view.horizontalScrollBar().maximum() == 0 and picked(w) == 'm-00'
assert [view.columnWidth(c) for c in (0, 1, 3)] == [72, 56, 96]
w.close()
''')


# Findings of the first review of the Operations Room.

def test_excerpt_survives_leading_blanks_and_cuts_only_between_words() -> None:
    pytest.importorskip('woff.p0_desktop.formatting')
    from woff.p0_desktop.formatting import excerpt
    assert excerpt(' ' * 300 + 'The cloud lifted at noon.') == 'The cloud lifted at noon.'
    assert excerpt('\n\t ' * 200 + 'cloud ' * 100) == ('cloud ' * 46).rstrip() + '…'
    assert excerpt(' ' * 500) == '' and excerpt('') == ''
    assert excerpt('x' * 400) == 'x' * 280 + '…'


_DIARY = _MISSION_LOG + '''
from woff.ui_contracts import DiaryEntryId, DiaryEntryView
def entry(name, mission, narrative):
    return DiaryEntryView(DiaryEntryId(name), owner, FieldValue.known(MissionId(mission)),
                          FieldValue.known(datetime(1917, 4, 17, 6, 10, tzinfo=timezone.utc)), FieldValue.known(narrative))
class Diary(Demo):
    entries = ()
    def snapshot(self, screen, career_id, state='ready'):
        case, value = super().snapshot(screen, career_id, state)
        if screen == 'JRN-01' and value.envelope.state is ScreenState.READY:
            value = replace(value, entries=tuple(self.entries))
        return case, value
'''


@needs_qt
def test_offscreen_panel_never_mixes_two_missions_even_when_it_fails() -> None:
    _run_offscreen(_DIARY + '''
from woff.p0_desktop import missions as log_module
fixtures = Diary()
fixtures.log = [flight(owner, 'm-1', 17, (6, 10), 'First patrol'), flight(owner, 'm-2', 16, (6, 10), 'Second patrol')]
fixtures.entries = (entry('d-1', 'm-1', 'Words of the first.'), entry('d-2', 'm-2', ' ' * 300 + 'Words of the second.'))
w = P0Window(fixtures); w.show(); w.resize(1440, 900); w.navigate('MIS-01'); settle()
assert 'Words of the first.' in panel(w)
table(w).selectRow(1); settle()
assert 'Second patrol' in panel(w) and 'Words of the second.' in panel(w) and 'Words of the first.' not in panel(w)
for name in ('excerpt', 'moment_text'):  # Whatever part fails, nothing of the first mission stays.
    table(w).selectRow(0); settle(); assert 'Words of the first.' in panel(w)
    original = getattr(log_module, name)
    def broken(*args): raise RuntimeError('synthetic failure')
    setattr(log_module, name, broken); table(w).selectRow(1); settle(); setattr(log_module, name, original)
    box = w.page.findChild(MissionLog).panel
    assert not any('first' in l.text().lower() for l in box.findChildren(QLabel)), panel(w)
    assert 'First' not in box.accessibleName() and w._mission_id.value == 'm-2'
    assert not [b for b in box.findChildren(QPushButton) if b.isVisibleTo(w)]
w.close()
''')


@needs_qt
@pytest.mark.parametrize('scale', ('1', '2'))
def test_offscreen_words_longer_than_a_column_break_and_stay_exact(scale: str) -> None:
    _run_offscreen(_DIARY + '''
from PySide6.QtGui import QTextDocument
name = 'Maximilian Featherstonehaugh Schwarzkoppen'
word = 'Reconnaissanceballoonescortoverthefrontline'; assert len(word) > 40
known = FieldValue.known
class Long(Diary):
    """Fictional records whose words are wider than any column."""
    def snapshot(self, screen, career_id, state='ready'):
        case, value = super().snapshot(screen, career_id, state)
        if value.envelope.state is not ScreenState.READY: return case, value
        if screen in ('OPR-01', 'DOS-01'):
            value = replace(value, pilot=replace(value.pilot, display_name=known(name),
                            squadron_label=known(word), status=known(word)))
        elif screen == 'SQD-01':
            value = replace(value, squadron=replace(value.squadron, display_name=known(word)), members=tuple(
                replace(m, display_name=known(word), role=known(word)) for m in value.members))
        elif screen == 'RPT-01':
            value = replace(value, reports=tuple(replace(r, title=known(word), summary=known(word * 3))
                                                 for r in value.reports))
        return case, value
fixtures = Long()
fixtures.log = fixtures.recent = [flight(owner, 'm-1', 17, (6, 10), word, result=word)]
fixtures.entries = (entry('d-1', 'm-1', f'{word * 3} over the lines.'),)
w = P0Window(fixtures); w.show(); settle()
for size in ((680, 520), (760, 600), (1000, 700), (1440, 900)):
    w.resize(*size); settle(); assert w.size().toTuple() == size
    for screen in w.nav_buttons:
        w.navigate(screen); settle()
        view = w.scroll_area.viewport().width()
        assert w.page.width() <= view and w.page.minimumSizeHint().width() <= view, (size, screen)
        for label in w.page.findChildren(QLabel):
            if not label.text() or not label.isVisible(): continue
            where = (size, screen, label.text()); label.grab()
            left = label.mapTo(w.page, QPoint(0, 0)).x()
            assert left >= 0 and left + label.width() <= view, where
            assert label.height() >= label.heightForWidth(label.width()), where
            document = label.findChild(QTextDocument)
            if document is None: continue
            assert document.size().width() <= label.width(), (where, document.size(), label.size())
            assert document.size().height() <= label.height(), (where, document.size(), label.size())
            label.setSelection(0, len(label.text()))
            assert label.selectedText() == label.text() and label.text().isprintable()
        shown = labels(w)
        if screen in ('OPR-01', 'DOS-01'): assert name in shown and word in shown
        if screen == 'MIS-01': assert f'{word * 3} over the lines.' in shown and word in shown
w.close()
''', scale)


@needs_qt
@pytest.mark.parametrize('reason', ('source_unavailable', 'snapshot_expired'))
def test_offscreen_retained_log_never_shows_another_mission_as_the_requested_one(reason: str) -> None:
    _run_offscreen(_MISSION_LOG + _STATE_CASES + f'reason = {reason!r}' + '''
class Retained(Demo):
    """The last safe log of a source that no longer answers."""
    def snapshot(self, screen, career_id, state='ready'):
        case, value = super().snapshot(screen, career_id, state)
        if screen == 'MIS-01':
            value = replace(value, envelope=replace(value.envelope, state=ScreenState.STALE_OR_UNAVAILABLE,
                reason=SnapshotReason(reason), warnings=(Warning(WarningCode(reason)),),
                freshness=Freshness.STALE if reason == 'snapshot_expired' else Freshness.UNKNOWN))
        return case, value
spoken = listen()
fixtures = Retained(); fixtures.recent = (flight(owner, 'm-9', 17, (6, 10)),)
fixtures.log = [flight(owner, 'm-1', 17, (6, 10)), flight(owner, 'm-2', 17, (6, 10))]
w = P0Window(fixtures); w.show(); w.activateWindow(); settle()
button(w, 'Open mission').click(); settle()
assert picked(w) is None and panel(w) == ['Select a mission to see its details.']
said = [l.text() for l in notice(w).findChildren(QLabel) if l.text()]
assert said[:2] == ['Mission not found in the log', 'The overview lists it, but this log does not.']
# The age of the log is still told, once each.
assert ('This is an older record.' if reason == 'snapshot_expired' else 'Mission log not available.') in said
assert w.current_snapshot.envelope.warnings[0].message in said and 'Observed 1 Jan 2026, 11:59 UTC.' in said
assert len(set(said)) == len(said) and w.heading.hasFocus() and len(spoken) == 1
button(w, 'View data status')
# A present ID is still opened, and an ordinary visit keeps the state notice.
fixtures.recent = (fixtures.log[1],); w.navigate('OPR-01'); button(w, 'Open mission').click(); settle()
assert picked(w) == 'm-2' and table(w).hasFocus()
assert 'Mission not found in the log' not in labels(w)
w.close()
''')


@needs_qt
def test_offscreen_empty_views_show_only_the_supplied_identity() -> None:
    _run_offscreen('''
_, ready = FixturePresentation().snapshot('OPR-01', FixturePresentation().careers[0].pilot_id)
class Counted(FixturePresentation):
    """An empty view whose contract still carries statistics."""
    def snapshot(self, screen, career_id, state='ready'):
        case, value = super().snapshot(screen, career_id, state)
        if screen in ('OPR-01', 'DOS-01') and state == 'empty': value = replace(value, statistics=ready.statistics)
        return case, value
w = P0Window(Counted()); w.show(); settle()
for screen in ('OPR-01', 'DOS-01'):
    w.navigate(screen); w.set_fixture_state('empty'); settle()
    assert w.current_snapshot.statistics is not None
    assert 'Career identity' in labels(w) and not w.page.findChildren(QFrame, 'panel'), screen
    assert 'Flight time' not in labels(w)
w.close()
''')


@needs_qt
def test_offscreen_resizing_keeps_the_selected_row_on_screen() -> None:
    _run_offscreen(_MISSION_LOG + '''
fixtures = Demo(); fixtures.log = [flight(owner, f'm-{n:04}', 28, (6, 0)) for n in range(2000)]
w = P0Window(fixtures); w.show(); w.resize(1440, 900); w.navigate('MIS-01'); settle()
def inside(): return table(w).viewport().rect().contains(table(w).visualRect(table(w).currentIndex()))
table(w).select(MissionId('m-1999')); table(w).show_selected(); settle(); assert inside() and row_on_screen(w)
for size in ((680, 520), (1440, 900), (1000, 700), (1200, 850), (760, 600), (1440, 520), (1440, 900)):
    w.resize(*size); settle()
    assert picked(w) == 'm-1999' and inside() and row_on_screen(w), size
# A row that the reader scrolled away from does not pull the view back.
table(w).verticalScrollBar().setValue(0); settle(); w.resize(680, 520); settle()
assert table(w).verticalScrollBar().value() == 0 and w.scroll_area.verticalScrollBar().value() == 0
w.close()
''')


@needs_qt
@pytest.mark.parametrize('width', (1440, 680))
def test_offscreen_cells_stay_on_one_line_with_whole_short_words(width: int) -> None:
    _run_offscreen(_MISSION_LOG + f'width = {width}' + '''
from PySide6.QtGui import QFontMetrics
from woff.p0_desktop import missions as log_module
drawn = []
class Recorder(QFontMetrics):
    def elidedText(self, text, *rest):
        fitted = super().elidedText(text, *rest); drawn.append((text, fitted)); return fitted
log_module.QFontMetrics = Recorder
def gap(name): return FieldValue.unavailable(UnavailableReason(name))
title = 'Dawn patrol\\nover the fictional lines\\r\\nand the synthetic river'
reasons = {'source_conflict': 'Unknown', 'unknown': 'Unknown', 'redacted': 'Hidden', 'not_supplied': 'N/A',
           'truncated': 'N/A', 'unreadable': 'N/A', 'unsupported': 'N/A'}
fixtures = Demo(); fixtures.log = [
    flight(owner, f'm-{n}', 17, (6, 10), title, result=gap(reason)) for n, reason in enumerate(reasons)]
w = P0Window(fixtures); w.show(); w.resize(width, 900); w.navigate('MIS-01'); settle()
view = table(w); model = view.model()
for row, short in enumerate(reasons.values()):
    drawn.clear(); view.selectRow(row); view.scrollTo(model.index(row, 0)); view.viewport().grab()
    assert (short, short) in drawn, (short, drawn)  # Whole, also in the selected weight.
    names = [fitted for text, fitted in drawn if text.startswith('Dawn')]
    assert names and all(name.endswith('…') and name.isprintable() for name in names), names
full = 'Unknown — source conflict'
result = model.index(0, 3)
assert result.data() == 'Unknown' and result.data(Qt.ItemDataRole.ToolTipRole) == full
assert result.data(Qt.ItemDataRole.AccessibleTextRole) == f'Result: {full}'
assert model.index(0, 2).data(Qt.ItemDataRole.ToolTipRole) == title
view.selectRow(0); assert full in panel(w) and title in panel(w)
w.close()
''')


def test_diary_leaves_out_only_the_date_that_its_margin_already_shows() -> None:
    pytest.importorskip('PySide6.QtWidgets')
    from datetime import datetime, timezone

    from woff.p0_desktop.diary import months, told
    from woff.ui_contracts import (
        DiaryEntryId,
        DiaryEntryView,
        FieldValue,
        MissionId,
        PilotId,
        UnavailableReason,
    )

    def entry(words: str, on: datetime | None = datetime(1917, 4, 17, tzinfo=timezone.utc)) -> DiaryEntryView:
        when = FieldValue.known(on) if on else FieldValue.unavailable(UnavailableReason.UNKNOWN)
        return DiaryEntryView(DiaryEntryId('d-1'), PilotId('p-1'), FieldValue.known(MissionId('m-1')), when,
                              FieldValue.known(words))
    assert told(entry('1917-04-17\nWe flew.\n\nI landed.')) == 'We flew.\n\nI landed.'
    for kept in ('1917-04-16\nWe flew.', '1917-04-17', 'On 1917-04-17\nwe flew.', 'We flew.\n1917-04-17'):
        assert told(entry(kept)) == kept
    assert told(entry('1917-04-17\nWe flew.', None)) == '1917-04-17\nWe flew.'
    march = datetime(1917, 3, 2, tzinfo=timezone.utc)
    groups = months([entry('a'), entry('b'), entry('c', march), entry('d', None)])
    assert [(m.name, len(m.entries)) for m in groups] == [('April 1917', 2), ('March 1917', 1), ('Date unknown', 1)]


def test_diary_stamps_only_what_headquarters_answered() -> None:
    pytest.importorskip('PySide6.QtWidgets')
    from types import SimpleNamespace
    from typing import Any

    from woff.p0_desktop.claims import stamps_of
    claims = [SimpleNamespace(mission_id=mission, confirmed=answer) for mission, answer in (
        ('m-1', True), ('m-1', True), ('m-1', False), ('m-2', None), (None, True))]
    book: Any = SimpleNamespace(claims=claims)
    assert stamps_of(book) == {
        'm-1': (('2 claims confirmed', 'confirmed'), ('Claim rejected', 'rejected'))}
    assert stamps_of(None) == {}


@needs_qt
@pytest.mark.parametrize('scale', ('1', '2'))
def test_offscreen_diary_is_one_sheet_and_its_months_lead_there(scale: str) -> None:
    _run_offscreen(_DIARY + '''
from datetime import timedelta
from woff.p0_desktop.diary import DiaryPage
def day(n):
    when = datetime(1917, 6, 28, 6, 10, tzinfo=timezone.utc) - timedelta(days=n)
    return replace(entry(f'd-{n:03}', f'm-{n}', f'{when:%Y-%m-%d}\\nWords of day {n}.'), occurred_at=FieldValue.known(when))
fixtures = Diary(); fixtures.entries = [day(0), replace(day(0), diary_entry_id=DiaryEntryId('d-same'))] + [day(n) for n in range(1, 80)]
w = P0Window(fixtures); w.show(); w.resize(1440, 900); w.navigate('JRN-01'); settle()
def page(): return w.page.findChild(DiaryPage)
def index(): return [b for b in page().findChildren(QPushButton) if b.objectName() == 'month']
def here(): return [b.text() for b in index() if b.property('here') == 'true']
shown = labels(w)
assert 'Your days, newest first.' in shown and shown.count('28') == 2, shown  # Once in June, once in May.
assert 'Words of day 0.' in shown and not any('1917-06' in line for line in shown)
assert [b.text() for b in index()] == ['June 1917', 'May 1917', 'April 1917']
assert [line for line in shown if line.endswith(' entries')] == ['29 entries', '31 entries', '21 entries']
assert here() == ['June 1917']
index()[2].click(); settle()  # April begins on the second page.
target = app.focusWidget()
assert 'Entries 51 to 81 of 81.' in labels(w) and target.accessibleName() == 'War Diary entry, 30 Apr 1917'
assert here() == ['April 1917'] and on_screen(w, target) and index()[2].isVisible()
bar = w.scroll_area.verticalScrollBar(); bar.setValue(0); settle(); assert here() == ['May 1917']
bar.setValue(bar.maximum()); settle(); assert here() == ['April 1917']
assert index()[0].visibleRegion().boundingRect().height() == index()[0].height()  # The list came along.
for size in ((1440, 900), (1000, 700), (680, 520)):
    w.resize(*size); w.navigate('JRN-01'); settle()
    assert w.scroll_area.horizontalScrollBar().maximum() == 0, size
    assert page().width() <= w.scroll_area.viewport().width(), size
    sheet = page().sheet
    for label in sheet.findChildren(QLabel):
        left = label.mapTo(sheet, label.rect().topLeft()).x()
        assert 0 <= left and left + label.width() <= sheet.width(), (size, label.text())
        if label.text() in ('28', 'Thursday'): assert left + label.width() <= sheet._margin + 12, (size, label.text())
        elif label.text().startswith('Words'):
            assert sheet._margin < left <= sheet._margin + 30 and label.width() > sheet.width() * .5, (size, label.geometry())
w.close()
''', scale)


@needs_qt
def test_offscreen_idle_window_does_not_keep_repainting() -> None:
    _run_offscreen('''
from PySide6.QtCore import QObject
class Paints(QObject):
    count = 0
    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Paint and isinstance(obj, QLabel): Paints.count += 1
        return False
paints = Paints(); app.installEventFilter(paints)
w = P0Window(); w.show()
for size in ((1440, 900), (680, 520)):
    w.resize(*size)
    for screen in w.nav_buttons:
        w.navigate(screen); QTest.qWait(120)
        Paints.count = 0; QTest.qWait(150)
        assert Paints.count <= len(w.findChildren(QLabel)), (size, screen, Paints.count)
''')


@pytest.mark.skipif(__import__('importlib').util.find_spec('PySide6') is None,
                    reason='Optional P0 toolkit unavailable')
def test_window_shows_a_stored_career_without_any_synthetic_wording(tmp_path: Path) -> None:
    sys.path.insert(0, str(ROOT / 'tests'))
    from career_database_support import OWNER, career_database, change
    from squadron_files_support import ace_file, period, picture_file, squadron_file
    path = career_database(tmp_path)
    change(path, "UPDATE pilots SET photo = '3' WHERE id = ?", OWNER)
    change(path, "INSERT INTO decorations (id, pilotId, name, date) VALUES ('d-2', ?, 'Fictional Star', '1917-04-03')",
           OWNER)
    picture_file(tmp_path, 'PilotPhotos/Britain/Pilot3.bmp', 247, 303)
    picture_file(tmp_path, 'Medals/(Britain) Fictional Cross.bmp', 82, 137)
    change(path, "UPDATE squad_members SET medals = 'Fictional Garter' || char(10) || 'Fictional Cross' WHERE id = 'w-1'")
    picture_file(tmp_path, 'line.bmp', 2000, 1)
    picture_file(tmp_path, 'strip.bmp', 2000, 15)
    ace_file(tmp_path)
    picture_file(tmp_path, 'Squadrons/Cedar Squadron.bmp')
    picture_file(tmp_path, 'Aces/Alder.bmp')
    (tmp_path / 'Aces' / 'Alder.txt').write_text('Alder\nTestland\n\nA quiet life.')
    squadron_file(tmp_path, 'Cedar Squadron.txt', [period(
        ('01', '04', '1917'), ('05', '04', '1917'), short='Cedar Squadron')])
    picture_file(tmp_path, 'Squadrons/Birch-7.bmp')
    squadron_file(tmp_path, 'Birch-7.txt', [period(
        ('01', '04', '1917'), ('05', '04', '1917'), short='7 Birch'), period(
        ('01', '03', '1917'), ('31', '03', '1917'), short='7 Alder')])
    code = '''
import sys
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from woff.career_queries import CareerQueries
from pathlib import Path
from woff.p0_desktop.window import P0Window
from woff.pilot_pictures import PilotPictures
from woff.squadron_history import SquadronHistory
from woff_desktop import DatabasePresentation
from woff_query import connect_db
app = QApplication([])
w = P0Window(live=DatabasePresentation(CareerQueries(lambda: connect_db(sys.argv[1])),
                                       SquadronHistory(Path(sys.argv[1]).parent),
                                       PilotPictures(Path(sys.argv[1]).parent)))
w.show(); app.processEvents()
def said():
    app.processEvents()
    return [l.text() for l in w.findChildren(QLabel) if l.isVisibleTo(w)]
from woff.p0_desktop.squadron import ManCard
from woff.p0_desktop.widgets import GamePicture
assert 'ynthetic' not in w.windowTitle() + w.career.accessibleName() and not w.state_picker.isVisible()
wanted = {
    'OPR-01': ('Balloon Busting', '1 h 44 min'),
    'DOS-01': ('Fictional Aster', 'Fictional Cross, 2 Apr 1917', 'Fictional Star, 3 Apr 1917'),
    'MIS-01': ('The balloon came down.',),
    'SQD-01': ('In your career', 'Historical pilots of the squadron', 'Captain',
               'Squadron history', 'Base: Cedar Field, Test Sector. Aircraft: Scout A, Scout B.',
               '1 victory', '2 victories', 'The men of Cedar Squadron in April 1917.', '3 April 1917'),
    'JRN-01': ('3 entries', '3', 'Tuesday', 'Balloon Busting', 'Claim confirmed', 'Career event'),
    'RPT-01': ('Missions by aircraft', 'Fictional Scout', '1 h 44 min', 'Missions by type', 'Balloon Busting',
               'How the missions ended', 'Completed', 'Claims confirmed', 'Without a decision', '100%'),
    'SYS-01': ('2 careers stored.',),
}
for career in range(2):
    w.career.setCurrentIndex(career)
    for screen, phrases in wanted.items():
        w.navigate(screen)
        shown = said()
        assert not any('ynthetic' in line or 'P0' in line for line in shown), (screen, shown)
        # How the data was read matters to nobody who plays; only the data status tells it.
        technical = ('Observed', 'Partial record', 'Complete record', 'unavailable;', 'source', 'files', 'imported')
        assert screen == 'SYS-01' or not any(word in line for word in technical for line in shown), (screen, shown)
        assert screen == 'SYS-01' or not [b for b in w.page.findChildren(QPushButton) if b.text() == 'View data status']
        if career == 0:
            assert all(phrase in shown for phrase in phrases), (screen, shown)
            assert 'In memoriam' not in shown
            assert screen != 'SQD-01' or 'Page of Fictional Birch' in [b.accessibleName() for b in w.page.findChildren(QPushButton)]
        elif screen == 'RPT-01':
            assert 'No reports yet.' in shown and 'Missions by aircraft' not in shown
        elif screen == 'DOS-01':
            assert {'In memoriam', 'Gone west.', '0 missions, 0 min of flight, 0 confirmed victories.'} <= set(shown), shown
        elif screen not in ('RPT-01', 'SYS-01', 'DOS-01'):
            # Both careers have a squadron list; only its titles are the same.
            assert not any(phrase in shown for phrase in phrases if phrase not in ('In your career', 'Squadron history')), (screen, shown)
        if (career, screen) == (1, 'SQD-01'):
            assert 'No companions recorded.' in shown and 'Deceased' in shown
        elif screen == 'SQD-01':
            size = w.size()
            for width in (640, 1400):  # The parts of a person stay together and inside the page.
                w.resize(width, 900); said()
                men = {man.accessibleName(): man for man in w.page.findChildren(ManCard)}
                own, birch, alder = (men[f'Fictional {name}'] for name in ('Aster', 'Birch', 'Alder'))
                assert birch.accessibleDescription() == (
                    'Companion in your career. In Service. Born 1 Jan 1890. Medals: Fictional Garter, Fictional Cross.')
                pinned = lambda man: [p.toolTip() for p in man.findChildren(GamePicture) if p.toolTip()]
                assert [pinned(man) for man in (own, birch, alder)] == [['Fictional Cross'], ['Fictional Cross'], []]
                assert 'Fictional Garter' in said()  # The game has no picture of it.
                assert own.property('own') == 'true' and own.x() < birch.x() and own.y() == birch.y() < alder.y()
                assert all(0 <= man.x() and man.geometry().right() < man.parent().width() for man in men.values())
                assert w.scroll_area.horizontalScrollBar().maximum() == 0, width
            w.resize(size); said()
from woff.p0_desktop.squadron import SquadronHistory, SquadronRoster
from woff.p0_desktop.widgets import GamePicture
def medals_apart(): return [name for name in pictures() if name != 'Fictional Cross']
def shown_pictures(): return [p.accessibleName() for p in w.page.findChildren(GamePicture)
                        if not p.pixmap().isNull() and p.isVisibleTo(w)]
# The insignia of the ranks, which are the project's own, apart from the pictures of the game.
def insignia(): return sorted(name.removeprefix('Insignia of the rank ') for name in shown_pictures() if name.startswith('Insignia'))
def pictures(): return [name for name in shown_pictures() if not name.startswith('Insignia')]
# The dossier shows the photo chosen in the game and the medals it has a picture for.
w.career.setCurrentIndex(0); w.navigate('DOS-01')
assert 'Portrait unavailable' not in said() and pictures() == [
    'Portrait of Fictional Aster', 'Royal Flying Corps wings', 'Fictional Cross']
photo = w.page.findChildren(GamePicture)[0]
size = w.size()
for width in (640, 1400):
    w.resize(width, 900); said(); said()  # The page settles after the scroll area.
    assert (photo.width() < 200) == (width == 640) and w.scroll_area.horizontalScrollBar().maximum() == 0, width
w.resize(size); said()
# A medal opens the information card of the game, and closing returns to the same medal.
from PySide6.QtGui import QColor, QImage
from woff.p0_desktop.widgets import NameButton
def medals(): return {' '.join(b.text().split()): b for b in w.page.findChildren(NameButton) if b.isVisibleTo(w)}
assert medals() == {}  # Without a card, a medal is plain text.
folder = Path(sys.argv[1]).parent / 'Medals'
paper = QImage(922, 768, QImage.Format.Format_RGB32); paper.fill(QColor('navy'))
assert paper.save(str(folder / '(Britain) Fictional Star and Info.jpg'))
w.navigate('DOS-01'); shown = said()
assert list(medals()) == ['Fictional Star, 3 Apr 1917'] and 'Fictional Cross, 2 Apr 1917' in shown
star = medals()['Fictional Star, 3 Apr 1917']
assert star.accessibleName() == 'Information card of Fictional Star, 3 Apr 1917'
from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest
def light(): image = star.grab().toImage(); return sum(
    image.pixelColor(x, y).lightness() > 150 for x in range(image.width()) for y in range(image.height()))
w.scroll_area.ensureWidgetVisible(star); said()
QTest.mouseMove(w.heading, QPoint(1, 1)); said(); rest, place = light(), star.geometry()
QTest.mouseMove(star, star.rect().center()); said()
assert star.underMouse() and light() > rest * 1.15 and star.geometry() == place  # Bold, in the same place.
QTest.mouseMove(w.heading, QPoint(1, 1)); said(); assert light() == rest
star.click(); shown = said()
assert {'Fictional Star', 'Awarded on 3 Apr 1917.'} <= set(shown) and 'Decorations' not in shown
assert 'Career identity' not in shown and pictures() == ['Information card of Fictional Star']
assert app.focusWidget().accessibleName() == 'Fictional Star'
[card] = w.page.findChildren(GamePicture)
for width in (640, 1000, 1440):
    w.resize(width, 900); said(); said()
    edge = card.mapTo(w.page, card.rect().topRight()).x()
    assert (card.width() == 922) == (width == 1440) and edge < w.scroll_area.viewport().width(), width
    assert abs(card.width() / card.height() - 922 / 768) < 0.01 and w.scroll_area.horizontalScrollBar().maximum() == 0
w.resize(size); said()
def back(): return next(b for b in w.page.findChildren(QPushButton) if b.text() == 'Back to the dossier')
back().click(); assert 'Decorations' in said() and app.focusWidget() is medals()['Fictional Star, 3 Apr 1917']
app.focusWidget().click(); w.navigate('DOS-01'); assert 'Decorations' in said()  # Navigation closes it too.
medals()['Fictional Star, 3 Apr 1917'].click()
w.career.setCurrentIndex(1); assert 'No decorations.' in said() and 'Fictional Star' not in said()
w.career.setCurrentIndex(0); star = medals()['Fictional Star, 3 Apr 1917']
stored, sys.argv[1] = sys.argv[1], str(folder / 'missing.db')  # The record cannot be read at this moment.
star.click(); assert 'Pilot dossier not available' in said() and 'Fictional Star' not in said()
sys.argv[1] = stored; w.navigate('DOS-01'); star = medals()['Fictional Star, 3 Apr 1917']
(folder / '(Britain) Fictional Star and Info.jpg').unlink()
star.click(); assert 'No information card available.' in said() and pictures() == []
back().click(); assert 'Decorations' in said() and medals() == {} and w.heading.hasFocus()
w.career.setCurrentIndex(1); assert 'Portrait unavailable' in said() and pictures() == [
    "Prussian pilot's badge", "Military pilot's certificate"]
from PySide6.QtCore import QSize
from woff.p0_desktop.widgets import game_picture
for name in ('line.bmp', 'strip.bmp'):  # Too thin to be seen, the second only in the small box.
    line = Path(sys.argv[1]).with_name(name).read_bytes()
    assert game_picture(line, QSize(200, 250), 'Line', lambda draw: None) is None, name
# A historical pilot opens in place of the list, and closing returns to the same name.
w.career.setCurrentIndex(0); w.navigate('SQD-01'); said()
assert sorted(pictures()) == ['Emblem of Cedar Squadron', 'Fictional Cross', 'Fictional Cross']
assert insignia() == ['Captain']  # The nation of the historical pilot is invented.
[name] = w.page.findChild(SquadronRoster).names.values()
name.click(); shown = said()
assert app.focusWidget().accessibleName() == 'Profile of Fictional Alder' and pictures() == ['Photo of Fictional Alder']
assert {'Fictional Alder', 'Victories up to 3 Apr 1917', '2', 'A quiet life.'} <= set(shown)
assert 'In your career' not in shown and 'Partial record' not in shown
assert 'Rank' in shown
from PySide6.QtWidgets import QPushButton
[back] = [b for b in w.page.findChildren(QPushButton) if b.text() == 'Back to the squadron']
back.click(); assert 'In your career' in said() and app.focusWidget().text() == 'Fictional Alder'
app.focusWidget().click(); w.navigate('SQD-01'); assert 'In your career' in said()
size = w.size(); w.resize(800, 420); w.navigate('SQD-01'); said(); w.scroll_area.verticalScrollBar().setValue(0)
w._open_profile('TestAce1'); said(); bar = w.scroll_area.verticalScrollBar(); bar.setValue(bar.maximum()); assert bar.value()
w.navigate('SQD-01'); said(); assert w.scroll_area.verticalScrollBar().value() == 0 and w.heading.hasFocus()
w.resize(size); said()
# After a transfer the title goes with the emblem, although the Dossier still names the earlier squadron.
import sqlite3
def write(sql):
    db = sqlite3.connect(sys.argv[1]); db.execute(sql); db.commit(); db.close(); w.navigate('SQD-01')
def titles(): return [l.text() for l in w.page.findChildren(QLabel) if l.text() and l.text() == w.page.findChild(SquadronHistory).name]
write("UPDATE missions SET squadron = 'Cedar Squadron'"); assert titles() == ['Cedar Squadron']
write("UPDATE missions SET squadron = 'Birch-7'")
assert titles() == ['7 Birch in full'] and medals_apart() == ['Emblem of 7 Birch in full'], (titles(), pictures())
# The name of any day and the name of the file are all the same squadron, also after it was renamed.
for same in ('7  BIRCH', 'Birch-7', '7 Birch in full', '7 Alder', '7 Alder in full'):
    write(f"UPDATE pilots SET squadron = '{same}' WHERE id = 'career-aster-1'"); assert titles() == [same]
write("UPDATE pilots SET squadron = 'Cedar Squadron' WHERE id = 'career-aster-1'")
write("UPDATE missions SET squadron = 'Elm-3'")  # Without a file of the game there is no other name to show.
assert titles() == ['Cedar Squadron'] and medals_apart() == []
write("UPDATE missions SET squadron = NULL"); assert titles() == ['Cedar Squadron']
w._open_profile('TestAce1'); w.career.setCurrentIndex(1); assert 'In your career' in said()
from woff.p0_desktop.formatting import RosterRow
long_name = 'Fictional Bartholomew Freiherr von Aldersleben'
roster = SquadronRoster([RosterRow(long_name, 'Captain', '1', 'Historical pilot.', 'id')], [], print)
wrapped = roster.names['id']; assert '\\n' in wrapped.text() and wrapped.text().split() == long_name.split()
assert wrapped.sizeHint().width() <= roster.findChild(ManCard).photo.width()
assert long_name in roster.names['id'].accessibleName()
# The name looks like plain text until the pointer is on it, then turns bold in the same place.
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QTest
def ink(widget):
    image = w.grab(QRect(widget.mapTo(w, QPoint(0, 0)), widget.size())).toImage()
    paper = image.pixelColor(image.width() - 1, 0).lightness()
    rows = [sum(image.pixelColor(x, y).lightness() < paper - 60 for x in range(image.width()))
            for y in range(image.height())]
    return sum(rows), max(rows) / image.width()
w.career.setCurrentIndex(0); w.navigate('SQD-01'); w.heading.setFocus(); said()
[name] = w.page.findChild(SquadronRoster).names.values()
w.scroll_area.ensureWidgetVisible(name); QTest.mouseMove(w.heading, QPoint(1, 1)); said()
(rest, line), place = ink(name), name.geometry()
assert line < 0.8, 'the name is underlined'
QTest.mouseMove(name, name.rect().center()); said()
assert name.underMouse() and ink(name)[0] > rest * 1.15 and name.geometry() == place, (name.underMouse(), ink(name)[0], rest, name.geometry(), place, name.font().toString())
bold = name.font(); bold.setBold(True)
from PySide6.QtGui import QFontMetrics
assert name.width() >= QFontMetrics(bold).horizontalAdvance(name.text()) + 6  # Not cut by its own ring.
assert name.cursor().shape() == Qt.CursorShape.PointingHandCursor
QTest.mouseMove(w.heading, QPoint(1, 1)); said(); assert ink(name)[0] == rest
w.career.setCurrentIndex(1)
w._open_profile('Unknown'); assert 'In your career' in said()
w.navigate('DOS-01'); assert 'No decorations.' in said()
w.navigate('MIS-01'); assert 'No missions recorded.' in said()
w.career.setCurrentIndex(0); w.navigate('OPR-01')
w._open_mission(w.current_snapshot.recent_missions[1].mission_id)
assert w.destination == 'MIS-01' and 'Escort' in said()
# A mission opens its full report in place of the log, and closing returns to the same mission.
from woff.ui_contracts import MissionId
def buttons(): return {b.text(): b for b in w.page.findChildren(QPushButton) if b.isVisibleTo(w)}
w._open_mission(MissionId('m-1')); said(); buttons()['Open mission report'].click(); shown = said()
assert app.focusWidget().accessibleName() == 'Mission report: Dawn Patrol, 1 Apr 1917 at 06:30'
assert {'Not recorded', '40 min', '1 claim, 1 confirmed', 'Confirmed', 'The dawn was quiet.',
        'No report recorded.'} <= set(shown) and 'Escort' not in shown
assert 'Later mission' in buttons() and 'Earlier mission' not in buttons()
size = w.size()
for width in (680, 1440):
    w.resize(width, 900); said(); said(); assert w.scroll_area.horizontalScrollBar().maximum() == 0, width
w.resize(size); said()
assert 'Flew with you' not in shown  # The game's file of this flight was not read.
import sqlite3
db = sqlite3.connect(sys.argv[1])
db.execute("INSERT INTO mission_companions VALUES ('1917-04-01', '06:30', 'Fictional Scout', '', 0, 'Fictional Cedar', NULL)")
db.commit()
w._open_report(MissionId('m-1')); shown = said()
assert {'Flew with you', 'Fictional Cedar'} <= set(shown)
assert any(label.accessibleName() == 'Fictional Cedar: Not recorded' for label in w.page.findChildren(QLabel))
for width in (680, 1440):
    w.resize(width, 900); said(); said(); assert w.scroll_area.horizontalScrollBar().maximum() == 0, width
w.resize(size); said()
assert not {'Your orders', 'Planned route'} & set(shown)
flight = "'1917-04-01', '06:30', 'Fictional Scout', ''"
db.execute(f"INSERT INTO mission_plans VALUES ({flight}, 'Fictional orders. {'Hold the line. ' * 30}', 'Sleet')")
for place, (kind, height, stay) in enumerate((
        ('SearchIntercept', 400, None), ('Loiter', 1500, 81), ('Turn', None, None), ('Altitude', 0, None), ('Unheard', 9, None), ('Landing', 300, None))):
    db.execute(f"INSERT INTO mission_route_points VALUES ({flight}, {place}, ?, ?, ?, NULL, NULL)", (kind, height, stay))
db.commit(); w._open_report(MissionId('m-1')); shown = said()
assert {'1 Apr 1917 at 06:30. Sleet', 'Your orders', 'Planned route', 'Look for enemy aircraft', '1,310 ft (400 m)',
        'Patrol the area for 1 h 21 min', '4,920 ft (1,500 m)', 'Change course', 'Change height', 'Land'} <= set(shown), shown
assert not any('Unheard' in line or '300 m' in line or '(0 m)' in line for line in shown)
for width in (680, 1440):
    w.resize(width, 900); said(); said(); assert w.scroll_area.horizontalScrollBar().maximum() == 0, width
w.resize(size); said()
for table in ('mission_companions', 'mission_plans', 'mission_route_points'): db.execute(f'DELETE FROM {table}')
db.commit(); db.close()
buttons()['Later mission'].click(); shown = said()
assert {'Escort', '1 claim', 'No decision yet', 'No diary entry is linked to this mission.'} <= set(shown)
assert {'Later mission', 'Earlier mission'} <= set(buttons()) and 'Open diary entry' not in buttons()
buttons()['Later mission'].click(); shown = said()
assert 'No claims' in shown and 'Claims from this mission' not in shown and 'Later mission' not in buttons()
buttons()['Back to the mission log'].click(); said()
table = w._mission_table(); assert table.hasFocus() and table.mission(table.selected_row()).mission_id.value == 'm-3'
read, w._live.mission_report = w._live.mission_report, lambda career, mission: None
buttons()['Open mission report'].click()
assert 'The report could not be read. Your records were not changed.' in said()
w._live.mission_report = read
w._open_report(MissionId('gone')); shown = said()
assert w._mission_table() is not None and any('Mission not found' in line for line in shown), shown
w._select_mission(MissionId('m-3'))
w.navigate('MIS-01'); assert w._mission_table() is not None  # Navigation closes it too.
buttons()['Open mission report'].click(); buttons()['Open diary entry'].click()
assert w.destination == 'JRN-01' and 'The balloon came down.' in said()
w.navigate('MIS-01'); buttons()['Open mission report'].click()
w.career.setCurrentIndex(1); assert 'No missions recorded.' in said(); w.career.setCurrentIndex(0)
# A long diary opens page by page, and a link lands on the page of its entry.
import sqlite3
from PySide6.QtWidgets import QPushButton
db = sqlite3.connect(sys.argv[1])
db.executemany("INSERT INTO diary_entries VALUES (?, 'career-aster-1', NULL, '1917-03-01', ?)",
               [(f'old-{n:03}', f'Old day {n:03}.') for n in range(60)])
db.execute("UPDATE missions SET time = '' WHERE id = 'm-3'")
db.commit(); db.close()
left_out = '1 recorded mission has no complete date and time, so the mission log cannot list it.'
w.navigate('OPR-01'); assert left_out in said() and 'No recent mission in this overview' in said()
w.navigate('DOS-01'); assert 'Latest mission' not in said()
w.navigate('MIS-01'); assert left_out in said()
from woff.career_views import CareerNotes
read, w._live.notes = w._live.notes, lambda career: CareerNotes(None, None, None)  # The count cannot be read.
for screen in ('OPR-01', 'MIS-01'):
    w.navigate(screen); assert 'Some recorded missions cannot be listed.' in said(), screen
w._live.notes = read
def press(label): next(b for b in w.page.findChildren(QPushButton) if b.text() == label).click()
w.navigate('JRN-01'); assert 'Entries 1 to 50 of 63.' in said() and 'Old day 046.' in said()
assert 'Old day 047.' not in said()
press('Next entries'); assert 'Entries 51 to 63 of 63.' in said() and 'Old day 047.' in said()
assert w.heading.hasFocus() and w.scroll_area.verticalScrollBar().value() == 0
press('Previous entries'); assert 'Entries 1 to 50 of 63.' in said()
from woff.ui_contracts import DiaryEntryId
w._open_diary_entry(DiaryEntryId('old-059')); assert 'Old day 059.' in said()
w.career.setCurrentIndex(1); w.career.setCurrentIndex(0); assert 'Entries 1 to 50 of 63.' in said()
w.close()
'''
    result = subprocess.run([sys.executable, '-c', code, str(path)], cwd=ROOT,
                            env=dict(os.environ, QT_QPA_PLATFORM='offscreen', QT_SCALE_FACTOR='1'),
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
