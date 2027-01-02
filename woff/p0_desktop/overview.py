"""Operations and Pilot Dossier blocks, built only from the supplied contracts."""
from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from ..ui_contracts import (
    MissionId,
    MissionSummary,
    OperationsSnapshot,
    PilotDossierSnapshot,
    PilotIdentityView,
    PilotStatistics,
    ScreenState,
)
from ..ui_theme import SIZES
from .formatting import (
    coverage_text,
    duration_text,
    field_text,
    mission_text,
    service_field,
)
from .items import RankCard
from .painting import ASSETS, MedalOutline, PaperCard, portrait_pixmap
from .widgets import (
    NARROW,
    Columns,
    Field,
    ImageHook,
    NameButton,
    StatPanel,
    game_picture,
    link,
    pad,
    text,
)

OpenMission = Callable[[MissionId], None]
MEDAL_SIZE = QSize(60, 100)
_ROOM_FOR_INSIGNIA = 900
_CARD_SIZE = QSize(922, 768)  # The game's own size.


def _column(*parts: QWidget) -> QWidget:
    """Blocks from the top down, at their own height."""
    column = QWidget()
    layout = QVBoxLayout(column)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(SIZES["space.3"])
    for part in parts:
        layout.addWidget(part)
    layout.addStretch(1)
    return column


class OperationsCard(PaperCard):
    """The latest mission beside the career it belongs to."""

    def __init__(self, snapshot: OperationsSnapshot, open_mission: OpenMission,
                 open_log: Callable[[], None]) -> None:
        super().__init__()
        parts: list[tuple[QWidget, int]] = []
        if snapshot.recent_missions:
            latest = snapshot.recent_missions[0]  # The contract orders newest first.
            parts.append((_column(
                text("Latest mission", "paperMuted"),
                text(field_text(latest.title), "paperDisplay"),
                text(mission_text(latest), "paper"),
                link("Open mission", lambda: open_mission(latest.mission_id)),
            ), 3))
        elif snapshot.envelope.state is ScreenState.READY:
            parts.append((_column(
                text("Latest mission", "paperMuted"),
                text("No recent mission in this overview", "paperTitle"),
                text("The mission log may still list earlier flights.", "paper"),
                link("Open mission log", open_log),
            ), 3))
        pilot = snapshot.pilot
        if pilot is not None:
            parts.append((_column(
                text("Career identity", "paperMuted"),
                Field("Pilot", field_text(pilot.display_name)),
                Field("Squadron", field_text(pilot.squadron_label)),
                Field("Status", field_text(pilot.status)),
            ), 2))
        layout = QVBoxLayout(self)
        pad(layout)
        self._columns = Columns(parts, gap="space.8")
        layout.addWidget(self._columns)

    def adapt(self, width: int) -> None:
        self._columns.adapt(width)


def operations_statistics(statistics: PilotStatistics) -> StatPanel:
    return StatPanel(_statistics(statistics)[:4])


def dossier_statistics(statistics: PilotStatistics) -> StatPanel:
    return StatPanel(_statistics(statistics))


def _statistics(statistics: PilotStatistics) -> list:
    return [
        ("Missions", statistics.missions, field_text(statistics.missions)),
        ("Flight time", statistics.flight_minutes, duration_text(statistics.flight_minutes)),
        ("Claims", statistics.claims, field_text(statistics.claims)),
        ("Confirmed victories", statistics.confirmed_victories, field_text(statistics.confirmed_victories)),
        ("Skill", statistics.skill, field_text(statistics.skill)),
        ("Reputation", statistics.reputation, field_text(statistics.reputation)),
    ]


class Portrait(QLabel):
    """The approved exemplar or the neutral tile; an image never supplies identity."""

    WIDE, SMALL = QSize(200, 250), QSize(104, 130)

    def __init__(self, exemplar: bool, name: str) -> None:
        super().__init__()
        self._path = ASSETS / "portraits" / (
            "ui_portrait_synthetic_aster_master.png" if exemplar else "ui_portrait_unavailable.svg")
        self.setAccessibleName(f"Portrait of {name}" if exemplar else "Portrait unavailable")
        self._box, self._ratio = self.WIDE, 1.0

    def draw(self, ratio: float) -> None:
        self._ratio = ratio
        self.setPixmap(portrait_pixmap(self._path, self._box, ratio))
        self.setFixedSize(self._box)

    def fit(self, box: QSize) -> None:
        if box != self._box:
            self._box = box
            self.draw(self._ratio)


class IdentityCard(PaperCard):
    """Portrait, name and the identity fields of the dossier."""

    def __init__(self, snapshot: PilotDossierSnapshot, pilot: PilotIdentityView, exemplar: bool,
                 image: ImageHook, coverage: bool, photo: bytes | None = None,
                 papers: Sequence[Field] = (), change: QWidget | None = None,
                 insignia: RankCard | None = None) -> None:
        super().__init__()
        name = field_text(pilot.display_name)
        chosen = game_picture(photo, Portrait.WIDE, f"Portrait of {name}", image)
        self._portrait = chosen or Portrait(exemplar, name)
        if chosen is None:
            image(self._portrait.draw)
        frame = QVBoxLayout()
        frame.setSpacing(SIZES["space.2"])
        frame.addWidget(self._portrait)
        if chosen is None and not exemplar:
            frame.addWidget(text("Portrait unavailable", "paperMuted"))
        frame.addStretch(1)
        body = QVBoxLayout()
        body.setSpacing(SIZES["space.1"])
        body.addWidget(text("Career identity", "paperMuted"))
        body.addWidget(text(name, "paperDisplay"))
        body.addSpacing(SIZES["space.2"])
        self._fields = [
            Field(*service_field(pilot.affiliation)),
            Field("Squadron", field_text(pilot.squadron_label)),
            *papers,
            Field("Status", field_text(pilot.status)),
        ]
        self._grid = QGridLayout()
        self._grid.setHorizontalSpacing(SIZES["space.8"])
        self._grid.setVerticalSpacing(SIZES["space.3"])
        body.addLayout(self._grid)
        body.addSpacing(SIZES["space.4"])
        body.addStretch(1)
        if coverage:
            body.addWidget(text(coverage_text(snapshot.envelope), "paperMuted"))
        # A grid keeps the portrait column as wide as the portrait and its caption.
        layout = QGridLayout(self)
        pad(layout)
        layout.setHorizontalSpacing(SIZES["space.6"])
        layout.addLayout(frame, 0, 0)
        layout.addLayout(body, 0, 1)
        layout.setColumnStretch(1, 1)
        self._sheet, self._body, self._change = layout, body, change
        self._frame, self._insignia = frame, insignia
        self._columns, self._beside = 0, False
        self._arrange(2)
        self._place_insignia(True)

    def adapt(self, width: int) -> None:
        self._portrait.fit(Portrait.SMALL if width < NARROW else Portrait.WIDE)
        self._arrange(1 if width < NARROW else 2)
        self._place_insignia(width >= _ROOM_FOR_INSIGNIA)

    def _place_insignia(self, beside: bool) -> None:
        """On the right of the name, or below the portrait when there is no room for a third column."""
        if self._insignia is None or beside == self._beside:
            return
        self._beside = beside
        self._insignia.fit(RankCard.WIDE if beside else Portrait.SMALL.width())
        if beside:
            self._frame.removeWidget(self._insignia)
            self._sheet.addWidget(self._insignia, 0, 2, Qt.AlignmentFlag.AlignTop)
        else:
            self._sheet.removeWidget(self._insignia)
            self._frame.insertWidget(self._frame.count() - 1, self._insignia, 0, Qt.AlignmentFlag.AlignLeft)

    def _arrange(self, columns: int) -> None:
        if columns == self._columns:
            return
        self._columns = columns
        self._grid.setColumnStretch(0, 1)
        self._grid.setColumnStretch(1, columns - 1)
        for index, item in enumerate(self._fields):
            self._grid.removeWidget(item)
            self._grid.addWidget(item, index // columns, index % columns, Qt.AlignmentFlag.AlignTop)
        if self._change is not None:
            # Beside a small portrait, the link would be wider than its column.
            (self._body if columns == 1 else self._sheet).removeWidget(self._change)
            if columns == 1:
                self._sheet.addWidget(self._change, 1, 0, 1, 2)
            else:
                self._body.addWidget(self._change)


def dossier_footer(latest: MissionSummary | None, open_mission: OpenMission,
                   decorations: Sequence[QWidget] | None = None) -> Columns:
    """The latest mission, when one is known, and the awards; None is a source without them."""
    parts: list[tuple[QWidget, int]] = []
    if latest is not None:
        mission_id = latest.mission_id
        parts.append((_sheet(PaperCard(), (
            text("Latest mission", "paperTitle"),
            text(f"{field_text(latest.title)}, {mission_text(latest)}", "paper"),
            link("Open mission", lambda: open_mission(mission_id)),
        )), 2))
    panel = QFrame()
    panel.setObjectName("panel")
    if decorations is None:
        shown: Sequence[QWidget] = [text("Not available. The current source does not provide this record.")]
    else:
        shown = decorations or [text("No decorations.")]
    parts.append((_sheet(panel, (text("Decorations", "feltTitle"), *shown)), 1))
    return Columns(parts)


def decoration(name: str, caption: str, picture: bytes | None, image: ImageHook,
               open_card: Callable[[], None] | None = None) -> QWidget:
    """A received medal beside its game picture; its caption opens the information card, if it has one."""
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(SIZES["space.4"])
    medal: QWidget = game_picture(picture, MEDAL_SIZE, name, image) or MedalOutline(MEDAL_SIZE)
    layout.addWidget(medal)
    if open_card is None:
        layout.addWidget(text(caption), 1)
    else:
        layout.addWidget(NameButton(caption, card_name(caption), open_card))
        layout.addStretch(1)
    return row


def card_name(caption: str) -> str:
    return f"Information card of {caption}"


class MedalCard(PaperCard):
    """The card that the game itself shows about a medal, as wide as the page allows."""

    def __init__(self, name: str, awarded: str, card: bytes | None, image: ImageHook,
                 close: Callable[[], None]) -> None:
        super().__init__()
        self.setAccessibleName(name)
        # A one-time target when the card opens; Tab goes on to the link below.
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        layout = QVBoxLayout(self)
        pad(layout)
        layout.setSpacing(SIZES["space.3"])
        layout.addWidget(link("Back to the dossier", close))
        layout.addWidget(text(name, "paperDisplay"))
        if awarded:
            layout.addWidget(text(f"Awarded on {awarded}.", "paper"))
        self._card = game_picture(card, _CARD_SIZE, card_name(name), image)
        layout.addWidget(self._card or text("No information card available.", "paperMuted"))

    def adapt(self, width: int) -> None:
        if self._card is not None:
            # Two margins, and as much again as one for the vertical scroll bar, which the width includes.
            self._card.fit(QSize(min(_CARD_SIZE.width(), width - 3 * SIZES["space.6"]), _CARD_SIZE.height()))


def _sheet(frame: QFrame, parts: Sequence[QWidget]) -> QFrame:
    layout = QVBoxLayout(frame)
    pad(layout)
    layout.setSpacing(SIZES["space.2"])
    for part in parts:
        layout.addWidget(part)
    layout.addStretch(1)
    return frame
