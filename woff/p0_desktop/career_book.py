"""The page that chooses what goes in the career book and saves it as a PDF."""
from __future__ import annotations

import re
from collections.abc import Callable
from typing import NamedTuple, Protocol

from PySide6.QtCore import QPoint, QPointF, QRect, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QCheckBox, QPushButton, QVBoxLayout, QWidget

from ..career_views import (
    DEAD,
    CareerFigures,
    CareerNotes,
    ClaimsBook,
    DossierPictures,
    Memorial,
    MissionReport,
    PilotPapers,
    ServiceRecord,
)
from ..ui_contracts import (
    MissionId,
    MissionsSnapshot,
    PilotDossierSnapshot,
    PilotId,
    ScreenState,
    SnapshotReason,
    WarDiarySnapshot,
)
from ..ui_theme import COLORS, SIZES
from .book_pdf import CareerRecord, Chapter, period_text
from .fixtures import Snapshot
from .formatting import service_field
from .painting import PaperCard, theme_font
from .widgets import Columns, Field, pad, text

_READINGS = 3
_READ = (ScreenState.READY, ScreenState.EMPTY)


class BookPlace(NamedTuple):
    """What the open page holds, kept while the window draws it again."""

    chapters: frozenset[Chapter] = frozenset(Chapter) - {Chapter.REPORTS}
    note: str = ""


class BookSource(Protocol):
    def snapshot(self, screen: str, career_id: PilotId | None, state: str = "ready") -> tuple[str, Snapshot]: ...

    def notes(self, career_id: PilotId) -> CareerNotes: ...

    def figures(self, career_id: PilotId) -> CareerFigures | None: ...

    def memorial(self, career_id: PilotId) -> Memorial | None: ...

    def mission_report(self, career_id: PilotId, mission_id: MissionId) -> MissionReport | None: ...

    def mission_records(self, career_id: PilotId) -> object: ...

    def claims_book(self, career_id: PilotId) -> ClaimsBook | None: ...

    def service_record(self, career_id: PilotId) -> ServiceRecord | None: ...

    def papers(self, career_id: PilotId) -> PilotPapers | None: ...

    def pictures(self, career_id: PilotId) -> DossierPictures: ...


def read_career(source: BookSource, owner: PilotId, whole: bool) -> CareerRecord | None:
    """The record as it stands at one moment: a flight stored during the reading makes it start again."""
    def stored() -> object:
        log, diary = source.snapshot("MIS-01", owner)[1], source.snapshot("JRN-01", owner)[1]
        return (log.missions if isinstance(log, MissionsSnapshot) else None,
                diary.entries if isinstance(diary, WarDiarySnapshot) else None,
                source.mission_records(owner), source.service_record(owner), source.claims_book(owner), source.figures(owner), source.notes(owner),
                source.papers(owner))

    before = stored()
    for _ in range(_READINGS):
        career = _read_career(source, owner, whole)
        after = stored()
        if career is None or before == after:
            return career
        before = after
    return None


def _read_career(source: BookSource, owner: PilotId, whole: bool) -> CareerRecord | None:
    """All that a book needs, or None when a part cannot be read: a book never hides a gap.

    Only the whole record has the photograph and the reports, which are read one by one.
    """
    dossier, log, diary = (source.snapshot(screen, owner)[1] for screen in ("DOS-01", "MIS-01", "JRN-01"))
    record, claims = source.service_record(owner), source.claims_book(owner)
    figures, notes = source.figures(owner), source.notes(owner)
    undated, decorations, papers = notes.undated_missions, notes.decorations, source.papers(owner)
    if (not isinstance(dossier, PilotDossierSnapshot) or dossier.pilot is None
            or not isinstance(log, MissionsSnapshot) or not isinstance(diary, WarDiarySnapshot)
            or diary.envelope.state not in _READ
            or record is None or claims is None or figures is None or undated is None or decorations is None
            or papers is None):
        return None
    # A log with nothing but undated missions is not a failure: the book counts them.
    if log.envelope.state not in _READ and not (
            undated and log.envelope.reason is SnapshotReason.SOURCE_UNSUPPORTED):
        return None
    memorial = source.memorial(owner)
    if memorial is None and dossier.pilot.status.value in DEAD:
        return None
    reports = {}
    for mission in log.missions if whole else ():
        report = source.mission_report(owner, mission.mission_id)
        if report is None:
            return None
        reports[mission.mission_id] = report
    pilot = dossier.pilot
    affiliation = pilot.affiliation.value
    return CareerRecord(
        pilot.display_name.value or "Name not available", record.rank.value or "",
        service_field(pilot.affiliation)[1].partition(" (")[0] if affiliation is not None
        and (affiliation.service_label or affiliation.nation_label) else "",
        pilot.squadron_label.value or "", source.pictures(owner).photo if whole else None, record,
        decorations, tuple(reversed(log.missions)), reports, diary.entries, claims, figures, memorial, undated,
        papers.biography.strip())


def _counted(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def book_facts(career: CareerRecord) -> tuple[tuple[str, str], ...]:
    return (("Pilot", career.pilot), ("Period", period_text(career.record, career.missions)), ("Contents", ", ".join((
        _counted(career.figures.recorded, "mission", "missions"),
        _counted(sum(bool(entry.narrative.value) for entry in career.diary), "diary entry", "diary entries"),
        _counted(len(career.claims.claims), "claim", "claims")))))


def file_name(career: CareerRecord) -> str:
    """The pilot's name without what a file system refuses."""
    name = " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", career.name).split()).strip(". ")
    return f"Career book, {name or 'pilot'}.pdf"


class _Choice(QCheckBox):
    """A check box in the colors of the paper, whatever the theme of the system."""

    def __init__(self, chapter: Chapter) -> None:
        super().__init__(chapter.title)
        self.setAccessibleDescription(chapter.value[1])
        self.setFont(theme_font("type.body"))
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _box(self) -> QRect:
        side = SIZES["space.4"] + SIZES["space.1"]
        return QRect(SIZES["space.1"], (self.height() - side) // 2, side, side)

    def sizeHint(self) -> QSize:
        width = self.fontMetrics().horizontalAdvance(self.text())
        return QSize(self._box().right() + SIZES["space.3"] + width + SIZES["space.2"], SIZES["size.control"])

    minimumSizeHint = sizeHint

    def hitButton(self, pos: QPoint) -> bool:
        return self.rect().contains(pos)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        ink = QColor(COLORS["color.text.ink" if self.isEnabled() else "color.text.muted-ink"])
        box, width = self._box(), SIZES["border.emphasis"]
        painter.setPen(QPen(ink, SIZES["border.hairline"]))
        painter.setBrush(QColor(COLORS["color.surface.felt" if self.isChecked() else "color.surface.paper-raised"]))
        painter.drawRect(box)
        if self.isChecked():
            painter.setPen(QPen(QColor(COLORS["color.text.on-dark"]), width))
            side = box.width()
            painter.drawPolyline([QPointF(box.x() + side * x, box.y() + side * y)
                                  for x, y in ((0.22, 0.52), (0.42, 0.72), (0.78, 0.28))])
        painter.setPen(ink)
        painter.drawText(self.rect().adjusted(box.right() + SIZES["space.3"], 0, 0, 0),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.text())
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(COLORS["color.focus.inner"]), width))
            painter.drawRect(self.rect().adjusted(1, 1, -1, -1))
        painter.end()


class CareerBookPage(QWidget):
    """The choices in place of the reports, with the way back."""

    title = "Career Book"
    purpose = "Your campaign as a book to keep, print or share."

    def __init__(self, career: CareerRecord | None, place: BookPlace,
                 save: Callable[[], None], close: Callable[[], None]) -> None:
        super().__init__()
        self.choices: dict[Chapter, _Choice] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SIZES["space.6"])
        back = QPushButton("Back to reports")
        back.clicked.connect(lambda: close())
        self.setFocusProxy(back)
        layout.addWidget(back, 0, Qt.AlignmentFlag.AlignLeft)
        self._columns: Columns | None = None
        self.place_asked = place  # Kept for when a career that could not be read returns.
        self._note = text(place.note)
        self._note.setVisible(False)
        if career is None:
            layout.addWidget(text("Could not be read. Your records were not changed."))
            layout.addWidget(self._note)
            self._note.setVisible(bool(place.note))
            return
        listed, beside = PaperCard(), PaperCard()
        inside = QVBoxLayout(listed)
        pad(inside)
        inside.setSpacing(0)
        inside.addWidget(text("What goes in the book", "paperTitle"))
        for chapter in Chapter:
            if chapter is Chapter.BIOGRAPHY and not career.biography:
                continue
            choice = self.choices[chapter] = _Choice(chapter)
            choice.setChecked(chapter in place.chapters)
            choice.toggled.connect(lambda checked: self._changed())
            inside.addWidget(choice, 0, Qt.AlignmentFlag.AlignLeft)
            what = text(chapter.value[1], "paperMuted")
            what.setContentsMargins(SIZES["space.8"], 0, 0, SIZES["space.2"])
            inside.addWidget(what)
        inside.addStretch(1)
        inside = QVBoxLayout(beside)
        pad(inside)
        inside.setSpacing(SIZES["space.4"])
        inside.addWidget(text("Your book", "paperTitle"))
        for caption, value in book_facts(career):
            inside.addWidget(Field(caption, value))
        inside.addWidget(text("A4 pages, ready to print. The book is saved on your computer and nothing is sent.",
                              "paperMuted"))
        inside.addStretch(1)
        self._columns = Columns([(listed, 3), (beside, 2)])
        layout.addWidget(self._columns)
        self.save = QPushButton("Save the book as PDF")
        self.save.setObjectName("primary")
        self.save.clicked.connect(lambda: save())
        layout.addWidget(self.save, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self._note)
        self._note.setVisible(bool(place.note))
        self._changed()

    @property
    def place(self) -> BookPlace:
        if not self.choices:
            return self.place_asked._replace(note=self._note.text())
        # A chapter that was not offered may be the next time, and nobody refused it.
        return BookPlace(self._chosen | (self.place_asked.chapters - self.choices.keys()), self._note.text())

    @property
    def _chosen(self) -> frozenset[Chapter]:
        return frozenset(chapter for chapter, choice in self.choices.items() if choice.isChecked())

    def say(self, note: str) -> None:
        self._note.setText(note)
        self._note.show()

    def _changed(self) -> None:
        # The full reports are part of the missions; the choice is kept while it does not count.
        self.choices[Chapter.REPORTS].setEnabled(self.choices[Chapter.FLIGHTS].isChecked())
        self.save.setEnabled(bool(self._chosen - {Chapter.REPORTS}))

    def adapt(self, width: int) -> None:
        if self._columns is not None:
            self._columns.adapt(width)
