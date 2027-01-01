"""The biography of the pilot, and the page on which the player writes it and changes his papers."""
from __future__ import annotations

from collections.abc import Callable
from typing import NamedTuple

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from ..career_views import PilotPapers
from ..starting_items import BAVARIAN, PRUSSIAN
from ..ui_theme import COLORS, SIZES
from .formatting import date_text
from .painting import PaperCard
from .widgets import Columns, Field, pad, text

WRITE = "Write a biography or change the papers"
CHANGE = "Change the pilot's papers"
_EDITOR_HEIGHT = 220
_LONGEST = 40  # Characters of a number or a date.


class Draft(NamedTuple):
    """What the player has written and not saved; None is a suggestion that he left as it was."""

    number: str | None
    date: str | None
    biography: str
    kingdom: str | None = None


def papers_fields(papers: PilotPapers) -> list[Field]:
    """The birth and the document, each only when something is known of it."""
    fields = []
    day = date_text(papers.born) if papers.born.value is not None else ""
    place = f"in {papers.birth_place}" if papers.birth_place else ""
    if day or place:
        born = f"{day}, {place}" if day and place else day or f"I{place[1:]}"
        fields.append(Field("Born", born, f"{papers.age} years old" if papers.age is not None else ""))
    if papers.number or papers.date:
        fields.append(Field(papers.document, f"No. {papers.number}" if papers.number else papers.word, papers.date))
    return fields


class BiographyCard(PaperCard):
    """The player's own words."""

    def __init__(self, words: str) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        pad(layout)
        layout.setSpacing(SIZES["space.3"])
        layout.addWidget(text("Biography", "paperTitle"))
        for line in words.splitlines():
            if line.strip():
                layout.addWidget(text(line.strip(), "paper"))


def _labelled(caption: str, box: QWidget) -> QWidget:
    part = QWidget()
    layout = QVBoxLayout(part)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(SIZES["space.1"])
    layout.addWidget(text(caption, "paperMuted"))
    layout.addWidget(box)
    box.setAccessibleName(caption)
    return part


class PapersPage(QWidget):
    """The papers in place of the dossier. What is written reaches ``keep_draft`` at every change."""

    title = "Pilot Dossier"
    purpose = ""

    def __init__(self, papers: PilotPapers, draft: Draft | None, keep_draft: Callable[[Draft], None],
                 save: Callable[[Draft], None], close: Callable[[], None]) -> None:
        super().__init__()
        written = draft or Draft(papers.number, papers.date, papers.biography, papers.kingdom)
        self._suggested = papers.suggested_number, papers.suggested_date
        self.number, self.date = (QLineEdit(suggested if own is None else own) for own, suggested in zip(
            written[:2], self._suggested))
        self.biography = QPlainTextEdit(written.biography)
        self.biography.setMinimumHeight(_EDITOR_HEIGHT)
        self.biography.setTabChangesFocus(True)
        self.setFocusProxy(self.biography)
        sheet = PaperCard()
        inside = QVBoxLayout(sheet)
        pad(inside)
        inside.setSpacing(SIZES["space.3"])
        inside.addWidget(text("The pilot's papers", "paperTitle"))
        self._boxes = Columns([(_labelled(f"{papers.document}, number", self.number), 1),
                               (_labelled("Date", self.date), 1)])
        inside.addWidget(self._boxes)
        inside.addWidget(text(
            "WoFF Mate suggests a number that fits the date, also when you change the date. Clear it to leave it out of the dossier."
            if papers.suggested_number else
            "WoFF Mate knows no number for this paper. You can write one, or leave it empty.", "paperMuted"))
        self._suggested_kingdom = papers.suggested_kingdom
        self.kingdoms = {name: QRadioButton(name) for name in (PRUSSIAN, BAVARIAN)} if papers.suggested_kingdom else {}
        if self.kingdoms:
            choice = QWidget()
            side = QHBoxLayout(choice)
            side.setContentsMargins(0, 0, 0, 0)
            side.setSpacing(SIZES["space.6"])
            for name, button in self.kingdoms.items():
                button.setChecked(name == (written.kingdom or papers.suggested_kingdom))
                # The theme of the system may write in white, which the paper would hide.
                button.setStyleSheet(f"color: {COLORS['color.text.ink']};")
                button.toggled.connect(lambda: keep_draft(self.draft))
                side.addWidget(button)
            side.addStretch(1)
            inside.addWidget(_labelled("Prussian or Bavarian badge", choice))
            inside.addWidget(text("WoFF Mate chooses it from his first squadron. A transfer does not change it.",
                                  "paperMuted"))
        inside.addWidget(_labelled("Biography", self.biography))
        inside.addWidget(text("Your own words. They also go in the career book, and nothing in the story "
                              "changes with them.", "paperMuted"))
        self._note = text("", "paper")
        self._note.setVisible(False)
        inside.addWidget(self._note)
        self._save, self._cancel = QPushButton("Save"), QPushButton("Cancel")
        self._save.setObjectName("primary")
        self._save.clicked.connect(lambda: save(self.draft))
        self._cancel.clicked.connect(lambda: close())
        row = QHBoxLayout()
        row.setSpacing(SIZES["space.3"])
        row.addWidget(self._save)
        row.addWidget(self._cancel)
        row.addStretch(1)
        inside.addLayout(row)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(sheet)
        for box in (self.number, self.date):
            box.setMaxLength(_LONGEST)
            box.textChanged.connect(lambda: keep_draft(self.draft))
        self.biography.textChanged.connect(lambda: keep_draft(self.draft))

    @property
    def draft(self) -> Draft:
        number, day = (None if (own := box.text().strip()) == suggested else own
                       for box, suggested in zip((self.number, self.date), self._suggested))
        kingdom = next((name for name, button in self.kingdoms.items() if button.isChecked()), None)
        return Draft(number, day, self.biography.toPlainText(), None if kingdom == self._suggested_kingdom else kingdom)

    def wait(self) -> None:
        """While the words are being kept."""
        if self._save.hasFocus() or self._cancel.hasFocus():
            self.biography.setFocus()  # Or Qt would move the focus out of the page.
        self._show(working=True, note="")

    def say(self, note: str) -> None:
        self._show(working=False, note=note)

    def _show(self, working: bool, note: str) -> None:
        for box in (self.number, self.date, self.biography):
            box.setReadOnly(working)
        for button in self.kingdoms.values():
            button.setEnabled(not working)
        self._save.setText("Saving\u2026" if working else "Save")
        self._save.setEnabled(not working)
        self._cancel.setEnabled(not working)
        self._note.setText(note)
        self._note.setVisible(bool(note))

    def adapt(self, width: int) -> None:
        self._boxes.adapt(width)
