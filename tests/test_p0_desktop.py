"""Behavioral and structural checks for the synthetic desktop milestone."""
from __future__ import annotations

import ast
from dataclasses import FrozenInstanceError
from pathlib import Path
import os
import subprocess
import sys

import pytest

from woff.p0_desktop.fixtures import FixturePresentation, SCREENS, ReportsView
from woff.ui_contracts import (
    MissionsSnapshot, OperationsSnapshot, PilotDossierSnapshot, PilotId,
    ScreenState, UnavailableReason,
)

ROOT = Path(__file__).resolve().parents[1]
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
from PySide6.QtGui import QFontDatabase
serif = ['Source Serif 4', 'Georgia', 'serif']
assert w.heading.font().families() == serif[0 if QFontDatabase.hasFamily(serif[0]) else 1:]
for screen in w.nav_buttons:
    for state in ('ready', 'loading', 'empty', 'missing', 'stale/unavailable', 'error'):
        w.navigate(screen); w.set_fixture_state(state); settle()
        for label in w.findChildren(QLabel):
            if label.objectName() == 'paper': assert size(label) == 16
            if label.objectName() == 'muted': assert size(label) == 14
            if not label.text(): continue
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
for raw, expected in (('Germany', 'Germany, service unknown'), ('France', 'France, service unknown'),
                      ('RFC', 'Royal Flying Corps (RFC)'), ('RNAS', 'Royal Naval Air Service (RNAS)'),
                      ('RAF', 'Royal Air Force (RAF)'), ('', 'Unknown'),
                      ('Atlantis', 'Not available — unsupported')):
    def change(value, raw=raw):
        return replace(value, pilot=replace(value.pilot,
            affiliation=FieldValue.known(NationService(raw).presentation())))
    w = P0Window(Altered(change)); w.show(); w.navigate('DOS-01'); settle()
    assert any(text.endswith(expected) for text in labels(w)), (raw, labels(w))
    assert not any('None' in text for text in labels(w))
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
@pytest.mark.parametrize('width', (680, 760, 1000))
@pytest.mark.parametrize('length', (21, 32, 48))
def test_offscreen_long_homonyms_keep_their_slot_in_the_closed_selector(length: int, width: int) -> None:
    _run_offscreen(f'length, width = {length}, {width}' + '''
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
assert needed > selector.width() and view.viewport().width() >= needed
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
    assert len(colors) == 21 and dict(ui_theme.COLORS) == colors
    sizes = {name: int(value) for name, value in
             re.findall(r'`((?:space|radius|border|elevation)\.[a-z0-9.]+)=(\d+)`', documented)}
    assert len(sizes) == 16
    assert sizes.items() <= ui_theme.SIZES.items()
    assert {'size.control': 40, 'size.nav': 44, 'size.row': 48,
            'border.marker': 3}.items() <= ui_theme.SIZES.items()
    kinds = {name: tuple(map(int, rest)) for name, *rest in
             re.findall(r'^\| `(type\.[a-z0-9-]+)` \| (\d+) / (\d+) \| (\d+)', documented, re.M)}
    assert len(kinds) == 8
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
               'Simulator slot: WoFF Pilot 2', 'Portrait of Synthetic Pilot Aster'):
    assert spoken().count(phrase) == 1, phrase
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
