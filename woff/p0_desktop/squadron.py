"""The Squadron view: its emblem, one list of people, and the profile of a historical pilot."""
from __future__ import annotations

from textwrap import fill
from typing import Callable, Optional, Sequence

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFontMetrics, QPixmap
from PySide6.QtWidgets import (
    QGridLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..career_views import HistoricalPilot, SquadronPeriod
from ..ui_theme import SIZES
from .formatting import RosterRow, day_text, victories_text
from .painting import PaperCard
from .widgets import NARROW, Columns, Field, ImageHook, link, pad, text

_HEADERS = ("Name", "Rank", "Victories", "About")
_STRETCHES = (4, 3, 2, 7)
_NAME_WIDTH = 30  # Characters in a line; a button does not wrap by itself.
# Line, column and columns taken by each part of a person.
_WIDE = ((0, 0, 1), (0, 1, 1), (0, 2, 1), (0, 3, 1))
_STACKED = ((0, 0, 2), (1, 0, 1), (0, 2, 1), (1, 1, 2))


class GamePicture(QLabel):
    """A picture read from the installed game, never enlarged beyond its own size."""

    def __init__(self, pixmap: QPixmap, box: QSize, name: str) -> None:
        super().__init__()
        self._pixmap = pixmap
        self._size = pixmap.size().scaled(box.boundedTo(pixmap.size()), Qt.AspectRatioMode.KeepAspectRatio)
        self.setAccessibleName(name)
        self.setFixedSize(self._size)

    def draw(self, ratio: float) -> None:
        shown = self._pixmap.scaled(self._size * ratio, Qt.AspectRatioMode.KeepAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation)
        shown.setDevicePixelRatio(ratio)
        self.setPixmap(shown)


def _picture(data: Optional[bytes], box: QSize, name: str, image: ImageHook) -> Optional[GamePicture]:
    pixmap = QPixmap()
    if data is None or not pixmap.loadFromData(data):
        return None
    picture = GamePicture(pixmap, box, name)
    image(picture.draw)
    return picture


def _beside(picture: Optional[GamePicture], body: QWidget) -> QWidget:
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

    def __init__(self, name: str, period: Optional[SquadronPeriod], image: ImageHook) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        pad(layout)
        body = [text("Squadron", "paperMuted"), text(name, "paperDisplay")]
        if period is not None:
            body.append(text(f"{period.name}, on {day_text(period.seen_on)}.", "paper"))
        layout.addWidget(_beside(_picture(period.emblem if period else None, QSize(200, 230),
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
        photo = _picture(pilot.photo, QSize(200, 250), f"Photo of {pilot.name}", image)
        body = [text("Historical pilot", "paperMuted"), text(pilot.name, "paperDisplay"),
                Field("Rank" if pilot.rank_is_dated else "Rank, date not known", pilot.rank or "Not available"),
                Field(f"Victories up to {day_text(period.seen_on)}", victories_text(pilot)),
                Field("Squadron", period.name)]
        if photo is None:
            body.append(text("No photo available.", "paperMuted"))
        layout.addWidget(_beside(photo, _column(*body)))
        layout.addWidget(text("Biography", "paperTitle"))
        for paragraph in pilot.biography or ("No biography available.",):
            layout.addWidget(text(paragraph, "paper"))


class PilotName(QPushButton):
    """A name that opens a profile; it looks like text and turns bold under the pointer."""

    def __init__(self, name: str, action: Callable[[], None]) -> None:
        super().__init__(fill(name.replace("&", "&&"), _NAME_WIDTH))
        self.setObjectName("name")
        self.setAccessibleName(f"Profile of {name}")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.clicked.connect(lambda: action())

    def sizeHint(self) -> QSize:
        """Leave room for the bold name, so that nothing moves under the pointer."""
        bold = self.font()
        bold.setBold(True)
        regular, wide = (QFontMetrics(font).size(Qt.TextFlag.TextShowMnemonic, self.text()).width()
                         for font in (self.font(), bold))
        return super().sizeHint() + QSize(max(0, wide - regular), 0)


class SquadronRoster(PaperCard):
    """Plain labels in reading order; a narrow page gives each person two lines."""

    def __init__(self, rows: Sequence[RosterRow], notes: Sequence[str],
                 open_profile: Callable[[str], None]) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        pad(layout)
        layout.setSpacing(SIZES["space.3"])
        layout.addWidget(text("Squadron members", "paperTitle"))
        self._grid = QGridLayout()
        self._grid.setHorizontalSpacing(SIZES["space.4"])
        self._grid.setVerticalSpacing(SIZES["space.1"])
        for column, stretch in enumerate(_STRETCHES):
            self._grid.setColumnStretch(column, stretch)
        layout.addLayout(self._grid)
        self.names: dict[str, QPushButton] = {}
        self._headers: list[QWidget] = [text(header, "paperMuted") for header in _HEADERS]
        self._rows = [self._cells(row, open_profile) for row in rows]
        self._stacked = False
        self._arrange()  # Before the notes, so that the reading order is the one on screen.
        for note in notes:
            layout.addWidget(text(note, "paperMuted"))

    def _cells(self, row: RosterRow, open_profile: Callable[[str], None]) -> list[QWidget]:
        name: QWidget = text(row.name, "paper")
        if row.pilot_id is not None:
            pilot_id = row.pilot_id
            name = self.names[pilot_id] = PilotName(row.name, lambda: open_profile(pilot_id))
        cells = [name, text(row.rank, "paper"), text(row.victories, "paper"), text(row.about, "paper")]
        cells[1].setAccessibleName(f"Rank: {row.rank}")
        cells[2].setAccessibleName(f"Victories: {row.victories}")
        return cells

    def adapt(self, width: int) -> None:
        if self._stacked != (width < NARROW):
            self._stacked = not self._stacked
            self._arrange()

    def _arrange(self) -> None:
        last = len(_HEADERS) - 1
        self._grid.setColumnStretch(last, 0 if self._stacked else _STRETCHES[last])
        for index, cells in enumerate([self._headers, *self._rows]):
            for cell, (line, column, columns) in zip(cells, _STACKED if self._stacked else _WIDE):
                self._grid.addWidget(cell, 2 * index + line, column, 1, columns)
