"""The career's pilot among the historical aces of the simulator, on the day of the campaign."""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..career_views import AceRow, AceStanding, SquadronGap
from ..ui_theme import COLORS, SIZES
from .formatting import day_text
from .painting import PaperCard
from .widgets import NARROW, Columns, Field, pad, text

_GAPS = {
    SquadronGap.NO_GAME_FOLDER: "The game's list of aces was not found on this computer.",
    SquadronGap.NO_SQUADRON_OR_DATE: "The date of this career could not be read.",
    SquadronGap.UNREADABLE: "The game's list of aces could not be read.",
}
_TOP = Qt.AlignmentFlag.AlignTop
_RIGHT = Qt.AlignmentFlag.AlignRight


def ordinal(number: int) -> str:
    ending = "th" if number % 100 in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{ending}"


def _victories(count: int) -> str:
    return f"{count} {'victory' if count == 1 else 'victories'}"


def _whose(standing: AceStanding) -> str:
    return "Aces of all nations" if standing.all_nations else f"{standing.nation} aces"


class _Place(PaperCard):
    """The place, and what the next one takes."""

    def __init__(self, standing: AceStanding) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        pad(layout)
        self._columns: Columns | None = None
        if standing.place is None:
            layout.addWidget(text(
                "No place on this list" if standing.fallen else "You have no place yet", "paperTitle"))
            layout.addWidget(text(
                "The confirmed victories are not recorded." if standing.victories is None else
                "This career ended without a confirmed victory." if standing.fallen else
                "Your first confirmed victory puts you on this list. "
                "Claims still waiting for an answer do not count.", "paper"))
            return
        place, facts = QWidget(), QWidget()
        for part in (place, facts):
            inside = QVBoxLayout(part)
            inside.setContentsMargins(0, 0, 0, 0)
        shown = text(ordinal(standing.place), "paperDisplay")
        shown.setAccessibleName(f"Your place: {ordinal(standing.place)}")
        whose = "airmen of all nations" if standing.all_nations else f"{standing.nation} airmen"
        for label in (text("Your place", "paperMuted"), shown,
                      text(f"of {standing.listed} {whose} with a victory by this day, you included", "paperMuted")):
            _box(place).addWidget(label)
        _box(place).addStretch(1)
        _box(facts).setSpacing(SIZES["space.3"])
        _box(facts).addWidget(Field("Your confirmed victories", str(standing.victories)))
        ahead = standing.ahead
        if ahead is None:
            _box(facts).addWidget(Field("Next ahead of you", "No one"))
        else:
            missing = ahead.victories - (standing.victories or 0)
            _box(facts).addWidget(Field(
                "Next ahead of you", f"{ahead.name}, {_victories(ahead.victories)}",
                "" if standing.fallen else f"{'One' if missing == 1 else missing} more confirmed "
                f"{'victory' if missing == 1 else 'victories'} and you draw level."))
        self._columns = Columns([(place, 1), (facts, 3)])
        layout.addWidget(self._columns)

    def adapt(self, width: int) -> None:
        if self._columns is not None:
            self._columns.adapt(width)


def _box(widget: QWidget) -> QVBoxLayout:
    layout = widget.layout()
    assert isinstance(layout, QVBoxLayout)
    return layout


class _Table(QWidget):
    """One line for each airman; a narrow page moves rank and nation below the name."""

    def __init__(self, standing: AceStanding) -> None:
        super().__init__()
        self._nations = standing.all_nations
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(0)
        self._wide: list[QWidget] = []  # Shown only while there is room.
        self._below: list[tuple[QLabel, QLabel]] = []  # What takes their place, and what it replaces.
        self._lines: list[QWidget] = []
        self._own: QWidget | None = None
        for column, header in enumerate(("Place", "Name", "Rank", "Nation", "Victories")):
            label = text(header, "paperMuted")
            if column == 4:
                label.setAlignment(_RIGHT)
            self._cell(label, 0, column)
        for line, row in enumerate(standing.rows, start=1):
            if isinstance(row, int):
                gap = text(f"{row} more {'airman' if row == 1 else 'airmen'}", "paperMuted")
                self._lines.append(self._cell(gap, line, 1))
            else:
                self._airman(row, line)
        self._stretch(narrow=False)

    def _cell(self, inside: QWidget, line: int, column: int) -> QWidget:
        """Each cell carries the room around it, so that the lines below can run under all of them."""
        cell = QWidget()
        layout = QVBoxLayout(cell)
        layout.setContentsMargins(SIZES["space.3"], SIZES["space.2"], SIZES["space.3"], SIZES["space.2"])
        layout.setSpacing(0)
        layout.addWidget(inside, 0, _TOP)
        self._grid.addWidget(cell, line, column)
        if column == 2 or column == 3 and self._nations:
            self._wide.append(cell)
        elif column == 3:
            cell.hide()
        return cell

    def _airman(self, row: AceRow, line: int) -> None:
        plain, small = ("strong", "muted") if row.own else ("paper", "paperMuted")
        name = f"{row.name} (you)" if row.own else row.name
        who = QWidget()
        lines = QVBoxLayout(who)
        lines.setContentsMargins(0, 0, 0, 0)
        lines.setSpacing(0)
        lines.addWidget(text(name, plain))
        died = f"Died {day_text(row.died_on)}" if row.died_on is not None else ""
        always = text(died, small)
        if not died:
            always.hide()  # Showing it here, without a parent yet, would open a window of its own.
        narrow = text(" · ".join(part for part in (row.rank, row.nation if self._nations else "", died) if part), small)
        narrow.hide()
        lines.addWidget(always)
        lines.addWidget(narrow)
        self._below.append((narrow, always))
        for column, value in ((0, str(row.place)), (2, row.rank), (3, row.nation), (4, str(row.victories))):
            label = text(value, plain)
            label.setAccessibleName(f"{name}, {('Place', '', 'Rank', 'Nation', 'Victories')[column]}: {value}")
            if column == 4:
                label.setAlignment(_RIGHT)
            self._cell(label, line, column)
        cell = self._cell(who, line, 1)
        self._lines.append(cell)
        if row.own:
            self._own = cell

    def _stretch(self, narrow: bool) -> None:
        for column, share in enumerate((0, 5, 0 if narrow else 3, 3 if self._nations and not narrow else 0, 0)):
            self._grid.setColumnStretch(column, share)

    def adapt(self, width: int) -> None:
        narrow = width < NARROW
        for cell in self._wide:
            cell.setVisible(not narrow)
        for instead, always in self._below:
            instead.setVisible(narrow and bool(instead.text()))
            always.setVisible(not narrow and bool(always.text()))
        self._stretch(narrow)

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        if self._own is not None:
            painter.fillRect(0, self._own.y(), self.width(), self._own.height(), QColor(COLORS["color.surface.felt"]))
        for index, line in enumerate(self._lines):
            painter.fillRect(0, line.y(), self.width(), SIZES["border.hairline" if index else "border.emphasis"],
                             QColor(COLORS["color.border.paper" if index else "color.text.muted-ink"]))
        painter.end()


class _List(PaperCard):
    def __init__(self, standing: AceStanding) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        pad(layout)
        layout.setSpacing(SIZES["space.3"])
        layout.addWidget(text(_whose(standing), "paperTitle"))
        self._table = _Table(standing) if standing.rows else None
        layout.addWidget(self._table or text("No ace has a victory by this day.", "paper"))
        layout.addWidget(text("Only aces whose victories the game dates are counted. "
                              "Equal scores share a place.", "paperMuted"))

    def adapt(self, width: int) -> None:
        if self._table is not None:
            self._table.adapt(width)


class AcesPage(QWidget):
    """The list in place of the reports, with the way back."""

    title = "Among the Aces"

    def __init__(self, standing: AceStanding | SquadronGap, all_nations: bool,
                 choose: Callable[[bool], None], close: Callable[[], None]) -> None:
        super().__init__()
        self.all_nations = all_nations
        self.scopes: dict[bool, QPushButton] = {}
        self._parts: list[_Place | _List] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SIZES["space.6"])
        back = QPushButton("Back to reports")
        back.clicked.connect(lambda: close())
        self.setFocusProxy(back)
        layout.addWidget(back, 0, Qt.AlignmentFlag.AlignLeft)
        if isinstance(standing, SquadronGap):
            self.purpose = "Your confirmed victories beside those of the historical aces."
            layout.addWidget(text(_GAPS[standing]))
            return
        what = "the day of the last flight" if standing.fallen else "the day your campaign has reached"
        self.purpose = f"Confirmed victories up to {day_text(standing.on)}, {what}."
        if standing.nation:
            row = QHBoxLayout()
            row.setSpacing(SIZES["space.3"])
            for every, caption in ((False, f"{standing.nation} aces"), (True, "All nations")):
                button = self.scopes[every] = QPushButton(caption)
                button.setObjectName("scope")
                button.setCheckable(True)
                button.setAutoExclusive(True)
                button.setChecked(every == all_nations)
                button.clicked.connect(lambda checked=False, every=every: choose(every))
                row.addWidget(button)
            row.addStretch(1)
            layout.addLayout(row)
        self._parts += [_Place(standing), _List(standing)]
        for part in self._parts:
            layout.addWidget(part)

    def adapt(self, width: int) -> None:
        for part in self._parts:
            part.adapt(width)
