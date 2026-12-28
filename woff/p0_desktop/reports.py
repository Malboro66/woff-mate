"""The statistics of a stored career, and the memorial of a pilot who died."""
from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QVBoxLayout, QWidget

from ..career_views import CareerFigures, ClaimOutcomes, FlightGroup, Memorial
from ..ui_contracts import FieldValue
from ..ui_theme import SIZES
from .formatting import date_text, day_text, duration_text
from .painting import PaperCard
from .widgets import Columns, StatPanel, link, pad, text


class FigureTable(PaperCard):
    """A name and its figures on each line, read as one phrase per figure."""

    def __init__(self, title: str, headers: Sequence[str], rows: Sequence[Sequence[str]]) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        pad(layout)
        layout.setSpacing(SIZES["space.3"])
        layout.addWidget(text(title, "paperTitle"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(SIZES["space.4"])
        grid.setVerticalSpacing(SIZES["space.1"])
        for column, header in enumerate(headers):
            grid.setColumnStretch(column, 2 if column == 0 else 1)
            grid.addWidget(text(header, "paperMuted"), 0, column, Qt.AlignmentFlag.AlignTop)
        for line, row in enumerate(rows, start=1):
            for column, value in enumerate(row):
                cell = text(value, "paper")
                if column:
                    cell.setAccessibleName(f"{row[0]}, {headers[column]}: {value}")
                grid.addWidget(cell, line, column, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(grid)
        layout.addStretch(1)


def _flights(title: str, header: str, groups: Sequence[FlightGroup]) -> FigureTable:
    return FigureTable(title, (header, "Missions", "Flight time"), [
        (group.name or "Not recorded", str(group.missions), duration_text(group.minutes)) for group in groups])


def statistics_report(figures: CareerFigures) -> list[QWidget]:
    """The blocks of the report, from the top down."""
    parts: list[QWidget] = []
    flown = figures.flown.value
    if flown is not None and flown > figures.recorded:
        parts.append(text(f"These statistics cover {figures.recorded} of {flown} missions."))
    if figures.claims is None:
        parts.append(text("Claim results are not available yet, because some claims are missing."))
    elif figures.claims == ClaimOutcomes(0, 0, 0):
        parts.append(text("No claims recorded."))
    else:
        claims = figures.claims
        decided = claims.confirmed + claims.rejected
        items = [(caption, FieldValue.known(count), str(count)) for caption, count in (
            ("Claims confirmed", claims.confirmed), ("Claims rejected", claims.rejected),
            ("Without a decision", claims.undecided))]
        if decided:
            rate = round(100 * claims.confirmed / decided)
            if claims.confirmed and claims.rejected:
                rate = min(max(rate, 1), 99)  # 0% and 100% mean none and all.
            items.append(("Confirmation rate", FieldValue.known(rate), f"{rate}%"))
        parts.append(StatPanel(items))
    parts.append(_flights("Missions by aircraft", "Aircraft", figures.aircraft))
    parts.append(Columns([
        (_flights("Missions by type", "Type", figures.mission_types), 3),
        (FigureTable("How the missions ended", ("Result", "Missions"),
                     [(name or "Not recorded", str(count)) for name, count in figures.results]), 2)]))
    return parts


def _counted(count: int, noun: str, plural: str) -> str:
    return f"{count} {noun if count == 1 else plural}"


def _age(memorial: Memorial) -> int | None:
    born, died = memorial.born_on.value, memorial.last_flight.value
    if born is None or died is None or not memorial.fell_in_flight:
        return None
    years = died.year - born.year - ((died.month, died.day) < (born.month, born.day))
    return years if 0 < years < 100 else None


def epitaph(memorial: Memorial) -> list[str]:
    """Sentences from the record alone. "Gone west" is what airmen of the war said of the fallen."""
    last = memorial.last_flight.value
    lines = []
    if last is not None and memorial.fell_in_flight:
        age = _age(memorial)
        craft = f", flying the {memorial.aircraft}" if memorial.aircraft else ""
        lines.append(f"Gone west on {day_text(last)}{f', aged {age}' if age is not None else ''}{craft}.")
    elif last is not None:
        lines.append(f"Gone west. The last flight was on {day_text(last)}.")
    else:
        lines.append("Gone west.")
    first = memorial.first_flight.value
    if first is not None and last is not None and first.date() != last.date():
        lines.append(f"First flight on {date_text(memorial.first_flight)}.")
    service = []
    if memorial.missions.value is not None:
        service.append(_counted(memorial.missions.value, "mission", "missions"))
    if memorial.flight_minutes.value is not None:
        service.append(f"{duration_text(memorial.flight_minutes)} of flight")
    if memorial.confirmed_victories.value is not None:
        service.append(_counted(memorial.confirmed_victories.value, "confirmed victory", "confirmed victories"))
    if service:
        lines.append(f"{', '.join(service)}.")
    if memorial.decorations:
        lines.append(f"Decorated with {', '.join(memorial.decorations)}.")
    return lines


class MemorialCard(PaperCard):
    """A page of remembrance in the dossier of a pilot who died."""

    def __init__(self, memorial: Memorial) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        pad(layout)
        layout.setSpacing(SIZES["space.2"])
        parts = [text("In memoriam", "paperMuted"), text(memorial.name or "Name not available", "paperDisplay")]
        if memorial.squadron:
            parts.append(text(memorial.squadron, "paperTitle"))
        for part in (*parts, *(text(line, "paper") for line in epitaph(memorial))):
            part.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            layout.addWidget(part)


class UnreadMemorialCard(PaperCard):
    """In the place of the memorial, when the database did not answer."""

    def __init__(self, retry: Callable[[], None]) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        pad(layout)
        layout.setSpacing(SIZES["space.2"])
        for part in (text("In memoriam", "paperMuted"),
                     text("The memorial could not be read. Your records were not changed.", "paper")):
            part.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            layout.addWidget(part)
        layout.addWidget(link("Try again", retry), 0, Qt.AlignmentFlag.AlignHCenter)
