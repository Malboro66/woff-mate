"""The service record: the squadrons of a career and what happened in each, by date."""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..career_views import ServiceEntry, ServiceKind, ServicePosting, ServiceRecord
from ..ui_contracts import FieldValue
from ..ui_theme import COLORS, SIZES
from .formatting import date_text
from .painting import PaperCard
from .widgets import Columns, Field, StatPanel, pad, text

_NOT_RECORDED = "Not recorded"
_FELT, _BRASS = COLORS["color.surface.felt"], COLORS["color.selection.paper"]


def _recorded(value: FieldValue) -> str:
    return str(value.value) if value.value is not None else _NOT_RECORDED


def _day(entry: ServiceEntry) -> str:
    return date_text(entry.on) if entry.on.value is not None else _NOT_RECORDED


def span(posting: ServicePosting) -> str:
    since = date_text(posting.since)
    if posting.until is not None:
        return f"{since} to {date_text(posting.until)}"
    return f"{since} to today" if posting.serving else f"From {since}"


class _Mark(QWidget):
    """A shape for each kind of entry; the word beside it says the same."""

    def __init__(self, kind: ServiceKind) -> None:
        super().__init__()
        self._kind = kind
        self.setFixedSize(QSize(SIZES["space.3"], SIZES["space.6"]))

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = self.width()
        box = QRectF(0, (self.height() - side) / 2, side, side)
        painter.setPen(Qt.PenStyle.NoPen)
        if self._kind in (ServiceKind.POSTING, ServiceKind.END):
            painter.fillRect(box, QColor(
                _FELT if self._kind is ServiceKind.POSTING else COLORS["color.paper.rejected"]))
        elif self._kind is ServiceKind.PROMOTION:
            painter.setBrush(QColor(_BRASS))
            painter.translate(box.center())
            painter.rotate(45)
            half = side * 0.35
            painter.drawRect(QRectF(-half, -half, 2 * half, 2 * half))
        elif self._kind is ServiceKind.DECORATION:
            painter.setBrush(QColor(_BRASS))
            painter.drawEllipse(box)
        else:
            width = SIZES["border.emphasis"]
            painter.setPen(QPen(QColor(COLORS["color.text.muted-ink"]), width))
            painter.drawEllipse(box.adjusted(width, width, -width, -width))
        painter.end()


class _Entries(QWidget):
    """One line for each entry, in the order in which things happened."""

    def __init__(self, entries: tuple[ServiceEntry, ...]) -> None:
        super().__init__()
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(SIZES["space.4"])
        self._grid.setVerticalSpacing(0)
        self._grid.setColumnStretch(2, 1)
        self._grid.setColumnMinimumWidth(0, 3 * SIZES["space.8"])
        self._lines: list[QWidget] = []
        top = Qt.AlignmentFlag.AlignTop
        for row, entry in enumerate(entries):
            what = QWidget()
            lines = QVBoxLayout(what)
            lines.setSpacing(0)
            lines.addWidget(text(entry.kind.value, "paperMuted"))
            lines.addWidget(text(entry.title, "paperStrong"))
            if entry.detail:
                lines.addWidget(text(entry.detail, "paperMuted"))
            day, mark = QWidget(), QWidget()
            for column, (cell, inside) in enumerate(((day, text(_day(entry), "paper")), (mark, _Mark(entry.kind)))):
                around = QVBoxLayout(cell)
                around.addWidget(inside, 0, top)
                self._grid.addWidget(cell, row, column, top)
            self._grid.addWidget(what, row, 2)
            for cell in (day, mark, what):
                if (around := cell.layout()) is not None:
                    around.setContentsMargins(0, SIZES["space.3"], 0, SIZES["space.3"])
            self._lines.append(what)
        self._grid.setRowStretch(len(entries), 1)

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.fillRect(0, 0, self.width(), SIZES["border.emphasis"], QColor(COLORS["color.text.muted-ink"]))
        for line in self._lines[1:]:
            painter.fillRect(0, line.y(), self.width(), SIZES["border.hairline"],
                             QColor(COLORS["color.border.paper"]))
        painter.end()


class _Posting(PaperCard):
    """One squadron: where and how long on one side, what happened there on the other."""

    def __init__(self, posting: ServicePosting) -> None:
        super().__init__()
        facts = QWidget()
        head = QVBoxLayout(facts)
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(SIZES["space.3"])
        head.addWidget(text(posting.squadron or "Squadron not recorded", "paperTitle"))
        head.addWidget(text(span(posting), "paperMuted"))
        for caption, value in (("Base", posting.base), ("Missions", posting.missions),
                               ("Confirmed victories", posting.confirmed_victories)):
            head.addWidget(Field(caption, _recorded(value)))
        head.addStretch(1)
        layout = QHBoxLayout(self)
        pad(layout)
        self._columns = Columns([(facts, 1), (_Entries(posting.entries), 2)])
        layout.addWidget(self._columns)

    def adapt(self, width: int) -> None:
        self._columns.adapt(width)


class ServiceRecordPage(QWidget):
    """The record in place of the Pilot Dossier, with the way back."""

    title = "Service Record"
    purpose = "The postings, ranks, aircraft and decorations of this pilot, in order."

    def __init__(self, record: ServiceRecord | None, close: Callable[[], None]) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SIZES["space.6"])
        back = QPushButton("Back to the dossier")
        back.clicked.connect(lambda: close())
        self.setFocusProxy(back)
        layout.addWidget(back, 0, Qt.AlignmentFlag.AlignLeft)
        self._parts: list[StatPanel | _Posting] = []
        if record is None:
            layout.addWidget(text("Could not be read. Your records were not changed."))
            return
        if not record.postings:
            layout.addWidget(text("No postings recorded."))
            return
        squadrons, medals = record.squadrons, record.decorations
        self._parts.append(StatPanel([
            ("In service since", record.since, date_text(record.since)),
            ("Rank", record.rank, _recorded(record.rank)),
            ("Squadron" if squadrons == 1 else "Squadrons", FieldValue.known(squadrons), str(squadrons)),
            ("Decoration" if medals == 1 else "Decorations", FieldValue.known(medals), str(medals))]))
        self._parts.extend(_Posting(posting) for posting in record.postings)
        for part in self._parts:
            layout.addWidget(part)
        if record.undated_decorations:
            layout.addWidget(text(
                f"Decorations without a recorded date: {', '.join(record.undated_decorations)}."))

    def adapt(self, width: int) -> None:
        for part in self._parts:
            part.adapt(width)
