"""What the player writes about his pilot. No import reads or changes it."""
from __future__ import annotations

from .base import BaseRepository


class PilotPapersRepository(BaseRepository):
    def keep(self, pilot_id: str, number: str | None, day: str | None, biography: str,
             kingdom: str | None = None) -> None:
        """Replace the papers of one career. None keeps the suggestion; an empty text leaves it out.

        ``kingdom`` is the one that the player chose for a German pilot, which decides his badge.
        """
        with self._db.transaction():
            self._conn.execute(
                "INSERT INTO pilot_papers (pilotId, number, date, biography, kingdom) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(pilotId) DO UPDATE SET number = excluded.number, date = excluded.date, "
                "biography = excluded.biography, kingdom = excluded.kingdom",
                (pilot_id, number, day, biography, kingdom))
