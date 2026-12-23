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
             if button.text() == 'Retry fixture view')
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
career_label = next(label for label in w.findChildren(QLabel) if label.text() == 'CAREER')
assert career_label.objectName() == 'muted'
w.set_fixture_state('error'); app.processEvents()
failure_message = w.current_snapshot.envelope.failure.message
notice = next(frame for frame in w.findChildren(QFrame) if frame.objectName() == 'notice')
assert [label.text() for label in notice.findChildren(QLabel)].count(failure_message) == 1
retry = next(button for button in w.findChildren(QPushButton)
             if button.text() == 'Retry fixture view')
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
        if isinstance(value, OperationsSnapshot) and value.pilot and value.statistics:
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
retry = button(w, 'Retry fixture view'); retry.setFocus(); seen.clear()
QTest.keyClick(retry, Qt.Key.Key_Space); settle()
assert w.current_snapshot.envelope.state is ScreenState.READY
assert w.heading.hasFocus(), app.focusWidget()
assert all(item in (None, w.heading) for item in seen), seen
w.set_fixture_state('error'); settle()
w.skip.setFocus(); button(w, 'Retry fixture view').click(); settle()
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
w.set_fixture_state('error'); settle(); button(w, 'Retry fixture view').click(); settle()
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
retry = button(w, 'Retry fixture view'); retry.setFocus(); seen.clear(); retry.click(); settle()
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
for state, word in (('loading', 'Loading'), ('empty', 'Empty'), ('missing', 'Missing'),
                    ('stale/unavailable', 'Unavailable'), ('error', 'Error')):
    spoken.clear(); w.set_fixture_state(state); settle()
    assert len(spoken) == 1, (state, spoken)
    message = spoken[0][0]
    assert message.startswith(f'Missions. {word}. '), message
    box = notice(w)
    assert box.accessibleName().startswith(f'{word}. ')
    for label in box.findChildren(QLabel):
        if label.objectName() == 'noticeText': assert label.text() in message
        if label.objectName() == 'noticeText': assert label.text() in box.accessibleName()
spoken.clear(); button(w, 'Retry fixture view').click(); settle(); assert spoken == []
w.career.setCurrentIndex(1); settle()  # A missing career speaks after focus arrives.
assert len(spoken) == 1 and 'Missing' in spoken[0][0] and spoken[0][1] is w.heading
w.close()
''')


@needs_qt
def test_offscreen_images_follow_the_device_pixel_ratio() -> None:
    _run_offscreen('''
w = P0Window(); w.show(); w.resize(680, 520); w.navigate('DOS-01'); settle()
def portrait(): return next(l for l in w.findChildren(QLabel) if l.accessibleName().startswith('Portrait'))
def check(ratio):
    for label, box in ((w.brand_symbol, (24, 24)), (portrait(), (140, 175))):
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
assert button(w, 'Retry fixture view').icon().availableSizes()[0].width() == 30
w.devicePixelRatioF = lambda: 1.0
app.sendEvent(w, QEvent(QEvent.Type.ScreenChangeInternal))
assert icon.pixmap().devicePixelRatio() == 1.0 and icon.pixmap().width() == 20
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
    source = Path(f'woff/assets/ui/icons/ui_state_{icon}_20_regular.svg').read_text(encoding='utf-8')
    image = QImage(20, 20, QImage.Format.Format_ARGB32_Premultiplied); image.fill(0)
    painter = QPainter(image)
    QSvgRenderer(QByteArray(source.replace('currentColor', color).encode())).render(painter)
    painter.end()
    return image
w = P0Window(); w.show(); settle(); w.navigate('MIS-01')
for state, color, icon, word in (
    ('loading', '#77afc2', 'information', 'Loading'), ('empty', '#77afc2', 'information', 'Empty'),
    ('missing', '#e0b65c', 'unavailable', 'Missing'),
    ('stale/unavailable', '#e0b65c', 'unavailable', 'Unavailable'),
    ('error', '#d97872', 'error', 'Error')):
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
for raw, nation, service in (('Germany', 'Germany', 'Unknown'), ('France', 'France', 'Unknown'),
                             ('RFC', 'Britain', 'RFC'), ('', 'Unknown', 'Unknown'),
                             ('Atlantis', 'Not available — unsupported', 'Unknown')):
    def change(value, raw=raw):
        return replace(value, pilot=replace(value.pilot,
            affiliation=FieldValue.known(NationService(raw).presentation())))
    w = P0Window(Altered(change)); w.show(); settle()
    text = next(t for t in labels(w) if 'Squadron:' in t)
    assert text.startswith(f'Nation: {nation} · Service: {service} · Squadron: '), text
    assert not any('None' in t for t in labels(w))
    w.close()
''')


@needs_qt
def test_offscreen_flight_time_is_readable_and_keeps_zero_and_unavailable() -> None:
    _run_offscreen('''
for value, expected in ((FieldValue.known(90), '1 h 30 min'), (FieldValue.known(0), '0 h 00 min'),
                        (FieldValue.known(65), '1 h 05 min'), (FieldValue.known(6000), '100 h 00 min'),
                        (FieldValue.unavailable(UnavailableReason.UNKNOWN), 'Unknown'),
                        (FieldValue.unavailable(UnavailableReason.NOT_SUPPLIED), 'Not available')):
    w = P0Window(Altered(lambda s, value=value: replace(s, statistics=replace(s.statistics, flight_minutes=value))))
    text = next(t for t in labels(w) if 'Flight time:' in t)
    assert text.endswith(f'Flight time: {expected}'), text
    assert w.current_snapshot.statistics.flight_minutes == value
''')


@needs_qt
def test_offscreen_operations_shows_the_supplied_latest_mission() -> None:
    _run_offscreen('''
absent = 'No recent mission supplied in this overview snapshot.'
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
assert '1917-04-09 · Returned' in text
assert 'Claims: 2 · Confirmed victories: Unknown' in text
assert absent in labels(P0Window())
''')


@needs_qt
def test_offscreen_selector_distinguishes_homonyms_and_keeps_stable_ids() -> None:
    _run_offscreen('''
w = P0Window(); w.show(); w.resize(680, 520); settle()
assert w.size().toTuple() == (680, 520)
texts = [w.career.itemText(index) for index in range(w.career.count())]
assert texts == ['Synthetic Pilot Aster · WoFF Pilot 2 · RFC · Synthetic Squadron Cedar',
                 'Synthetic Pilot Aster · WoFF Pilot 3 · RAF · Synthetic Squadron Cedar']
assert [w.career.itemData(i) for i in range(2)] == [c.pilot_id.value for c in w.fixtures.careers]
assert w.career.toolTip() == texts[0]
w.career.setCurrentIndex(1); assert w.career.toolTip() == texts[1]
w.close()
fixtures = FixturePresentation()
unknown = FieldValue.unavailable(UnavailableReason.UNKNOWN)
hidden = FieldValue.unavailable(UnavailableReason.REDACTED)
fixtures.careers = (replace(fixtures.careers[0], service=unknown, squadron=hidden), fixtures.careers[1])
assert P0Window(fixtures).career.itemText(0) == (
    'Synthetic Pilot Aster · WoFF Pilot 2 · Service: Unknown · Squadron: Hidden')
''')


@needs_qt
@pytest.mark.parametrize('width', (680, 760))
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
    full = f'{name} · {slot} · RFC · Synthetic Squadron Cedar'
    assert slot in shown, shown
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
