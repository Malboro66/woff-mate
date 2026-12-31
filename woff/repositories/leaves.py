"""The leaves of the player's pilot: the day each one began and, when known, the day he was back."""
from __future__ import annotations

from collections.abc import Collection, Mapping
from datetime import date

from .base import BaseRepository

# The simulator grants a leave only 15 days after the last one. A nearer day is the same leave.
_DAYS_BETWEEN = 15
_LONGEST = 14


class LeaveRepository(BaseRepository):
    """Leaves are only added. The Dossier states only the last one."""

    def record(self, pilot_id: str, first_day: str, squadron: str) -> None:
        with self._db.transaction():
            began = date.fromisoformat(first_day)
            for (known,) in self._fetch_all("SELECT firstDay FROM leaves WHERE pilotId = ?", (pilot_id,)):
                if abs((date.fromisoformat(known) - began).days) < _DAYS_BETWEEN:
                    return
            self._conn.execute(
                "INSERT INTO leaves (pilotId, firstDay, squadron, back) VALUES (?, ?, ?, NULL)",
                (pilot_id, first_day, squadron))

    def learn_return(self, steps: Mapping[tuple[str, str], Collection[str]]) -> None:
        """Complete the leaves whose next campaign day the simulator's log tells without doubt."""
        if not steps:
            return
        with self._db.transaction():
            for pilot_id, first_day, squadron in self._fetch_all(
                    "SELECT pilotId, firstDay, squadron FROM leaves WHERE back IS NULL"):
                days = steps.get((squadron.casefold(), first_day), ())
                if len(days) != 1:
                    continue
                [back] = days
                if 0 < (date.fromisoformat(back) - date.fromisoformat(first_day)).days <= _LONGEST:
                    self._conn.execute(
                        "UPDATE leaves SET back = ? WHERE pilotId = ? AND firstDay = ?", (back, pilot_id, first_day))
