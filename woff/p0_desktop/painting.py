"""Fonts, icons, paper and the generic biplane drawing. No career data arrives here."""
from __future__ import annotations

import math
import random
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontDatabase,
    QImage,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPixmap,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QFrame, QWidget

from ..ui_theme import (
    COLORS,
    HEADING_FALLBACKS,
    HEADING_FAMILY,
    PAPER_VARIATION,
    SIZES,
    STAMP_FAMILIES,
    TEXT_FAMILIES,
    TYPE,
)

ASSETS = Path(__file__).resolve().parents[1] / "assets/ui"
FONTS = ASSETS.parent / "fonts"  # Apart from the assets with a manifest, which stay as approved.
TILE = 256
DRAWING_MINIMUM = QSize(360, 220)
_loaded: dict[Path, tuple[str, ...]] = {}


def _load_fonts(folder: Path) -> tuple[str, ...]:
    """Register the bundled fonts once; an absent or damaged file never stops startup."""
    if folder not in _loaded:
        families: list[str] = []
        for path in sorted((*folder.glob("*.ttf"), *folder.glob("*.otf"))):
            families += QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(str(path)))
        _loaded[folder] = tuple(families)
    return _loaded[folder]


def heading_families(folder: Path | None = None) -> list[str]:
    """Headings in Source Serif 4 when bundled or installed, otherwise Georgia."""
    bundled = [name for name in _load_fonts(folder or FONTS) if name.startswith(HEADING_FAMILY)]
    # Fontconfig replaces an absent first family with a sans-serif face, so
    # headings would lose their serif before Georgia or serif is considered.
    if QFontDatabase.hasFamily(HEADING_FAMILY):
        bundled.insert(0, HEADING_FAMILY)
    return [*dict.fromkeys(bundled), *HEADING_FALLBACKS]


def theme_font(token: str, *, heading: bool = False, strong: bool = False, stamp: bool = False) -> QFont:
    style = TYPE[token]
    font = QFont(heading_families() if heading else list(STAMP_FAMILIES if stamp else TEXT_FAMILIES))
    font.setPixelSize(style.size)
    font.setWeight(QFont.Weight(TYPE["type.body-strong"].weight if strong else style.weight))
    return font


def svg_pixmap(path: Path, color: str, size: int, ratio: float) -> QPixmap:
    # #129 masters are immutable currentColor SVG. Resolve color in memory only.
    data = path.read_text(encoding="utf-8").replace("currentColor", color).encode()
    renderer = QSvgRenderer(QByteArray(data))
    if not renderer.isValid():
        raise ValueError("Invalid committed icon")
    pixmap = QPixmap(QSize(size, size) * ratio)
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pixmap


def portrait_pixmap(path: Path, box: QSize, ratio: float) -> QPixmap:
    pixmap = QPixmap(str(path)).scaled(
        box * ratio, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def relative_luminance(color: QColor) -> float:
    linear = [part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4
              for part in (color.redF(), color.greenF(), color.blueF())]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _paper_shades() -> list[QColor]:
    """Neighbours of the paper color that stay inside the material limit, darkest first."""
    base = QColor(COLORS["color.surface.paper"])
    reference = relative_luminance(base)
    shades = [QColor(base.red() + step, base.green() + step, base.blue() + step)
              for step in range(-8, 3)]
    return [shade for shade in shades
            if abs(relative_luminance(shade) - reference) <= PAPER_VARIATION * reference]


def paper_image() -> QImage:
    """Draw the seamless paper tile; the fixed seed makes every run identical."""
    generator = random.Random(1917)
    shades = _paper_shades()
    plain = shades.index(QColor(COLORS["color.surface.paper"]))
    # Fine grain: one step around the base color.
    grain = bytes(plain + (byte % 3) - 1 for byte in range(256))
    cells = bytearray(generator.randbytes(TILE * TILE).translate(grain))
    for _ in range(140):  # Short fibers; they wrap, so the edges join.
        x, y = generator.random() * TILE, generator.random() * TILE
        angle, bend = generator.random() * math.tau, generator.uniform(-0.05, 0.05)
        shade = generator.choice((0, 0, 1))
        for _ in range(generator.randint(8, 20)):
            cells[int(y) % TILE * TILE + int(x) % TILE] = shade
            x, y, angle = x + math.cos(angle), y + math.sin(angle), angle + bend
    image = QImage(bytes(cells), TILE, TILE, TILE, QImage.Format.Format_Indexed8)
    image.setColorTable([shade.rgb() for shade in shades])
    return image.convertToFormat(QImage.Format.Format_RGB32)


@lru_cache(maxsize=1)
def _paper_tile() -> QPixmap:
    return QPixmap.fromImage(paper_image())


def draw_pins(painter: QPainter, area: QRectF, inset: float, color: str = "color.accent.brass") -> None:
    """Two round brass heads, level with each other."""
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    radius = SIZES["space.1"]
    painter.setPen(QPen(QColor(COLORS["color.brass.shadow"]), SIZES["border.hairline"]))
    painter.setBrush(QColor(COLORS[color]))
    for x in (area.left() + inset, area.right() - inset):
        painter.drawEllipse(QPointF(x, area.top() + inset), radius, radius)


class PinnedBoard(QFrame):
    """The dark board of the squadron office; the pins carry no meaning."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("panel")

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        draw_pins(painter, QRectF(self.rect()), SIZES["space.4"])
        painter.end()


class BiplanePanel(QWidget):
    """The generic drawing on paper, where there is no map to show."""

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        draw_biplane(painter, QRectF(self.rect()), COLORS["color.border.paper"], COLORS["color.surface.paper"])
        painter.end()


class PaperCard(QFrame):
    """A single reading surface; the texture carries no meaning."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("card")

    def paintEvent(self, event: QPaintEvent) -> None:
        focused = self.hasFocus()
        width = SIZES["border.focus" if focused else "border.hairline"]
        inset = width / 2
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QBrush(_paper_tile()))
        painter.setPen(QPen(QColor(COLORS["color.focus.inner" if focused else "color.border.paper"]), width))
        radius = SIZES["radius.card"]
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(inset, inset, -inset, -inset), radius, radius)
        painter.end()


# The drawing is authored in its own units: 760 by 290 around the propeller hub.
_SHEET = (760.0, 290.0)
_STRUTS = (92, 205, 318)


def _wing(y: float, half: float, dihedral: float, chord: float) -> QPainterPath:
    path = QPainterPath(QPointF(0, y))
    for side in (1, -1):
        tip = side * (half - 6)
        near, far = (y - dihedral, y - dihedral + chord)
        if side < 0:
            near, far = far, near
        path.lineTo(tip, near)
        path.quadTo(side * (half + 3), y - dihedral + chord / 2, tip, far)
        path.lineTo(0, y + chord if side > 0 else y)
    path.closeSubpath()
    return path


def _upper(x: float) -> float:
    return -76 - 10 * x / 350


def _lower(x: float) -> float:
    return 40 - 12 * x / 330


def draw_biplane(painter: QPainter, area: QRectF, color: str, fill: str) -> None:
    """Generic front elevation, line only: no marking, nationality or type."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    scale = min(area.width() / _SHEET[0], area.height() / _SHEET[1], 1.1)
    painter.translate(area.center())
    painter.scale(scale, scale)
    line = QColor(color)
    faint = QColor(line)
    faint.setAlpha(150)
    main_pen, thin_pen = QPen(line, 1.8), QPen(faint, 0.8)
    painter.setBrush(QColor(fill))
    hub = QPointF(0, 2)

    painter.setPen(thin_pen)
    painter.drawLine(QPointF(-95, -4), QPointF(95, -4))
    for side in (-1, 1):  # Bracing wires behind the struts.
        for inner, outer in zip(_STRUTS, _STRUTS[1:]):
            painter.drawLine(QPointF(side * inner, _upper(inner)), QPointF(side * outer, _lower(outer)))
            painter.drawLine(QPointF(side * outer, _upper(outer)), QPointF(side * inner, _lower(inner)))

    painter.setPen(main_pen)
    painter.drawPath(_wing(-84, 350, 10, 8))
    painter.drawPath(_wing(38, 330, 12, 8))
    for side in (-1, 1):
        for x in _STRUTS:
            painter.drawLine(QPointF(side * x, _upper(x)), QPointF(side * x * 0.99, _lower(x) - 2))
        painter.drawLine(QPointF(side * 34, -76), QPointF(side * 22, -32))
        painter.drawLine(QPointF(side * 26, 44), QPointF(side * 58, 96))
        painter.drawLine(QPointF(side * 70, 44), QPointF(side * 58, 96))
        painter.drawRoundedRect(QRectF(side * 66 - 6, 72, 12, 50), 6, 6)
    painter.drawLine(QPointF(-60, 97), QPointF(60, 97))

    painter.drawEllipse(hub, 42, 42)
    painter.save()
    painter.translate(hub)
    for _ in range(9):  # Rotary cylinders.
        painter.drawRoundedRect(QRectF(-5, -36, 10, 21), 2, 2)
        painter.rotate(40)
    painter.drawEllipse(QPointF(0, 0), 13, 13)
    painter.rotate(28)
    for _ in range(2):
        blade = QPainterPath(QPointF(-3, -8))
        blade.cubicTo(-13, -45, -9, -88, 0, -98)
        blade.cubicTo(8, -88, 6, -45, 3, -8)
        blade.closeSubpath()
        painter.drawPath(blade)
        painter.rotate(180)
    painter.drawEllipse(QPointF(0, 0), 5, 5)
    painter.restore()

    painter.setPen(thin_pen)  # Unlabelled dimension and center lines.
    painter.drawLine(QPointF(-350, -118), QPointF(350, -118))
    for x in (-350, 350):
        painter.drawLine(QPointF(x, -126), QPointF(x, -98))
    painter.setPen(QPen(faint, 0.8, Qt.PenStyle.DashDotLine))
    painter.drawLine(QPointF(0, -130), QPointF(0, 132))
    painter.restore()


class MedalOutline(QWidget):
    """A generic medal, line only, where the game has no picture for the one received."""

    def __init__(self, size: QSize) -> None:
        super().__init__()
        self.setFixedSize(size)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(COLORS["color.text.muted-dark"]), 1.5))
        middle, radius = self.width() / 2, self.width() / 4
        painter.drawPolygon([QPointF(middle - radius, 10), QPointF(middle + radius, 10),
                             QPointF(middle + radius, 40), QPointF(middle, 52), QPointF(middle - radius, 40)])
        center = QPointF(middle, 54 + radius)
        painter.drawEllipse(center, radius, radius)
        painter.drawEllipse(center, radius / 2, radius / 2)
