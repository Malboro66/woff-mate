"""The Squadron view: its emblem, one list of people, and the profile of a historical pilot."""
from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QGridLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..career_views import HistoricalPilot, SquadronPeriod
from ..ui_theme import SIZES
from .formatting import RosterRow, day_text, victories_text
from .painting import PaperCard
from .widgets import (
    NARROW,
    Columns,
    Field,
    GamePicture,
    ImageHook,
    NameButton,
    game_picture,
    link,
    pad,
    text,
)

_HEADERS = ("Name", "Rank", "Victories", "About")
_STRETCHES = (4, 3, 2, 7)
# Line, column and columns taken by each part of a person.
_WIDE = ((0, 0, 1), (0, 1, 1), (0, 2, 1), (0, 3, 1))
_STACKED = ((0, 0, 2), (1, 0, 1), (0, 2, 1), (1, 1, 2))
# The same with the squadron story, which has one part more.
_STORY_HEADERS = ("Name", "Rank", "Victories", "Toward you", "About")
_STORY_STRETCHES = (4, 3, 2, 2, 6)
_STORY_WIDE = (*_WIDE, (0, 4, 1))
_STORY_STACKED = ((0, 0, 2), (1, 0, 1), (0, 2, 1), (1, 1, 2), (2, 0, 3))


def _beside(picture: GamePicture | None, body: QWidget) -> QWidget:
    if picture is None:
        return body
    frame = QWidget()
    inside = QVBoxLayout(frame)
    inside.setContentsMargins(0, 0, 0, 0)
    inside.addWidget(picture)
    inside.addStretch(1)
    return Columns([(frame, 0), (body, 1)], below=0)


def _column(*parts: QWidget) -> QWidget:
    column = QWidget()
    layout = QVBoxLayout(column)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(SIZES["space.2"])
    for part in parts:
        layout.addWidget(part)
    layout.addStretch(1)
    return column


class SquadronBanner(PaperCard):
    """The squadron of the career below the emblem that the simulator uses on that day."""

    def __init__(self, name: str, period: SquadronPeriod | None, image: ImageHook) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        pad(layout)
        body = [text("Squadron", "paperMuted"), text(name, "paperDisplay")]
        if period is not None:
            body.append(text(f"{period.name}, on {day_text(period.seen_on)}.", "paper"))
        layout.addWidget(_beside(game_picture(period.emblem if period else None, QSize(200, 230),
                                          f"Emblem of {name}", image), _column(*body)))


class PilotProfile(PaperCard):
    """What the simulator's files tell about one historical pilot."""

    def __init__(self, pilot: HistoricalPilot, period: SquadronPeriod, image: ImageHook,
                 close: Callable[[], None]) -> None:
        super().__init__()
        self.setAccessibleName(f"Profile of {pilot.name}")
        # A one-time target when the profile opens; Tab goes on to the link below.
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        layout = QVBoxLayout(self)
        pad(layout)
        layout.setSpacing(SIZES["space.3"])
        layout.addWidget(link("Back to the squadron", close))
        photo = game_picture(pilot.photo, QSize(200, 250), f"Photo of {pilot.name}", image)
        body = [text("Historical pilot", "paperMuted"), text(pilot.name, "paperDisplay"),
                Field("Rank", pilot.rank or "Not available"),
                Field(f"Victories up to {day_text(period.seen_on)}", victories_text(pilot)),
                Field("Squadron", period.name)]
        if photo is None:
            body.append(text("No photo available.", "paperMuted"))
        layout.addWidget(_beside(photo, _column(*body)))
        layout.addWidget(text("Biography", "paperTitle"))
        for paragraph in pilot.biography or ("No biography available.",):
            layout.addWidget(text(paragraph, "paper"))


class SquadronRoster(PaperCard):
    """Plain labels in reading order; a narrow page gives each person two lines."""

    def __init__(self, rows: Sequence[RosterRow], notes: Sequence[str],
                 open_profile: Callable[[str], None],
                 open_companion: Callable[[str], None] | None = None) -> None:
        super().__init__()
        self._story = open_companion is not None  # Whether to tell what the companions think of the pilot.
        self._open_companion = open_companion
        self._stretches = _STORY_STRETCHES if self._story else _STRETCHES
        layout = QVBoxLayout(self)
        pad(layout)
        layout.setSpacing(SIZES["space.3"])
        layout.addWidget(text("Squadron members", "paperTitle"))
        self._grid = QGridLayout()
        self._grid.setHorizontalSpacing(SIZES["space.4"])
        self._grid.setVerticalSpacing(SIZES["space.1"])
        for column, stretch in enumerate(self._stretches):
            self._grid.setColumnStretch(column, stretch)
        layout.addLayout(self._grid)
        self.names: dict[str, QPushButton] = {}
        self.companions: dict[str, QPushButton] = {}
        self._headers: list[QWidget | None] = [text(header, "paperMuted")
                                        for header in (_STORY_HEADERS if self._story else _HEADERS)]
        self._rows = [self._cells(row, open_profile) for row in rows]
        self._stacked = False
        self._arrange()  # Before the notes, so that the reading order is the one on screen.
        for note in notes:
            layout.addWidget(text(note, "paperMuted"))

    def _cells(self, row: RosterRow, open_profile: Callable[[str], None]) -> list[QWidget | None]:
        name: QWidget = text(row.name, "paper")
        if row.pilot_id is not None:
            pilot_id = row.pilot_id
            name = self.names[pilot_id] = NameButton(
                row.name, f"Profile of {row.name}", lambda: open_profile(pilot_id))
        elif row.companion_id is not None and self._open_companion is not None:
            person, open_companion = row.companion_id, self._open_companion
            name = self.companions[person] = NameButton(
                row.name, f"Page of {row.name}", lambda: open_companion(person))
        rank, victories = text(row.rank, "paper"), text(row.victories, "paper")
        rank.setAccessibleName(f"Rank: {row.rank}")
        victories.setAccessibleName(f"Victories: {row.victories}")
        about = text(row.about, "paper")
        if not self._story:
            return [name, rank, victories, about]
        toward = text(row.toward, "paper") if row.toward else None  # Nothing to read in an empty place.
        if toward is not None:
            toward.setAccessibleName(f"Toward you: {row.toward}")
        return [name, rank, victories, toward, about]

    def adapt(self, width: int) -> None:
        if self._stacked != (width < NARROW):
            self._stacked = not self._stacked
            self._arrange()

    def _arrange(self) -> None:
        places = ((_STORY_STACKED if self._stacked else _STORY_WIDE) if self._story
                  else _STACKED if self._stacked else _WIDE)
        for last in range(3, len(self._stretches)):
            self._grid.setColumnStretch(last, 0 if self._stacked else self._stretches[last])
        lines = 3 if self._story else 2  # For each person, when stacked.
        for index, cells in enumerate([self._headers, *self._rows]):
            for cell, (line, column, columns) in zip(cells, places):
                if cell is not None:
                    self._grid.addWidget(cell, lines * index + line, column, 1, columns)
