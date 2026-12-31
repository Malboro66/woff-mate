"""War Diary: one sheet of dated entries, beside the list of the months."""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from functools import partial
from itertools import groupby
from typing import NamedTuple

from PySide6.QtCore import QEvent, QObject, QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QResizeEvent
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..ui_contracts import DiaryEntryId, DiaryEntryView, MissionId
from ..ui_theme import COLORS, SIZES
from .claims import Stamps, stamp
from .formatting import date_text, field_text, month_text, weekday_text
from .painting import PaperCard
from .widgets import NARROW, Columns, link, restyle, text

# Entries built at once; hundreds of them take seconds to lay out.
DIARY_PAGE = 50
_MARGIN = 130  # The margin of the sheet, where the day stands.
_NARROW_MARGIN = 96
_INDEX = 200



class Month(NamedTuple):
    """Entries of one month that follow each other; the first one is where a jump lands."""

    name: str
    entries: tuple[DiaryEntryView, ...]


def months(entries: Sequence[DiaryEntryView]) -> list[Month]:
    return [Month(name, tuple(group)) for name, group in groupby(entries, lambda e: month_text(e.occurred_at))]


def told(entry: DiaryEntryView) -> str:
    """The narrative without the date that its first line repeats; the stored text never changes."""
    words, on = field_text(entry.narrative), entry.occurred_at.value
    first, _, rest = words.partition("\n")
    return rest.lstrip("\n") if on is not None and rest.strip() and first.strip() == f"{on:%Y-%m-%d}" else words


class _Entry(QFrame):
    """The day in the margin, and what happened on it."""

    def __init__(self, entry: DiaryEntryView, title: str, stamps: Sequence[tuple[str, str]],
                 new_day: bool, open_report: Callable[[], None] | None) -> None:
        super().__init__()
        self.entry_id = entry.diary_entry_id
        self.setObjectName("entry")
        self.setAccessibleName(f"War Diary entry, {date_text(entry.occurred_at)}")
        grid = QGridLayout(self)
        grid.setContentsMargins(0, SIZES["space.4"], SIZES["space.8"], SIZES["space.4"])
        grid.setHorizontalSpacing(SIZES["space.6"])
        grid.setColumnStretch(1, 1)
        self._margin = QWidget()
        day = QVBoxLayout(self._margin)
        day.setContentsMargins(0, 0, 0, 0)
        day.setSpacing(0)
        if new_day:
            on = entry.occurred_at.value
            shown = [text(str(on.day), "paperDay"), text(weekday_text(on), "paperMuted")] if on is not None else [
                text(field_text(entry.occurred_at), "paperMuted")]
            shown[0].setAccessibleName(date_text(entry.occurred_at))
            for label in shown:
                label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
                day.addWidget(label)
        day.addStretch(1)
        grid.addWidget(self._margin, 0, 0)
        body = QVBoxLayout()
        body.setSpacing(SIZES["space.1"])
        stamped = [stamp(*one) for one in stamps]
        self._head = Columns([(text(title, "paperEntry"), 1), *((one, 0) for one in stamped)], gap="space.2")
        for one in stamped:
            self._head.align(one, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        body.addWidget(self._head)
        for paragraph in told(entry).split("\n\n"):
            body.addWidget(text(paragraph.strip("\n"), "paper"))
        if open_report is not None:
            opener = link("Open mission report", open_report)
            opener.setAccessibleName(f"Open mission report, {title}, {date_text(entry.occurred_at)}")
            body.addWidget(opener, 0, Qt.AlignmentFlag.AlignLeft)  # Its fixed width would limit the text.
        body.addStretch(1)
        grid.addLayout(body, 0, 1)

    def adapt(self, width: int) -> None:
        self._head.adapt(width)
        self._margin.setFixedWidth(_NARROW_MARGIN if width < NARROW else _MARGIN)


class _MonthBand(QFrame):
    """The name of a month over its entries, across the whole sheet."""

    def __init__(self, name: str) -> None:
        super().__init__()
        self.name = name
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SIZES["space.6"], SIZES["space.2"], SIZES["space.6"], SIZES["space.2"])
        layout.addWidget(text(name, "paperTitle"))

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(COLORS["color.surface.paper-dim"]))
        painter.end()


class _Sheet(PaperCard):
    """All the entries of the page on one sheet, with a ruled margin."""

    def __init__(self, parts: Sequence[QWidget]) -> None:
        super().__init__()
        self._parts = parts
        self._margin = _MARGIN
        layout = QVBoxLayout(self)
        edge = SIZES["border.hairline"]
        layout.setContentsMargins(edge, SIZES["space.1"], edge, SIZES["space.1"])
        layout.setSpacing(0)
        for part in parts:
            layout.addWidget(part)

    def adapt(self, width: int) -> None:
        self._margin = _NARROW_MARGIN if width < NARROW else _MARGIN
        for part in self._parts:
            if isinstance(part, _Entry):
                part.adapt(width)
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        line, color = SIZES["border.hairline"], QColor(COLORS["color.border.paper"])
        painter.fillRect(QRect(self._margin + SIZES["space.1"], line, line, self.height() - 2 * line), color)
        left = self._margin + SIZES["space.6"] + SIZES["border.marker"]
        before: QWidget | None = None
        for part in self._parts:
            if isinstance(part, _Entry) and isinstance(before, _Entry):
                painter.fillRect(QRect(left, part.y(), self.width() - left - SIZES["space.8"], line), color)
            before = part
        painter.end()


class _Index(QWidget):
    """Every month of the diary, whatever page of it is open."""

    def __init__(self, known: Sequence[Month], pick: Callable[[DiaryEntryId], None]) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, SIZES["space.2"], 0, 0)
        layout.setSpacing(0)
        self._months: list[tuple[str, QPushButton, QLabel]] = []
        for month in known:
            count = len(month.entries)
            words = f"{count} {'entry' if count == 1 else 'entries'}"
            button = QPushButton(month.name)
            button.setObjectName("month")
            button.setAccessibleName(f"Go to {month.name}, {words}")
            first = month.entries[0].diary_entry_id
            button.clicked.connect(lambda checked=False, first=first: pick(first))
            counted = text(words, "monthCount")
            layout.addWidget(button)
            layout.addWidget(counted)
            layout.addSpacing(SIZES["space.4"])
            self._months.append((month.name, button, counted))

    def mark(self, name: str) -> None:
        for month, *parts in self._months:
            for part in parts:
                restyle(part, "here", "true" if month == name else "false")

    def buttons(self) -> list[QPushButton]:
        return [button for _, button, _ in self._months]

    def span(self, name: str) -> tuple[int, int]:
        """Where the button and the count of a month begin and end."""
        for month, button, counted in self._months:
            if month == name:
                return button.geometry().top(), counted.geometry().bottom()
        return 0, 0


class _IndexFrame(QScrollArea):
    """The months in the height that the window has; a long career scrolls them on their own."""

    def __init__(self, index: _Index, parent: QWidget) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWidgetResizable(True)
        index.setMinimumWidth(_INDEX - SIZES["space.6"])  # Clear of the scroll bar.
        self.setWidget(index)
        self._index = index
        self._shown: tuple[str, int] | None = None
        for button in index.buttons():
            button.installEventFilter(self)

    def whole(self) -> int:
        return self._index.sizeHint().height() + 2 * self.frameWidth()

    def mark(self, name: str) -> None:
        """Bring the month into sight when it changes, so that the player can scroll the list meanwhile."""
        self._index.mark(name)
        if self._shown != (name, self.height()):
            self._shown = name, self.height()
            focused = next((button.text() for button in self._index.buttons() if button.hasFocus()), None)
            self._bring(focused or name)

    def _bring(self, name: str) -> None:
        self._index.resize(self._index.width(), max(self._index.sizeHint().height(), self.viewport().height()))
        layout, bar, gap = self._index.layout(), self.verticalScrollBar(), SIZES["space.2"]
        if layout is not None:
            layout.activate()
        bar.setRange(0, max(0, self._index.height() - self.viewport().height()))
        top, bottom = self._index.span(name)
        bar.setValue(min(max(bar.value(), bottom + gap - self.viewport().height()), top - gap))

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        # Before the page looks for the control with the focus, so that it finds it in sight and stays.
        if event.type() == QEvent.Type.FocusIn and isinstance(watched, QPushButton):
            self._bring(watched.text())
        return super().eventFilter(watched, event)


class DiaryPage(QWidget):
    """One page of the diary; the months follow the reader down the page."""

    def __init__(self, entries: Sequence[DiaryEntryView], page: int, titles: Mapping[MissionId, str] | None,
                 stamps: Stamps, open_report: Callable[[MissionId], None] | None,
                 pick: Callable[[DiaryEntryId], None]) -> None:
        super().__init__()
        self._titles, self._stamps, self._open_report = titles, stamps, open_report
        self._place = (0, 0, 0)
        self._picked: tuple[int, str] | None = None
        self._entries: list[_Entry] = []
        parts: list[QWidget] = []
        self._months: list[tuple[str, _MonthBand]] = []
        for month in months(entries[page * DIARY_PAGE:(page + 1) * DIARY_PAGE]):
            band = _MonthBand(month.name)
            self._months.append((month.name, band))
            parts += [band, *self._written(month.entries)]
        self.sheet = _Sheet(parts)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(SIZES["space.6"])
        grid.setColumnStretch(1, 1)
        grid.addWidget(self.sheet, 0, 1, Qt.AlignmentFlag.AlignTop)
        self._beside = QWidget()
        self._beside.setFixedWidth(_INDEX)
        self._index = _IndexFrame(_Index(months(entries), pick), self._beside)
        grid.addWidget(self._beside, 0, 0)

    def _written(self, entries: Sequence[DiaryEntryView]) -> list[_Entry]:
        sheet: list[_Entry] = []
        day: str | None = None
        for entry in entries:
            mission = entry.mission_id.value
            opens = None
            if self._open_report is not None and mission is not None and mission in (self._titles or ()):
                opens = partial(self._open_report, mission)
            on = date_text(entry.occurred_at)
            sheet.append(_Entry(entry, self._title(entry), self._stamps.get(mission, ()) if mission else (),
                                on != day, opens))
            day = on
        self._entries += sheet
        return sheet

    def _title(self, entry: DiaryEntryView) -> str:
        if self._titles is None:
            return f"Mission {field_text(entry.mission_id)}"
        if entry.mission_id.value is None:
            return "Career event"
        return self._titles.get(entry.mission_id.value, "Mission not in the log")

    def entry(self, wanted: DiaryEntryId) -> QWidget | None:
        """A one-time target of the focus, like the page heading; Tab never stops there."""
        for entry in self._entries:
            if entry.entry_id == wanted:
                entry.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
                return entry
        return None

    def month_top(self, wanted: DiaryEntryId) -> int | None:
        """Where the month of this entry begins, or None when the entry is on another page."""
        entry = self.entry(wanted)
        if entry is None:
            return None
        return max((band.y() for _, band in self._months if band.y() <= entry.y()), default=0)

    def adapt(self, width: int) -> None:
        shown = width >= NARROW
        self._beside.setVisible(shown)
        # The list beside the sheet already names the first month.
        self._months[0][1].setVisible(not shown)
        self.sheet.adapt(width - (_INDEX if shown else 0))

    def follow(self, top: int, height: int, above: int = 0) -> None:
        """Keep the months in sight while the page moves; `top` is the first visible line of this widget,
        and `above` is what the scrolled page has over it."""
        self._place = top, height, above
        gap, least = SIZES["space.4"], SIZES["size.row"]
        # The heading stands above the page until it is scrolled away. A short page keeps one height meanwhile.
        kept = min(self._index.whole(), max(height - above - 2 * gap, least))
        self._beside.setMinimumHeight(kept)
        at = top + gap if top > 0 else 0
        # What follows the page takes some of the window at its end, and the list becomes shorter there.
        ends = max(self.height(), kept) - at
        shown = min(self._index.whole(), max(min(height - max(-top, 0) - 2 * gap, ends), least))
        self._index.resize(_INDEX, shown)
        self._index.move(0, at)
        here = self._months[0][0]
        for name, band in self._months[1:]:
            if band.y() <= top + SIZES["space.12"]:
                here = name
        if top + above > 0 and top + height >= self.height():  # The last months cannot come any higher.
            here = self._months[-1][0]
        if self._picked is not None and self._picked[0] == top:
            here = self._picked[1]
        self._index.mark(here)

    def pick(self, wanted: DiaryEntryId) -> None:
        """Mark the month of this entry until the page moves, also when it cannot come up to the top."""
        entry = self.entry(wanted)
        if entry is not None:
            self._picked = self._place[0], [name for name, band in self._months if band.y() <= entry.y()][-1]
            self.follow(*self._place)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.follow(*self._place)
