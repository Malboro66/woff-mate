"""The squadron list: one line per person, with no one set apart."""
from __future__ import annotations

from typing import Sequence

from PySide6.QtWidgets import QGridLayout, QLabel, QVBoxLayout

from ..ui_theme import SIZES
from .formatting import RosterRow
from .painting import PaperCard
from .widgets import NARROW, pad, text

_HEADERS = ("Name", "Rank", "Victories", "About")
_STRETCHES = (4, 3, 2, 7)


class SquadronRoster(PaperCard):
    """Plain labels in reading order; a narrow page puts the last part below the others."""

    def __init__(self, rows: Sequence[RosterRow], notes: Sequence[str]) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        pad(layout)
        layout.setSpacing(SIZES["space.3"])
        layout.addWidget(text("Squadron members", "paperTitle"))
        self._grid = QGridLayout()
        self._grid.setHorizontalSpacing(SIZES["space.4"])
        self._grid.setVerticalSpacing(SIZES["space.1"])
        for column, stretch in enumerate(_STRETCHES):
            self._grid.setColumnStretch(column, stretch)
        layout.addLayout(self._grid)
        self._headers = [text(header, "paperMuted") for header in _HEADERS]
        self._rows = [self._cells(row) for row in rows]
        self._stacked = False
        self._arrange()  # Before the notes, so that the reading order is the one on screen.
        for note in notes:
            layout.addWidget(text(note, "paperMuted"))

    @staticmethod
    def _cells(row: RosterRow) -> list[QLabel]:
        cells = [text(value, "paper") for value in row]
        for header, cell, value in zip(_HEADERS[1:3], cells[1:3], row[1:3]):
            cell.setAccessibleName(f"{header}: {value}")
        return cells

    def adapt(self, width: int) -> None:
        if self._stacked != (width < NARROW):
            self._stacked = not self._stacked
            self._arrange()

    def _arrange(self) -> None:
        last = len(_HEADERS) - 1
        self._grid.setColumnStretch(last, 0 if self._stacked else _STRETCHES[last])
        for line, cells in enumerate([self._headers, *self._rows]):
            for column, cell in enumerate(cells[:last]):
                self._grid.addWidget(cell, 2 * line, column)
            if self._stacked:
                self._grid.addWidget(cells[last], 2 * line + 1, 0, 1, last)
            else:
                self._grid.addWidget(cells[last], 2 * line, last)
        # Only now does the header have a parent; shown before, it would open a window of its own.
        self._headers[last].setVisible(not self._stacked)
