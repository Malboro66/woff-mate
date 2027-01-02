"""The Squadron view: the wall of portraits, its history, and the profile of a historical pilot."""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import date
from functools import partial

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QMouseEvent, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..career_views import HistoricalPilot, SquadronGap, SquadronPeriod
from ..squadron_past import Chapter, DatedName, SquadronPast, squadron_past
from ..ui_theme import SIZES
from .formatting import (
    RosterRow,
    day_text,
    medal_day_text,
    short_month_text,
    squadron_history_card,
    victories_text,
)
from .items import beside_rank, insignia_picture, insignia_shown, rank_card
from .painting import ASSETS, PaperCard, PinnedBoard
from .widgets import (
    NARROW,
    Columns,
    Field,
    GamePicture,
    ImageHook,
    NameButton,
    game_picture,
    link,
    medal_line,
    pad,
    text,
)

_MOST, _FEWEST = 5, 2  # Cards in a row.
_CARD = 180  # The least width that a card needs, before a row takes one more.
_MEDAL, _MEDALS = QSize(28, 44), 5  # As many in a row as the narrowest card holds.
_EMBLEM, _DRAWN_EMBLEM = QSize(96, 110), QSize(190, 131)
_CHAPTER = 200  # The least width of a chapter beside the others, before they are stacked.
_INSIGNIA = QSize(44, 54)
_PHOTO_SHAPE = 200 / 173
_DRAWINGS = ASSETS.parent / "squadrons"
_UNKNOWN_MAN = ASSETS / "portraits/ui_portrait_unavailable.svg"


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


def _dated(title: str, entries: Sequence[DatedName], now: bool) -> QWidget:
    """A short list with the day of each; the last one of the current chapter is the one in force."""
    table = QWidget()
    grid = QGridLayout(table)
    grid.setContentsMargins(0, SIZES["space.2"], 0, 0)
    grid.setSpacing(SIZES["space.1"])
    grid.setColumnStretch(0, 1)
    grid.addWidget(text(title, "paperMuted"), 0, 0, 1, 2)
    for row, entry in enumerate(entries, 1):
        in_force = now and row == len(entries)
        name = text(entry.name, "paperStrong" if in_force else "paper")
        day = text(day_text(entry.since) if entry.whole_day else short_month_text(entry.since), "paperMuted")
        day.setWordWrap(False)
        name.setAccessibleName(f"{entry.name}, since {day.text()}")
        grid.addWidget(name, row, 0)
        grid.addWidget(day, row, 1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
    return table


class _ChapterCard(QFrame):
    """The squadron under one of its names."""

    def __init__(self, chapter: Chapter) -> None:
        super().__init__()
        now = chapter.ends_on is None
        self.setObjectName("chapter")
        self.setProperty("now", "true" if now else "false")
        self.setAccessibleName(chapter.name)
        start = day_text(chapter.starts_on) if chapter.whole_start else short_month_text(chapter.starts_on)
        days = f"Since {start}"
        if chapter.ends_on is not None:
            days = f"{start} to {(day_text if chapter.whole_end else short_month_text)(chapter.ends_on)}"
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*(SIZES["space.4"],) * 4)
        layout.setSpacing(SIZES["space.1"])
        commanders = "Commander" if len(chapter.commanders) == 1 else "Commanders"
        for part in (text(chapter.name, "paperHeading"), text(days, "paperMuted"), text(chapter.work, "paper"),
                     _dated(commanders, chapter.commanders, now),
                     _dated("Base" if len(chapter.bases) == 1 else "Bases", chapter.bases, now)):
            layout.addWidget(part)
        layout.addStretch(1)


class SquadronHistory(PaperCard):
    """What the simulator records of the squadron: where it stands, and the rest on request."""

    def __init__(self, name: str, period: SquadronPeriod | SquadronGap, image: ImageHook,
                 opened: bool = False, told: Callable[[bool], None] | None = None) -> None:
        super().__init__()
        self.name, self._told = name, told
        self._emblem: GamePicture | None = None
        self._columns: Columns | None = None
        self._chapters: Columns | None = None
        self._cards: list[_ChapterCard] = []
        layout = QVBoxLayout(self)
        pad(layout)
        title, lines = squadron_history_card(period)
        parts: list[QWidget] = [text("Squadron history", "paperTitle")]
        if name:
            parts.insert(0, text(name, "paperMuted"))
        if isinstance(period, SquadronGap):
            parts += [text(line, "paper") for line in lines]
            layout.addWidget(_column(*parts))
            return
        past = squadron_past(name, period.seen_on) or squadron_past(period.name, period.seen_on)
        base = ", ".join(part for part in (period.base or "Not available", period.sector) if part)
        place = "Base" if past is None else "In your campaign"  # Apart from the bases of the real war.
        parts.append(text(f"{place}: {base}. Aircraft: {', '.join(period.aircraft) or 'Not available'}.", "paper"))
        self._rest: list[QWidget] = [text(line, "paper") for line in (f"{title.partition(', ')[2]}: {lines[0]}", *lines[3:])]
        if past is not None and past.emblem_text:
            self._rest.append(text(past.emblem_text, "paperMuted"))
        parts += self._rest
        self.read = link("Read the squadron history", self._open)
        self._columns = Columns([(_column(*parts), 1), (self.read, 0)])
        self._columns.align(self.read, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        picture, box = period.emblem, _EMBLEM
        if past is not None and past.emblem:
            try:
                picture, box = (_DRAWINGS / past.emblem).read_bytes(), _DRAWN_EMBLEM
            except OSError:
                pass  # A damaged installation keeps the game's picture.
        self._emblem, self._box = game_picture(picture, box, f"Emblem of {name}", image), box
        layout.addWidget(_beside(self._emblem, self._columns))
        if past is not None:
            self._tell(past, period.seen_on, layout)
        self._show_rest(opened)

    def _tell(self, past: SquadronPast, on: date, layout: QVBoxLayout) -> None:
        """What the squadron did in the real war, below what the simulator says of it."""
        layout.setSpacing(SIZES["space.4"])
        self._cards = [_ChapterCard(chapter) for chapter in past.chapters]
        self._chapters = Columns([(one, 1) for one in self._cards], "space.4", below=1)  # `adapt` decides.
        below: list[QWidget] = [text(f"In the real war, up to {day_text(on)}", "paperTitle"), self._chapters,
                                text(past.source, "paperMuted")]
        for part in below:
            layout.addWidget(part)
        self._rest += below

    def _open(self) -> None:
        shown = self._rest[0].isHidden()
        self._show_rest(shown)
        if self._told is not None:
            self._told(shown)

    def _show_rest(self, shown: bool) -> None:
        for line in self._rest:
            line.setVisible(shown)
        self.read.setText("Close the squadron history" if shown else "Read the squadron history")

    def adapt(self, width: int) -> None:
        if self._emblem is not None:  # The wide drawing leaves room for the text beside it.
            self._emblem.fit(self._box if width >= NARROW else self._box.boundedTo(_EMBLEM))
        if self._columns is not None:
            self._columns.adapt(width)
        if self._chapters is not None:
            # Names and dates that do not break set the least width, which depends on the font. The edges of
            # the paper and the scroll bar of the page take some too.
            needed = (sum(max(_CHAPTER, one.minimumSizeHint().width()) + SIZES["space.4"] for one in self._cards)
                      + 3 * SIZES["space.6"])
            self._chapters.adapt(width if width >= needed else 0)


class PilotProfile(PaperCard):
    """What the simulator's files tell about one historical pilot."""

    def __init__(self, pilot: HistoricalPilot, period: SquadronPeriod, image: ImageHook,
                 close: Callable[[], None], medals: Mapping[str, bytes] | None = None) -> None:
        super().__init__()
        self.setAccessibleName(f"Profile of {pilot.name}")
        # A one-time target when the profile opens; Tab goes on to the link below.
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        layout = QVBoxLayout(self)
        pad(layout)
        layout.setSpacing(SIZES["space.3"])
        layout.addWidget(link("Back to the squadron", close))
        photo = game_picture(pilot.photo, QSize(200, 250), f"Photo of {pilot.name}", image)
        rank = rank_card(pilot.insignia, pilot.rank, image)
        body = [text("Historical pilot", "paperMuted"), text(pilot.name, "paperDisplay"),
                *([] if rank is not None else [Field("Rank", pilot.rank or "Not available")]),
                Field(f"Victories up to {day_text(period.seen_on)}", victories_text(pilot)),
                Field("Squadron", period.name)]
        if photo is None:
            body.append(text("No photo available.", "paperMuted"))
        self._top = beside_rank(_beside(photo, _column(*body)), rank)
        layout.addWidget(self._top)
        if pilot.medals:
            layout.addWidget(text("Medals", "paperTitle"))
            for medal in pilot.medals:
                layout.addWidget(medal_line(medal.name, medals or {}, image, medal_day_text(medal)))
            layout.addWidget(text("Medals whose date is not known are not listed.", "paper"))
        layout.addWidget(text("Biography", "paperTitle"))
        for paragraph in pilot.biography or ("No biography available.",):
            layout.addWidget(text(paragraph, "paper"))

    def adapt(self, width: int) -> None:
        if isinstance(self._top, Columns):
            self._top.adapt(width)


class _Photo(QLabel):
    """A portrait that fills its place on the card, or the plain figure of an airman."""

    def __init__(self, name: str, photo: bytes | None) -> None:
        super().__init__()
        self.setObjectName("photo")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        picture = QPixmap()
        known = photo is not None and picture.loadFromData(photo)
        self._picture = picture if known else QPixmap(str(_UNKNOWN_MAN))
        self.setAccessibleName(f"Portrait of {name}" if known else "Portrait unavailable")
        self._box, self._ratio = QSize(1, 1), 1.0

    def fit(self, box: QSize) -> None:
        if box != self._box:
            self._box = box
            self.setFixedSize(box)
            self.draw(self._ratio)

    def draw(self, ratio: float) -> None:
        self._ratio = ratio
        size = self._picture.size()
        box = self._box * ratio
        shape = size.width() * box.height() / max(1, size.height() * box.width())
        # A little of an edge may go; a picture of another shape stays whole.
        fill = 0.75 <= shape <= 1.35
        shown = self._picture.scaled(box, Qt.AspectRatioMode.KeepAspectRatioByExpanding if fill
                                     else Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation)
        if fill:
            shown = shown.copy((shown.width() - box.width()) // 2, (shown.height() - box.height()) // 2,
                               box.width(), box.height())
        shown.setDevicePixelRatio(ratio)
        self.setPixmap(shown)


class ManCard(QFrame):
    """One man of the squadron: his portrait, his name and what the record counts."""

    def __init__(self, row: RosterRow, opens: Callable[[], None] | None,
                 medals: Mapping[str, bytes] | None = None, image: ImageHook | None = None) -> None:
        super().__init__()
        self.setObjectName("man")
        self.setProperty("own", "true" if row.own else "false")
        self.setToolTip(row.about)
        self.setAccessibleName(row.name)
        self.setAccessibleDescription(row.about)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        self._opens = opens
        self.photo = _Photo(row.name, row.photo)
        self.name: QWidget = text(row.name, "manName")
        if opens is not None:
            spoken = "Profile" if row.pilot_id is not None else "Page"
            self.name = NameButton(row.name, f"{spoken} of {row.name}", opens)
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*(SIZES["space.2"],) * 4)
        layout.setSpacing(0)
        layout.addWidget(self.photo)
        layout.addSpacing(SIZES["space.2"])
        layout.addWidget(self.name)
        self._above, words, beside = QVBoxLayout(), QVBoxLayout(), QHBoxLayout()
        self._words = words
        layout.addLayout(self._above)
        words.setSpacing(0)
        beside.setSpacing(SIZES["space.2"])
        beside.addLayout(words, 1)
        layout.addLayout(beside)
        picture, self._insignia = insignia_picture(row.insignia), None
        if picture is not None:
            self._insignia = insignia_shown(picture, row.rank, _INSIGNIA, image or (lambda draw: None))
            beside.addWidget(self._insignia, 0, Qt.AlignmentFlag.AlignTop)
        for caption, line in (("Rank", row.rank), *(("", line) for line in row.lines)):
            label = text(line, "paperMuted")
            label.setAccessibleName(f"{caption}: {line}" if caption else line)
            if opens is not None:  # Text that can be selected would keep the click from the card.
                label.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
            words.addWidget(label)
            if caption:
                self._rank = label
        words.addStretch(1)
        self._pin(row.medals, medals or {}, image or (lambda draw: None), layout)
        layout.addStretch(1)

    def _pin(self, names: Sequence[str], pictures: Mapping[str, bytes], image: ImageHook,
             layout: QVBoxLayout) -> None:
        """The medals in short rows; one without a picture in the game is named instead."""
        grid = QGridLayout()
        grid.setSpacing(SIZES["space.1"])
        for name in names:
            picture = game_picture(pictures.get(name), _MEDAL, name, image)
            if picture is None:
                label = text(name, "paperMuted")
                if self._opens is not None:
                    label.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
                layout.addWidget(label)
            else:
                picture.setToolTip(name)
                grid.addWidget(picture, *divmod(grid.count(), _MEDALS), Qt.AlignmentFlag.AlignTop)
        if grid.count():
            grid.setColumnStretch(_MEDALS, 1)
            layout.addSpacing(SIZES["space.2"])
            layout.addLayout(grid)

    def fit(self, width: int) -> None:
        self.setFixedWidth(width)
        inside = width - 2 * SIZES["space.2"] - 2 * SIZES["border.marker"]
        self.photo.fit(QSize(inside, round(inside * _PHOTO_SHAPE)))
        if self._insignia is not None:
            # A rank with a word too long to stand beside the insignia, as some German ones, stands above it.
            self._rank.ensurePolished()
            longest = max(self._rank.fontMetrics().horizontalAdvance(word) for word in self._rank.text().split())
            fits = longest < inside - self._insignia.width() - SIZES["space.2"]
            (self._words if fits else self._above).insertWidget(0, self._rank)
        if isinstance(self.name, NameButton):
            self.name.ensurePolished()
            for characters in range(len(self.name.accessibleName()), 5, -1):  # The longest lines that fit.
                self.name.wrap(characters)
                if self.name.sizeHint().width() <= inside:
                    break
            self.name.setMaximumWidth(inside)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._opens is not None and event.button() == Qt.MouseButton.LeftButton:
            self._opens()


class SquadronRoster(PinnedBoard):
    """The wall of the office: a card for every man, the men of the career first."""

    def __init__(self, rows: Sequence[RosterRow], notes: Sequence[str],
                 open_profile: Callable[[str], None],
                 open_companion: Callable[[str], None] | None = None,
                 image: ImageHook | None = None, medals: Mapping[str, bytes] | None = None) -> None:
        super().__init__()
        self._medals = medals
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SIZES["space.8"], SIZES["space.6"], SIZES["space.8"], SIZES["space.6"])
        layout.setSpacing(SIZES["space.3"])
        self.names: dict[str, QPushButton] = {}
        self.companions: dict[str, QPushButton] = {}
        self._groups: list[tuple[QGridLayout, list[ManCard]]] = []
        for title in dict.fromkeys(row.group for row in rows):
            layout.addWidget(text(title, "feltTitle"))
            grid = QGridLayout()
            grid.setSpacing(SIZES["space.4"])
            layout.addLayout(grid)
            layout.addSpacing(SIZES["space.3"])
            men = sorted((row for row in rows if row.group == title), key=lambda row: not row.own)
            self._groups.append((grid, [self._man(row, open_profile, open_companion, image) for row in men]))
        self._columns = 0
        self.adapt(NARROW)
        for note in notes:
            layout.addWidget(text(note))

    def _man(self, row: RosterRow, open_profile: Callable[[str], None],
             open_companion: Callable[[str], None] | None, image: ImageHook | None) -> ManCard:
        opens = None
        if row.pilot_id is not None:
            opens = partial(open_profile, row.pilot_id)
        elif row.companion_id is not None and open_companion is not None:
            opens = partial(open_companion, row.companion_id)
        man = ManCard(row, opens, self._medals, image)
        if isinstance(man.name, QPushButton):
            if row.pilot_id is not None:
                self.names[row.pilot_id] = man.name
            elif row.companion_id is not None:
                self.companions[row.companion_id] = man.name
        if image is not None:
            image(man.photo.draw)
        return man

    def adapt(self, width: int) -> None:
        gap = SIZES["space.4"]
        # The scroll bar of the page takes a little of the width.
        room = width - 2 * SIZES["space.8"] - SIZES["space.6"]
        columns = max(_FEWEST, min(_MOST, (room + gap) // (_CARD + gap)))
        for grid, men in self._groups:
            for index, man in enumerate(men):
                man.fit((room - gap * (columns - 1)) // columns)
                if columns != self._columns:
                    grid.addWidget(man, index // columns, index % columns)
            for column in range(_MOST + 1):
                grid.setColumnStretch(column, 1 if column == columns else 0)
        self._columns = columns
