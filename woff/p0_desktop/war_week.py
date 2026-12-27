"""One week of the war as a newspaper: the game's own stories and the airmen lost by the pilot's side."""
from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from datetime import date, timedelta
from typing import NamedTuple

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..career_views import (
    FallenAirman,
    Masthead,
    NewsStory,
    SquadronGap,
    WarWeek,
)
from ..ui_theme import SIZES
from .formatting import day_text
from .painting import PaperCard
from .widgets import Columns, ImageHook, game_picture, pad, text

_GAPS = {
    SquadronGap.NO_GAME_FOLDER: "The game's newspaper was not found on this computer.",
    SquadronGap.NO_SQUADRON_OR_DATE: "The date of this career could not be read.",
    SquadronGap.UNREADABLE: "The game's newspaper could not be read.",
}
_IN_A_ROW = 3
_PICTURE = QSize(420, 320)
_MASTHEAD_WIDTH = 640
_OFF_THE_SHEET = QColor(65, 72, 87)  # What the gray sheet of the game's pages lacks to be white.
_WEEK = timedelta(days=7)


class WeekPlace(NamedTuple):
    """The week on screen; without a day, the newest one, also after another flight."""

    starts_on: date | None = None


def week_text(first: date) -> str:
    """As in `7 to 13 May 1917`: what both days share is written once."""
    last = first + _WEEK - timedelta(days=1)
    day, month, year = day_text(first).split()
    if first.year != last.year:
        return f"{day} {month} {year} to {day_text(last)}"
    return f"{day} to {day_text(last)}" if first.month == last.month else f"{day} {month} to {day_text(last)}"


def _box(widget: QWidget, gap: str) -> QVBoxLayout:
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(SIZES[gap])
    return layout


def _rule() -> QFrame:
    line = QFrame()
    line.setObjectName("field")  # Its line on paper, without a value above it.
    line.setFixedHeight(SIZES["border.hairline"])
    return line


class _Name(QWidget):
    """The name of the paper, printed on the card: its own gray sheet does not show."""

    def __init__(self, masthead: Masthead, page: QPixmap) -> None:
        super().__init__()
        left, top, right, bottom = masthead.edges
        width, height = page.width(), page.height()
        self._name = page.copy(QRect(round(left * width), round(top * height),
                                     round((right - left) * width), round((bottom - top) * height)))
        # Its sheet turns white and disappears when the ink darkens the card.
        painter = QPainter(self._name)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_ColorDodge)
        painter.fillRect(self._name.rect(), _OFF_THE_SHEET)
        painter.end()
        self.setAccessibleName("Newspaper of the pilot's country")
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.setMaximumWidth(_MASTHEAD_WIDTH)

    def heightForWidth(self, width: int) -> int:
        return round(min(width, _MASTHEAD_WIDTH) * self._name.height() / max(1, self._name.width()))

    def sizeHint(self) -> QSize:
        return QSize(_MASTHEAD_WIDTH, self.heightForWidth(_MASTHEAD_WIDTH))

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
        size = self._name.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        painter.drawPixmap(QRect((self.width() - size.width()) // 2, 0, size.width(), size.height()), self._name)
        painter.end()


def _lead(stories: Sequence[NewsStory], fallen: Sequence[FallenAirman]) -> NewsStory:
    """The story about an airman whom the list below names, otherwise the newest one."""
    surnames = {airman.name.split()[-1].casefold() for airman in fallen}
    return next((story for story in reversed(stories)
                 if surnames & set(re.findall(r"\w+", story.headline.casefold()))), stories[-1])


def _first_page(story: NewsStory, image: ImageHook) -> Columns:
    words = QWidget()
    column = _box(words, "space.2")
    column.addWidget(text(day_text(story.day), "paperMuted"))
    column.addWidget(text(story.headline, "paperDisplay"))
    column.addWidget(text(story.text, "paper"))
    column.addStretch(1)
    parts: list[tuple[QWidget, int]] = [(words, 3)]
    picture = game_picture(story.picture, _PICTURE, "", image)
    if picture is not None:
        picture.setAccessibleName(f"Photograph of the story: {story.headline}")
        side = QWidget()
        beside = _box(side, "space.2")
        beside.addWidget(picture, 0, Qt.AlignmentFlag.AlignHCenter)
        beside.addStretch(1)
        parts.append((side, 2))
    return Columns(parts)


def _short_story(story: NewsStory) -> QWidget:
    part = QWidget()
    column = _box(part, "space.1")
    column.addWidget(text(day_text(story.day), "paperMuted"))
    column.addWidget(text(story.headline, "paperTitle"))
    column.addWidget(text(story.text, "paper"))
    column.addStretch(1)
    return part


def _airman(airman: FallenAirman) -> QWidget:
    row = QWidget()
    line = QHBoxLayout(row)
    line.setContentsMargins(0, SIZES["space.2"], 0, SIZES["space.2"])
    line.setSpacing(SIZES["space.4"])
    who = QWidget()
    lines = _box(who, "space.1")
    lines.setSpacing(0)
    lines.addWidget(text(f"{airman.rank} {airman.name}".strip(), "paper"))
    victories = "" if not airman.victories else f"{airman.victories} {'victory' if airman.victories == 1 else 'victories'}"
    more = ", ".join(part for part in (airman.nation, victories) if part)
    if more:
        lines.addWidget(text(more, "paperMuted"))
    line.addWidget(who, 1)
    day = text(day_text(airman.died_on).rsplit(" ", 1)[0], "paper")
    day.setWordWrap(False)
    day.setAccessibleName(f"{airman.name} died on {day_text(airman.died_on)}")
    line.addWidget(day, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
    return row


def _list(caption: str, airmen: Sequence[FallenAirman]) -> QWidget:
    part = QWidget()
    column = _box(part, "space.1")
    column.setSpacing(0)
    column.addWidget(text(caption, "paperStrong"))
    for airman in airmen:
        column.addWidget(_rule())
        column.addWidget(_airman(airman))
    column.addStretch(1)
    return part


class _Paper(PaperCard):
    def __init__(self, week: WarWeek, image: ImageHook) -> None:
        super().__init__()
        self._columns: list[Columns] = []
        layout = QVBoxLayout(self)
        pad(layout)
        layout.setSpacing(SIZES["space.4"])
        page = QPixmap()
        if week.masthead is not None and page.loadFromData(week.masthead.page):
            layout.addWidget(_Name(week.masthead, page), 0, Qt.AlignmentFlag.AlignHCenter)
            layout.addWidget(_rule())
        if week.stories is None:
            layout.addWidget(text("The news of this week could not be read.", "paper"))
        elif not week.stories:
            layout.addWidget(text("No news this week.", "paper"))
        else:
            lead = _lead(week.stories, week.fallen or ())
            self._place(layout, _first_page(lead, image))
            others = [story for story in week.stories if story is not lead]
            for start in range(0, len(others), _IN_A_ROW):
                layout.addWidget(_rule())
                row: list[tuple[QWidget, int]] = [(_short_story(story), 1) for story in others[start:start + _IN_A_ROW]]
                if start:  # The last row keeps the widths of the one above it.
                    row += [(QWidget(), 1) for _ in range(_IN_A_ROW - len(row))]
                self._place(layout, Columns(row))
        lists: list[tuple[QWidget, int]] = []
        if week.fallen:
            lists.append((_list(f"{week.side} airmen", week.fallen), 3))
        if week.companions:
            lists.append((_list("Your squadron", week.companions), 2))
        if lists or week.fallen is None:
            layout.addWidget(_rule())
            layout.addWidget(text("Fallen this week", "paperHeading"))
        if week.fallen is None:
            layout.addWidget(text(f"The game's list of {week.side} airmen could not be read.", "paper"))
        if lists:
            self._place(layout, Columns(lists))

    def _place(self, layout: QVBoxLayout, columns: Columns) -> None:
        self._columns.append(columns)
        layout.addWidget(columns)

    def adapt(self, width: int) -> None:
        for columns in self._columns:
            columns.adapt(width)


class WarWeekPage(QWidget):
    """The paper in place of the reports, with the way back."""

    title = "The War This Week"

    def __init__(self, week: WarWeek | SquadronGap, image: ImageHook,
                 choose: Callable[[WeekPlace, bool], None], close: Callable[[], None]) -> None:
        super().__init__()
        self.place = WeekPlace()
        self.earlier: QPushButton | None = None
        self.later: QPushButton | None = None
        self._paper: _Paper | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SIZES["space.6"])
        row = QHBoxLayout()
        row.setSpacing(SIZES["space.3"])
        back = QPushButton("Back to reports")
        back.clicked.connect(lambda: close())
        self.setFocusProxy(back)
        row.addWidget(back)
        layout.addLayout(row)
        if isinstance(week, SquadronGap):
            self.purpose = "The game's own newspaper."
            row.addStretch(1)
            layout.addWidget(text(_GAPS[week]))
            return
        monday = week.starts_on
        if week.has_later:
            self.place = WeekPlace(monday)
        self.purpose = f"{week_text(monday)}."
        if week.known_until < monday + _WEEK - timedelta(days=1):
            what = "the day of the last flight" if week.over else "the day your campaign has reached"
            self.purpose += f" News up to {day_text(week.known_until)}, {what}."
        self.earlier, self.later = QPushButton("Previous week"), QPushButton("Next week")
        self.earlier.setEnabled(week.has_earlier)
        self.later.setEnabled(week.has_later)
        self.earlier.clicked.connect(lambda: choose(WeekPlace(monday - _WEEK), False))
        self.later.clicked.connect(lambda: choose(WeekPlace(monday + _WEEK), True))
        row.addWidget(self.earlier)
        row.addWidget(self.later)
        row.addStretch(1)
        self._paper = _Paper(week, image)
        layout.addWidget(self._paper)

    def adapt(self, width: int) -> None:
        if self._paper is not None:
            self._paper.adapt(width)
