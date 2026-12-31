"""The flights of a career on the simulator's own map."""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import NamedTuple

from PySide6.QtCore import (
    QModelIndex,
    QPersistentModelIndex,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
)
from PySide6.QtGui import (
    QColor,
    QFocusEvent,
    QFontMetrics,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPixmap,
    QPolygonF,
    QResizeEvent,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)

from ..career_views import CampaignMap, FrontLine, MapFlight, MapPlace
from ..ui_contracts import MissionId, MissionSummary
from ..ui_theme import COLORS, SIZES
from .formatting import date_text, duration_text, field_text, moment_text
from .painting import PaperCard, theme_font
from .widgets import MEDIUM, pad, text

# The picture shows W7 4.5' to E14 4.5' and N55 to N41 in even degrees, but its drawing is a little
# off that frame. The shift was measured on coasts and on towns whose coordinates the game states;
# single towns are still up to 10 km from their place, as in the simulator itself.
_SIDE = 4096.0  # The unit of a position on the map, whatever the size of the picture.
_CLOSEST = 6.0
_START_CLOSEST = 3.0
_STEP = 1.4
_MARKER = 11
_CHOSEN = 14
_STAR = 15
_MAP_HEIGHT = 560
_LOW_MAP_HEIGHT = 400
_PANEL_WIDTH = 312
_FEW_ROWS = 4
_PAN = 64
_TINT = 0.3
_HALO = 0.6


def position(place: MapPlace) -> QPointF:
    """Where the drawing of the simulator has this place."""
    return QPointF((place.longitude + 7.075) / 21.15 * _SIDE + 1.5 * place.longitude - 20.5,
                   (55 - place.latitude) / 14 * _SIDE - 16)


class MapView(NamedTuple):
    """The middle of what is shown, and the screen pixels for each unit of the map."""

    x: float
    y: float
    scale: float


class MapPicture:
    """The picture and smaller copies of it, which stay clear when the map shows a wide area."""

    def __init__(self, data: bytes) -> None:
        full = QPixmap()
        full.loadFromData(data)
        self._sizes = [full] if not full.isNull() and full.width() == full.height() else []

    def __bool__(self) -> bool:
        return bool(self._sizes)

    def fitting(self, pixels: float) -> QPixmap:
        """The smallest copy that still has as many pixels across as the screen shows."""
        while self._sizes[-1].width() >= 2 * max(pixels, 256):
            half = self._sizes[-1].size() / 2
            self._sizes.append(self._sizes[-1].scaled(half, Qt.AspectRatioMode.IgnoreAspectRatio,
                                                      Qt.TransformationMode.SmoothTransformation))
        return next(size for size in reversed(self._sizes) if size.width() >= pixels or size is self._sizes[0])


class MapPlaceShown(NamedTuple):
    """What the page needs to return to the same place after it is drawn again."""

    flight: MissionId | None = None
    view: MapView | None = None
    picture: MapPicture | None = None
    scrolled: int = 0


def _star(size: float) -> QPolygonF:
    outline = QPolygonF()
    for x, y in ((0, -15), (4, -5), (15, -5), (6, 2), (9, 13), (0, 6), (-9, 13), (-6, 2), (-15, -5), (-4, -5)):
        outline.append(QPointF(x, y) * size / _STAR)
    return outline


def _dash(pen: QPen) -> QPen:
    pen.setDashPattern([3, 2])
    return pen


class MapCanvas(QWidget):
    """Drag to move, wheel to come closer; the keys do both."""

    def __init__(self, flights: Sequence[MapFlight], picture: MapPicture | None, view: MapView | None,
                 choose: Callable[[int], None]) -> None:
        super().__init__()
        self._flights, self._picture, self._choose = flights, picture, choose
        self._marks = [position(flight.place) for flight in flights]
        self._fonts = {name: theme_font(name, strong=True) for name in ("type.caption", "type.small")}
        self._chosen = 0
        self._view = view
        self._grabbed: QPointF | None = None
        self._moved = False
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setAccessibleName("Campaign map")

    # ── The part of the map that is shown ──

    @property
    def view(self) -> MapView:
        if self._view is None:
            self._view = self._all()
        return self._view

    @property
    def placed(self) -> MapView | None:
        """The view once the reader or the layout has set it."""
        return self._view

    def _all(self) -> MapView:
        """Every target, the airfields they were flown from and the route of the chosen flight."""
        shown = QPolygonF(self._marks)
        for flight in self._flights:
            if flight.airfield is not None:
                shown.append(position(flight.airfield))
        for place in self._flights[self._chosen].route:
            shown.append(position(place))
        area, room = shown.boundingRect(), 2 * SIZES["space.12"]
        scale = min((self.width() - room) / max(area.width(), 1), (self.height() - room) / max(area.height(), 1))
        return self._within(MapView(area.center().x(), area.center().y(), min(scale, _START_CLOSEST)))

    def _within(self, view: MapView) -> MapView:
        """Never beyond the edge of the map."""
        scale = min(max(view.scale, max(self.width(), self.height()) / _SIDE), _CLOSEST)
        across, down = self.width() / scale / 2, self.height() / scale / 2
        return MapView(min(max(view.x, across), _SIDE - across), min(max(view.y, down), _SIDE - down), scale)

    def _show(self, view: MapView) -> None:
        self._view = self._within(view)
        self.update()

    def show_all(self) -> None:
        self._show(self._all())

    def zoom(self, steps: float, at: QPointF | None = None) -> None:
        """Closer or farther, with the place under the pointer staying where it is."""
        old, at = self.view, at or QPointF(self.width() / 2, self.height() / 2)
        scale = self._within(old._replace(scale=old.scale * _STEP ** steps)).scale
        fixed, middle = self._on_map(at), QPointF(self.width() / 2, self.height() / 2)
        self._show(MapView(fixed.x() - (at.x() - middle.x()) / scale, fixed.y() - (at.y() - middle.y()) / scale, scale))

    def _on_map(self, point: QPointF) -> QPointF:
        view = self.view
        return QPointF(view.x + (point.x() - self.width() / 2) / view.scale,
                       view.y + (point.y() - self.height() / 2) / view.scale)

    def on_screen(self, mark: QPointF) -> QPointF:
        view = self.view
        return QPointF((mark.x() - view.x) * view.scale + self.width() / 2,
                       (mark.y() - view.y) * view.scale + self.height() / 2)

    def choose(self, index: int, reveal: bool) -> None:
        self._chosen = index
        mark = self._marks[index]
        edge = SIZES["space.8"]
        if reveal and not QRectF(self.rect()).adjusted(edge, edge, -edge, -edge).contains(self.on_screen(mark)):
            self._show(self.view._replace(x=mark.x(), y=mark.y()))
        flight = self._flights[index]
        self.setAccessibleDescription(f"Flight {index + 1} is chosen, with its target at {field_text(flight.target)}. "
                                      "The arrow keys move the map; plus and minus change its scale.")
        self.update()

    # ── Pointer and keys ──

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if self._view is not None:
            self._view = self._within(self._view)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._grabbed, self._moved = event.position(), False
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._grabbed is None:
            return
        by = event.position() - self._grabbed
        if not self._moved and by.manhattanLength() < SIZES["space.1"]:
            return  # A hand that shakes while it clicks.
        self._moved, self._grabbed = True, event.position()
        view = self.view
        self._show(view._replace(x=view.x - by.x() / view.scale, y=view.y - by.y() / view.scale))

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self._grabbed is None:
            return
        self._grabbed = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if self._moved:
            return
        under = [index for index, mark in enumerate(self._marks)
                 if (self.on_screen(mark) - event.position()).manhattanLength() <= _CHOSEN + SIZES["space.1"]]
        if under:
            # Flights to one target lie on top of each other: each click takes the next one.
            place = under.index(self._chosen) if self._chosen in under else 0
            self._choose(under[place - 1])

    def wheelEvent(self, event: QWheelEvent) -> None:
        if event.angleDelta().y():
            self.zoom(event.angleDelta().y() / 120, event.position())
            event.accept()
        else:
            event.ignore()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        by = {Qt.Key.Key_Left: (-_PAN, 0), Qt.Key.Key_Right: (_PAN, 0),
              Qt.Key.Key_Up: (0, -_PAN), Qt.Key.Key_Down: (0, _PAN)}.get(Qt.Key(event.key()))
        if by is not None:
            view = self.view
            self._show(view._replace(x=view.x + by[0] / view.scale, y=view.y + by[1] / view.scale))
        elif event.key() in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.zoom(1)
        elif event.key() == Qt.Key.Key_Minus:
            self.zoom(-1)
        else:
            super().keyPressEvent(event)

    def focusInEvent(self, event: QFocusEvent) -> None:
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event: QFocusEvent) -> None:
        super().focusOutEvent(event)
        self.update()

    # ── Drawing ──

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        self._background(painter)
        flight = self._flights[self._chosen]
        if flight.front is not None:
            self._line(painter, [position(point) for point in flight.front.points],
                       "color.paper.rejected", SIZES["border.marker"])
        self._line(painter, [position(point) for point in flight.route], "color.text.ink",
                   SIZES["border.emphasis"], dashed=True)
        order = [index for index in range(len(self._marks)) if index != self._chosen] + [self._chosen]
        for index in order[:-1]:
            self._mark(painter, index, _MARKER, "color.shell.graphite", "color.focus.outer")
        if flight.airfield is not None:
            self._airfield(painter, self.on_screen(position(flight.airfield)), flight.aerodrome)
        self._mark(painter, order[-1], _CHOSEN, "color.accent.brass", "color.shell.graphite")
        focused = self.hasFocus()
        width = SIZES["border.focus" if focused else "border.hairline"]
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(COLORS["color.focus.outer" if focused else "color.border.paper"]), width))
        painter.drawRect(QRectF(self.rect()).adjusted(width / 2, width / 2, -width / 2, -width / 2))
        painter.end()

    def _background(self, painter: QPainter) -> None:
        paper = QColor(COLORS["color.surface.paper"])
        painter.fillRect(self.rect(), paper)
        if self._picture is None:
            return
        picture = self._picture.fitting(_SIDE * self.view.scale * self.devicePixelRatioF())
        unit = picture.width() / _SIDE
        corner = self._on_map(QPointF(0, 0)) * unit
        shown = QRectF(corner.x(), corner.y(), self.width() / self.view.scale * unit,
                       self.height() / self.view.scale * unit)
        painter.drawPixmap(QRectF(self.rect()), picture, shown)
        paper.setAlphaF(_TINT)
        painter.fillRect(self.rect(), paper)

    def _line(self, painter: QPainter, places: Sequence[QPointF], color: str, width: int, dashed: bool = False) -> None:
        points = QPolygonF([self.on_screen(place) for place in places])
        painter.setBrush(Qt.BrushStyle.NoBrush)
        under = QColor(COLORS["color.focus.outer"])
        under.setAlphaF(_HALO)
        pen = QPen(QColor(COLORS[color]), width)
        for one in (QPen(under, 2 * width + 1), _dash(pen) if dashed else pen):
            one.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(one)
            painter.drawPolyline(points)

    def _mark(self, painter: QPainter, index: int, radius: int, fill: str, ring: str) -> None:
        at = self.on_screen(self._marks[index])
        painter.setPen(QPen(QColor(COLORS[ring]), SIZES["border.emphasis"]))
        painter.setBrush(QColor(COLORS[fill]))
        painter.drawEllipse(at, radius, radius)
        painter.setFont(self._fonts["type.caption"])
        painter.setPen(QColor(COLORS[ring]))
        painter.drawText(QRectF(at.x() - 2 * radius, at.y() - radius, 4 * radius, 2 * radius),
                         Qt.AlignmentFlag.AlignCenter, str(index + 1))

    def _airfield(self, painter: QPainter, at: QPointF, name: str) -> None:
        light = QColor(COLORS["color.focus.outer"])
        painter.setPen(QPen(light, SIZES["border.emphasis"]))
        painter.setBrush(QColor(COLORS["color.map.airfield"]))
        painter.drawPolygon(_star(_STAR).translated(at))
        font = self._fonts["type.small"]
        width = QFontMetrics(font).horizontalAdvance(name)
        gap = SIZES["space.2"]
        left = max(gap, min(at.x() - width / 2, self.width() - gap - width))
        if not -width < at.x() < self.width() + width:
            left = at.x() - width / 2  # An airfield out of sight takes its name along.
        words = QPainterPath()
        words.addText(QPointF(left, at.y() - _STAR - SIZES["space.2"]), font, name)
        painter.strokePath(words, QPen(light, SIZES["space.1"], Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                                       Qt.PenJoinStyle.RoundJoin))
        painter.fillPath(words, QColor(COLORS["color.text.ink"]))


class _FlightPainter(QStyledItemDelegate):
    """Number, name, date and target of each flight."""

    def __init__(self, parent: QListWidget) -> None:
        super().__init__(parent)
        self._name, self._chosen = theme_font("type.body"), theme_font("type.body", strong=True)
        self._day = theme_font("type.small")

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex) -> QSize:
        return QSize(0, SIZES["size.row"] + SIZES["space.2"])

    def paint(self, painter: QPainter, option: QStyleOptionViewItem,
              index: QModelIndex | QPersistentModelIndex) -> None:
        # PySide exposes these option members at run time without typing them.
        rect: QRect = getattr(option, "rect")
        state: QStyle.StateFlag = getattr(option, "state")
        chosen = bool(state & QStyle.StateFlag.State_Selected)
        painter.save()
        if chosen:
            painter.fillRect(rect, QColor(COLORS["color.surface.paper-raised"]))
            painter.fillRect(QRect(rect.topLeft(), QSize(SIZES["border.marker"], rect.height())),
                             QColor(COLORS["color.selection.paper"]))
        line = SIZES["border.hairline"]
        painter.fillRect(QRect(rect.left(), rect.bottom() + 1 - line, rect.width(), line),
                         QColor(COLORS["color.border.paper"]))
        name, more = index.data(Qt.ItemDataRole.UserRole)
        inside = rect.adjusted(SIZES["space.2"], SIZES["space.1"], -SIZES["space.2"], -SIZES["space.1"])
        words = inside.adjusted(SIZES["space.8"], 0, 0, 0)
        painter.setPen(QColor(COLORS["color.text.ink"]))
        painter.setFont(self._chosen)
        half = inside.height() // 2
        middle = Qt.AlignmentFlag.AlignVCenter
        painter.drawText(QRect(inside.left(), inside.top(), SIZES["space.8"], half), middle, str(index.row() + 1))
        font = self._chosen if chosen else self._name
        painter.setFont(font)
        painter.drawText(QRect(words.left(), words.top(), words.width(), half), middle,
                         QFontMetrics(font).elidedText(name, Qt.TextElideMode.ElideRight, words.width()))
        painter.setFont(self._day)
        painter.setPen(QColor(COLORS["color.text.muted-ink"]))
        painter.drawText(QRect(words.left(), words.top() + half, words.width(), half), middle,
                         QFontMetrics(self._day).elidedText(more, Qt.TextElideMode.ElideRight, words.width()))
        painter.restore()


class _Key(QWidget):
    """One sign of the map and what it means."""

    def __init__(self, sign: str, meaning: str) -> None:
        super().__init__()
        self._sign = sign
        row = QHBoxLayout(self)
        row.setContentsMargins(SIZES["space.8"], 0, 0, 0)
        self.meaning = text(meaning)
        self.meaning.setWordWrap(False)
        row.addWidget(self.meaning)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width, middle = SIZES["space.6"], self.height() / 2
        light, line = QColor(COLORS["color.focus.outer"]), SIZES["border.emphasis"]
        if self._sign == "airfield":
            painter.setPen(QPen(light, 1))
            painter.setBrush(QColor(COLORS["color.map.airfield"]))
            painter.drawPolygon(_star(SIZES["space.2"]).translated(width / 2, middle))
        elif self._sign == "target":
            painter.setPen(QPen(light, line))
            painter.drawEllipse(QPointF(width / 2, middle), SIZES["space.2"] - 1, SIZES["space.2"] - 1)
        else:
            route = self._sign == "route"
            pen = QPen(light if route else QColor(COLORS["color.state.error"]), line)
            painter.setPen(_dash(pen) if route else pen)
            painter.drawLine(QPointF(0, middle), QPointF(width, middle))
        painter.end()


class CampaignMapPage(QWidget):
    """The map in place of the mission log, with the way back."""

    title = "Campaign Map"
    purpose = "Where you flew, on the map of the simulator."

    def __init__(self, career: CampaignMap | None, missions: Sequence[MissionSummary], shown: MapPlaceShown,
                 picture: Callable[[], bytes | None], chosen: Callable[[MissionId], None],
                 open_report: Callable[[MissionId], None], close: Callable[[], None]) -> None:
        super().__init__()
        self._asked = shown
        self._selected: Callable[[MissionId], None] | None = None  # Opening the map selects nothing in the log.
        titles: Mapping[MissionId, MissionSummary] = {mission.mission_id: mission for mission in missions}
        self.flights = [flight for flight in career.flights if flight.mission_id in titles] if career else []
        self._missions = [titles[flight.mission_id] for flight in self.flights]
        self.canvas: MapCanvas | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SIZES["space.4"])
        back = QPushButton("Back to missions")
        back.clicked.connect(lambda: close())
        self.setFocusProxy(back)
        layout.addWidget(back, 0, Qt.AlignmentFlag.AlignLeft)
        if not self.flights:
            layout.addWidget(text(
                "The flights could not be read. Your records were not changed." if career is None else
                "No flight of this career has a recorded target position yet. "
                "Free and test flights have none; a mission with a target appears here after you fly it."))
            layout.addStretch(1)
            return
        loaded = shown.picture
        if loaded is None and (data := picture()) is not None:
            loaded = MapPicture(data)
        self._picture = loaded or None
        self.canvas = MapCanvas(self.flights, self._picture, shown.view, self.choose)
        self._box = QHBoxLayout()
        self._box.setSpacing(SIZES["space.6"])
        self._box.addWidget(self._map(self.canvas), 1)
        self.list = QListWidget()
        self._panel = self._flight_panel(career.missions if career else 0, open_report)
        self._box.addWidget(self._panel)
        layout.addLayout(self._box, 1)
        first = next((index for index, flight in enumerate(self.flights) if flight.mission_id == shown.flight),
                     len(self.flights) - 1)
        self.canvas.choose(first, reveal=False)
        self.list.currentRowChanged.connect(self._changed)
        self.list.setCurrentRow(first)
        self._selected = chosen
        self.adapt(MEDIUM)

    def return_to_place(self) -> None:
        """Scroll the list as it was; called once the page is in the window."""
        if self.canvas is not None:
            self.list.doItemsLayout()
            self.list.verticalScrollBar().setValue(self._asked.scrolled)

    @property
    def place(self) -> MapPlaceShown:
        if self.canvas is None:
            return self._asked
        return MapPlaceShown(self.flights[self.list.currentRow()].mission_id, self.canvas.placed, self._picture,
                             self.list.verticalScrollBar().value())

    def _map(self, canvas: MapCanvas) -> QWidget:
        side = QWidget()
        column = QVBoxLayout(side)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(SIZES["space.3"])
        controls = QHBoxLayout()
        controls.setSpacing(SIZES["space.2"])
        for caption, spoken, action in (("+", "Closer", lambda: canvas.zoom(1)),
                                        ("−", "Farther", lambda: canvas.zoom(-1)),
                                        ("Show all", "Show all flights", canvas.show_all)):
            button = QPushButton(caption)
            button.setAccessibleName(spoken)
            button.setToolTip(spoken)
            button.clicked.connect(lambda checked=False, action=action: action())
            controls.addWidget(button)
        inside = QVBoxLayout(canvas)
        inside.setContentsMargins(SIZES["space.3"], SIZES["space.3"], SIZES["space.3"], SIZES["space.3"])
        controls.insertStretch(0, 1)
        inside.addLayout(controls)
        inside.addStretch(1)
        column.addWidget(canvas, 1)
        if self._picture is None:
            column.addWidget(text("The simulator's map was not found or could not be read, "
                                  "so the places are shown without it."))
        self._keys = {sign: _Key(sign, meaning) for sign, meaning in (
            ("airfield", "Your airfield"), ("target", "Target"), ("route", "Planned route"), ("front", "Front line"))}
        self._legend = [QHBoxLayout(), QHBoxLayout()]
        for line in self._legend:
            line.setSpacing(SIZES["space.6"])
            column.addLayout(line)
        for index, key in enumerate(self._keys.values()):
            self._legend[index // 2].addWidget(key)
        for line in self._legend:
            line.addStretch(1)
        return side

    def _flight_panel(self, missions: int, open_report: Callable[[MissionId], None]) -> QWidget:
        panel = PaperCard()
        column = QVBoxLayout(panel)
        pad(column, "space.4")
        column.setSpacing(SIZES["space.3"])
        column.addWidget(text("Flights on the map", "paperTitle"))
        self.list.setAccessibleName("Flights on the map")
        self.list.setFrameShape(QFrame.Shape.NoFrame)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list.viewport().setAutoFillBackground(False)
        self.list.setItemDelegate(_FlightPainter(self.list))
        for number, (flight, mission) in enumerate(zip(self.flights, self._missions), start=1):
            name, more = field_text(mission.title), date_text(mission.occurred_at)
            if flight.target.value is not None:
                more = f"{more} · {flight.target.value}"
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, (name, more))
            item.setData(Qt.ItemDataRole.AccessibleTextRole, f"{number}. {name}, {more}")
            item.setToolTip(f"{name}\n{more}")
            self.list.addItem(item)
        column.addWidget(self.list, 1)
        self._name, self._target, self._when = text("", "paperStrong"), text("", "paper"), text("", "paperMuted")
        report = QPushButton("Open mission report")
        report.clicked.connect(lambda: open_report(self.flights[self.list.currentRow()].mission_id))
        for part in (self._name, self._target, self._when, report):
            column.addWidget(part)
        shown = len(self.flights)
        if shown < missions:
            column.addWidget(text(f"{shown} of {missions} missions {'is' if shown == 1 else 'are'} shown. "
                                  f"The {'other has' if missions - shown == 1 else 'others have'} no recorded target position.",
                                  "paperMuted"))
        return panel

    def choose(self, index: int) -> None:
        self.list.setCurrentRow(index)

    def _changed(self, row: int) -> None:
        if row < 0 or self.canvas is None:
            return
        flight, mission = self.flights[row], self._missions[row]
        self._name.setText(field_text(mission.title))
        self._target.setText(f"Target: {field_text(flight.target)}")
        when = moment_text(mission.occurred_at)
        self._when.setText(when if flight.minutes.value is None else f"{when}, {duration_text(flight.minutes)}")
        self._keys["airfield"].setVisible(flight.airfield is not None)
        self._keys["route"].setVisible(len(flight.route) > 1)
        self._keys["front"].setVisible(flight.front is not None)
        if flight.front is not None:
            self._keys["front"].meaning.setText(_front_text(flight.front))
        # While the page is being made the map has no size yet, so nothing can be said to be out of sight.
        self.canvas.choose(row, reveal=self._selected is not None and self.canvas.placed is not None)
        if self._selected is not None:
            self._selected(flight.mission_id)

    def adapt(self, width: int) -> None:
        if self.canvas is None:
            return
        beside = width >= MEDIUM
        self._box.setDirection(QHBoxLayout.Direction.LeftToRight if beside else QHBoxLayout.Direction.TopToBottom)
        self.canvas.setMinimumHeight(_MAP_HEIGHT if beside else _LOW_MAP_HEIGHT)
        self._panel.setMinimumWidth(_PANEL_WIDTH if beside else 0)
        self._panel.setMaximumWidth(_PANEL_WIDTH if beside else _UNBOUNDED)
        rows = min(len(self.flights), _FEW_ROWS)
        self.list.setMinimumHeight(rows * (SIZES["size.row"] + SIZES["space.2"]) + 2 * SIZES["border.focus"])


def _front_text(front: FrontLine) -> str:
    return f"Front line, from {_MONTHS[front.since.month - 1]} {front.since.year}"


_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
           "October", "November", "December")
_UNBOUNDED = 16777215  # QWIDGETSIZE_MAX, which PySide does not export.


class FlightMap(MapCanvas):
    """One flight, to look at: the page of the map is the place to move it."""

    _WAY_POINT = 5

    def __init__(self) -> None:
        super().__init__([], None, None, lambda index: None)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setMinimumSize(SIZES["space.12"] * 5, SIZES["space.12"] * 5)

    def show_flight(self, flight: MapFlight | None, picture: MapPicture | None) -> None:
        self._flights = [flight] if flight is not None else []
        self._marks = [position(one.place) for one in self._flights]
        self._picture, self._view = picture, None
        self.setAccessibleName(f"Map of the flight, with its target at {field_text(flight.target)}"
                               if flight is not None else "")
        self.setVisible(flight is not None)
        self.update()

    @property
    def asks_picture(self) -> bool:
        return self._picture is None

    def show_picture(self, picture: MapPicture | None) -> None:
        self._picture = picture
        self.update()

    def resizeEvent(self, event: QResizeEvent) -> None:
        self._view = None
        super().resizeEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        if self._flights:
            super().paintEvent(event)

    def _mark(self, painter: QPainter, index: int, radius: int, fill: str, ring: str) -> None:
        """The points of the route, then the target; there is no other flight to tell apart by a number."""
        painter.setPen(QPen(QColor(COLORS["color.text.ink"]), SIZES["border.emphasis"]))
        painter.setBrush(QColor(COLORS["color.surface.paper"]))
        for place in self._flights[index].route[1:-1]:
            painter.drawEllipse(self.on_screen(position(place)), self._WAY_POINT, self._WAY_POINT)
        at = self.on_screen(self._marks[index])
        painter.setBrush(QColor(COLORS[fill]))
        painter.drawEllipse(at, SIZES["space.2"], SIZES["space.2"])
