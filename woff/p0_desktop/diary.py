"""War Diary: sheets of dated entries, one for each month, beside the list of the months."""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from functools import partial
from itertools import groupby
from typing import NamedTuple

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QResizeEvent
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..career_views import ClaimsBook
from ..ui_contracts import DiaryEntryId, DiaryEntryView, MissionId
from ..ui_theme import COLORS, SIZES
from .formatting import date_text, field_text, month_text, weekday_text
from .painting import PaperCard
from .widgets import NARROW, Columns, link, restyle, text

# Entries built at once; hundreds of them take seconds to lay out.
DIARY_PAGE = 50
_MARGIN = 112  # The margin of the sheet, where the day stands.
_NARROW_MARGIN = 88
_INDEX = 176

Stamps = Mapping[MissionId, tuple[tuple[str, str], ...]]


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


def stamps_of(book: ClaimsBook | None) -> Stamps:
    """What headquarters answered to the claims of each mission; a claim still waiting has no stamp."""
    counted: dict[MissionId, dict[str, int]] = {}
    for claim in book.claims if book is not None else ():
        if claim.mission_id is not None and claim.confirmed is not None:
            answers = counted.setdefault(claim.mission_id, {"confirmed": 0, "rejected": 0})
            answers["confirmed" if claim.confirmed else "rejected"] += 1
    return {mission: tuple((f"Claim {answer}" if count == 1 else f"{count} claims {answer}", answer)
                           for answer, count in answers.items() if count)
            for mission, answers in counted.items()}


def _stamp(words: str, answer: str) -> QLabel:
    label = text(words, "stamp")
    label.setWordWrap(False)
    label.setProperty("answer", answer)
    return label


class _Entry(QFrame):
    """The day in the margin, and what happened on it."""

    def __init__(self, entry: DiaryEntryView, title: str, stamps: Sequence[tuple[str, str]],
                 new_day: bool, open_report: Callable[[], None] | None) -> None:
        super().__init__()
        self.entry_id = entry.diary_entry_id
        self.setObjectName("entry")
        self.setAccessibleName(f"War Diary entry, {date_text(entry.occurred_at)}")
        grid = QGridLayout(self)
        grid.setContentsMargins(0, SIZES["space.4"], SIZES["space.6"], SIZES["space.4"])
        grid.setHorizontalSpacing(SIZES["space.6"])
        grid.setColumnStretch(1, 1)
        self._margin = QWidget()
        day = QVBoxLayout(self._margin)
        day.setContentsMargins(0, 0, 0, 0)
        day.setSpacing(0)
        if new_day:
            on = entry.occurred_at.value
            shown = [text(str(on.day), "paperDisplay"), text(weekday_text(on), "paperMuted")] if on is not None else [
                text(field_text(entry.occurred_at), "paperMuted")]
            shown[0].setAccessibleName(date_text(entry.occurred_at))
            for label in shown:
                label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
                day.addWidget(label)
        day.addStretch(1)
        grid.addWidget(self._margin, 0, 0)
        body = QVBoxLayout()
        body.setSpacing(SIZES["space.2"])
        stamped = [_stamp(*stamp) for stamp in stamps]
        self._head = Columns([(text(title, "paperTitle"), 1), *((stamp, 0) for stamp in stamped)], gap="space.2")
        for stamp in stamped:
            self._head.align(stamp, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        body.addWidget(self._head)
        body.addWidget(text(told(entry), "paper"))
        if open_report is not None:
            opener = link("Open mission report", open_report)
            opener.setAccessibleName(f"Open mission report, {title}, {date_text(entry.occurred_at)}")
            body.addWidget(opener, 0, Qt.AlignmentFlag.AlignLeft)  # Its fixed width would limit the text.
        body.addStretch(1)
        grid.addLayout(body, 0, 1)

    def adapt(self, width: int) -> None:
        self._head.adapt(width)
        self._margin.setFixedWidth(_NARROW_MARGIN if width < NARROW else _MARGIN)


class _Sheet(PaperCard):
    """The entries of a month on one sheet, with a ruled margin."""

    def __init__(self, entries: Sequence[_Entry]) -> None:
        super().__init__()
        self._entries = entries
        self._margin = _MARGIN
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        for entry in entries:
            layout.addWidget(entry)

    def adapt(self, width: int) -> None:
        self._margin = _NARROW_MARGIN if width < NARROW else _MARGIN
        for entry in self._entries:
            entry.adapt(width)
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        line, color = SIZES["border.hairline"], QColor(COLORS["color.border.paper"])
        painter.fillRect(QRect(self._margin + SIZES["space.3"], line, line, self.height() - 2 * line), color)
        left = self._margin + SIZES["space.6"]
        for entry in self._entries[1:]:
            painter.fillRect(QRect(left, entry.y(), self.width() - left - SIZES["space.6"], line), color)
        painter.end()


class _Index(QWidget):
    """Every month of the diary, whatever page of it is open."""

    def __init__(self, known: Sequence[Month], pick: Callable[[DiaryEntryId], None]) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SIZES["space.2"])
        self._buttons: list[tuple[str, QPushButton]] = []
        for month in known:
            count = len(month.entries)
            words = f"{count} {'entry' if count == 1 else 'entries'}"
            button = QPushButton(f"{month.name}\n{words}")
            button.setObjectName("month")
            button.setAccessibleName(f"Go to {month.name}, {words}")
            first = month.entries[0].diary_entry_id
            button.clicked.connect(lambda checked=False, first=first: pick(first))
            layout.addWidget(button)
            self._buttons.append((month.name, button))

    def mark(self, name: str) -> None:
        for month, button in self._buttons:
            restyle(button, "here", month == name)


class DiaryPage(QWidget):
    """One page of the diary; the months follow the reader down the page."""

    def __init__(self, entries: Sequence[DiaryEntryView], page: int, titles: Mapping[MissionId, str] | None,
                 stamps: Stamps, open_report: Callable[[MissionId], None] | None,
                 pick: Callable[[DiaryEntryId], None]) -> None:
        super().__init__()
        self._titles, self._stamps, self._open_report = titles, stamps, open_report
        self._place = (0, 0)
        self._entries: list[_Entry] = []
        self._sheets: list[_Sheet] = []
        self._months: list[tuple[str, QLabel]] = []
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(SIZES["space.6"])
        grid.setColumnStretch(1, 1)
        written = QVBoxLayout()
        written.setSpacing(SIZES["space.3"])
        for month in months(entries[page * DIARY_PAGE:(page + 1) * DIARY_PAGE]):
            if self._months:
                written.addSpacing(SIZES["space.3"])
            title = text(month.name, "feltTitle")
            written.addWidget(title)
            self._months.append((month.name, title))
            sheet = _Sheet(self._written(month.entries))
            self._sheets.append(sheet)
            written.addWidget(sheet)
        grid.addLayout(written, 0, 1)
        known = months(entries)
        self._index: _Index | None = None
        if len(known) > 1:
            self._beside = QWidget()
            self._beside.setFixedWidth(_INDEX)
            self._index = _Index(known, pick)
            self._index.setParent(self._beside)
            self._index.setFixedWidth(_INDEX)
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
        if entry is not None:
            for (_, title), sheet in zip(self._months, self._sheets, strict=True):
                if sheet.isAncestorOf(entry):
                    return title.y()
        return None

    def adapt(self, width: int) -> None:
        shown = self._index is not None and width >= NARROW
        if self._index is not None:
            self._beside.setVisible(shown)
        for sheet in self._sheets:
            sheet.adapt(width - (_INDEX if shown else 0))

    def follow(self, top: int, height: int) -> None:
        """Keep the months in sight while the page moves; `top` is the first visible line of this widget."""
        self._place = top, height
        if self._index is None:
            return
        self._index.adjustSize()
        room = self.height() - self._index.height()
        fits = top > 0 and self._index.height() <= height
        self._index.move(0, max(0, min(top + SIZES["space.4"], room)) if fits else 0)
        here = self._months[0][0]
        for name, title in self._months:
            if title.y() <= top + SIZES["space.12"]:
                here = name
        self._index.mark(here)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.follow(*self._place)
