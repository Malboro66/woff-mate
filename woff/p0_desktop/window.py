"""Experimental Qt Widgets shell; no production service or mutable model imports."""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QByteArray, QCoreApplication, QEvent, QObject, QRectF, QSize, Qt
from PySide6.QtGui import (
    QAccessible, QAccessibleAnnouncementEvent, QFontDatabase, QFontMetrics, QIcon, QPainter, QPixmap, QResizeEvent,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFrame, QHBoxLayout, QLabel, QMainWindow,
    QPushButton, QScrollArea, QStyle, QStyleOptionComboBox, QStylePainter, QVBoxLayout, QWidget,
)

from ..nation import NationServicePresentation
from ..ui_contracts import (
    Completeness, FieldValue, MissionSummary, PilotId, ScreenState, SnapshotEnvelope,
    SnapshotReason, UnavailableReason, WarningCode,
)
from .fixtures import CareerOption, FixturePresentation, SCREENS, Snapshot, ReportsView

_ASSETS = Path(__file__).resolve().parents[1] / "assets/ui"
_EMPTY_MESSAGES = {
    "OPR-01": "No operations recorded in this synthetic view.",
    "DOS-01": "No pilot dossier entries recorded in this synthetic view.",
    "MIS-01": "No missions recorded in this synthetic view.",
    "SQD-01": "No squadron members recorded in this synthetic view.",
    "JRN-01": "No diary entries recorded in this synthetic view.",
    "RPT-01": "No reports recorded in this synthetic view.",
    "SYS-01": "No diagnostics recorded in this synthetic view.",
}
# Text on dark surfaces; state tokens color only the notice edge and its icon.
_ON_DARK = "#F4EFE2"
_CAREER_PARTS = Qt.ItemDataRole.UserRole + 1
_SHORT_NAME = 12  # Approximate characters of a name kept before the details shorten.
_INFO, _WARNING, _ERROR = "#77AFC2", "#E0B65C", "#D97872"
_PALETTE = """
QWidget { font-family: 'Segoe UI', 'Inter', sans-serif; font-size: 16px; }
QMainWindow, QWidget#shell { background: #18231F; color: #F4EFE2; }
QWidget#rail { background: #111614; border-right: 1px solid #46534C; }
QWidget#context { background: #26332D; border-bottom: 1px solid #46534C; }
QScrollArea, QScrollArea > QWidget > QWidget { background: #18231F; border: 0; }
QScrollArea { border: 2px solid #18231F; }
QScrollArea:focus { border-color: #F7F2E6; }
QLabel#brand { font-family: 'Source Serif 4', Georgia, serif; font-size: 19px; font-weight: bold; color: #F4EFE2; }
QLabel#heading { font-family: 'Source Serif 4', Georgia, serif; font-size: 28px; font-weight: bold; color: #F4EFE2;
  border: 2px solid #18231F; }
QLabel#heading:focus { border-color: #F7F2E6; }
QLabel#muted, QLabel#caption { color: #C2BCAF; font-size: 14px; }
QLabel#paper, QLabel#paperTitle { color: #201D18; background: #E7D8B8; }
QLabel#paperTitle { font-family: 'Source Serif 4', Georgia, serif; font-size: 19px; font-weight: bold; }
QFrame#card { background: #E7D8B8; border: 1px solid #A99A7C; border-radius: 6px; }
QFrame#notice { background: #26332D; border-left: 3px solid #77AFC2; }
QFrame#notice[tone="warning"] { border-left-color: #E0B65C; }
QFrame#notice[tone="error"] { border-left-color: #D97872; }
QLabel#noticeState { color: #F4EFE2; font-weight: 600; }
QLabel#noticeText { color: #F4EFE2; }
QPushButton, QComboBox { min-height: 40px; padding: 3px 10px; border-radius: 4px;
  border: 1px solid #46534C; background: #26332D; color: #F4EFE2; text-align: left; }
QComboBox QAbstractItemView { background: #26332D; color: #F4EFE2; }
QComboBox, QComboBox QAbstractItemView { selection-background-color: #C2A86B; selection-color: #18231F; }
QPushButton:hover, QComboBox:hover { border-color: #C2A86B; }
QPushButton:checked { border-left: 3px solid #C2A86B; padding-left: 8px; background: #334138; }
QPushButton:focus, QComboBox:focus { border: 2px solid #F7F2E6; padding: 2px 9px; background: #334138; }
QPushButton#skip { background: #18231F; }
"""


def _palette() -> str:
    # Fontconfig replaces an absent first family with a sans-serif face, so
    # headings would lose their serif before Georgia or serif is considered.
    if QFontDatabase.hasFamily("Source Serif 4"):
        return _PALETTE
    return _PALETTE.replace("'Source Serif 4', ", "")


def _svg_pixmap(path: Path, color: str, size: int, ratio: float) -> QPixmap:
    # #129 masters are immutable currentColor SVG. Resolve color in memory only.
    data = path.read_text(encoding="utf-8").replace("currentColor", color).encode()
    renderer = QSvgRenderer(QByteArray(data))
    if not renderer.isValid():
        raise ValueError("Invalid committed icon")
    pixmap = QPixmap(QSize(size, size) * ratio)
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pixmap


def _portrait_pixmap(path: Path, ratio: float) -> QPixmap:
    pixmap = QPixmap(str(path)).scaled(
        QSize(140, 176) * ratio, Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation)
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def _field_text(value: FieldValue) -> str:
    if value.value is not None:
        return str(value.value)
    reason = value.reason
    if reason is None:
        raise ValueError("Unavailable value requires a reason")
    return {
        UnavailableReason.UNKNOWN: "Unknown",
        UnavailableReason.REDACTED: "Hidden",
        UnavailableReason.SOURCE_CONFLICT: "Unknown — source conflict",
        UnavailableReason.TRUNCATED: "Not available — incomplete",
        UnavailableReason.UNREADABLE: "Not available — unreadable",
        UnavailableReason.UNSUPPORTED: "Not available — unsupported",
    }.get(reason, "Not available")


def _duration_text(minutes: FieldValue[int]) -> str:
    if minutes.value is None:
        return _field_text(minutes)
    return f"{minutes.value // 60} h {minutes.value % 60:02d} min"


def _affiliation_text(affiliation: FieldValue[NationServicePresentation]) -> str:
    """Name nation and service separately; a nation never stands in for a service."""
    value = affiliation.value
    if value is None:
        return f"Service: {_field_text(affiliation)}"
    nation = ("Not available — unsupported" if value.nation_state == "unsupported"
              else value.nation_label or "Unknown")
    return f"Nation: {nation} · Service: {value.service_label or 'Unknown'}"


def _career_parts(option: CareerOption) -> list[str]:
    """Name, slot and details; joined, they are the full identity of a career."""
    details = "".join(
        f" · {_field_text(field)}" if field.value is not None else f" · {name}: {_field_text(field)}"
        for name, field in (("Service", option.service), ("Squadron", option.squadron)))
    return [_field_text(option.display_name), f" · WoFF Pilot {_field_text(option.source_slot)}", details]


def _fit_career(parts: list[str], metrics: QFontMetrics, room: int) -> str:
    """Shorten the name first, then the details; the slot tells homonyms apart and stays whole."""
    name, slot, details = parts
    width = metrics.horizontalAdvance
    if width(name + slot + details) <= room:
        return name + slot + details
    # Details give way only once the name is down to a recognizable start.
    short = name if len(name) <= _SHORT_NAME else f"{name[:_SHORT_NAME]}…"
    free = room - width(slot)
    name = metrics.elidedText(name, Qt.TextElideMode.ElideRight,
                              max(0, min(free, max(free - width(details), width(short)))))
    details = metrics.elidedText(details, Qt.TextElideMode.ElideRight, max(0, free - width(name)))
    return name + slot + details


def _mission_lines(mission: MissionSummary) -> list[str]:
    return [
        f"{mission.occurred_at.value.date().isoformat() if mission.occurred_at.value else 'Unknown'} · {_field_text(mission.result)}",
        f"Claims: {_field_text(mission.claims)} · Confirmed victories: {_field_text(mission.confirmed_victories)}",
    ]


def _notice_style(envelope: SnapshotEnvelope) -> tuple[str, str, str, str]:
    """Visible state wording, QSS tone, token color and committed state icon."""
    if envelope.state is ScreenState.ERROR:
        return "Error", "error", _ERROR, "error"
    if envelope.state is ScreenState.LOADING:
        return "Loading", "info", _INFO, "information"
    if envelope.state is ScreenState.EMPTY:
        return "Empty", "info", _INFO, "information"
    if envelope.state is ScreenState.MISSING:
        if envelope.reason is SnapshotReason.CAREER_NOT_SELECTED:
            return "No career selected", "info", _INFO, "information"
        return "Missing", "warning", _WARNING, "unavailable"
    if envelope.state is ScreenState.STALE_OR_UNAVAILABLE:
        if envelope.reason is SnapshotReason.SNAPSHOT_EXPIRED:
            return "Stale", "warning", _WARNING, "stale"
        return "Unavailable", "warning", _WARNING, "unavailable"
    if {warning.code for warning in envelope.warnings} <= {WarningCode.REDACTED_FIELDS}:
        return "Information", "info", _INFO, "information"  # Deliberate, not a fault.
    word = "Partial record" if envelope.completeness is Completeness.PARTIAL else "Warning"
    return word, "warning", _WARNING, "partial"


def _line(text: str, paper: bool = False, title: bool = False) -> QLabel:
    label = QLabel(text)
    label.setObjectName("paperTitle" if title else "paper" if paper else "muted")
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


class _ElidedSelection(QObject):
    """Fit the closed career selector without hiding which homonym is selected."""

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() != QEvent.Type.Paint or not isinstance(obj, QComboBox):
            return False
        option = QStyleOptionComboBox()
        obj.initStyleOption(option)
        painter = QStylePainter(obj)
        painter.drawComplexControl(QStyle.ComplexControl.CC_ComboBox, option)
        room = obj.style().subControlRect(
            QStyle.ComplexControl.CC_ComboBox, option,
            QStyle.SubControl.SC_ComboBoxEditField, obj).width()
        parts = obj.currentData(_CAREER_PARTS)
        if parts:
            option.currentText = _fit_career(parts, option.fontMetrics, room - 4)
        painter.drawControl(QStyle.ControlElement.CE_ComboBoxLabel, option)
        painter.end()
        return True


class P0Window(QMainWindow):
    def __init__(self, fixtures: Optional[FixturePresentation] = None) -> None:
        super().__init__()
        self.fixtures = fixtures or FixturePresentation()
        self.active_career_id: Optional[PilotId] = self.fixtures.careers[0].pilot_id
        self.destination = "OPR-01"
        self.fixture_state = "ready"
        self.current_snapshot: Optional[Snapshot] = None
        self.current_case_id = ""
        # Scroll offsets of the active career only, by destination and state.
        self._scroll_offsets: dict[tuple[str, ScreenState], int] = {}
        self._rendered: Optional[tuple[str, ScreenState]] = None
        # Page images redrawn in place when the device pixel ratio changes.
        self._page_images: list[Callable[[float], None]] = []
        self._image_ratio = 0.0
        self.setWindowTitle("WoFF Mate — Synthetic P0")
        self.setWindowIcon(QIcon(str(_ASSETS / "branding/woff_mate_app.ico")))
        self.resize(1200, 850)
        self.setMinimumSize(680, 520)
        self.setStyleSheet(_palette())
        shell = QWidget()
        shell.setObjectName("shell")
        self.setCentralWidget(shell)
        outer = QHBoxLayout(shell)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        rail = QWidget()
        rail.setObjectName("rail")
        self.rail = rail
        rail.setFixedWidth(256)
        rail_layout = QVBoxLayout(rail)
        rail_layout.setContentsMargins(16, 20, 16, 20)
        rail_layout.setSpacing(8)
        brand_row = QHBoxLayout()
        self.brand_symbol = QLabel()
        brand_row.addWidget(self.brand_symbol)
        self.brand_name = QLabel("WoFF Mate")
        self.brand_name.setObjectName("brand")
        brand_row.addWidget(self.brand_name)
        brand_row.addStretch()
        rail_layout.addLayout(brand_row)
        rail_layout.addSpacing(22)
        self.skip = QPushButton("Skip to content")
        self.skip.setObjectName("skip")
        self.skip.clicked.connect(lambda: self.heading.setFocus())
        rail_layout.addWidget(self.skip)
        rail_layout.addSpacing(12)
        self.nav_buttons: dict[str, QPushButton] = {}
        for screen, title, icon in SCREENS[:6]:
            button = self._nav_button(screen, title, icon)
            rail_layout.addWidget(button)
        rail_layout.addStretch()
        rail_layout.addWidget(_line("SYSTEM", title=False))
        screen, title, icon = SCREENS[6]
        rail_layout.addWidget(self._nav_button(screen, title, icon))
        outer.addWidget(rail)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)
        outer.addWidget(right, 1)
        context = QWidget()
        context.setObjectName("context")
        context_layout = QVBoxLayout(context)
        context_layout.setContentsMargins(24, 12, 24, 12)
        context_layout.setSpacing(8)
        career_row = QHBoxLayout()
        career_row.setSpacing(12)
        selector_label = QLabel("CAREER")
        selector_label.setObjectName("muted")
        career_row.addWidget(selector_label)
        self.career = QComboBox()
        self.career.setAccessibleName("Select synthetic career")
        self.career.setMinimumWidth(220)
        for option in self.fixtures.careers:
            self.career.addItem(f"{_field_text(option.display_name)} · WoFF Pilot {_field_text(option.source_slot)}", option.pilot_id.value)
        self.career.currentIndexChanged.connect(self._career_changed)
        career_row.addWidget(self.career, 1)
        self._describe_careers()
        context_layout.addLayout(career_row)
        state_row = QHBoxLayout()
        state_row.setSpacing(12)
        self.coverage = _line("Synthetic fixture-backed only")
        state_row.addWidget(self.coverage, 1)
        self.state_picker = QComboBox()
        self.state_picker.setAccessibleName("P0 fixture state")
        for state in ("ready", "loading", "empty", "missing", "stale/unavailable", "error"):
            self.state_picker.addItem(state)
        self.state_picker.currentTextChanged.connect(self.set_fixture_state)
        state_row.addWidget(_line("P0 FIXTURE STATE"))
        state_row.addWidget(self.state_picker)
        context_layout.addLayout(state_row)
        right_layout.addWidget(context)
        scroll = QScrollArea()
        self.scroll_area = scroll
        self._return_to_top_on_skip()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.page = QWidget()
        self.page_layout = QVBoxLayout(self.page)
        self.page_layout.setContentsMargins(24, 24, 24, 32)
        self.page_layout.setSpacing(16)
        scroll.setWidget(self.page)
        right_layout.addWidget(scroll, 1)
        self._render(focus=False)
        # Structural tab order: skip, selector, navigation, status, page controls.
        QWidget.setTabOrder(self.skip, self.career)
        previous: QWidget = self.career
        for screen, _, _ in SCREENS:
            QWidget.setTabOrder(previous, self.nav_buttons[screen])
            previous = self.nav_buttons[screen]
        QWidget.setTabOrder(previous, self.state_picker)

    def resizeEvent(self, event: QResizeEvent) -> None:
        compact = self.width() < 1000
        self.brand_name.setStyleSheet("font-size: 15px;" if compact else "")
        self.nav_buttons["SYS-01"].setText("Data && System\nStatus" if compact else "Data && System Status")
        size = 24 if compact else 32
        # Native font metrics vary by platform. Reserve the brand's actual
        # width plus symbol, layout spacing and rail margins before shrinking.
        self.brand_name.ensurePolished()
        brand_width = self.brand_name.fontMetrics().horizontalAdvance(self.brand_name.text())
        for button in self.nav_buttons.values():
            button.ensurePolished()
        # The style's 40 px floor lets a short window squeeze the two-line label.
        status = self.nav_buttons["SYS-01"]
        status.setMinimumHeight(status.minimumSizeHint().height())
        button_width = max(button.sizeHint().width() for button in self.nav_buttons.values())
        self.rail.setFixedWidth(max(184 if compact else 256, brand_width + size + 8 + 32 + 2, button_width + 32))
        self._draw_brand(self.devicePixelRatioF())
        super().resizeEvent(event)

    def event(self, event: QEvent) -> bool:
        handled = super().event(event)
        if event.type() in (QEvent.Type.Show, QEvent.Type.ScreenChangeInternal,
                            QEvent.Type.DevicePixelRatioChange):
            self._refresh_images()
            self._fit_career_list()
        return handled

    def _refresh_images(self) -> None:
        """Redraw at the current pixel ratio without rebuilding the page or moving focus."""
        ratio = self.devicePixelRatioF()
        if ratio == self._image_ratio:
            return
        self._image_ratio = ratio
        self._draw_brand(ratio)
        self._draw_navigation(ratio)
        for draw in self._page_images:
            draw(ratio)

    def _draw_brand(self, ratio: float) -> None:
        size = 24 if self.width() < 1000 else 32
        self.brand_symbol.setPixmap(_svg_pixmap(
            _ASSETS / "branding/woff_mate_symbol_light.svg", _ON_DARK, size, ratio))

    def _draw_navigation(self, ratio: float) -> None:
        for screen, _, icon in SCREENS:
            current = screen == self.destination
            path = _ASSETS / f"icons/ui_nav_{icon}_20_{'filled' if current else 'regular'}.svg"
            self.nav_buttons[screen].setIcon(
                QIcon(_svg_pixmap(path, "#C2A86B" if current else _ON_DARK, 20, ratio)))

    def _page_image(self, draw: Callable[[float], None]) -> None:
        draw(self.devicePixelRatioF())
        self._page_images.append(draw)

    def _describe_careers(self) -> None:
        """Show full identities; the persistent career ID stays the item value."""
        selector = self.career
        for index, option in enumerate(self.fixtures.careers):
            parts = _career_parts(option)
            selector.setItemText(index, "".join(parts))
            selector.setItemData(index, parts, _CAREER_PARTS)
        # Long names shorten inside the field instead of widening the window.
        # The list and the tooltip keep the full text.
        selector.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        selector.installEventFilter(_ElidedSelection(selector))
        selector.view().setTextElideMode(Qt.TextElideMode.ElideRight)
        selector.setToolTip(selector.currentText())
        selector.currentTextChanged.connect(selector.setToolTip)

    def _fit_career_list(self) -> None:
        # Styles without a pop-up list keep it as narrow as the field, which
        # would cut the slot. The final font is known only once shown.
        selector = self.career
        widest = max((selector.fontMetrics().horizontalAdvance(selector.itemText(index))
                      for index in range(selector.count())), default=0)
        selector.view().setMinimumWidth(widest + 40)

    def _return_to_top_on_skip(self) -> None:
        # The skip control already focuses the heading; this also brings it into view.
        self.skip.clicked.connect(self._scroll_to_top)

    def _scroll_to_top(self) -> None:
        self.scroll_area.verticalScrollBar().setValue(0)

    def _nav_button(self, screen: str, title: str, icon: str) -> QPushButton:
        button = QPushButton(title.replace("&", "&&"))
        button.setCheckable(True)
        button.setAccessibleName(title)
        button.setIconSize(QSize(20, 20))
        button.clicked.connect(lambda checked=False, target=screen: self.navigate(target))
        button.installEventFilter(self)
        self.nav_buttons[screen] = button
        return button

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.KeyPress and isinstance(obj, QPushButton) and obj in self.nav_buttons.values():
            from PySide6.QtGui import QKeyEvent
            if isinstance(event, QKeyEvent) and event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                items = list(self.nav_buttons.values())
                index = items.index(obj)
                items[(index + (1 if event.key() == Qt.Key.Key_Down else -1)) % len(items)].setFocus()
                return True
        return super().eventFilter(obj, event)

    def navigate(self, screen: str) -> None:
        if screen not in self.nav_buttons:
            raise ValueError("Unknown primary destination")
        self.destination = screen
        self.fixture_state = "ready"
        self.state_picker.blockSignals(True)
        self.state_picker.setCurrentText("ready")
        self.state_picker.blockSignals(False)
        self._render(focus=True)

    def _career_changed(self, index: int) -> None:
        if index < 0:
            return
        selected = PilotId(self.career.itemData(index))
        if selected == self.active_career_id:
            return
        # Clear before updating active identity, including portrait and pending page.
        self._clear_page()
        self.current_snapshot = None
        self.current_case_id = ""
        self._rendered = None
        self._scroll_offsets.clear()
        self.active_career_id = selected
        self.fixture_state = "ready"
        self.state_picker.blockSignals(True)
        self.state_picker.setCurrentText("ready")
        self.state_picker.blockSignals(False)
        self._render(focus=True)

    def set_fixture_state(self, state: str) -> None:
        if state not in ("ready", "loading", "empty", "missing", "stale/unavailable", "error"):
            raise ValueError("Unknown fixture state")
        self.fixture_state = state
        if self.state_picker.currentText() != state:
            self.state_picker.blockSignals(True)
            self.state_picker.setCurrentText(state)
            self.state_picker.blockSignals(False)
        self._render(focus=False)

    def _page_has_focus(self) -> bool:
        focused = self.focusWidget()
        return focused is not None and self.page.isAncestorOf(focused)

    def _focus_heading(self) -> None:
        self.heading.setFocus(Qt.FocusReason.OtherFocusReason)

    def _retry(self) -> None:
        # The button disappears with the failure, so its focus moves to the heading.
        # Forgetting the earlier position keeps that heading on screen.
        self._scroll_offsets.pop((self.destination, ScreenState.READY), None)
        self.set_fixture_state("ready")
        self._focus_heading()
        self._scroll_to_top()

    def _clear_page(self) -> None:
        focused = self.focusWidget()
        if focused is not None and self._page_has_focus():
            # Otherwise Qt hands the focus to an unrelated control on hide.
            focused.clearFocus()
        self._page_images.clear()
        while self.page_layout.count():
            item = self.page_layout.takeAt(0)
            if item is not None and item.widget() is not None:
                widget = item.widget()
                if widget is not None:
                    widget.hide()
                    widget.setParent(None)
                    widget.deleteLater()

    def _card(self, title: str, lines: list[str]) -> None:
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(9)
        layout.addWidget(_line(title, title=True))
        for item in lines:
            layout.addWidget(_line(item, paper=True))
        self.page_layout.addWidget(card)

    def _remember_scroll(self) -> None:
        if self._rendered is not None:
            self._scroll_offsets[self._rendered] = self.scroll_area.verticalScrollBar().value()

    def _restore_scroll(self, rendered: tuple[str, ScreenState]) -> None:
        self._rendered = rendered
        # Qt would lay the new page out later; the offset needs its height now.
        for index in range(self.page_layout.count()):
            item = self.page_layout.itemAt(index)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.show()
        self.page_layout.activate()
        QCoreApplication.sendEvent(self.scroll_area, QEvent(QEvent.Type.LayoutRequest))
        self.scroll_area.verticalScrollBar().setValue(self._scroll_offsets.get(rendered, 0))

    def _heading_is_visible(self) -> bool:
        return self.scroll_area.verticalScrollBar().value() <= self.heading.y()

    def _announce(self, message: str, urgent: bool) -> None:
        event = QAccessibleAnnouncementEvent(self, message)
        event.setPoliteness(QAccessible.AnnouncementPoliteness.Assertive if urgent
                            else QAccessible.AnnouncementPoliteness.Polite)
        QAccessible.updateAccessibility(event)

    def _notice(self, envelope: SnapshotEnvelope, messages: list[str]) -> str:
        """Add the state notice and return its text for assistive technology."""
        word, tone, color, icon = _notice_style(envelope)
        notice = QFrame()
        notice.setObjectName("notice")
        notice.setProperty("tone", tone)
        layout = QVBoxLayout(notice)
        header = QHBoxLayout()
        header.setSpacing(8)
        symbol = QLabel()
        symbol.setObjectName("noticeIcon")
        path = _ASSETS / f"icons/ui_state_{icon}_20_regular.svg"
        self._page_image(lambda ratio: symbol.setPixmap(_svg_pixmap(path, color, 20, ratio)))
        header.addWidget(symbol)
        state = QLabel(word)
        state.setObjectName("noticeState")
        header.addWidget(state)
        header.addStretch()
        layout.addLayout(header)
        for message in messages:
            text = _line(message)
            text.setObjectName("noticeText")
            layout.addWidget(text)
        if envelope.observed_at.value:
            layout.addWidget(_line(f"Observed: {envelope.observed_at.value.isoformat()} · {envelope.freshness.value}"))
        spoken = " ".join([f"{word}.", *messages])
        notice.setAccessibleName(spoken)
        self.page_layout.addWidget(notice)
        return spoken

    def _render(self, focus: bool) -> None:
        self._remember_scroll()
        restore_focus = self._page_has_focus()
        self._clear_page()
        case_id, snapshot = self.fixtures.snapshot(self.destination, self.active_career_id, self.fixture_state)
        self.current_snapshot = snapshot
        self.current_case_id = case_id
        envelope = snapshot.envelope
        screen_title = next(label for key, label, _ in SCREENS if key == self.destination)
        self.heading = QLabel(screen_title)
        self.heading.setObjectName("heading")
        self.heading.setAccessibleName(f"{screen_title} page heading")
        self.heading.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.page_layout.addWidget(self.heading)
        self.page_layout.addWidget(_line(f"{self.destination}  ·  Synthetic  ·  {case_id}  ·  {envelope.state.value}"))
        self.coverage.setText(f"Synthetic · {envelope.state.value} · {envelope.freshness.value}")
        for screen, button in self.nav_buttons.items():
            button.setChecked(screen == self.destination)
        self._draw_navigation(self.devicePixelRatioF())
        announcement = ""
        if envelope.state in {ScreenState.READY, ScreenState.EMPTY, ScreenState.STALE_OR_UNAVAILABLE}:
            self._content(snapshot)
        if envelope.state is not ScreenState.READY or envelope.warnings:
            messages = list(dict.fromkeys(
                [warning.message for warning in envelope.warnings]
                + ([envelope.failure.message] if envelope.failure else [])
            ))
            if not messages:
                messages.append({
                    ScreenState.LOADING: "Loading the synthetic view.",
                    ScreenState.EMPTY: _EMPTY_MESSAGES[self.destination],
                    ScreenState.MISSING: ("Select a career." if envelope.reason is SnapshotReason.CAREER_NOT_SELECTED
                                          else "This synthetic career has no source for this view."),
                    ScreenState.STALE_OR_UNAVAILABLE: "This synthetic source is unavailable. No current value is inferred.",
                }.get(envelope.state, ""))
            spoken = self._notice(envelope, messages)
            if envelope.state is not ScreenState.READY:
                announcement = f"{screen_title}. {spoken}"
        can_retry = (
            envelope.state is ScreenState.ERROR
            and envelope.failure is not None
            and envelope.failure.retryable
        ) or (
            self.destination == "OPR-01"
            and envelope.state is ScreenState.STALE_OR_UNAVAILABLE
        )
        if can_retry:
            retry = QPushButton("Retry fixture view")
            retry.setIconSize(QSize(20, 20))
            retry_path = _ASSETS / "icons/ui_action_retry_20_regular.svg"
            self._page_image(lambda ratio: retry.setIcon(QIcon(_svg_pixmap(retry_path, _ON_DARK, 20, ratio))))
            retry.clicked.connect(self._retry)
            self.page_layout.addWidget(retry)
        if self.destination != "SYS-01" and envelope.state in {ScreenState.ERROR, ScreenState.MISSING, ScreenState.STALE_OR_UNAVAILABLE}:
            status = QPushButton("View data status")
            status.clicked.connect(lambda: self.navigate("SYS-01"))
            self.page_layout.addWidget(status)
        self.page_layout.addStretch()
        self._restore_scroll((self.destination, envelope.state))
        self.scroll_area.setAccessibleName(f"{screen_title} content")
        if (focus or restore_focus) and not self._heading_is_visible():
            # The restored position wins; focus stays where its ring can be seen.
            self.scroll_area.setFocus(Qt.FocusReason.OtherFocusReason)
            focus = restore_focus = False
        if focus:
            self.heading.setFocus(Qt.FocusReason.OtherFocusReason)
        if restore_focus and not focus:
            self._focus_heading()
        if announcement:
            # After any focus change, which would otherwise interrupt the speech.
            self._announce(announcement, urgent=envelope.state is ScreenState.ERROR)

    def _content(self, snapshot: Snapshot) -> None:
        from ..ui_contracts import (OperationsSnapshot, PilotDossierSnapshot, MissionsSnapshot,
                                    SquadronSnapshot, WarDiarySnapshot, SystemStatusSnapshot)
        if isinstance(snapshot, (OperationsSnapshot, PilotDossierSnapshot)):
            if snapshot.pilot:
                pilot = snapshot.pilot
                self._card("Career identity", [
                    f"{_field_text(pilot.display_name)} · WoFF Pilot {_field_text(pilot.source_slot)}",
                    f"{_affiliation_text(pilot.affiliation)} · Squadron: {_field_text(pilot.squadron_label)}",
                    f"Status: {_field_text(pilot.status)}",
                ])
                if self.destination == "DOS-01":
                    portrait = QLabel()
                    path = (_ASSETS / "portraits/ui_portrait_synthetic_aster_master.png"
                            if self.current_case_id == "pilot-ready" else
                            _ASSETS / "portraits/ui_portrait_unavailable.svg")
                    self._page_image(lambda ratio: portrait.setPixmap(_portrait_pixmap(path, ratio)))
                    portrait.setAccessibleName(f"Portrait of {_field_text(pilot.display_name)}" if self.current_case_id == "pilot-ready" else "Portrait unavailable")
                    self.page_layout.addWidget(portrait)
                    if self.current_case_id != "pilot-ready":
                        self.page_layout.addWidget(_line("Portrait unavailable"))
            if snapshot.statistics:
                stats = snapshot.statistics
                self._card("Service record", [
                    f"Missions: {_field_text(stats.missions)} · Flight time: {_duration_text(stats.flight_minutes)}",
                    f"Claims: {_field_text(stats.claims)} · Confirmed victories: {_field_text(stats.confirmed_victories)}",
                    f"Skill: {_field_text(stats.skill)} · Reputation: {_field_text(stats.reputation)}",
                ])
            if isinstance(snapshot, OperationsSnapshot) and (
                snapshot.pilot is not None
                or snapshot.statistics is not None
                or bool(snapshot.recent_missions)
            ):
                latest = snapshot.recent_missions[:1]  # The contract orders newest first.
                self._card("Latest mission", (
                    [_field_text(latest[0].title), *_mission_lines(latest[0])] if latest
                    else ["No recent mission supplied in this overview snapshot."]))
        elif isinstance(snapshot, MissionsSnapshot):
            for mission in snapshot.missions:
                self._card(_field_text(mission.title), _mission_lines(mission))
        elif isinstance(snapshot, SquadronSnapshot):
            if snapshot.squadron:
                self._card("Squadron", [_field_text(snapshot.squadron.display_name)])
            for member in snapshot.members:
                self._card(_field_text(member.display_name), [
                    f"Role: {_field_text(member.role)} · Transfer status: {_field_text(member.transfer_status)}"])
        elif isinstance(snapshot, WarDiarySnapshot):
            for entry in snapshot.entries:
                self._card("War Diary entry", [
                    f"{entry.occurred_at.value.date().isoformat() if entry.occurred_at.value else 'Unknown'} · Mission {entry.mission_id.value.value if entry.mission_id.value else 'Unknown'}",
                    _field_text(entry.narrative),
                ])
        elif isinstance(snapshot, ReportsView):
            for report in snapshot.reports:
                self._card(_field_text(report.title), [_field_text(report.summary)])
        elif isinstance(snapshot, SystemStatusSnapshot):
            if snapshot.profile:
                self._card("Read-only profile", [_field_text(snapshot.profile),
                    "Live installation, database, watchdog and last sync: Not available in P0."])
            for diagnostic in snapshot.diagnostics:
                self._card("Diagnostic", [diagnostic.message])
