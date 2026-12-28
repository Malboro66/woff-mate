"""The full report of one mission of a stored career."""
from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..career_views import Companion, MissionClaim, MissionReport, PlannedPoint
from ..ui_contracts import DiaryEntryId, FieldValue, MissionId, MissionSummary
from ..ui_theme import SIZES
from .formatting import duration_text, field_text, moment_text
from .missions import Diary, diary_words
from .painting import PaperCard
from .widgets import NARROW, Columns, Field, link, pad, text

_NOT_RECORDED = "Not recorded"
# The simulator's words for a target; any other word is left out, because it is not meant for a reader.
_TARGET_TYPES = {"railyards": "Rail yard", "frontsectors": "Front sector", "troops": "Troops"}

# The same rule for the points of a route.
_POINTS = {"Takeoff": "Take off", "SearchIntercept": "Look for enemy aircraft", "SearchBombing": "Look for a target",
           "Loiter": "Patrol the area", "AllWeapons": "Attack", "StartLoop": "Begin the patrol line",
           "EndLoop": "End the patrol line", "Turn": "Change course", "Altitude": "Change height", "Landing": "Land"}
_ON_THE_GROUND = ("Takeoff", "Landing")


def _recorded(value: FieldValue[str]) -> str:
    return value.value if value.value is not None else _NOT_RECORDED


def _claims_field(mission: MissionSummary, claims: Sequence[MissionClaim]) -> str:
    count = mission.claims.value
    if count is None:
        return field_text(mission.claims)
    if not count:
        return "No claims"
    filed = f"{count} {'claim' if count == 1 else 'claims'}"
    confirmed = sum(claim.confirmed is True for claim in claims)
    if not confirmed and mission.confirmed_victories.value is None:
        return filed  # Without a decision, "0 confirmed" would say too much.
    return f"{filed}, {confirmed} confirmed"


def _sheet(title: str) -> tuple[PaperCard, QVBoxLayout]:
    sheet = PaperCard()
    layout = QVBoxLayout(sheet)
    pad(layout)
    layout.setSpacing(SIZES["space.3"])
    layout.addWidget(text(title, "paperTitle"))
    return sheet, layout


class _Summary(PaperCard):
    """Title, outcome and the facts of the flight."""

    def __init__(self, mission: MissionSummary, report: MissionReport | None) -> None:
        super().__init__()
        title, when = field_text(mission.title), moment_text(mission.occurred_at)
        self.setAccessibleName(f"Mission report: {title}, {when}")
        # A one-time target when the report opens; Tab goes on to the controls.
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        layout = QVBoxLayout(self)
        pad(layout)
        layout.setSpacing(SIZES["space.1"])
        weather = f". {report.weather}" if report is not None and report.weather else ""
        layout.addWidget(text(when + weather, "paperMuted"))
        layout.addWidget(text(title, "paperDisplay"))
        outcome = f"{field_text(mission.result).rstrip('.')}."
        if report is not None and report.aircraft_damaged:
            outcome += " Aircraft damaged."
        layout.addWidget(text(outcome, "paperStrong"))
        self._grid = QGridLayout()
        self._grid.setHorizontalSpacing(SIZES["space.8"])
        self._grid.setVerticalSpacing(SIZES["space.3"])
        layout.addSpacing(SIZES["space.3"])
        layout.addLayout(self._grid)
        self._fields: list[Field] = []
        if report is None:
            layout.addWidget(text("The report could not be read. Your records were not changed.", "paper"))
        else:
            self._fields = [
                Field("Target", _recorded(report.target),
                      _TARGET_TYPES.get(report.target_type.casefold(), "")),
                Field("Took off from", _recorded(report.aerodrome), report.sector),
                Field("Time in the air", duration_text(report.minutes)
                      if report.minutes.value is not None else _NOT_RECORDED),
                Field("Aircraft", _recorded(report.aircraft)),
                Field("Squadron", _recorded(report.squadron)),
                Field("Claims", _claims_field(mission, report.claims)),
            ]
        self._columns = 0
        self._arrange(3)

    def adapt(self, width: int) -> None:
        self._arrange(2 if width < NARROW else 3)

    def _arrange(self, columns: int) -> None:
        if columns == self._columns:
            return
        for column in range(max(columns, self._columns)):
            self._grid.setColumnStretch(column, 1 if column < columns else 0)
        self._columns = columns
        for index, field in enumerate(self._fields):
            self._grid.removeWidget(field)
            self._grid.addWidget(field, index // columns, index % columns)


def _words(report: MissionReport) -> PaperCard:
    sheet, layout = _sheet("Mission report")
    for paragraph in report.paragraphs or ("No report recorded.",):
        layout.addWidget(text(paragraph, "paper"))
    layout.addStretch(1)
    return sheet


def _told(report: MissionReport) -> QWidget:
    """The game's own texts: the orders before the flight, when known, then the report."""
    if not report.orders:
        return _words(report)
    both = QWidget()
    column = QVBoxLayout(both)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(SIZES["space.6"])
    orders, inside = _sheet("Your orders")
    inside.addWidget(text(report.orders, "paper"))
    column.addWidget(orders)
    column.addWidget(_words(report), 1)
    return both


def _decision(claim: MissionClaim) -> str:
    if claim.confirmed is None:
        return "No decision yet"
    return "Confirmed" if claim.confirmed else "Rejected"


def _planned(route: Iterable[PlannedPoint]) -> list[tuple[str, str]]:
    """What to do at each point, then how high; the height over an airfield tells a player nothing."""
    lines = []
    for point in route:
        if (what := _POINTS.get(point.kind)) is None:
            continue
        if point.minutes:
            what += f" for {duration_text(FieldValue.known(point.minutes))}"
        height = "" if point.kind in _ON_THE_GROUND or not point.altitude or point.altitude < 0 else (
            f"{round(point.altitude / 0.3048, -1):,.0f} ft ({point.altitude:,} m)")
        lines.append((what, height))
    return lines


def _pairs(title: str, pairs: Iterable[tuple[str, str]], more: QWidget | None = None,
           note: str = "") -> PaperCard:
    """One line for each pair: what it is about, then what the record says; and what follows them."""
    sheet, layout = _sheet(title)
    if note:
        layout.addWidget(text(note, "paperMuted"))
    for subject, detail in pairs:
        row = QFrame()
        row.setObjectName("field")
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, SIZES["space.2"])
        line.setSpacing(SIZES["space.4"])
        if not detail:
            line.addWidget(text(subject, "paper"), 1)
            layout.addWidget(row)
            continue
        said = text(detail, "paperStrong")
        said.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
        said.setAccessibleName(f"{subject}: {detail}")
        line.addWidget(text(subject, "paper"), 1)
        line.addWidget(said, 1)
        layout.addWidget(row)
    if more is not None:
        layout.addWidget(more)
    return sheet


def _airmen(title: str, airmen: Iterable[Companion], note: str) -> PaperCard:
    return _pairs(title, ((_recorded(airman.name), _recorded(airman.aircraft)) for airman in airmen), note=note)


class MissionReportPage(QWidget):
    """The report in place of the mission log, with the way back and to its neighbours."""

    def __init__(self, mission: MissionSummary, report: MissionReport | None, diary: Diary | None,
                 close: Callable[[], None], open_report: Callable[[MissionId], None],
                 open_entry: Callable[[DiaryEntryId], None],
                 earlier: MissionId | None, later: MissionId | None,
                 open_claims: Callable[[MissionId], None]) -> None:
        super().__init__()
        self.mission_id = mission.mission_id
        self.was_read = report is not None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SIZES["space.6"])
        controls = QHBoxLayout()
        controls.setSpacing(SIZES["space.3"])
        back = QPushButton("Back to the mission log")
        back.clicked.connect(lambda: close())
        controls.addWidget(back)
        controls.addStretch(1)
        for label, target in (("Earlier mission", earlier), ("Later mission", later)):
            if target is not None:
                button = QPushButton(label)
                button.clicked.connect(lambda checked=False, target=target: open_report(target))
                controls.addWidget(button)
        layout.addLayout(controls)
        self._summary = _Summary(mission, report)
        self.setFocusProxy(self._summary)
        layout.addWidget(self._summary)
        self._columns: Columns | None = None
        if report is None:
            return
        beside = QWidget()
        column = QVBoxLayout(beside)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(SIZES["space.6"])
        if planned := _planned(report.route):
            column.addWidget(_pairs("Planned route", planned))
        if report.companions:
            column.addWidget(_airmen("Flew with you", report.companions,
                                     f"{report.flight} Flight" if report.flight else ""))
        for flight in report.other_flights:
            column.addWidget(_airmen("Also flying from your squadron", flight.airmen,
                                     f"{flight.letter} Flight, on the same mission"))
        if report.claims:
            column.addWidget(_pairs("Claims from this mission", (
                (_recorded(claim.enemy), _decision(claim)) for claim in report.claims),
                link("Open the claims book", lambda: open_claims(mission.mission_id))))
        entry, said = diary_words(diary, mission.mission_id)
        sheet, inside = _sheet("From the war diary")
        inside.addWidget(text(said, "paper"))
        if entry is not None:
            inside.addWidget(link("Open diary entry", lambda: open_entry(entry.diary_entry_id)))
        column.addWidget(sheet)
        column.addStretch(1)
        self._columns = Columns([(_told(report), 3), (beside, 2)])
        layout.addWidget(self._columns)

    def adapt(self, width: int) -> None:
        self._summary.adapt(width)
        if self._columns is not None:
            self._columns.adapt(width)
