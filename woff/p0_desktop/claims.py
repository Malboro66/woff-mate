"""The claims book: every victory that the pilot claimed and the answer of headquarters."""
from __future__ import annotations

from collections.abc import Callable, Mapping

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..career_views import ClaimRecord, ClaimsBook
from ..ui_contracts import FieldValue, MissionId, MissionSummary
from ..ui_theme import COLORS, SIZES
from .formatting import date_text, field_text, moment_text
from .painting import PaperCard
from .widgets import (
    NARROW,
    NARROW_NAME,
    Columns,
    Field,
    NameButton,
    StatPanel,
    pad,
    restyle,
    text,
)

_NOT_RECORDED = "Not recorded"
# What headquarters said, the tone of the stylesheet and the color of the mark.
_ANSWERS = {
    True: ("Confirmed", "confirmed", COLORS["color.paper.confirmed"]),
    False: ("Rejected", "rejected", COLORS["color.paper.rejected"]),
    None: ("No answer yet", "waiting", COLORS["color.text.muted-ink"]),
}


# The answers to the claims of each mission: the words of the stamp and its tone.
Stamps = Mapping[MissionId, tuple[tuple[str, str], ...]]


def stamps_of(book: ClaimsBook | None) -> Stamps:
    """What headquarters answered to the claims of each mission; a claim still waiting has no stamp."""
    counted: dict[MissionId, dict[str, int]] = {}
    for claim in book.claims if book is not None else ():
        if claim.mission_id is not None and claim.confirmed is not None:
            answers = counted.setdefault(claim.mission_id, {"confirmed": 0, "rejected": 0})
            answers["confirmed" if claim.confirmed else "rejected"] += 1
    return {mission: tuple((f"Claim {answer}" if count == 1 else f"{count} claims {answer}", answer)
                           for answer, count in answers.items() if count)
            for mission, answers in counted.items()}


def stamp(words: str, answer: str) -> QLabel:
    label = text(words, "stamp")
    label.setWordWrap(False)
    label.setProperty("answer", answer)
    return label


def claim_words(mission: MissionSummary, stamps: Stamps) -> str:
    """The claims of a flight in words: `None`, `1 confirmed`, `2 confirmed, 1 without an answer`."""
    claims, confirmed = mission.claims, mission.confirmed_victories
    if claims.value is None:
        return field_text(claims)
    if not claims.value and not confirmed.value:
        return "None"
    answers = {tone: count_of(words) for words, tone in stamps.get(mission.mission_id, ())}
    if confirmed.value and "confirmed" not in answers:
        answers = {"confirmed": confirmed.value, **answers}
    said = [f"{count} {tone}" for tone, count in answers.items()]
    left = claims.value - sum(answers.values())
    if left > 0:
        said.append(f"{left} without an answer" if stamps  # Otherwise the answers may be unread.
                    else f"{left} {'claim' if left == 1 else 'claims'}")
    return ", ".join(said) or field_text(claims)


def count_of(words: str) -> int:
    """How many claims a stamp stands for: `Claim confirmed` or `2 claims confirmed`."""
    return int(words.split()[0]) if words[:1].isdigit() else 1


def _recorded(value: FieldValue[str]) -> str:
    return value.value if value.value is not None else _NOT_RECORDED


def _enemy(claim: ClaimRecord) -> str:
    return claim.enemy.value or "Aircraft not recorded"


def _answered(claim: ClaimRecord) -> str:
    if claim.confirmed is None:
        return "Waiting"
    return date_text(claim.answered_on) if claim.answered_on.value is not None else _NOT_RECORDED


def answer_line(claim: ClaimRecord) -> str:
    """When the answer came, counted from the claim when both days are known."""
    if claim.confirmed is None:
        return "Headquarters has not answered."
    answered, claimed = claim.answered_on.value, claim.claimed_at.value
    if answered is None:
        return "The date was not recorded."
    if claimed is None:
        return f"On {date_text(claim.answered_on)}."
    days = (answered.date() - claimed.date()).days
    after = "the day of the claim" if not days else "the day after the claim" if days == 1 else (
        f"{days} days after the claim")
    return f"On {date_text(claim.answered_on)}, {after}."


class _Mark(QWidget):
    """A filled dot for an answer and an open one while there is none; the words beside it say the same."""

    def __init__(self, color: str, filled: bool) -> None:
        super().__init__()
        self._color, self._filled = QColor(color), filled
        self.setFixedSize(QSize(SIZES["space.3"], SIZES["space.3"]))

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = SIZES["border.emphasis"]
        painter.setPen(QPen(self._color, width))
        if self._filled:
            painter.setBrush(self._color)
        painter.drawEllipse(self.rect().adjusted(width, width, -width, -width))
        painter.end()


def _answer(claim: ClaimRecord) -> QWidget:
    said, tone, color = _ANSWERS[claim.confirmed]
    cell = QWidget()
    line = QHBoxLayout(cell)
    line.setContentsMargins(0, 0, 0, 0)
    line.setSpacing(SIZES["space.2"])
    line.addWidget(_Mark(color, claim.confirmed is not None))
    word = text(said, "paperStrong")
    word.setProperty("answer", tone)
    line.addWidget(word, 1)
    return cell


class _ClaimList(PaperCard):
    """One line for each claim; the name of the aircraft opens it."""

    def __init__(self, claims: tuple[ClaimRecord, ...], pick: Callable[[ClaimRecord], None]) -> None:
        super().__init__()
        self._chosen = 0
        self.names: dict[str, NameButton] = {}
        self._grid = QGridLayout(self)
        edge = SIZES["space.4"]
        self._grid.setContentsMargins(edge, SIZES["space.2"], edge, SIZES["space.2"])
        self._grid.setHorizontalSpacing(edge)
        self._grid.setVerticalSpacing(0)
        self._last: list[QWidget] = []
        for column, (header, stretch) in enumerate((
                ("Claimed on", 3), ("Enemy aircraft", 4), ("Answer", 4), ("Answered on", 3))):
            self._grid.setColumnStretch(column, stretch)
            caption = text(header, "paperMuted")
            self._grid.addWidget(caption, 0, column)
            if column == 3:
                self._last.append(caption)
        self._grid.setRowMinimumHeight(0, SIZES["size.control"])
        for row, claim in enumerate(claims, start=1):
            when, said = date_text(claim.claimed_at), _ANSWERS[claim.confirmed][0]
            name = NameButton(_enemy(claim), f"{_enemy(claim)}, claimed on {when}, {said}",
                              lambda claim=claim: pick(claim))
            name.setCheckable(True)
            name.setAutoExclusive(True)
            self.names[claim.claim_id] = name
            answered = text(_answered(claim), "paper")
            answered.setAccessibleName(f"Answered on: {_answered(claim)}")
            self._last.append(answered)
            for column, cell in enumerate((text(when, "paper"), name, _answer(claim), answered)):
                self._grid.addWidget(cell, row, column)
            self._grid.setRowMinimumHeight(row, SIZES["size.row"])
        # Below the last claim, when the list is shorter than the claim beside it.
        self._grid.setRowStretch(len(claims) + 1, 1)
        self._rows = list(self.names)

    def choose(self, claim_id: str) -> None:
        self._chosen = self._rows.index(claim_id) + 1
        self.names[claim_id].setChecked(True)
        self.update()

    def adapt(self, width: int) -> None:
        for cell in self._last:
            cell.setVisible(width >= NARROW)
        self._grid.setColumnStretch(3, 3 if width >= NARROW else 0)
        for name in self.names.values():
            if width >= NARROW:
                name.wrap()
            else:
                name.wrap(NARROW_NAME)

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        hairline = SIZES["border.hairline"]
        across = QRect(hairline, 0, self.width() - 2 * hairline, 0)
        if self._chosen:
            band = self._grid.cellRect(self._chosen, 0)
            band.setLeft(across.left())
            band.setWidth(across.width())
            painter.fillRect(band, QColor(COLORS["color.surface.paper-raised"]))
            band.setWidth(SIZES["border.marker"])
            painter.fillRect(band, QColor(COLORS["color.selection.paper"]))
        for row in range(len(self._rows)):
            line = self._grid.cellRect(row, 0)
            thick = hairline if row else SIZES["border.emphasis"]
            painter.fillRect(QRect(across.left(), line.bottom() + 1 - thick, across.width(), thick),
                             QColor(COLORS["color.border.paper" if row else "color.text.muted-ink"]))
        painter.end()


class _Claim(PaperCard):
    """Everything recorded about one claim."""

    def __init__(self, claim: ClaimRecord, open_report: Callable[[MissionId], None]) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        pad(layout)
        layout.setSpacing(SIZES["space.3"])
        claimed = (moment_text if claim.timed else date_text)(claim.claimed_at)
        layout.addWidget(text(f"Claimed on {claimed}"
                              if claim.claimed_at.value is not None else "Date not recorded", "paperMuted"))
        layout.addWidget(text(_enemy(claim), "paperHeading"))
        said, tone, _ = _ANSWERS[claim.confirmed]
        verdict = QFrame()
        verdict.setObjectName("verdict")
        restyle(verdict, "answer", tone)
        inside = QVBoxLayout(verdict)
        pad(inside, "space.3")
        inside.setSpacing(0)
        inside.addWidget(text(said, "paperTitle"))
        inside.addWidget(text(answer_line(claim), "paperMuted"))
        for label in verdict.findChildren(type(text(""))):
            label.setProperty("answer", tone)
        layout.addWidget(verdict)
        grid = QGridLayout()
        grid.setHorizontalSpacing(SIZES["space.6"])
        grid.setVerticalSpacing(SIZES["space.3"])
        for index, (caption, value) in enumerate((
                ("Witness", claim.witness), ("Flying", claim.aircraft),
                ("Region", claim.region), ("Enemy unit", claim.enemy_unit))):
            grid.addWidget(Field(caption, _recorded(value)), index // 2, index % 2)
            grid.setColumnStretch(index % 2, 1)
        layout.addLayout(grid)
        layout.addWidget(text("Your account", "paperTitle"))
        layout.addWidget(text(field_text(claim.account) if claim.account.value is not None
                              else "No account recorded.", "paper"))
        mission = claim.mission_id
        if mission is not None:
            button = QPushButton("Open mission report")
            button.clicked.connect(lambda: open_report(mission))
            layout.addWidget(button)
        layout.addStretch(1)


class ClaimsBookPage(QWidget):
    """The book in place of the Pilot Dossier, with the way back."""

    title = "Claims Book"
    purpose = "Every victory this pilot claimed, and the answer from headquarters."

    def __init__(self, book: ClaimsBook | None, close: Callable[[], None],
                 open_report: Callable[[MissionId], None], chosen: str | None = None,
                 mission: MissionId | None = None) -> None:
        super().__init__()
        self._open_report = open_report
        self.claim_id: str | None = None
        self.asked = chosen, mission  # Kept for when a book that could not be read returns.
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SIZES["space.6"])
        back = QPushButton("Back to the dossier")
        back.clicked.connect(lambda: close())
        self.setFocusProxy(back)
        layout.addWidget(back, 0, Qt.AlignmentFlag.AlignLeft)
        self._panel: StatPanel | None = None
        self._columns: Columns | None = None
        if book is None:
            layout.addWidget(text("Could not be read. Your records were not changed."))
            return
        claims = book.claims
        if not book.complete:
            layout.addWidget(text("Some claims of this pilot are not in the record."))
        if not claims:
            if book.complete:
                layout.addWidget(text("No claims recorded."))
            return
        self._panel = StatPanel([(caption, FieldValue.known(count), str(count)) for caption, count in (
            ("Claims", len(claims)),
            *((said, sum(claim.confirmed is answer for claim in claims))
              for answer, (said, _, _) in _ANSWERS.items()))])
        layout.addWidget(self._panel)
        self._list = _ClaimList(claims, self._show)
        self._beside = QWidget()
        self._shown = QVBoxLayout(self._beside)
        self._shown.setContentsMargins(0, 0, 0, 0)
        self._columns = Columns([(self._list, 3), (self._beside, 2)])
        layout.addWidget(self._columns)
        self._show(next((claim for claim in claims if claim.claim_id == chosen
                         or chosen is None and mission is not None and claim.mission_id == mission), claims[0]))

    def _show(self, claim: ClaimRecord) -> None:
        if claim.claim_id == self.claim_id:
            return
        self.claim_id = claim.claim_id
        while (item := self._shown.takeAt(0)) is not None:
            if (sheet := item.widget()) is not None:
                sheet.hide()
                sheet.deleteLater()
        self._shown.addWidget(_Claim(claim, self._open_report))
        self._list.choose(claim.claim_id)

    def adapt(self, width: int) -> None:
        for part in (self._panel, self._columns):
            if part is not None:
                part.adapt(width)
        if self._columns is not None:
            self._list.adapt(width)
