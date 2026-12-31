"""Operations of a stored career: the latest flight on the map, the pilot and the last flights."""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..career_views import MapFlight, MissionReport
from ..ui_contracts import (
    FieldValue,
    MissionId,
    MissionSummary,
    PilotIdentityView,
    PilotStatistics,
)
from ..ui_theme import COLORS, SIZES, TYPE
from .campaign_map import FlightMap, MapPicture
from .claims import Stamps, claim_words, stamp
from .formatting import (
    duration_text,
    ended_badly,
    field_text,
    long_day_text,
    short_day_text,
    time_text,
)
from .overview import Portrait
from .painting import BiplanePanel, PaperCard, PinnedBoard
from .story import RuledCard
from .widgets import (
    NARROW,
    Columns,
    Fact,
    ImageHook,
    NameButton,
    game_picture,
    link,
    text,
)

_SIDE = 336  # The pilot, beside the latest flight.
_BEARING = 376
_BESIDE = 944  # The least width with room for both columns.
_NAME_WIDTHS = (40, 28, 20, 14)  # Characters in a line of a mission name, tried before a flight takes three lines.
_UNLIMITED = 16777215  # QWIDGETSIZE_MAX, which the binding does not offer.
_PHOTO = QSize(128, 160)


@dataclass(frozen=True)
class Flights:
    """What the records add to the lines of the mission log."""

    minutes: Mapping[MissionId, FieldValue[int]] = field(default_factory=dict)
    stamps: Stamps = field(default_factory=dict)
    places: Mapping[MissionId, MapFlight] = field(default_factory=dict)


def _column(*parts: QWidget, gap: str = "space.1") -> QWidget:
    column = QWidget()
    layout = QVBoxLayout(column)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(SIZES[gap])
    for part in parts:
        layout.addWidget(part)
    return column


def flight_facts(mission: MissionSummary, report: MissionReport | None, flights: Flights) -> list[Fact]:
    """What the record says of one flight. Airmen that no file named are left out, not counted as none."""
    unread = "Could not be read"
    facts = [Fact("Aircraft", field_text(report.aircraft) if report is not None else unread),
             Fact("Time in the air", duration_text(flights.minutes[mission.mission_id])
                  if mission.mission_id in flights.minutes else unread)]
    if report is not None and report.companions:
        count = len(report.companions)
        facts.append(Fact("Flew with you", f"{count} {'airman' if count == 1 else 'airmen'}"))
    facts.append(Fact("Claims", claim_words(mission, flights.stamps)))
    return facts


class LatestFlight(PaperCard):
    """The newest flight in words, and where it went."""

    def __init__(self, mission: MissionSummary, report: MissionReport | None, flights: Flights,
                 picture: MapPicture | None, open_report: Callable[[MissionId], None]) -> None:
        super().__init__()
        when = mission.occurred_at.value
        opener = QPushButton("Open mission report")
        opener.clicked.connect(lambda: open_report(mission.mission_id))
        said = _column(
            text("Latest mission", "paperMuted"), text(field_text(mission.title), "paperDisplay"),
            text(f"{long_day_text(when)}, {time_text(mission.occurred_at)}. {field_text(mission.result).rstrip('.')}."
                 if when is not None else field_text(mission.result), "paper"),
            *flight_facts(mission, report, flights))
        inside = said.layout()
        if isinstance(inside, QVBoxLayout):
            inside.setContentsMargins(SIZES["space.2"], SIZES["space.2"], 0, 0)
            inside.addStretch(1)
            inside.addSpacing(SIZES["space.3"])
            inside.addWidget(opener, 0, Qt.AlignmentFlag.AlignLeft)
        place = flights.places.get(mission.mission_id)
        self.map = FlightMap()
        self.map.show_flight(place, picture)
        shown: QWidget = self.map if place is not None else BiplanePanel()
        shown.setMinimumSize(SIZES["space.12"] * 5, SIZES["space.12"] * 5)
        self._columns = Columns([(said, 2), (shown, 3)])
        layout = QHBoxLayout(self)
        edge = SIZES["space.4"]
        layout.setContentsMargins(edge, edge, edge, edge)
        layout.addWidget(self._columns)

    def adapt(self, width: int) -> None:
        self._columns.adapt(width)


class NoFlight(PaperCard):
    """Why there is no latest flight to show, over the drawing of the biplane."""

    def __init__(self, open_log: Callable[[], None]) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        edge = SIZES["space.6"]
        layout.setContentsMargins(edge, edge, edge, edge)
        layout.addWidget(text("Latest mission", "paperMuted"))
        layout.addWidget(text("No recent mission in this overview", "paperTitle"))
        layout.addWidget(text("The mission log may still list earlier flights.", "paper"))
        layout.addWidget(link("Open mission log", open_log))
        drawing = BiplanePanel()
        drawing.setMinimumHeight(SIZES["space.12"] * 4)
        layout.addWidget(drawing, 1)


class PilotCard(PaperCard):
    """The pilot, the photo chosen in the game and the four counts of the career."""

    def __init__(self, pilot: PilotIdentityView, rank: str, statistics: PilotStatistics | None,
                 photo: bytes | None, image: ImageHook) -> None:
        super().__init__()
        name = field_text(pilot.display_name)
        portrait: QWidget | None = game_picture(photo, _PHOTO, f"Portrait of {name}", image)
        if portrait is None:
            empty = Portrait(False, name)
            empty.fit(_PHOTO)
            image(empty.draw)
            portrait = empty
        about = _column(text(name, "paperEntry"), *(text(line, "paper") for line in (
            rank, field_text(pilot.squadron_label), field_text(pilot.status)) if line))
        who = QHBoxLayout()
        who.setSpacing(SIZES["space.4"])
        who.addWidget(portrait, 0, Qt.AlignmentFlag.AlignTop)
        who.addWidget(about, 1, Qt.AlignmentFlag.AlignTop)
        layout = QVBoxLayout(self)
        edge = SIZES["space.6"]
        layout.setContentsMargins(edge, edge, edge, edge)
        layout.setSpacing(SIZES["space.4"])
        layout.addLayout(who)
        layout.addStretch(1)
        if statistics is None:
            return
        self._line = QFrame()
        self._line.setFixedHeight(SIZES["border.emphasis"])
        layout.addWidget(self._line)
        grid = QGridLayout()
        grid.setHorizontalSpacing(SIZES["space.4"])
        grid.setVerticalSpacing(SIZES["space.3"])
        grid.setColumnStretch(0, 2)
        grid.setColumnStretch(1, 3)
        for index, (caption, shown) in enumerate((
                ("Missions", field_text(statistics.missions)), ("Flight time", duration_text(statistics.flight_minutes)),
                ("Claims", field_text(statistics.claims)),
                ("Confirmed victories", field_text(statistics.confirmed_victories)))):
            number = text(shown, "paperHeading" if shown[:1].isdigit() else "paper")
            number.setMinimumHeight(TYPE["type.heading-1"].line_height)
            number.setAccessibleName(f"{caption}: {shown}")
            grid.addWidget(_column(number, text(caption, "paperMuted"), gap="border.hairline"),
                           index // 2, index % 2, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(grid)

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        line = getattr(self, "_line", None)
        if line is not None:
            painter = QPainter(self)
            painter.fillRect(line.geometry(), QColor(COLORS["color.text.muted-ink"]))
            painter.end()


# Line, column and columns of the date, time, name, result, duration and stamps of a flight.
_WIDE = ((0, 0, 1), (0, 1, 1), (0, 2, 1), (0, 3, 1), (0, 4, 1), (0, 5, 1))
_STACKED = ((0, 0, 1), (0, 1, 1), (1, 0, 3), (2, 0, 2), (0, 2, 1), (2, 2, 1))


class LastFlights(PinnedBoard):
    """The newest flights of the career, each one leading to its report."""

    def __init__(self, missions: Sequence[MissionSummary], flights: Flights,
                 open_report: Callable[[MissionId], None], open_log: Callable[[], None]) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SIZES["space.6"], SIZES["space.6"], SIZES["space.6"], SIZES["space.4"])
        layout.setSpacing(SIZES["space.2"])
        layout.addWidget(text("Last flights", "feltTitle"))
        self._grid = QGridLayout()
        self._grid.setHorizontalSpacing(SIZES["space.4"])
        self._grid.setVerticalSpacing(0)
        layout.addLayout(self._grid)
        self._rows = [self._cells(mission, flights, open_report) for mission in missions]
        self._rules = [QFrame() for _ in self._rows]
        for rule in self._rules:
            rule.setObjectName("rule")
            rule.setFixedHeight(SIZES["border.hairline"])
        self._stacked: bool | None = None
        self._arrange(False)
        layout.addWidget(link("Open the mission log", open_log))
        layout.addStretch(1)

    @staticmethod
    def _cells(mission: MissionSummary, flights: Flights,
               open_report: Callable[[MissionId], None]) -> list[QWidget]:
        when, title = mission.occurred_at.value, field_text(mission.title)
        day = text(short_day_text(when) if when is not None else field_text(mission.occurred_at), "flight")
        clock = text(time_text(mission.occurred_at), "flight")
        name = NameButton(title, f"Mission report of {title}, {day.text()} at {clock.text()}",
                          lambda: open_report(mission.mission_id))
        name.setProperty("title", "true")
        result = text(field_text(mission.result), "flight")
        result.setProperty("bad", "true" if ended_badly(mission.result) else "false")
        minutes = flights.minutes.get(mission.mission_id)
        lasted = text(duration_text(minutes) if minutes is not None else "", "flight")
        for short in (day, clock, lasted):
            short.setWordWrap(False)
        stamps = QWidget()
        row = QHBoxLayout(stamps)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(SIZES["space.1"])
        row.addStretch(1)
        for words, answer in flights.stamps.get(mission.mission_id, ()):
            row.addWidget(stamp(words.removeprefix("Claim ").capitalize(), answer))
        return [day, clock, name, result, lasted, stamps]

    def adapt(self, width: int) -> None:
        room = width - SIZES["space.12"] - SIZES["space.6"]  # Without its margins and the scroll bar of the page.
        if width >= NARROW and any(self._needs(characters) <= room for characters in _NAME_WIDTHS):
            self._arrange(False)
            return
        self._needs(_NAME_WIDTHS[1])
        self._arrange(True)

    def _needs(self, characters: int) -> int:
        """The width of the flights on one line each, with names of this many characters in a line."""
        widths = [0] * len(_WIDE)
        for cells in self._rows:
            for column, cell in enumerate(cells):
                cell.ensurePolished()
                if isinstance(cell, NameButton):
                    cell.wrap(characters)
                widths[column] = max(widths[column], cell.minimumSizeHint().width(),
                                     cell.sizeHint().width() if isinstance(cell, NameButton) else 0)
        return sum(widths) + (len(widths) - 1) * SIZES["space.4"]

    def _arrange(self, stacked: bool) -> None:
        if stacked == self._stacked:
            return
        self._stacked = stacked
        self._grid.setColumnStretch(2, 1)
        lines = 3 if stacked else 1
        for row in range(len(self._rows) * 4):
            self._grid.setRowMinimumHeight(row, 0)
        for index, (cells, rule) in enumerate(zip(self._rows, self._rules, strict=True)):
            top = index * (lines + 1)
            self._grid.setRowMinimumHeight(top, SIZES["size.control" if stacked else "size.row"])
            for cell, (line, column, columns) in zip(cells, _STACKED if stacked else _WIDE, strict=True):
                self._grid.addWidget(cell, top + line, column, 1, columns, Qt.AlignmentFlag.AlignVCenter)
            self._grid.addWidget(rule, top + lines, 0, 1, len(_WIDE))


class OperationsPage(QWidget):
    """The four parts of the page, side by side where there is room."""

    def __init__(self, latest: QWidget | None, pilot: QWidget | None, flights: QWidget | None,
                 bearing: QWidget | None) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SIZES["space.4"])
        self._parts = [part for part in (latest, flights, bearing) if part is not None]
        self._sides = [(side, width) for main, side, width in ((latest, pilot, _SIDE), (flights, bearing, _BEARING))
                       if main is not None and side is not None]
        self._rows: list[Columns] = []
        for main, side in ((latest, pilot), (flights, bearing)):
            parts = [(part, stretch) for part, stretch in ((main, 1), (side, 0)) if part is not None]
            if parts:
                row = Columns(parts, gap="space.4", below=_BESIDE)
                self._rows.append(row)
                layout.addWidget(row)

    def adapt(self, width: int) -> None:
        for row in self._rows:
            row.adapt(width)
        for side, least in self._sides:
            side.setMinimumWidth(least if width >= _BESIDE else 0)
            side.setMaximumWidth(least if width >= _BESIDE else _UNLIMITED)
        for part in self._parts:
            if isinstance(part, LatestFlight):
                part.adapt(width)
            elif isinstance(part, LastFlights):
                beside = width >= _BESIDE and any(least == _BEARING for _, least in self._sides)
                part.adapt(width - _BEARING - SIZES["space.4"] if beside else width)
            elif isinstance(part, RuledCard):
                part.adapt(0)  # A narrow column at every width.
