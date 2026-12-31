"""The leaves of the player's pilot: the day each one began and, when known, the day he was back."""
from __future__ import annotations

from collections.abc import Collection, Mapping
from datetime import date

from ..models import DAYS_BETWEEN_LEAVES
from .base import BaseRepository


class LeaveRepository(BaseRepository):
    """Leaves are only added. The Dossier states only the last one."""

    def record(self, pilot_id: str, first_day: str, squadron: str, campaign_day: str,
               steps: Mapping[tuple[str, str], Collection[str]]) -> None:
        """Keep the last leave of one Dossier, and its end when the simulator's log tells it without doubt."""
        began = date.fromisoformat(first_day)
        with self._db.transaction():
            for known, back in self._fetch_all("SELECT firstDay, back FROM leaves WHERE pilotId = ?", (pilot_id,)):
                if abs((date.fromisoformat(known) - began).days) < DAYS_BETWEEN_LEAVES:
                    if back:
                        return
                    first_day = known  # A nearer day is the same leave.
                    break
            days = steps.get((squadron.casefold(), first_day), ())
            # He was back by the day of his Dossier. A later answer is of another career.
            ends = [day for day in days if len(days) == 1 and day <= campaign_day]
            self._conn.execute(
                "INSERT INTO leaves (pilotId, firstDay, back) VALUES (?, ?, ?) "
                "ON CONFLICT(pilotId, firstDay) DO UPDATE SET back = excluded.back",
                (pilot_id, first_day, ends[0] if ends else None))
