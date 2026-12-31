"""The career book: one stored career as an A4 document, written to a PDF file."""
from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from html import escape

from PySide6.QtCore import QMarginsF, QRectF, QSaveFile, QSizeF, Qt
from PySide6.QtGui import (
    QColor,
    QImage,
    QPageSize,
    QPainter,
    QPdfWriter,
    QPen,
    QTextBlock,
    QTextBlockFormat,
    QTextCursor,
    QTextDocument,
    QTextFormat,
)

from ..career_views import (
    CareerFigures,
    ClaimRecord,
    ClaimsBook,
    Decoration,
    FlightGroup,
    Memorial,
    MissionReport,
    ServicePosting,
    ServiceRecord,
)
from ..ui_contracts import DiaryEntryView, FieldValue, MissionId, MissionSummary
from ..ui_theme import COLORS, PRINT_SIZES, print_stylesheet
from .formatting import date_text, day_text, duration_text, field_text, moment_text
from .painting import heading_families
from .reports import epitaph
from .service_record import span

log = logging.getLogger("WoFFWatch")

# The page in points of 1/96 inch, the unit of the text sizes below.
_WIDTH, _HEIGHT, _MARGIN = 794, 1123, 76
_TEXT = QSizeF(_WIDTH - 2 * _MARGIN, _HEIGHT - 2 * _MARGIN - 24)  # The rest is for the page number.
_DOTS = 1200
_NOT_RECORDED = "Not recorded"
_FACTS = 6
_AT_ONCE = 25  # Flights laid out together: every heading that moves lays out its whole document again.
_MUTED, _RULE = COLORS["color.text.muted-ink"], COLORS["color.border.paper"]


class Chapter(Enum):
    """What the reader can leave out: the name and what the chapter holds."""

    COVER = "Cover", "Photograph, name, squadron and dates"
    BIOGRAPHY = "Biography", "What you wrote about the pilot"
    SERVICE = "Service record", "Squadrons, bases, aircraft, promotions and medals"
    FLIGHTS = "Missions and diary", "Each flight in order, with its diary page"
    REPORTS = "Full mission reports", "The complete text of the simulator. Makes a much longer book."
    CLAIMS = "Claims", "Every claim, its witness and the answer"
    FIGURES = "The career in figures", "Flight time, aircraft and results"

    @property
    def title(self) -> str:
        return self.value[0]


@dataclass(frozen=True)
class CareerRecord:
    """Everything that a book can hold; the names are as the career states them."""

    name: str
    rank: str
    service: str
    squadron: str
    photo: bytes | None
    record: ServiceRecord
    decorations: tuple[Decoration, ...]
    missions: tuple[MissionSummary, ...]  # Oldest first.
    reports: Mapping[MissionId, MissionReport]
    diary: tuple[DiaryEntryView, ...]
    claims: ClaimsBook
    figures: CareerFigures
    memorial: Memorial | None
    undated_missions: int
    biography: str = ""

    @property
    def pilot(self) -> str:
        return f"{self.rank} {self.name}".strip()


def period_text(record: ServiceRecord, missions: Sequence[MissionSummary]) -> str:
    """From the enlistment, or else the first flight, to the last flight."""
    days = [mission.occurred_at.value for mission in missions if mission.occurred_at.value is not None]
    first = record.since.value or (min(days) if days else None)
    if first is None:
        return _NOT_RECORDED
    last = max(days, default=first)
    return day_text(first) if last.date() <= first.date() else f"{day_text(first)} to {day_text(last)}"


def _known(value: FieldValue) -> str:
    return str(value.value) if value.value is not None else _NOT_RECORDED


def _table(headers: Sequence[tuple[str, int]], rows: Iterable[Sequence[str]]) -> str:
    head = "".join(f'<th width="{width}%">{escape(name)}</th>' for name, width in headers)
    body = "".join(f"<tr>{''.join(f'<td>{escape(cell)}</td>' for cell in row)}</tr>" for row in rows)
    # The table head comes back on every page that the table reaches.
    return (f'<table width="100%" cellspacing="0" cellpadding="6" style="border-collapse: collapse">'
            f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>")


def _paragraphs(value: str) -> str:
    return "".join(f"<p>{escape(line.strip())}</p>" for line in value.splitlines() if line.strip())


def _diary(entry: DiaryEntryView) -> str:
    """The words of an entry, without the date that some begin with: the heading already states it."""
    told, on = (entry.narrative.value or "").strip(), entry.occurred_at.value
    return _paragraphs(told.removeprefix(on.date().isoformat() + "\n") if on is not None else told)


def _counted(value: FieldValue[int], one: str, many: str) -> str:
    if value.value is None:
        return ""
    return f"{value.value or 'No'} {one if value.value == 1 else many}"


def _posting(posting: ServicePosting) -> str:
    facts = [", ".join(part for part in (posting.base.value or "", span(posting)) if part),
             _counted(posting.missions, "mission", "missions"),
             _counted(posting.confirmed_victories, "confirmed victory", "confirmed victories")]
    rows = [(date_text(entry.on) if entry.on.value is not None else _NOT_RECORDED, entry.kind.value,
             f"{entry.title}. {entry.detail}" if entry.detail else entry.title) for entry in posting.entries]
    return (f"<h2>{escape(posting.squadron or 'Squadron not recorded')}</h2>"
            f"<h6>{escape('. '.join(fact for fact in facts if fact))}.</h6>"
            + (_table((("Date", 20), ("Event", 25), ("", 55)), rows) if rows else ""))


def _service(career: CareerRecord) -> str:
    record = career.record
    if not record.postings:
        # The medals have a record of their own.
        return "<p>No postings recorded.</p>" + (_table((("Date", 20), ("Decoration", 80)), (
            (date_text(medal.awarded_on) if medal.awarded_on.value is not None else _NOT_RECORDED, medal.name)
            for medal in career.decorations)) if career.decorations else "")
    told = "".join(_posting(posting) for posting in reversed(record.postings))  # A book begins at the beginning.
    if record.undated_decorations:
        told += f"<p>Decorations without a recorded date: {escape(', '.join(record.undated_decorations))}.</p>"
    return told


def _flight_facts(mission: MissionSummary, report: MissionReport | None) -> str:
    facts = [field_text(mission.title)]
    if report is not None:
        craft = [report.aircraft.value or "",
                 duration_text(report.minutes) if report.minutes.value is not None else ""]
        with_him = [airman.name.value for airman in report.companions if airman.name.value]
        facts += [f"Target: {report.target.value}" if report.target.value else "",
                  ", ".join(part for part in craft if part), report.weather,
                  f"With {', '.join(with_him)}" if with_him else ""]
    facts.append(field_text(mission.result))
    if report is not None and report.aircraft_damaged:
        facts.append("Aircraft damaged")
    return " ".join(f"{fact.rstrip('.')}." for fact in facts if fact)


def _flight(mission: MissionSummary, report: MissionReport | None, entries: Sequence[DiaryEntryView],
            full: bool) -> str:
    told = (f"<h2>{escape(moment_text(mission.occurred_at))}</h2>"
            f"<h6>{escape(_flight_facts(mission, report))}</h6>")
    told += "".join(_diary(entry) for entry in entries)
    if full and report is not None:
        if report.orders:
            told += f'<p class="label">Orders</p>{_paragraphs(report.orders)}'
        if report.paragraphs:
            told += f'<p class="label">Mission report</p>{_paragraphs(chr(10).join(report.paragraphs))}'
    return told


def _gap(figures: CareerFigures) -> str:
    flown = figures.flown.value
    return (f"<p>This record covers {figures.recorded} of {flown} missions.</p>"
            if flown is not None and flown > figures.recorded else "")


def _flights(career: CareerRecord, full: bool) -> list[str]:
    """Every flight and every diary entry once, in the order of their days."""
    flown = {mission.mission_id for mission in career.missions}
    own: dict[MissionId, list[DiaryEntryView]] = {}
    parts: list[tuple[datetime, int, str]] = []
    undated = []
    for entry in career.diary:
        if not entry.narrative.value:
            continue
        if entry.mission_id.value in flown and entry.mission_id.value is not None:
            own.setdefault(entry.mission_id.value, []).append(entry)
        elif entry.occurred_at.value is not None:
            parts.append((entry.occurred_at.value, 0, f"<h2>{escape(date_text(entry.occurred_at))}</h2>"
                                                     f"{_diary(entry)}"))
        else:
            undated.append(_diary(entry))
    for mission in career.missions:
        if mission.occurred_at.value is not None:
            parts.append((mission.occurred_at.value, 1, _flight(
                mission, career.reports.get(mission.mission_id), own.get(mission.mission_id, ()), full)))
    told = [part for _, _, part in sorted(parts, key=lambda part: part[:2])]
    if undated:
        told.append(f"<h2>Diary entries without a date</h2>{''.join(undated)}")
    if career.undated_missions:
        count = career.undated_missions
        told.append(f"<p>{count} {'mission has' if count == 1 else 'missions have'} no readable date "
                    "and could not be placed here.</p>")
    return [_gap(career.figures), *(told or ["<p>No missions recorded.</p>"])]


def _answer(claim: ClaimRecord) -> str:
    if claim.confirmed is None:
        return "Waiting for an answer"
    said = "Confirmed" if claim.confirmed else "Rejected"
    return f"{said} on {date_text(claim.answered_on)}" if claim.answered_on.value is not None else said


def _claims(book: ClaimsBook) -> str:
    told = "" if book.complete else "<p>Some claims of this pilot are not in the record.</p>"
    if not book.claims:
        return told or "<p>No claims recorded.</p>"
    return told + _table((("Date", 18), ("Enemy", 24), ("Witness", 26), ("Answer", 32)), (
        (date_text(claim.claimed_at), _known(claim.enemy), _known(claim.witness), _answer(claim))
        for claim in reversed(book.claims)))


def _figures(figures: CareerFigures) -> str:
    def flights(header: str, groups: Sequence[FlightGroup]) -> str:
        return _table(((header, 50), ("Missions", 20), ("Flight time", 30)), (
            (group.name or _NOT_RECORDED, str(group.missions), duration_text(group.minutes)) for group in groups))

    return (_gap(figures) + flights("Aircraft", figures.aircraft) + flights("Mission type", figures.mission_types)
            + _table((("Result", 70), ("Missions", 30)), (
                (name or _NOT_RECORDED, str(count)) for name, count in figures.results)))


def _document(body: str) -> QTextDocument:
    document = QTextDocument()
    document.setUseDesignMetrics(True)  # Letters keep their places at the resolution of a printer.
    document.setDocumentMargin(0)
    font = document.defaultFont()
    font.setFamilies(heading_families())
    font.setPixelSize(PRINT_SIZES["body"])
    document.setDefaultFont(font)
    document.setDefaultStyleSheet(print_stylesheet())
    document.setHtml(f"<body>{body}</body>")
    return document


def _top_of_text(block: QTextBlock) -> float:
    """Where the first line is written, which may be a page below the start of its block."""
    lines = block.layout()
    # The position of the layout itself counts from the table that holds the block.
    top = block.document().documentLayout().blockBoundingRect(block).top()
    return top + (lines.lineAt(0).y() if lines.lineCount() else 0)


def _announces(block: QTextBlock) -> bool:
    """A title; the line of facts under one is a heading of the last level."""
    return 0 < block.blockFormat().headingLevel() < _FACTS


def _follows(heading: QTextBlock) -> QTextBlock:
    """The first text under a heading: a paragraph, or the first line of a table after its head."""
    block = heading
    while block.isValid() and _announces(block):
        block = block.next()
    if block.isValid() and block.blockFormat().headingLevel() == _FACTS:
        if not block.next().isValid() or _announces(block.next()):
            return block  # A flight without a diary page.
        block = block.next()
    table = QTextCursor(block).currentTable() if block.isValid() else None
    return table.cellAt(1, 0).firstCursorPosition().block() if table is not None and table.rows() > 1 else block


def _keep_headings(document: QTextDocument) -> None:
    """Move a heading to the next page when the text that it announces begins there."""
    layout, height = document.documentLayout(), document.pageSize().height()
    layout.documentSize()  # Completes the layout.
    block, under_heading = document.begin(), False
    while block.isValid():
        heading = _announces(block)
        if heading and not under_heading:
            text = _follows(block)
            if text.isValid() and int(_top_of_text(block) // height) != int(_top_of_text(text) // height):
                form = block.blockFormat()
                form.setTopMargin(0)
                form.setPageBreakPolicy(QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore)
                QTextCursor(block).setBlockFormat(form)
                layout.documentSize()
        block, under_heading = block.next(), heading


def _end_of_text(document: QTextDocument) -> float:
    block = document.lastBlock()
    lines = block.layout()
    last = lines.lineAt(lines.lineCount() - 1)
    top = document.documentLayout().blockBoundingRect(block).top()
    return top + last.y() + last.height() + block.blockFormat().bottomMargin()


class _Press:
    """Puts the pages on paper, in the units of the page."""

    def __init__(self, writer: QPdfWriter, painter: QPainter, foot: str) -> None:
        self._writer, self._painter, self._foot = writer, painter, foot
        self._pages = 0
        self._reached: float | None = None  # How far down the page the text goes; None before a new page.

    def _turn(self) -> None:
        if self._pages:
            self._writer.newPage()
        self._pages += 1

    def plate(self, body: str, photo: QImage | None = None) -> None:
        """One framed page with its text in the middle: the cover and the memorial."""
        self._turn()
        painter = self._painter
        for inset, color in ((0, _MUTED), (7, _RULE)):
            painter.setPen(QPen(QColor(color), 1))
            painter.drawRect(QRectF(_MARGIN, _MARGIN, _WIDTH - 2 * _MARGIN, _HEIGHT - 2 * _MARGIN).adjusted(
                inset, inset, -inset, -inset))
        document = _document(body)
        document.setTextWidth(_TEXT.width() - 96)
        size = QSizeF(photo.size()).scaled(220, 280, Qt.AspectRatioMode.KeepAspectRatio) if photo else QSizeF(0, 0)
        gap = 28 if photo else 0
        room = _HEIGHT - 2 * _MARGIN - 48
        room -= size.height() + gap
        shrink = min(1.0, room / document.size().height())  # A long list of medals becomes smaller, never shorter.
        text = document.size().height() * shrink
        top = (_HEIGHT - text - size.height() - gap) / 2
        if photo is not None:
            painter.drawImage(QRectF((_WIDTH - size.width()) / 2, top, size.width(), size.height()), photo)
        painter.save()
        painter.translate((_WIDTH - document.textWidth() * shrink) / 2, top + size.height() + gap)
        painter.scale(shrink, shrink)
        document.drawContents(painter)
        painter.restore()

    def flow(self, body: str, turn: bool) -> None:
        """Go on under the last text, or on a new page."""
        document = _document(body)
        document.setPageSize(_TEXT)
        if turn or self._reached is None:
            self._reached = None
        else:
            cursor = QTextCursor(document)
            first, plain = document.begin().blockFormat(), QTextBlockFormat()
            cursor.insertBlock(first)
            # An empty line as high as what the page already holds.
            plain.setLineHeight(self._reached, QTextBlockFormat.LineHeightTypes.FixedHeight.value)
            QTextCursor(document.begin()).setBlockFormat(plain)
        _keep_headings(document)
        painter = self._painter
        for page in range(document.pageCount()):
            if page or self._reached is None:
                self._turn()
                self._number()
            # Without the last half unit, where the first line of the next page would be written unseen.
            shown = QRectF(0, page * _TEXT.height(), _TEXT.width(), _TEXT.height() - 0.5)
            painter.save()
            painter.translate(_MARGIN, _MARGIN - shown.top())
            document.drawContents(painter, shown)
            painter.restore()
        self._reached = _end_of_text(document) - (document.pageCount() - 1) * _TEXT.height()

    def _number(self) -> None:
        painter = self._painter
        font = _document("").defaultFont()
        font.setPixelSize(PRINT_SIZES["foot"])
        painter.setFont(font)
        line = QRectF(_MARGIN, _HEIGHT - _MARGIN, _TEXT.width(), 24)
        painter.setPen(QPen(QColor(_RULE), 1))
        painter.drawLine(line.topLeft(), line.topRight())
        painter.setPen(QColor(_MUTED))
        painter.drawText(line, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom, self._foot)
        painter.drawText(line, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom, str(self._pages))


def _cover(career: CareerRecord) -> str:
    under = " ".join(part for part in (f"{career.rank}," if career.rank and career.service else career.rank,
                                       career.service) if part)
    lines = (career.squadron, period_text(career.record, career.missions))
    return (f'<p align="center" class="name">{escape(career.name)}</p>'
            f'<p align="center" class="service">{escape(under)}</p><p></p>'
            + "".join(f'<p align="center" class="line">{escape(line)}</p>' for line in lines if line))


def _farewell(memorial: Memorial) -> str:
    return ('<p align="center" class="farewell">In memoriam</p>'
            f'<p align="center" class="lost">'
            f"{escape(memorial.name or 'Name not available')}</p>"
            f'<p align="center" class="line">{escape(memorial.squadron)}</p>'
            + "".join(f'<p align="center">{escape(line)}</p>' for line in epitaph(memorial)))


class BookError(Exception):
    """The program failed to make the book; another file or folder would not help."""


def write_book(path: str, career: CareerRecord, chapters: frozenset[Chapter]) -> bool:
    """Write the whole book, or leave whatever the path held.

    False when that file could not be saved; ``BookError`` when the book itself could not be made.
    """
    file = QSaveFile(path)
    if not file.open(QSaveFile.OpenModeFlag.WriteOnly):
        return False
    writer = QPdfWriter(file)
    writer.setResolution(_DOTS)
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(0, 0, 0, 0))
    writer.setTitle(f"Career book, {career.pilot}")
    writer.setCreator("WoFF Mate")
    painter = QPainter()
    if not painter.begin(writer):
        file.cancelWriting()
        return False
    try:
        painter.scale(_DOTS / 96, _DOTS / 96)
        press = _Press(writer, painter, career.pilot)
        if Chapter.COVER in chapters:
            photo = QImage.fromData(career.photo) if career.photo else QImage()
            press.plate(_cover(career), None if photo.isNull() else photo)
        told: dict[Chapter, Callable[[], list[str]]] = {
            Chapter.BIOGRAPHY: lambda: [_paragraphs(career.biography)],
            Chapter.SERVICE: lambda: [_service(career)],
            Chapter.FLIGHTS: lambda: _flights(career, Chapter.REPORTS in chapters),
            Chapter.CLAIMS: lambda: [_claims(career.claims)], Chapter.FIGURES: lambda: [_figures(career.figures)]}
        for chapter, tell in told.items():
            if chapter in chapters and (career.biography or chapter is not Chapter.BIOGRAPHY):
                parts = [f"<h1>{escape(chapter.title)}</h1>", *tell()]
                for start in range(0, len(parts), _AT_ONCE):
                    # The figures are short, so they may share the page of the claims.
                    press.flow("".join(parts[start:start + _AT_ONCE]),
                               turn=not start and chapter is not Chapter.FIGURES)
        if career.memorial is not None:
            press.plate(_farewell(career.memorial))
    except (ArithmeticError, AttributeError, LookupError, RuntimeError, TypeError, ValueError) as error:
        # Its values could hold the player's words, so only the kind of error is written.
        log.error("the career book could not be written: %s", type(error).__name__)
        painter.end()  # Qt stops the whole program when a file goes away while it is painted on.
        file.cancelWriting()
        raise BookError from None  # The cause may hold the player's words too.
    return painter.end() and file.commit()
