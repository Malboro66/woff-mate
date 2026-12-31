"""Mission log: one native table over a read-only model, and the selected mission."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime
from itertools import groupby
from typing import Any, NamedTuple

from PySide6.QtCore import (
    QAbstractTableModel,
    QEvent,
    QItemSelection,
    QItemSelectionModel,
    QModelIndex,
    QPersistentModelIndex,
    QRect,
    QRectF,
    Qt,
)
from PySide6.QtGui import (
    QColor,
    QFocusEvent,
    QFontMetrics,
    QPainter,
    QPen,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QPushButton,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from ..career_views import DaysWithoutFlying, MissionReport
from ..ui_contracts import (
    DiaryEntryId,
    DiaryEntryView,
    FieldValue,
    MissionId,
    MissionSummary,
)
from ..ui_theme import COLORS, SIZES
from .campaign_map import FlightMap, MapPicture
from .claims import claim_words
from .diary import told
from .formatting import (
    date_text,
    day_text,
    days_text,
    duration_text,
    ended_badly,
    excerpt,
    field_text,
    minutes_text,
    moment_text,
    month_name,
    short_day_text,
    short_text,
    time_text,
)
from .operations import Flights
from .painting import PaperCard, theme_font
from .widgets import MEDIUM, NARROW, Fact, link, pad, restyle, text

Index = QModelIndex | QPersistentModelIndex
Diary = Mapping[MissionId, DiaryEntryView]
Row = MissionSummary | DaysWithoutFlying

HEADERS = ("Date", "Time", "Mission", "Result", "In the air", "Claims")
DATE, TIME, TITLE, RESULT, AIR, CLAIMS = range(6)
_WIDTHS = {DATE: 84, TIME: 60, RESULT: 122, AIR: 96, CLAIMS: 126}
_NARROW_WIDTHS = {DATE: 72, TIME: 56, RESULT: 96}
_BESIDES = (AIR, CLAIMS)  # A narrow window tells them below the table.
_PANEL_WIDTH = 350
_BAND = SIZES["size.nav"]  # The month over its first row.
_VISIBLE_ROWS = 6
_NO_DIARY = "The war diary is not available."
_NO_ENTRY = "No diary entry is linked to this mission."

_LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
_RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
_NO_FLIGHTS = Flights()
OPEN_MAP = ("See it on the campaign map", "Open the campaign map")  # The second when the flight has no place on it.


def index_diary(entries: tuple[DiaryEntryView, ...]) -> Diary:
    """Entries by mission ID only; the lowest entry ID wins a tie."""
    found: dict[MissionId, DiaryEntryView] = {}
    for entry in sorted(entries, key=lambda item: item.diary_entry_id.value):
        if entry.mission_id.value is not None:
            found.setdefault(entry.mission_id.value, entry)
    return found


def diary_words(diary: Diary | None, mission_id: MissionId) -> tuple[DiaryEntryView | None, str]:
    """The entry of a mission, and what to show of it or why there is nothing to show."""
    if diary is None:
        return None, _NO_DIARY
    entry = diary.get(mission_id)
    if entry is None:
        return None, _NO_ENTRY
    return entry, (excerpt(told(entry)) if entry.narrative.value is not None
                   else field_text(entry.narrative))


def _full_text(mission: MissionSummary, column: int, flights: Flights) -> str:
    if column == DATE:
        return date_text(mission.occurred_at)
    if column == TIME:
        return time_text(mission.occurred_at)
    if column == AIR:
        minutes = flights.minutes.get(mission.mission_id)
        return duration_text(minutes) if minutes is not None else "Not available"
    if column == CLAIMS:
        return claim_words(mission, flights.stamps)
    return field_text(mission.title if column == TITLE else mission.result)


def _leave_text(days: DaysWithoutFlying) -> str:
    if days.back is None:
        return "Went on leave."
    count = (days.back - days.first).days
    length = f"{24 * count} hours" if count <= 3 else f"{count} days"
    return f"On leave for {length}. Back on {day_text(days.back)}."


def _said_of(days: DaysWithoutFlying, column: int, role: Qt.ItemDataRole) -> str | None:
    """The dates, then one sentence over the other columns."""
    when = days_text(days.first, days.last)
    why = _leave_text(days) if days.on_leave else " ".join(f"No flight. {days.weather}".split())
    if role == Qt.ItemDataRole.DisplayRole:
        return {DATE: when, TIME: why}.get(column, "")
    if role in (Qt.ItemDataRole.ToolTipRole, Qt.ItemDataRole.AccessibleTextRole):
        return f"{when}: {why}"
    return None


def _optional(mission: MissionSummary, column: int, flights: Flights) -> FieldValue | None:
    """The field of a column that shortens when its value is unavailable."""
    return {RESULT: mission.result, CLAIMS: mission.claims,
            AIR: flights.minutes.get(mission.mission_id)}.get(column)


def _month_of(row: Row) -> tuple[int, int] | None:
    day = row.last if isinstance(row, DaysWithoutFlying) else row.occurred_at.value
    return (day.year, day.month) if day is not None else None


class MonthSum(NamedTuple):
    name: str
    flown: str  # `9 flights, 10 h 15 min`; the time only while every flight states its own.


def _months(rows: tuple[Row, ...], flights: Flights) -> dict[int, MonthSum]:
    """The month that begins at each of these rows."""
    found: dict[int, MonthSum] = {}
    place = 0
    for month, group in groupby(rows, _month_of):
        listed = list(group)
        flown = [row for row in listed if isinstance(row, MissionSummary)]
        first = listed[0]
        day = first.last if isinstance(first, DaysWithoutFlying) else first.occurred_at.value
        minutes = [value.value for row in flown if (value := flights.minutes.get(row.mission_id)) is not None
                   and value.value is not None]
        said = f"{len(flown)} {'flight' if len(flown) == 1 else 'flights'}" if flown else "No flights"
        if flown and len(minutes) == len(flown):
            said += f", {minutes_text(sum(minutes))}"
        found[place] = MonthSum(month_name(day) if month is not None and day is not None else "Date unknown", said)
        place += len(listed)
    return found


def _in_order(missions: tuple[MissionSummary, ...], days: tuple[DaysWithoutFlying, ...]) -> tuple[Row, ...]:
    """The missions in their own order, newest first, with the days without flying in their places."""
    rows: list[Row] = []
    left = list(days)
    for mission in missions:
        flown = mission.occurred_at.value
        # A leave that begins on the day of a flight comes after it.
        while left and flown is not None and (
                left[0].first > flown.date() or left[0].on_leave and left[0].first == flown.date()):
            rows.append(left.pop(0))
        rows.append(mission)
    return (*rows, *left)


class MissionModel(QAbstractTableModel):
    """Presents the contract tuple in its own order; text is made only on request."""

    def __init__(self, missions: tuple[MissionSummary, ...], days: tuple[DaysWithoutFlying, ...],
                 flights: Flights, parent: QWidget) -> None:
        super().__init__(parent)
        self.flights = flights
        self.rows = _in_order(missions, days)
        self.months = _months(self.rows, flights)
        self._places = {row.mission_id if isinstance(row, MissionSummary) else row: place
                        for place, row in enumerate(self.rows)}

    def row_of(self, row: MissionId | DaysWithoutFlying | None) -> int | None:
        return self._places.get(row) if row is not None else None

    def row_near(self, days: DaysWithoutFlying) -> int | None:
        """The newest row that is not after these days."""
        for place, row in enumerate(self.rows):
            day = row.last if isinstance(row, DaysWithoutFlying) else row.occurred_at.value
            if day is not None and (day.date() if isinstance(day, datetime) else day) <= days.last:
                return place
        return None

    def flags(self, index: Index) -> Qt.ItemFlag:
        """Days without flying are read, never chosen."""
        if index.isValid() and isinstance(self.rows[index.row()], DaysWithoutFlying):
            return Qt.ItemFlag.ItemNeverHasChildren
        return super().flags(index)

    def rowCount(self, parent: Index = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent: Index = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(HEADERS)

    def data(self, index: Index, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        mission, column = self.rows[index.row()], index.column()
        if isinstance(mission, DaysWithoutFlying):
            return _said_of(mission, column, Qt.ItemDataRole(role))
        if role == Qt.ItemDataRole.DisplayRole:
            value = _optional(mission, column, self.flights)
            if value is not None and value.value is None:
                return short_text(value)
            # A cell is one line; the tooltip and the panel keep the supplied line breaks.
            return " ".join(_full_text(mission, column, self.flights).split())
        if role == Qt.ItemDataRole.ToolTipRole:
            return _full_text(mission, column, self.flights)
        if role == Qt.ItemDataRole.AccessibleTextRole:
            return f"{HEADERS[column]}: {_full_text(mission, column, self.flights)}"
        if role == Qt.ItemDataRole.AccessibleDescriptionRole and column == DATE:
            # Up and Down stay in this column, so it also carries the rest of the row.
            return ", ".join(f"{HEADERS[other]}: {_full_text(mission, other, self.flights)}"
                             for other in range(TIME, len(HEADERS)))
        return None

    def headerData(self, section: int, orientation: Qt.Orientation,
                   role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if orientation != Qt.Orientation.Horizontal:
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return HEADERS[section]
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return _LEFT
        return None


class _RowPainter(QStyledItemDelegate):
    """Fixed cells: no widget, no measuring, one marker on the selected row."""

    def __init__(self, table: MissionTable) -> None:
        super().__init__(table)
        self._table = table
        self._title = theme_font("type.heading-2", heading=True)
        self._stamp = theme_font("type.stamp", stamp=True)
        self._quiet = theme_font("type.small")
        self._quiet.setItalic(True)
        self._fonts = {(size, strong): theme_font(size, strong=strong)
                       for size in ("type.body", "type.small") for strong in (False, True)}

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: Index) -> None:
        # PySide exposes these option members at run time without typing them.
        rect: QRect = getattr(option, "rect")
        state: QStyle.StateFlag = getattr(option, "state")
        selected = bool(state & QStyle.StateFlag.State_Selected)
        column = index.column()
        painter.save()
        row = self._table.row(index.row())
        month = self._table.month(index.row())
        if month is not None:
            self._paint_month(painter, QRect(rect.left(), rect.top(), rect.width(), _BAND), month)
            rect = rect.adjusted(0, _BAND, 0, 0)
        if isinstance(row, DaysWithoutFlying):
            self._paint_days(painter, rect, row)
            painter.restore()
            return
        if selected:
            painter.fillRect(rect, QColor(COLORS["color.surface.paper-raised"]))
        line = SIZES["border.hairline"]
        painter.fillRect(QRect(rect.left(), rect.bottom() + 1 - line, rect.width(), line),
                         QColor(COLORS["color.border.paper"]))
        if selected and column == DATE:
            painter.fillRect(QRect(rect.left(), rect.top(), SIZES["border.marker"], rect.height()),
                             QColor(COLORS["color.selection.paper"]))
        shown = str(index.data())
        value = _optional(row, column, self._table.flights)
        absent = value is not None and value.value is None
        when = row.occurred_at.value
        if column == DATE and when is not None:
            shown = short_day_text(when)  # The month over the rows states the year.
        small = self._table.narrow or absent
        font = self._title if column == TITLE else self._fonts["type.small" if small else "type.body", selected]
        padding = SIZES["space.2"]
        area = QRectF(rect).adjusted(self._table.edge if column == DATE else padding, 0, -SIZES["space.1"], 0)
        answers = self._table.flights.stamps.get(row.mission_id, ()) if column == CLAIMS else ()
        if len(answers) == 1 and not absent and "," not in shown and self._paint_stamp(painter, area, shown, answers[0][1]):
            painter.restore()
            return
        bad = column == RESULT and not absent and ended_badly(row.result)
        quiet = absent or column == CLAIMS and shown == "None"
        painter.setFont(font)
        painter.setPen(QColor(COLORS["color.paper.rejected" if bad else
                                     "color.text.muted-ink" if quiet else "color.text.ink"]))
        fitted = QFontMetrics(font).elidedText(shown, Qt.TextElideMode.ElideRight, int(area.width()))
        painter.drawText(area, int(_LEFT), fitted)
        painter.restore()

    def _paint_stamp(self, painter: QPainter, area: QRectF, words: str, answer: str) -> bool:
        """The answer in a box; False when the column has no room for it."""
        measure, inside = QFontMetrics(self._stamp), SIZES["space.2"]
        width, height = measure.horizontalAdvance(words) + 2 * inside, SIZES["space.6"]
        if width > area.width():
            return False
        color, line = QColor(COLORS[f"color.paper.{answer}"]), SIZES["border.emphasis"]
        box = QRectF(area.left() + line / 2, area.center().y() - height / 2, width, height)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(color, line))
        painter.drawRoundedRect(box, SIZES["radius.control"], SIZES["radius.control"])
        painter.setFont(self._stamp)
        painter.drawText(box, int(Qt.AlignmentFlag.AlignCenter), words)
        return True

    def _paint_month(self, painter: QPainter, rect: QRect, month: MonthSum) -> None:
        """Every cell of the row draws its part of one band, so the words cross the columns."""
        painter.save()
        painter.setClipRect(rect)
        painter.fillRect(rect, QColor(COLORS["color.surface.paper-dim"]))
        line = SIZES["border.hairline"]
        painter.fillRect(QRect(rect.left(), rect.bottom() + 1 - line, rect.width(), line),
                         QColor(COLORS["color.border.paper"]))
        whole = QRectF(self._table.edge, rect.top(), self._table.viewport().width() - self._table.edge - SIZES["space.4"],
                       rect.height())
        painter.setFont(self._title)
        painter.setPen(QColor(COLORS["color.text.ink"]))
        painter.drawText(whole, int(_LEFT), month.name)
        painter.setFont(self._fonts["type.small", False])
        painter.setPen(QColor(COLORS["color.text.muted-ink"]))
        painter.drawText(whole, int(_RIGHT), month.flown)
        painter.restore()

    def _paint_days(self, painter: QPainter, rect: QRect, days: DaysWithoutFlying) -> None:
        """One cell over the whole row; a long span of days moves the sentence to the right."""
        line = SIZES["border.hairline"]
        painter.fillRect(QRect(rect.left(), rect.bottom() + 1 - line, rect.width(), line),
                         QColor(COLORS["color.border.paper"]))
        when, why = (_said_of(days, column, Qt.ItemDataRole.DisplayRole) or "" for column in (DATE, TIME))
        if when.endswith(f" {days.last.year}") and days.first.year == days.last.year:
            when = when.rsplit(" ", 1)[0]
        padding = SIZES["space.2"]
        painter.setFont(self._quiet)
        painter.setPen(QColor(COLORS["color.text.muted-ink"]))
        measure = QFontMetrics(self._quiet)
        area = QRectF(rect).adjusted(self._table.edge, 0, -padding, 0)
        painter.drawText(area, int(_LEFT), when)
        start = max(self._table.columnWidth(DATE) + padding - self._table.edge, measure.horizontalAdvance(when) + padding)
        area.setLeft(area.left() + start)
        painter.drawText(area, int(_LEFT),
                         measure.elidedText(why, Qt.TextElideMode.ElideRight, int(area.width())))


class MissionTable(QTableView):
    """Row selection by keyboard or pointer; Tab enters and leaves once."""

    def __init__(self, missions: tuple[MissionSummary, ...], days: tuple[DaysWithoutFlying, ...] = (),
                 flights: Flights = _NO_FLIGHTS) -> None:
        super().__init__()
        self.narrow = False
        self.flights = flights
        self.edge = SIZES["space.4"]  # Before the first column.
        self._model = MissionModel(missions, days, flights, self)
        self.setModel(self._model)
        for place, row in enumerate(self._model.rows):
            if isinstance(row, DaysWithoutFlying):
                self.setSpan(place, DATE, 1, len(HEADERS))
        self.setItemDelegate(_RowPainter(self))
        count = len(missions)
        self.setAccessibleName(f"Mission log, {count} {'mission' if count == 1 else 'missions'}")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setShowGrid(False)
        self.setCornerButtonEnabled(False)
        self.setTabKeyNavigation(False)
        self.setWordWrap(False)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.viewport().setAutoFillBackground(False)
        rows = self.verticalHeader()
        rows.hide()
        rows.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        rows.setDefaultSectionSize(SIZES["size.row"])
        for place in self._model.months:
            rows.resizeSection(place, SIZES["size.row"] + _BAND)
        header = self.horizontalHeader()
        header.setSectionsClickable(False)
        header.setHighlightSections(False)
        header.setFixedHeight(SIZES["size.control"])
        header.setMinimumSectionSize(0)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(TITLE, QHeaderView.ResizeMode.Stretch)
        self.set_narrow(False)

    def row(self, place: int) -> Row:
        return self._model.rows[place]

    def month(self, place: int) -> MonthSum | None:
        """The month that begins at this row."""
        return self._model.months.get(place)

    def mission(self, place: int) -> MissionSummary:
        row = self.row(place)
        if isinstance(row, DaysWithoutFlying):
            raise ValueError("not a mission")
        return row

    def set_narrow(self, narrow: bool) -> None:
        self.narrow = narrow
        restyle(self, "narrow", "true" if narrow else "false")
        header = self.horizontalHeader()
        header.style().unpolish(header)
        header.style().polish(header)
        for column, width in (_NARROW_WIDTHS if narrow else _WIDTHS).items():
            header.resizeSection(column, width)
        for column in _BESIDES:
            self.setColumnHidden(column, narrow or column == AIR and not self.flights.minutes)

    def rows_height(self) -> int:
        """Header plus up to six rows, inside the focus ring."""
        rows = min(self._model.rowCount(), _VISIBLE_ROWS)
        bands = sum(place < rows for place in self._model.months)
        return SIZES["size.control"] + rows * SIZES["size.row"] + bands * _BAND + 2 * SIZES["border.focus"]

    def select(self, mission_id: MissionId | None) -> bool:
        row = self._model.row_of(mission_id)
        if row is None:
            return False
        self.setCurrentIndex(self._model.index(row, DATE))
        return True

    def selected_row(self) -> int | None:
        rows = self.selectionModel().selectedRows()
        return rows[0].row() if rows else None

    def first_shown(self) -> MissionId | DaysWithoutFlying | None:
        """The row at the top, or None at the start of the log, where new flights appear."""
        place = self.rowAt(0) if self.verticalScrollBar().value() else -1
        if place < 0:
            return None
        row = self.row(place)
        return row if isinstance(row, DaysWithoutFlying) else row.mission_id

    def show_first(self, first: MissionId | DaysWithoutFlying | None) -> None:
        row = self._model.row_of(first)
        if row is None and isinstance(first, DaysWithoutFlying):
            row = self._model.row_near(first)  # A flight stored meanwhile may have changed these days.
        if row is None:
            self.scrollToTop()
        else:
            self.scrollTo(self._model.index(row, DATE), QAbstractItemView.ScrollHint.PositionAtTop)

    def show_selected(self) -> None:
        self.scrollTo(self.currentIndex(), QAbstractItemView.ScrollHint.EnsureVisible)

    def resizeEvent(self, event: QResizeEvent) -> None:
        """A row on screen before the resize is still there after it."""
        row = self.visualRect(self.currentIndex())
        shown = row.isValid() and row.top() < event.oldSize().height() and row.bottom() >= 0
        super().resizeEvent(event)
        if shown:
            self.show_selected()

    def selected_rect(self) -> QRect:
        """The selected row in the coordinates of the table."""
        row = self.visualRect(self.currentIndex())
        return QRect(self.viewport().mapTo(self, row.topLeft()), row.size())

    def moveCursor(self, action: QAbstractItemView.CursorAction,
                   modifiers: Qt.KeyboardModifier) -> QModelIndex:
        actions = QAbstractItemView.CursorAction
        missions = [place for place, row in enumerate(self._model.rows) if isinstance(row, MissionSummary)]
        if not missions:
            return QModelIndex()
        first, last = missions[0], missions[-1]
        current = self.currentIndex()
        step = 0
        if action == actions.MoveHome or not current.isValid():  # Nothing selected yet: start at the first one.
            place = first
        elif action == actions.MoveEnd:
            place, step = last, 1
        else:
            reached = super().moveCursor(action, modifiers)
            if not reached.isValid():
                return reached
            step = 1 if reached.row() > current.row() else -1
            place = min(max(reached.row(), first), last)
            while isinstance(self.row(place), DaysWithoutFlying):
                place += step
        target = self._model.index(place, max(current.column(), DATE))
        # No key reaches the days outside the flights, so they come into view.
        down = step > 0 or action in (actions.MoveDown, actions.MovePageDown, actions.MoveNext)
        if place == (last if down else first):
            self.scrollTo(self._model.index(self._model.rowCount() - 1 if down else 0, DATE))
            self.scrollTo(target)
        return target

    def selectionCommand(self, index: Index, event: QEvent | None = None
                         ) -> QItemSelectionModel.SelectionFlag:
        flags = QItemSelectionModel.SelectionFlag
        # Empty space and Ctrl+click never leave the panel without its mission.
        chosen = index.isValid() and isinstance(self.row(index.row()), MissionSummary)
        return flags.ClearAndSelect | flags.Rows if chosen else flags.NoUpdate

    def focusInEvent(self, event: QFocusEvent) -> None:
        selected = self.selected_row() is not None
        super().focusInEvent(event)
        if not selected:  # Qt marks a current cell; focus alone must not look like a choice.
            self.selectionModel().clear()


class MissionPanel(PaperCard):
    """The selected mission and what the war diary says about it."""

    def __init__(self, diary: Diary | None, open_entry: Callable[[DiaryEntryId], None],
                 open_report: Callable[[MissionId], None] | None = None, flights: Flights = _NO_FLIGHTS,
                 report_of: Callable[[MissionId], MissionReport | None] | None = None,
                 open_map: Callable[[], None] | None = None) -> None:
        super().__init__()
        self._flights, self._report_of = flights, report_of
        self._narrow = False
        self.picture: MapPicture | None = None
        self.map = FlightMap()
        self._diary = diary
        self._entry: DiaryEntryView | None = None
        self._mission: MissionSummary | None = None
        layout = QVBoxLayout(self)
        pad(layout)
        layout.setSpacing(SIZES["space.2"])
        self._title = text("", "paperHeading")
        self._hint = text("Select a mission to see its details.", "paper")
        self._when = text("", "paperMuted")
        self._aircraft = Fact("Aircraft", "")
        self._result = Fact("Result", "")
        self._air = Fact("In the air", "")
        self._crew = Fact("Flew with you", "")
        self._claims = Fact("Claims", "")
        self.report = QPushButton("Open mission report")
        self.report.clicked.connect(lambda: self._open_report(open_report))
        self._has_reports = open_report is not None
        self._section = text("From the war diary", "paperTitle")
        self._narrative = text("", "paper")
        self._link = link("Open diary entry", lambda: self._open(open_entry))
        self._to_map = link(OPEN_MAP[0], lambda: open_map() if open_map is not None else None)
        self._has_map = open_map is not None
        self._details = (self._title, self._when, self._aircraft, self._result, self._air, self._crew,
                         self._claims, self._section, self._narrative)
        self._values: tuple[Callable[[str], None], ...] = (
            self._title.setText, self._when.setText, self._aircraft.show_value, self._result.show_value,
            self._air.show_value, self._crew.show_value, self._claims.show_value, self._narrative.setText)
        layout.addWidget(self.map)
        for part in (self._hint, *self._details, self._link):
            layout.addWidget(part)
        layout.addStretch(1)
        layout.addWidget(self.report)
        layout.addWidget(self._to_map)
        self.show_mission(None)

    def _open(self, open_entry: Callable[[DiaryEntryId], None]) -> None:
        if self._entry is not None:
            open_entry(self._entry.diary_entry_id)

    def _open_report(self, open_report: Callable[[MissionId], None] | None) -> None:
        if self._mission is not None and open_report is not None:
            open_report(self._mission.mission_id)

    def show_mission(self, mission: MissionSummary | None) -> None:
        # Empty first and compose before showing: a failure on the way leaves an
        # empty panel, never one mission's title over another's narrative.
        self._mission = None
        self._show(("",) * len(self._values), "none", None)
        if mission is None:
            return
        entry, said = diary_words(self._diary, mission.mission_id)
        report = self._report_of(mission.mission_id) if self._report_of is not None else None
        crew = len(report.companions) if report is not None else 0
        minutes = self._flights.minutes.get(mission.mission_id)
        self._mission = mission
        title, when = field_text(mission.title), moment_text(mission.occurred_at)
        self._show((title, when, field_text(report.aircraft) if report is not None else "",
                    field_text(mission.result), duration_text(minutes) if minutes is not None else "",
                    f"{crew} {'airman' if crew == 1 else 'airmen'}" if crew else "",
                    claim_words(mission, self._flights.stamps), said), f"{title}, {when}", entry, chosen=True)
        place = self._flights.places.get(mission.mission_id)
        self.map.show_flight(place, self.picture)
        self._to_map.setText(OPEN_MAP[0 if place is not None else 1])

    def set_narrow(self, narrow: bool) -> None:
        """The panel tells what a narrow table leaves out."""
        self._narrow = narrow
        self._show_facts()

    def _show_facts(self) -> None:
        chosen = self._mission is not None
        for fact in (self._aircraft, self._crew):
            fact.setVisible(chosen and bool(fact.value.text()))
        self._air.setVisible(chosen and self._narrow and bool(self._air.value.text()))
        # Two different answers never fit in the table.
        self._claims.setVisible(chosen and (self._narrow or "," in self._claims.value.text()))

    def _show(self, values: tuple[str, ...], name: str, entry: DiaryEntryView | None,
              chosen: bool = False) -> None:
        self._entry = entry
        self.setAccessibleName(f"Selected mission: {name}")
        for show, value in zip(self._values, values):
            show(value)
        self._hint.setVisible(not chosen)
        for part in self._details:
            part.setVisible(chosen)
        self._show_facts()
        if not chosen:
            self.map.show_flight(None, None)
        self._to_map.setVisible(chosen and self._has_map)
        self._link.setVisible(entry is not None)
        self.report.setVisible(chosen and self._has_reports)


class MissionLog(QWidget):
    """Table and panel; the caller keeps the selected MissionId."""

    def __init__(self, missions: tuple[MissionSummary, ...], diary: Diary | None,
                 selected: Callable[[MissionId | None], None],
                 open_entry: Callable[[DiaryEntryId], None],
                 open_report: Callable[[MissionId], None] | None = None,
                 days: tuple[DaysWithoutFlying, ...] = (), flights: Flights = _NO_FLIGHTS,
                 report_of: Callable[[MissionId], MissionReport | None] | None = None,
                 open_map: Callable[[], None] | None = None) -> None:
        super().__init__()
        self._selected = selected
        self.table = MissionTable(missions, days, flights)
        self.panel = MissionPanel(diary, open_entry, open_report, flights, report_of, open_map)
        sheet = PaperCard()
        inside = QVBoxLayout(sheet)
        # The table keeps clear of the card border and of its rounded corners.
        inside.setContentsMargins(SIZES["border.hairline"], SIZES["space.1"],
                                  SIZES["border.hairline"], SIZES["space.2"])
        inside.addWidget(self.table)
        self._hint = text("Claims are shown below for the selected mission.")
        left = QWidget()
        column = QVBoxLayout(left)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(SIZES["space.2"])
        column.addWidget(sheet, 1)
        column.addWidget(self._hint)
        self._box = QHBoxLayout(self)
        self._box.setContentsMargins(0, 0, 0, 0)
        self._box.setSpacing(SIZES["space.4"])
        self._box.addWidget(left, 1)
        self._box.addWidget(self.panel)
        self.table.selectionModel().selectionChanged.connect(self._changed)
        self.adapt(MEDIUM)

    def _changed(self, chosen: QItemSelection, dropped: QItemSelection) -> None:
        row = self.table.selected_row()
        mission = self.table.mission(row) if row is not None else None
        self._selected(mission.mission_id if mission is not None else None)
        self.panel.show_mission(mission)

    def adapt(self, width: int) -> None:
        beside = width >= MEDIUM
        self.table.set_narrow(width < NARROW)
        self._hint.setVisible(width < NARROW)
        self.panel.set_narrow(width < NARROW)
        self._box.setDirection(QHBoxLayout.Direction.LeftToRight if beside
                               else QHBoxLayout.Direction.TopToBottom)
        height = self.table.rows_height()
        self.table.setMinimumHeight(height)
        self.table.setMaximumHeight(_UNBOUNDED if beside else height)
        self.panel.setMinimumWidth(_PANEL_WIDTH if beside else 0)
        self.panel.setMaximumWidth(_PANEL_WIDTH if beside else _UNBOUNDED)
        vertical = QSizePolicy.Policy.Expanding if beside else QSizePolicy.Policy.Preferred
        self.setSizePolicy(QSizePolicy.Policy.Expanding, vertical)


_UNBOUNDED = 16777215  # QWIDGETSIZE_MAX, which PySide does not export.
