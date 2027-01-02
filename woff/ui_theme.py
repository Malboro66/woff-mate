"""Visual tokens and shared stylesheet of the read-only desktop windows.

The values belong to ``docs/ui/ui-v2-visual-system.md``; the additions belong to
``docs/ui/operations-room-screens.md``. This module is plain text and numbers: it
loads no toolkit, so every desktop window can share one source of truth.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

COLORS: Mapping[str, str] = MappingProxyType({
    "color.shell.graphite": "#111614",
    "color.shell.aviation": "#18231F",
    "color.surface.felt": "#26332D",
    "color.surface.paper": "#E7D8B8",
    "color.surface.paper-raised": "#F0E4CA",
    "color.surface.paper-dim": "#DCCBA6",
    "color.border.dark": "#46534C",
    "color.border.paper": "#A99A7C",
    "color.border.control": "#7E8C84",
    "color.accent.brass": "#C2A86B",
    "color.text.on-dark": "#F4EFE2",
    "color.text.muted-dark": "#C2BCAF",
    "color.text.ink": "#201D18",
    "color.text.muted-ink": "#5B5345",
    "color.state.info": "#77AFC2",
    "color.state.success": "#82B58A",
    "color.state.warning": "#E0B65C",
    "color.state.error": "#D97872",
    "color.focus.outer": "#F7F2E6",
    "color.focus.inner": "#7D5A18",
    "color.selection.paper": "#7D5A18",
    "color.decor.line": "#5E6E65",
    "color.paper.confirmed": "#24502F",
    "color.paper.rejected": "#8A2B1D",
    "color.decor.rule": "#DED3BA",
    "color.map.airfield": "#2F5B7C",
    "color.wood.dark": "#271911",
    "color.wood.mid": "#2A1B13",
    "color.wood.light": "#301F16",
    "color.wood.text": "#D8CBB4",
    "color.brass.rim": "#8B7341",
    "color.brass.shadow": "#6B5733",
})

# Logical pixels.
SIZES: Mapping[str, int] = MappingProxyType({
    "space.1": 4, "space.2": 8, "space.3": 12, "space.4": 16,
    "space.6": 24, "space.8": 32, "space.12": 48,
    "radius.control": 4, "radius.card": 6, "radius.dialog": 8,
    "border.hairline": 1, "border.emphasis": 2, "border.focus": 2, "border.marker": 3,
    "elevation.base": 0, "elevation.card": 1, "elevation.overlay": 3,
    "size.control": 40, "size.nav": 44, "size.row": 48, "size.rule": 28,
})


@dataclass(frozen=True)
class TypeStyle:
    size: int
    line_height: int
    weight: int


TYPE: Mapping[str, TypeStyle] = MappingProxyType({
    "type.display": TypeStyle(32, 40, 600),
    "type.heading-1": TypeStyle(24, 32, 600),
    "type.heading-2": TypeStyle(18, 26, 600),
    "type.body": TypeStyle(16, 24, 400),
    "type.body-strong": TypeStyle(16, 24, 600),
    "type.small": TypeStyle(14, 20, 400),
    "type.caption": TypeStyle(12, 18, 500),
    "type.stat": TypeStyle(28, 34, 600),
    "type.day": TypeStyle(44, 48, 600),
    "type.entry": TypeStyle(22, 30, 600),
    "type.plate": TypeStyle(15, 20, 700),
    "type.stamp": TypeStyle(13, 20, 700),
})

HEADING_FAMILY = "Source Serif 4"
HEADING_FALLBACKS = ("Georgia", "serif")
STAMP_FAMILIES = ("Roboto Slab", "Rockwell", "Georgia", "serif")  # Stamps and the brass plate.
TEXT_FAMILIES = ("Segoe UI", "Inter", "sans-serif")

# Largest relative-luminance change of the paper texture (UI V2 material limit).
PAPER_VARIATION = 0.04


def _families(names: Sequence[str]) -> str:
    generic = {"serif", "sans-serif"}
    return ", ".join(name if name in generic else f"'{name}'" for name in names)


def _type(token: str) -> str:
    style = TYPE[token]
    return f"font-size: {style.size}px; font-weight: {style.weight};"


def stylesheet(heading_families: Sequence[str],
               text_families: Sequence[str] = TEXT_FAMILIES) -> str:
    """Return the shared stylesheet for font families that the host resolved."""
    serif = f"font-family: {_families(heading_families)};"
    sans = f"font-family: {_families(text_families)};"
    slab = f"font-family: {_families(STAMP_FAMILIES)};"
    c, s = COLORS, SIZES
    hairline, focus, marker = s["border.hairline"], s["border.focus"], s["border.marker"]
    ring = f"border: {focus}px solid {c['color.focus.outer']};"
    paper_ring = f"border: {focus}px solid {c['color.focus.inner']};"
    unused_ring = f"border: {focus}px solid transparent;"
    on_dark, muted = c["color.text.on-dark"], c["color.text.muted-dark"]
    ink, muted_ink = c["color.text.ink"], c["color.text.muted-ink"]
    # Borders replace padding one for one, so focus never moves the text.
    pad_x, pad_nav = s["space.3"], s["space.4"]
    return f"""
QWidget {{ {sans} {_type("type.body")} }}
QMainWindow, QWidget#shell {{ background: {c["color.shell.aviation"]}; color: {on_dark}; }}
QLabel#waiting {{ background: {c["color.shell.aviation"]}; color: {on_dark}; padding: {s["space.6"]}px; }}
QLabel {{ background: transparent; color: {on_dark}; }}
QToolTip {{ background: {c["color.surface.felt"]}; color: {on_dark};
  border: {hairline}px solid {c["color.border.control"]}; padding: {s["space.1"]}px; }}

QWidget#rail {{ background: qlineargradient(x1: 0, y1: 0, x2: 1, y2: 0, stop: 0 {c["color.wood.mid"]},
  stop: 0.45 {c["color.wood.light"]}, stop: 0.75 {c["color.wood.dark"]}, stop: 1 {c["color.wood.light"]});
  border-right: {s["border.emphasis"]}px solid {c["color.brass.shadow"]}; }}
QLabel#plate {{ {slab} {_type("type.plate")} color: {ink}; }}
QWidget#context {{ background: {c["color.surface.felt"]};
  border-bottom: {hairline}px solid {c["color.border.dark"]}; }}
QWidget#strip {{ background: {c["color.shell.graphite"]};
  border-top: {hairline}px solid {c["color.border.dark"]}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: {c["color.shell.aviation"]}; border: 0; }}
QScrollArea {{ border: {focus}px solid {c["color.shell.aviation"]}; }}
QScrollArea:focus {{ border-color: {c["color.focus.outer"]}; }}

QLabel#brand {{ {serif} {_type("type.heading-2")} }}
QLabel#brand[compact="true"] {{ font-size: {TYPE["type.body"].size}px; }}
QLabel#heading {{ {serif} {_type("type.display")} {unused_ring} qproperty-indent: 0; }}
QLabel#heading:focus {{ border-color: {c["color.focus.outer"]}; }}
QLabel#strong {{ font-weight: {TYPE["type.body-strong"].weight}; }}
QLabel#muted {{ color: {muted}; {_type("type.small")} }}
QLabel#feltTitle, QLabel#noticeState {{ {serif} {_type("type.heading-2")} }}
QLabel#noticeText {{ {_type("type.small")} }}
QLabel#stat {{ {serif} {_type("type.stat")} }}

QLabel#paper {{ color: {ink}; }}
QLabel#paperStrong {{ color: {ink}; font-weight: {TYPE["type.body-strong"].weight}; }}
QLabel#paperMuted {{ color: {muted_ink}; {_type("type.small")} }}
QLabel#paperTitle {{ color: {ink}; {serif} {_type("type.heading-2")} }}
QLabel#paperHeading {{ color: {ink}; {serif} {_type("type.heading-1")} }}
QLabel#paperDisplay {{ color: {ink}; {serif} {_type("type.display")} }}
QLabel[answer="confirmed"] {{ color: {c["color.paper.confirmed"]}; }}
QLabel[answer="rejected"] {{ color: {c["color.paper.rejected"]}; }}
QLabel[answer="waiting"] {{ color: {muted_ink}; }}
QFrame#verdict {{ border: {s["border.emphasis"]}px solid {muted_ink}; border-radius: {s["radius.control"]}px; }}
QFrame#verdict[answer="confirmed"] {{ border-color: {c["color.paper.confirmed"]}; }}
QFrame#verdict[answer="rejected"] {{ border-color: {c["color.paper.rejected"]}; }}
QLabel#paperDay {{ color: {ink}; {serif} {_type("type.day")} }}
QLabel#paperEntry {{ color: {ink}; {serif} {_type("type.entry")} }}
QLabel#flight {{ color: {on_dark}; }}
QLabel#flight[bad="true"] {{ color: {c["color.state.error"]}; }}
QLabel#stamp {{ {slab} {_type("type.stamp")} background: {c["color.surface.paper"]};
  padding: 0 {s["space.2"]}px; border: {s["border.emphasis"]}px solid {muted_ink};
  border-radius: {s["radius.control"]}px; }}
QLabel#stamp[answer="confirmed"] {{ border-color: {c["color.paper.confirmed"]}; }}
QLabel#stamp[answer="rejected"] {{ border-color: {c["color.paper.rejected"]}; }}
QFrame#entry {{ {unused_ring} }}
QFrame#entry:focus {{ {paper_ring} }}
QFrame#field {{ border: 0; border-bottom: {hairline}px solid {c["color.border.paper"]}; }}

QFrame#panel {{ background: {c["color.surface.felt"]};
  border: {hairline}px solid {c["color.border.dark"]}; border-radius: {s["radius.card"]}px; }}
QFrame#notice {{ background: {c["color.surface.felt"]};
  border-left: {marker}px solid {c["color.state.info"]}; }}
QFrame#notice[tone="warning"] {{ border-left-color: {c["color.state.warning"]}; }}
QFrame#notice[tone="error"] {{ border-left-color: {c["color.state.error"]}; }}

QPushButton, QComboBox {{ min-height: {s["size.control"] - 2 * hairline}px; padding: 0 {pad_x}px;
  border: {hairline}px solid {c["color.border.control"]}; border-radius: {s["radius.control"]}px;
  background: {c["color.surface.felt"]}; color: {on_dark}; }}
QPushButton:hover, QComboBox:hover {{ border-color: {c["color.accent.brass"]}; }}
QPushButton:focus, QComboBox:focus {{ {ring}
  min-height: {s["size.control"] - 2 * focus}px; padding: 0 {pad_x - focus + hairline}px; }}
QPushButton#scope:checked {{ border: {focus}px solid {c["color.accent.brass"]};
  min-height: {s["size.control"] - 2 * focus}px; padding: 0 {pad_x - focus + hairline}px;
  font-weight: {TYPE["type.body-strong"].weight}; }}
QPushButton#scope:checked:focus {{ border-color: {c["color.focus.outer"]}; }}
QPushButton#primary:enabled {{ background: {c["color.accent.brass"]}; color: {ink};
  font-weight: {TYPE["type.body-strong"].weight}; }}
QComboBox {{ background: {c["color.shell.aviation"]}; }}
QComboBox::drop-down {{ border: 0; width: {s["space.8"]}px; }}
QComboBox QAbstractItemView {{ background: {c["color.surface.felt"]}; color: {on_dark}; }}
QComboBox, QComboBox QAbstractItemView {{ selection-background-color: {c["color.accent.brass"]};
  selection-color: {c["color.shell.aviation"]}; }}
QWidget#strip QComboBox {{ min-height: {s["space.8"] - 2 * hairline}px; }}
QWidget#strip QComboBox:focus {{ min-height: {s["space.8"] - 2 * focus}px; }}

QWidget#rail QPushButton {{ min-height: {s["size.nav"]}px; padding: 0 {pad_nav}px; text-align: left;
  border: 0; border-left: {marker}px solid transparent; border-radius: 0;
  background: transparent; color: {c["color.wood.text"]}; }}
QWidget#rail QPushButton:hover {{ background: {c["color.shell.aviation"]}; color: {on_dark}; }}
QWidget#rail QPushButton:checked {{ background: {c["color.shell.aviation"]}; color: {on_dark};
  border-left-color: {c["color.accent.brass"]}; font-weight: {TYPE["type.body-strong"].weight}; }}
QWidget#rail QPushButton:focus {{ min-height: {s["size.nav"] - 2 * focus}px; {ring}
  padding: 0 {pad_nav - focus}px 0 {pad_nav + marker - focus}px; color: {on_dark}; }}
QWidget#rail QPushButton:checked:focus {{ padding-left: {pad_nav}px;
  border-left: {marker}px solid {c["color.accent.brass"]}; }}
QWidget#rail QPushButton#skip {{ min-height: 0; padding: 0 {pad_x}px; border: 0;
  background: transparent; color: transparent; }}
QWidget#rail QPushButton#skip:focus {{ {ring} padding: 0 {pad_x - focus}px;
  border-radius: {s["radius.control"]}px; background: {c["color.surface.felt"]}; color: {on_dark}; }}

QPushButton#month {{ min-height: {s["space.8"]}px; padding: 0 {pad_x}px; text-align: left;
  border: 0; border-left: {marker}px solid transparent; border-radius: 0;
  background: transparent; color: {muted}; {serif} {_type("type.heading-2")} }}
QPushButton#month:hover {{ color: {on_dark}; }}
QPushButton#month[here="true"] {{ color: {on_dark}; border-left-color: {c["color.accent.brass"]}; }}
QPushButton#month:focus {{ min-height: {s["space.8"] - 2 * focus}px; {ring}
  padding: 0 {pad_x - focus}px 0 {pad_x + marker - focus}px; color: {on_dark}; }}
QLabel#monthCount {{ color: {muted}; {_type("type.small")} padding-left: {pad_x}px; }}
QLabel#monthCount[here="true"] {{ color: {on_dark}; }}
QFrame#rule {{ background: {c["color.border.dark"]}; }}
QFrame#man {{ background: {c["color.surface.paper"]}; border: {focus}px solid {c["color.surface.paper"]};
  border-radius: {s["radius.control"]}px; }}
QFrame#man[own="true"] {{ background: {c["color.surface.paper-raised"]};
  border: {marker}px solid {c["color.accent.brass"]}; }}
QFrame#chapter {{ background: {c["color.surface.paper-raised"]}; border: {hairline}px solid {c["color.border.paper"]};
  border-radius: {s["radius.control"]}px; }}
QFrame#chapter[now="true"] {{ border: {focus}px solid {c["color.accent.brass"]}; }}
QLabel#photo {{ background: {c["color.surface.felt"]}; }}

QPushButton#link {{ min-height: {s["space.8"] - 2 * focus}px; padding: 0 {focus}px {hairline}px 0;
  border: {focus}px solid transparent; border-bottom: {hairline}px solid {muted_ink}; border-radius: 0;
  background: transparent; color: {ink}; text-align: left; }}
QPushButton#link:hover {{ border-bottom-color: {c["color.focus.inner"]}; color: {c["color.focus.inner"]}; }}
QPushButton#link:focus {{ {paper_ring} padding: 0 {focus}px 0 0; }}
QPushButton#name {{ min-height: {s["space.8"] - 2 * focus}px; padding: 0 {focus}px 0 0;
  {unused_ring} border-radius: 0; background: transparent; color: {ink}; text-align: left; }}
QPushButton#name:hover {{ font-weight: bold; }}
QPushButton#name:focus {{ {paper_ring} }}
QFrame#panel QPushButton#name {{ color: {muted}; {_type("type.small")} }}
QFrame#panel QPushButton#name:hover {{ color: {on_dark}; font-weight: bold; }}
QFrame#panel QPushButton#name:focus {{ {ring} }}

QFrame#man QPushButton#name, QFrame#man QLabel#manName {{ {serif} {_type("type.heading-2")} color: {ink}; }}
QFrame#man QPushButton#name {{ min-height: {TYPE["type.heading-2"].line_height - 2 * focus}px; padding: 0; }}
QFrame#man QPushButton#name:hover {{ color: {ink}; font-weight: bold; }}
QFrame#man QPushButton#name:focus {{ {paper_ring} }}
QFrame#panel QPushButton#name[title="true"] {{ {serif} {_type("type.heading-2")} color: {on_dark}; }}
QFrame#panel QPushButton#name[title="true"]:hover {{ font-weight: bold; }}
QFrame#panel QPushButton#link {{ color: {on_dark}; border-bottom-color: {muted}; }}
QFrame#panel QPushButton#link:hover {{ color: {c["color.accent.brass"]}; border-bottom-color: {c["color.accent.brass"]}; }}
QFrame#panel QPushButton#link:focus {{ {ring} }}
QPushButton#name[strong="true"] {{ font-weight: {TYPE["type.body-strong"].weight}; }}
QFrame#ruled QPushButton#link, QFrame#ruled QPushButton#name {{
  min-height: {s["size.rule"] - s["space.1"] - 2 * focus}px; padding-top: {s["space.1"]}px;
  padding-bottom: 0; }}
QFrame#ruled QPushButton:focus {{ {paper_ring} }}
QFrame#ruled QPushButton:disabled {{ color: {muted}; border-color: {c["color.border.dark"]}; }}

QLineEdit, QPlainTextEdit {{ background: {c["color.surface.paper-raised"]}; color: {ink};
  border: {hairline}px solid {c["color.border.paper"]}; border-radius: {s["radius.control"]}px;
  padding: {s["space.2"]}px; selection-background-color: {c["color.focus.inner"]}; selection-color: {on_dark}; }}
QLineEdit:focus, QPlainTextEdit:focus {{ {paper_ring} padding: {s["space.2"] - focus + hairline}px; }}
QLineEdit:read-only, QPlainTextEdit:read-only {{ color: {muted_ink}; }}

QTableView, QListWidget {{ background: transparent; color: {ink}; {unused_ring}
  selection-background-color: {c["color.surface.paper-raised"]}; selection-color: {ink}; }}
QTableView:focus, QListWidget:focus {{ border-color: {c["color.focus.inner"]}; }}
QHeaderView {{ background: transparent; border: 0; }}
QHeaderView::section {{ background: transparent; color: {muted_ink}; {_type("type.small")}
  border: 0; border-bottom: {s["border.emphasis"]}px solid {muted_ink}; padding: 0 {s["space.2"]}px; }}
QHeaderView::section:first {{ padding-left: {s["space.4"]}px; }}

QScrollBar:vertical {{ background: {c["color.shell.aviation"]}; width: {s["space.3"]}px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {c["color.border.control"]}; min-height: {s["space.8"]}px;
  border: {marker}px solid {c["color.shell.aviation"]}; border-radius: {s["radius.card"]}px; }}
QTableView QScrollBar:vertical, QListWidget QScrollBar:vertical, QPlainTextEdit QScrollBar:vertical {{ background: {c["color.surface.paper"]}; }}
QTableView QScrollBar::handle:vertical, QListWidget QScrollBar::handle:vertical, QPlainTextEdit QScrollBar::handle:vertical {{ background: {muted_ink}; border-color: {c["color.surface.paper"]}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
"""


# The career book, on white paper: units of 1/96 inch.
PRINT_SIZES = {"name": 46, "lost": 32, "chapter": 30, "service": 20, "line": 18, "section": 18, "body": 16,
               "label": 14, "foot": 13}


def print_stylesheet() -> str:
    """Return the rich-text style of the printed pages."""
    ink, muted, rule = (COLORS[name] for name in ("color.text.ink", "color.text.muted-ink", "color.border.paper"))
    size = PRINT_SIZES
    return f"""
body {{ color: {ink}; font-size: {size["body"]}px; }}
h1 {{ font-size: {size["chapter"]}px; font-weight: 600; margin: 24px 0 18px 0; }}
h2 {{ font-size: {size["section"]}px; font-weight: 600; margin: 22px 0 4px 0; }}
h6 {{ font-size: {size["label"]}px; font-weight: 400; color: {muted}; margin: 0 0 8px 0; }}
p {{ margin: 0 0 8px 0; line-height: 140%; }}
p.label {{ font-size: {size["label"]}px; color: {muted}; margin: 8px 0 2px 0; }}
p.name {{ font-size: {size["name"]}px; font-weight: 600; }}
p.lost {{ font-size: {size["lost"]}px; font-weight: 600; }}
p.service {{ font-size: {size["service"]}px; }}
p.line {{ font-size: {size["line"]}px; }}
p.farewell {{ color: {muted}; }}
table {{ margin: 10px 0 14px 0; }}
th {{ font-size: {size["label"]}px; font-weight: 400; color: {muted}; text-align: left;
  border-bottom: 2px solid {muted}; }}
td {{ border-bottom: 1px solid {rule}; }}
"""
