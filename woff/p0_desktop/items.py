"""The badge of the pilot and the paper that made him one, filled in with his own data."""
from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import NamedTuple

from PySide6.QtCore import QPointF, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPixmap, QShowEvent
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ..career_views import PilotPapers
from ..pilot_papers import read_day
from ..ui_theme import SIZES
from .painting import FONTS, PaperCard, load_fonts
from .widgets import Columns, GamePicture, ImageHook, NameButton, link, pad, text

ITEMS, INSIGNIA = FONTS.parent / "items", FONTS.parent / "insignia"
_THUMBNAIL = QSize(300, 190)
_SHEET_WIDTH = 860
_PEN, _TYPEWRITER = ("La Belle Aurore", "Segoe Script", "cursive"), ("Cutive Mono", "Courier New", "monospace")
_INK, _RIBBON = QColor(38, 42, 74), QColor(30, 28, 28)
_FRENCH = ("janvier", "f\u00e9vrier", "mars", "avril", "mai", "juin", "juillet", "ao\u00fbt", "septembre", "octobre",
           "novembre", "d\u00e9cembre")
_GERMAN = ("Januar", "Februar", "M\u00e4rz", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
           "November", "Dezember")
_ENGLISH = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
            "November", "December")


class Mark(NamedTuple):
    """Words on one dotted line: where they begin, how long the line is and how tall they are."""

    x: int
    y: int
    width: int
    size: int
    words: str


class _Filled(NamedTuple):
    """The data of the pilot as the papers ask for it; what is not known stays blank."""

    name: str
    place: str
    number: str
    born_day: str
    born_month: int
    born_year: str  # The papers print the century, 18.
    day: str
    month: int
    year: str  # Here they print 19.
    rank: str

    def date(self, months: tuple[str, ...], day_after: str = "") -> str:
        if not self.month:
            return ""
        month = months[self.month - 1]
        return f"{self.day}{day_after} {month}" if self.day else month


def _filled(papers: PilotPapers) -> _Filled:
    born, read = papers.born.value, read_day(papers.date)
    day, whole = read if read is not None and read[0].year // 100 == 19 else (None, False)
    return _Filled(
        papers.holder, papers.birth_place, papers.number,
        str(born.day) if born is not None else "", born.month if born is not None else 0,
        f"{born.year % 100:02}" if born is not None and born.year // 100 == 18 else "",
        str(day.day) if day is not None and whole else "", day.month if day is not None else 0,
        f"{day.year % 100:02}" if day is not None else "", papers.rank)


def _france(him: _Filled) -> list[Mark]:
    day = him.date(_FRENCH)
    return [Mark(430, 764, 300, 34, f"{day} 19{him.year}" if day else ""), Mark(185, 803, 545, 38, him.name),
            Mark(490, 953, 165, 32, day), Mark(708, 953, 40, 32, him.year), Mark(618, 1188, 115, 36, him.number)]


def _royal_aero_club(him: _Filled) -> list[Mark]:
    return [Mark(594, 209, 138, 20, him.date(_ENGLISH)), Mark(772, 211, 30, 20, him.year),
            Mark(388, 540, 44, 19, him.number), Mark(114, 922, 245, 20, him.name)]


def _royal_flying_corps(him: _Filled) -> list[Mark]:
    # The form prints 191; his regiment is not known.
    decade, year = him.year[:1], him.year[1:]
    return [Mark(540, 207, 100, 26, him.number), Mark(412, 444, 176, 26, him.date(_ENGLISH)),
            Mark(624, 445, 24, 26, year if decade == "1" else ""), Mark(306, 544, 340, 32, him.name),
            Mark(68, 597, 260, 30, him.rank)]


def _germany(him: _Filled) -> list[Mark]:
    return [Mark(376, 394, 590, 46, him.name), Mark(465, 597, 135, 34, him.date(_GERMAN, ".")),
            Mark(628, 597, 30, 32, him.year)]


def _belgium(him: _Filled) -> list[Mark]:
    born = f"{him.born_day} {_FRENCH[him.born_month - 1]}" if him.born_month else ""
    return [Mark(140, 440, 320, 34, him.name), Mark(150, 478, 310, 32, him.place), Mark(112, 511, 275, 30, born),
            Mark(428, 511, 32, 28, him.born_year), Mark(256, 682, 130, 30, him.date(_FRENCH)),
            Mark(428, 682, 32, 28, him.year), Mark(806, 770, 200, 34, him.number)]


def _usa(him: _Filled) -> list[Mark]:
    born = _ENGLISH[him.born_month - 1] if him.born_month else ""
    return [Mark(405, 197, 68, 26, him.number), Mark(77, 384, 390, 36, him.name),
            Mark(130, 443, 40, 28, him.born_day), Mark(282, 441, 115, 25, born), Mark(441, 443, 30, 24, him.born_year),
            Mark(140, 575, 235, 28, him.date(_ENGLISH)), Mark(397, 575, 32, 24, him.year)]


_MARKS: dict[str, Callable[[_Filled], list[Mark]]] = {
    "paper-france": _france, "paper-royal-aero-club": _royal_aero_club, "paper-germany": _germany,
    "paper-rfc": _royal_flying_corps,
    "paper-belgium": _belgium, "paper-usa": _usa}
# The booklets had a page for the photo of the pilot.
_PHOTOS = {"paper-belgium": QRect(705, 72, 300, 375), "paper-usa": QRect(657, 62, 260, 325)}


def marks(papers: PilotPapers) -> list[Mark]:
    """What is written on the paper of this pilot."""
    fill = _MARKS.get(papers.items.paper)
    return [mark for mark in fill(_filled(papers)) if mark.words] if fill is not None else []


def paper_picture(papers: PilotPapers, photo: bytes | None) -> QPixmap | None:
    """The paper with the pilot's data and, in a booklet, his photo; None when its picture is absent."""
    sheet = _picture(papers.items.paper)
    if sheet is None:
        return None
    load_fonts(FONTS)
    typed = papers.items.paper == "paper-royal-aero-club"
    painter = QPainter(sheet)
    painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    portrait, place = QPixmap(), _PHOTOS.get(papers.items.paper)
    if place is not None and photo is not None and portrait.loadFromData(photo):
        size = portrait.size().scaled(place.size(), Qt.AspectRatioMode.KeepAspectRatio)
        where = QRect(place.topLeft(), size)
        where.moveCenter(place.center())
        painter.drawPixmap(where, portrait.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio,
                                                  Qt.TransformationMode.SmoothTransformation))
    painter.setPen(_RIBBON if typed else _INK)
    for mark in marks(papers):
        font = QFont(list(_TYPEWRITER if typed else _PEN))
        font.setBold(typed)  # As dark as the typed letter around it.
        words = fitted(mark, font)
        painter.setFont(font)
        painter.drawText(QPointF(mark.x, mark.y), words)
    painter.end()
    return sheet


def fitted(mark: Mark, font: QFont) -> str:
    """Make the font as small as the line asks, to half its size; only what is longer still is cut."""
    size = mark.size
    font.setPixelSize(size)
    # Step by step, because with whole-pixel letters the width does not shrink as the size does.
    while QFontMetricsF(font).horizontalAdvance(mark.words) > mark.width and size > mark.size // 2:
        size -= 1
        font.setPixelSize(size)
    return QFontMetricsF(font).elidedText(mark.words, Qt.TextElideMode.ElideRight, mark.width + 1)


def _picture(name: str) -> QPixmap | None:
    """One picture of ``assets/items``; an absent or damaged file only leaves the item out."""
    found = sorted(ITEMS.glob(f"{name}.*")) if name else []
    picture = QPixmap(str(found[0])) if found else QPixmap()
    return None if picture.isNull() else picture


def paper_caption(papers: PilotPapers) -> str:
    return ", ".join(part for part in (f"No. {papers.number}" if papers.number else "", papers.date) if part)


def insignia_picture(name: str) -> QPixmap | None:
    """None when the rank has no drawing, or its file is absent or damaged."""
    drawing = QSvgRenderer(str(INSIGNIA / f"{name}.svg")) if name else None
    if drawing is None or not drawing.isValid():
        return None
    picture = QPixmap(drawing.defaultSize() * 2)  # Sharp on a screen of any usual scale.
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    drawing.render(painter)
    painter.end()
    return picture


def insignia_shown(picture: QPixmap, rank: str, box: QSize, image: ImageHook) -> GamePicture:
    shown = GamePicture(picture, box, f"Insignia of the rank {rank.removesuffix(', observer')}")
    image(shown.draw)
    return shown


class RankCard(QWidget):
    """The insignia of a rank above its name."""

    WIDE = 150

    def __init__(self, picture: QPixmap, rank: str, image: ImageHook) -> None:
        super().__init__()
        self._shown = insignia_shown(picture, rank, QSize(self.WIDE, self.WIDE * 2), image)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SIZES["space.2"])
        layout.addWidget(self._shown, 0, Qt.AlignmentFlag.AlignHCenter)
        self._name = text(rank, "paperTitle")
        self._name.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self._name)
        self.fit(self.WIDE)

    def showEvent(self, event: QShowEvent) -> None:
        """Only inside the window does the name have the font of the theme, which its room depends on."""
        super().showEvent(event)
        self.fit(self._room)

    def fit(self, width: int) -> None:
        self._room = width
        self._shown.fit(QSize(width, width * 2))
        self._name.ensurePolished()
        # No word of the rank is broken: some German ones are wider than the small insignia.
        metrics = self._name.fontMetrics()
        width = max(width, *(metrics.horizontalAdvance(word) + metrics.averageCharWidth()
                             for word in self._name.text().split()))
        self.setFixedWidth(width)
        # The layouts around it do not ask how tall a rank of two lines is.
        self._name.setMinimumHeight(0)
        tall = self._name.heightForWidth(width)
        self._name.setMinimumHeight(tall)
        self.setFixedHeight(self._shown.height() + SIZES["space.2"] + tall)


def rank_card(insignia: str, rank: str, image: ImageHook) -> RankCard | None:
    picture = insignia_picture(insignia)
    return RankCard(picture, rank, image) if picture is not None else None


def beside_rank(body: QWidget, rank: RankCard | None) -> QWidget:
    """The body with the insignia at its right, or below it in a narrow window."""
    if rank is None:
        return body
    columns = Columns([(body, 1), (rank, 0)])
    columns.align(rank, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
    return columns


class ItemsCard(PaperCard):
    """The badge beside the paper, whose name opens it at reading size."""

    def __init__(self, parts: list[QWidget]) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        pad(layout)
        layout.setSpacing(SIZES["space.4"])
        layout.addWidget(text("Badge and papers", "paperTitle"))
        self._parts = Columns([(part, 1) for part in parts])
        layout.addWidget(self._parts)

    def adapt(self, width: int) -> None:
        self._parts.adapt(width)


def items_card(papers: PilotPapers, photo: bytes | None, image: ImageHook,
               open_paper: Callable[[], None]) -> ItemsCard | None:
    """None when the pilot has neither, or their pictures are absent."""
    items, parts = papers.items, []
    badge, paper = _picture(items.badge), paper_picture(papers, photo)
    if badge is not None:
        parts.append(_item(badge, items.badge_name, image, text(items.badge_name, "paper")))
    if paper is not None:
        name = NameButton(items.paper_name, paper_link(papers), open_paper)
        caption = paper_caption(papers)
        parts.append(_item(paper, items.paper_name, image, name, *([text(caption, "paperMuted")] if caption else [])))
    return ItemsCard(parts) if parts else None


def paper_link(papers: PilotPapers) -> str:
    return f"Open the {papers.items.paper_name}"


def _item(picture: QPixmap, name: str, image: ImageHook, *words: QWidget) -> QWidget:
    part, layout = QWidget(), QVBoxLayout()
    part.setLayout(layout)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(SIZES["space.1"])
    shown = GamePicture(picture, _THUMBNAIL, name)
    image(shown.draw)
    frame = QWidget()
    frame.setMinimumHeight(_THUMBNAIL.height())
    inside = QVBoxLayout(frame)
    inside.setContentsMargins(0, 0, 0, 0)
    inside.addWidget(shown, 0, Qt.AlignmentFlag.AlignVCenter)
    layout.addWidget(frame)
    for line in words:
        layout.addWidget(line)
    layout.addStretch(1)
    return part


class PaperSheet(PaperCard):
    """The paper alone, as wide as the page allows. Its words are also in the accessible description."""

    def __init__(self, papers: PilotPapers, photo: bytes | None, image: ImageHook, close: Callable[[], None],
                 back: str = "Back to the dossier") -> None:
        super().__init__()
        name = papers.items.paper_name
        self.setAccessibleName(name)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        layout = QVBoxLayout(self)
        pad(layout)
        layout.setSpacing(SIZES["space.3"])
        layout.addWidget(link(back, partial(close)))
        layout.addWidget(text(name, "paperDisplay"))
        self._sheet: GamePicture | None = None
        picture = paper_picture(papers, photo)
        if picture is None:
            layout.addWidget(text("The picture of this paper could not be read.", "paperMuted"))
            return
        self._sheet = GamePicture(picture, self._box(_SHEET_WIDTH), name)
        self._sheet.setAccessibleDescription(", ".join(dict.fromkeys(mark.words for mark in marks(papers))))
        image(self._sheet.draw)
        layout.addWidget(self._sheet, 0, Qt.AlignmentFlag.AlignHCenter)

    @staticmethod
    def _box(width: int) -> QSize:
        return QSize(width, 2 * width)

    def adapt(self, width: int) -> None:
        if self._sheet is not None:
            # Two margins, and as much again as one for the vertical scroll bar, which the width includes.
            self._sheet.fit(self._box(min(_SHEET_WIDTH, width - 3 * SIZES["space.6"])))
