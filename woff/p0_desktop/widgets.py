"""Small read-only building blocks shared by the screens."""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from textwrap import fill
from typing import Protocol, runtime_checkable

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFontMetrics,
    QIcon,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
    QTextDocument,
    QTextOption,
)
from PySide6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..ui_contracts import FieldValue
from ..ui_theme import COLORS, SIZES, TYPE
from .notices import Action, Notice, Tone
from .painting import ASSETS, DRAWING_MINIMUM, PaperCard, draw_biplane, svg_pixmap

# Content widths, in logical pixels, where a layout changes.
MEDIUM = 1056
NARROW = 720
NARROW_NAME = 16  # Characters in a line of one beside other columns in a narrow window.
_NAME_WIDTH = 30  # Characters in a line of a name button, which does not wrap by itself.
_WORD_LIMIT = 4 * SIZES["space.8"]  # Longer words may break instead of widening a column.

# Registers an image that is redrawn when the device pixel ratio changes.
ImageHook = Callable[[Callable[[float], None]], None]


@runtime_checkable
class Adaptive(Protocol):
    """A block that chooses its layout from the logical content width."""

    def adapt(self, width: int) -> None: ...


_MEDAL = QSize(56, 88)
_TONES = {
    Tone.INFO: COLORS["color.state.info"],
    Tone.WARNING: COLORS["color.state.warning"],
    Tone.ERROR: COLORS["color.state.error"],
}


class Prose(QLabel):
    """Wrapped text that breaks inside a word when the word is wider than the label.

    A label only wraps between words and would cut the rest off. The text itself
    never changes, so reading, selecting and copying stay exact.
    """

    _laid_out: tuple[str, int, str, float] | None = None

    def _break_words(self) -> bool:
        """Set the break rule on the label's own document; True when it was not yet set.

        QLabel restores its default whenever it lays the text out again.
        """
        document = self.findChild(QTextDocument)
        if document is None or not self.wordWrap():
            return False
        option = document.defaultTextOption()
        if option.wrapMode() == QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere:
            return False
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        document.setDefaultTextOption(option)
        return True

    def heightForWidth(self, width: int) -> int:
        height = super().heightForWidth(width)
        return super().heightForWidth(width) if self._break_words() else height

    def minimumSizeHint(self) -> QSize:
        """Ask for the longest word, but never for more than a narrow column can give."""
        hint = super().minimumSizeHint()
        if self.wordWrap():
            self.ensurePolished()
            measure = self.fontMetrics().horizontalAdvance
            word = max((measure(part) for part in self.text().split()), default=0)
            hint.setWidth(min(word + 2 * SIZES["border.focus"], _WORD_LIMIT))
        return hint

    def paintEvent(self, event: QPaintEvent) -> None:
        # Measuring lays the text out, if that is still due, but it also asks for
        # another paint. Doing it every time would repaint an idle window forever.
        due = (self.text(), self.width(), self.font().key(), self.devicePixelRatioF())
        if due != self._laid_out:
            self._laid_out = due
            super().heightForWidth(self.width())
        self._break_words()
        super().paintEvent(event)


def text(value: str, style: str = "muted") -> QLabel:
    """Selectable text; the style is the object name used by the stylesheet."""
    label = Prose(value)
    label.setObjectName(style)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


def pad(layout: QLayout, token: str = "space.6") -> None:
    space = SIZES[token]
    layout.setContentsMargins(space, space, space, space)


def link(caption: str, action: Callable[[], None]) -> QPushButton:
    button = QPushButton(caption)
    button.setObjectName("link")
    button.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    button.clicked.connect(lambda: action())
    return button


class NameButton(QPushButton):
    """A name that opens a record; it looks like text and turns bold under the pointer."""

    def __init__(self, name: str, spoken: str, action: Callable[[], None]) -> None:
        super().__init__()
        self._name = name.replace("&", "&&")
        self.wrap()
        self.setObjectName("name")
        self.setAccessibleName(spoken)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.clicked.connect(lambda: action())

    def wrap(self, characters: int = _NAME_WIDTH) -> None:
        self.setText(fill(self._name, characters))

    def sizeHint(self) -> QSize:
        """Leave room for the bold name, so that nothing moves under the pointer."""
        bold = self.font()
        bold.setBold(True)
        regular, wide = (QFontMetrics(font).size(Qt.TextFlag.TextShowMnemonic, self.text()).width()
                         for font in (self.font(), bold))
        return super().sizeHint() + QSize(max(0, wide - regular), 0)


_THINNEST = 20  # A longer side beyond this many times the other leaves nothing to see in a box.


class GamePicture(QLabel):
    """A picture read from the installed game, never enlarged beyond its own size."""

    def __init__(self, pixmap: QPixmap, box: QSize, name: str) -> None:
        super().__init__()
        self._picture, self._ratio = pixmap, 1.0
        self.setAccessibleName(name)
        self.fit(box)

    def fit(self, box: QSize) -> None:
        size = self._picture.size()
        self._size = size.scaled(box.boundedTo(size), Qt.AspectRatioMode.KeepAspectRatio)
        self.setFixedSize(self._size)
        self.draw(self._ratio)

    def draw(self, ratio: float) -> None:
        self._ratio = ratio
        shown = self._picture.scaled(self._size * ratio, Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation)
        shown.setDevicePixelRatio(ratio)
        self.setPixmap(shown)


def game_picture(data: bytes | None, box: QSize, name: str, image: ImageHook) -> GamePicture | None:
    pixmap = QPixmap()
    if data is None or not pixmap.loadFromData(data):
        return None
    if max(pixmap.width(), pixmap.height()) > _THINNEST * min(pixmap.width(), pixmap.height()):
        return None
    picture = GamePicture(pixmap, box, name)
    image(picture.draw)
    return picture


def medal_line(name: str, pictures: Mapping[str, bytes], image: ImageHook, day: str = "") -> QWidget:
    """A medal and its name, with its day when it is known; only named when the game has no picture."""
    row = QWidget()
    line = QHBoxLayout(row)
    line.setContentsMargins(0, 0, 0, 0)
    line.setSpacing(SIZES["space.3"])
    picture = game_picture(pictures.get(name), _MEDAL, name, image)
    if picture is not None:
        line.addWidget(picture)
    line.addWidget(text(f"{name}, {day}" if day else name, "paper"), 1)
    return row


def restyle(widget: QWidget, name: str, value: object) -> None:
    """Change a property that the stylesheet selects on."""
    if widget.property(name) != value:
        widget.setProperty(name, value)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


class Field(QFrame):
    """A labelled value on paper, read as one phrase, and a smaller line that explains it."""

    def __init__(self, caption: str, value: str, more: str = "") -> None:
        super().__init__()
        self.setObjectName("field")
        self.caption = caption
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, SIZES["space.1"])
        layout.setSpacing(0)
        layout.addWidget(text(caption, "paperMuted"))
        self.value = text(value, "paper")
        layout.addWidget(self.value)
        if more:
            layout.addWidget(text(more, "paperMuted"))
        layout.addStretch(1)
        self.show_value(value)

    def show_value(self, value: str) -> None:
        self.value.setText(value)
        self.value.setAccessibleName(f"{self.caption}: {value}")


class Fact(QFrame):
    """A caption and its value on one line, over a hairline."""

    def __init__(self, caption: str, value: str) -> None:
        super().__init__()
        self.setObjectName("field")
        self.caption = caption
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, SIZES["space.1"], 0, SIZES["space.1"])
        layout.setSpacing(SIZES["space.3"])
        name = text(caption, "paperMuted")
        name.setWordWrap(False)
        layout.addWidget(name)
        self.value = text(value, "paperStrong")
        self.value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.value, 1)
        self.show_value(value)

    def show_value(self, value: str) -> None:
        self.value.setText(value)
        self.value.setAccessibleName(f"{self.caption}: {value}")


class Columns(QWidget):
    """Parts side by side, or stacked in the same reading order when space is short."""

    def __init__(self, parts: Sequence[tuple[QWidget, int]], gap: str = "space.6",
                 below: int = NARROW) -> None:
        super().__init__()
        self._stretches = [stretch for _, stretch in parts]
        self._below = below
        self._box = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self._box.setContentsMargins(0, 0, 0, 0)
        self._box.setSpacing(SIZES[gap])
        for part, stretch in parts:
            self._box.addWidget(part, stretch)

    def align(self, part: QWidget, alignment: Qt.AlignmentFlag) -> None:
        self._box.setAlignment(part, alignment)

    def adapt(self, width: int) -> None:
        stacked = width < self._below
        self._box.setDirection(QBoxLayout.Direction.TopToBottom if stacked
                               else QBoxLayout.Direction.LeftToRight)
        for index, stretch in enumerate(self._stretches):
            self._box.setStretch(index, 0 if stacked else stretch)


class StatPanel(QFrame):
    """Statistics with a visible label; an absent value uses body text, never a number."""

    def __init__(self, items: Sequence[tuple[str, FieldValue, str]]) -> None:
        super().__init__()
        self.setObjectName("panel")
        self._grid = QGridLayout(self)
        pad(self._grid, "space.4")
        self._grid.setSpacing(SIZES["space.6"])
        self._cells: list[QWidget] = []
        for caption, value, shown in items:
            cell = QWidget()
            layout = QVBoxLayout(cell)
            layout.setContentsMargins(SIZES["space.2"], 0, 0, 0)
            layout.setSpacing(0)
            number = text(shown, "stat" if value.value is not None else "statText")
            number.setMinimumHeight(TYPE["type.stat"].line_height)
            number.setAccessibleName(f"{caption}: {shown}")
            layout.addWidget(number)
            layout.addWidget(text(caption))
            layout.addStretch()
            self._cells.append(cell)
        self.columns = 0
        self._arrange(len(items))

    def adapt(self, width: int) -> None:
        count = len(self._cells)
        self._arrange(2 if width < NARROW else min(count, 3) if count > 4 and width < MEDIUM else count)

    def _arrange(self, columns: int) -> None:
        if columns == self.columns:
            return
        for index in range(max(columns, self.columns)):
            # In a single row, the flight time needs more room than a count to stay on one line.
            wide = 3 if columns >= 4 and index == 1 else 2
            self._grid.setColumnStretch(index, wide if index < columns else 0)
        self.columns = columns
        for index, cell in enumerate(self._cells):
            self._grid.removeWidget(cell)
            self._grid.addWidget(cell, index // columns, index % columns)

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        gap, width = SIZES["space.6"], SIZES["border.hairline"]
        for index, cell in enumerate(self._cells):
            if index % self.columns:
                box = cell.geometry()
                painter.fillRect(QRectF(box.left() - gap / 2, box.top(), width, box.height()),
                                 QColor(COLORS["color.border.dark"]))
        painter.end()


class NoticeFrame(QFrame):
    """One state notice: color and icon support a title that always names the condition."""

    def __init__(self, notice: Notice, image: ImageHook) -> None:
        super().__init__()
        self.setObjectName("notice")
        self.setProperty("tone", notice.tone.value)
        self.setAccessibleName(notice.spoken)
        layout = QHBoxLayout(self)
        pad(layout, "space.4")
        layout.setSpacing(SIZES["space.3"])
        symbol = QLabel()
        symbol.setObjectName("noticeIcon")
        path = ASSETS / f"icons/ui_state_{notice.icon}_24_regular.svg"
        color, size = _TONES[notice.tone], SIZES["space.6"]
        image(lambda ratio: symbol.setPixmap(svg_pixmap(path, color, size, ratio)))
        layout.addWidget(symbol, 0, Qt.AlignmentFlag.AlignTop)
        body = QVBoxLayout()
        body.setSpacing(SIZES["space.1"])
        body.addWidget(text(notice.title, "noticeState"))
        for line in notice.lines:
            body.addWidget(text(line, "noticeText"))
        layout.addLayout(body, 1)


def action_row(actions: Sequence[Action], run: Callable[[Action], None], image: ImageHook) -> QWidget:
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(SIZES["space.3"])
    for action in actions:
        button = QPushButton(action.value)
        if action is Action.RETRY:
            path = ASSETS / "icons/ui_action_retry_20_regular.svg"
            color, size = COLORS["color.text.on-dark"], 20
            button.setIconSize(QSize(size, size))
            image(lambda ratio, button=button: button.setIcon(QIcon(svg_pixmap(path, color, size, ratio))))
            button.setAccessibleDescription(
                "In this demonstration, opens the ready example. It does not repair data.")
        button.clicked.connect(lambda checked=False, action=action: run(action))
        layout.addWidget(button)
    layout.addStretch()
    return row


def card(title: str, lines: Sequence[str]) -> PaperCard:
    """The plain reading card of the screens that keep their earlier layout."""
    sheet = PaperCard()
    layout = QVBoxLayout(sheet)
    pad(layout)
    layout.setSpacing(SIZES["space.2"])
    layout.addWidget(text(title, "paperTitle"))
    for line in lines:
        layout.addWidget(text(line, "paper"))
    return sheet


class HeadingPurpose(QWidget):
    """What the page is for: on the line of its heading where that has room, otherwise below it."""

    def __init__(self, heading: QLabel, words: str) -> None:
        super().__init__()
        self._heading = heading
        self._beside = text(words)
        self._beside.setParent(heading)
        self._beside.setWordWrap(False)
        self._below = text(words)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._below)

    def adapt(self, width: int) -> None:
        heading, beside = self._heading, self._beside
        heading.ensurePolished()
        beside.ensurePolished()
        title, small = heading.fontMetrics(), beside.fontMetrics()
        left = title.horizontalAdvance(heading.text()) + SIZES["space.6"]
        fits = left + beside.sizeHint().width() + SIZES["space.6"] <= width  # The scroll bar takes a little of it.
        # Both lines of text stand on the same base.
        top = (heading.sizeHint().height() + title.ascent() - title.descent()) // 2 - small.ascent()
        beside.setGeometry(left, top, beside.sizeHint().width(), small.height())
        beside.setVisible(fits)
        self._below.setVisible(not fits)


class BrassPlate(QWidget):
    """Where and when the career stands, engraved on a plate with two rivets."""

    def __init__(self) -> None:
        super().__init__()
        self._base, self._day = text("", "plate"), text("", "plate")
        self._line = QFrame()
        self._line.setFixedWidth(SIZES["border.hairline"])
        layout = QHBoxLayout(self)
        layout.setContentsMargins(SIZES["space.8"], SIZES["space.2"], SIZES["space.8"], SIZES["space.2"])
        layout.setSpacing(SIZES["space.3"])
        for part in (self._base, self._line, self._day):
            layout.addWidget(part)
        for label in (self._base, self._day):
            label.setWordWrap(False)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Maximum)

    def show_place(self, base: str, day: str) -> None:
        self._base.setText(base)
        self._day.setText(day)
        self.setAccessibleName(f"{base}, {day}" if base else day)
        self.setToolTip(self.accessibleName())
        self._show_base(bool(base))

    def fit(self, room: int) -> None:
        """Leave the base out when the bar has no room for both; the name and the tooltip keep it."""
        self._show_base(bool(self._base.text()))
        if self.sizeHint().width() > room:
            self._show_base(False)

    def _show_base(self, shown: bool) -> None:
        self._base.setVisible(shown)
        self._line.setVisible(shown)
        self.updateGeometry()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        line, radius = SIZES["border.hairline"], SIZES["radius.control"]
        painter.setPen(QPen(QColor(COLORS["color.brass.rim"]), line))
        painter.setBrush(QColor(COLORS["color.accent.brass"]))
        area = QRectF(self.rect()).adjusted(line / 2, line / 2, -line / 2, -line / 2)
        painter.drawRoundedRect(area, radius, radius)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(COLORS["color.brass.shadow"]))
        for x in (SIZES["space.4"], self.width() - SIZES["space.4"]):
            painter.drawEllipse(QPointF(x, self.height() / 2), SIZES["space.1"], SIZES["space.1"])
        if self._line.isVisibleTo(self):
            painter.fillRect(self._line.geometry(), QColor(COLORS["color.brass.shadow"]))
        painter.end()


class Page(QWidget):
    """The scrolled page. It paints the drawing itself, so no widget or accessible
    node exists for a decoration that carries no information."""

    def __init__(self) -> None:
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.drawing: str | None = None

    def drawing_area(self) -> QRectF | None:
        """The free rectangle below the content, or None when the drawing must go."""
        layout = self.layout()
        if self.drawing is None or layout is None:
            return None
        bottoms = []
        for index in range(layout.count()):
            item = layout.itemAt(index)
            widget = item.widget() if item is not None else None
            if widget is not None:
                bottoms.append(widget.geometry().bottom() + 1)
        margins = layout.contentsMargins()
        top = max(bottoms, default=margins.top()) + SIZES["space.6"]
        area = QRectF(margins.left(), top, self.width() - margins.left() - margins.right(),
                      self.height() - margins.bottom() - top)
        if area.width() < DRAWING_MINIMUM.width() or area.height() < DRAWING_MINIMUM.height():
            return None
        return area

    def paintEvent(self, event: QPaintEvent) -> None:
        area = self.drawing_area()
        if area is None or self.drawing is None:
            return
        painter = QPainter(self)
        draw_biplane(painter, area, self.drawing, COLORS["color.shell.aviation"])
        painter.end()


class FocusReveal(QObject):
    """An unfocused skip control is unpainted; the pointer must not find it either."""

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if isinstance(obj, QWidget) and event.type() in (QEvent.Type.FocusIn, QEvent.Type.FocusOut):
            obj.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,
                             event.type() == QEvent.Type.FocusOut)
        return False
