"""What PilotSquads states about the career: squadrons, bases and aircraft, by date."""
from __future__ import annotations

import logging
from collections.abc import Sequence

from ..models import WoFFServiceRecord
from .base import BaseRepository

log = logging.getLogger("WoFFWatch")
_COLUMNS = "position, date, time, region, aerodrome, squadron, squadronName, aircraft, event"


def enlistment_of(records: Sequence[WoFFServiceRecord]) -> tuple[str, str] | None:
    """When the pilot of these records enlisted, if the first one says so with date and time."""
    if not records or not records[0].event.casefold().startswith("enlisted"):
        return None
    first = records[0]
    return (first.date, first.time) if first.date and first.time else None


class ServiceRecordRepository(BaseRepository):
    """The records of the last complete file, in its order.

    Each file repeats the whole career, so a new one takes the place of the old one. Adding
    to it would keep for good what a file cut short had said.
    """

    def enlistment(self, pilot_id: str) -> tuple[str, str] | None:
        """The date and time of the enlistment, which stay the same for the whole career."""
        row = self._fetch_one(
            "SELECT date, time, event FROM service_records WHERE pilotId = ? ORDER BY position LIMIT 1", (pilot_id,))
        return enlistment_of([WoFFServiceRecord(row[0], row[1], "", "", "", "", row[2], "")]) if row else None

    def enlistment_day(self, pilot_id: str) -> str:
        """The day of the enlistment that the last Dossier states."""
        row = self._fetch_one("SELECT enlisted FROM pilots WHERE id = ?", (pilot_id,))
        return (row[0] or "") if row else ""

    def record(self, pilot_id: str, records: Sequence[WoFFServiceRecord]) -> bool:
        rows = [(index, item.date, item.time, item.region, item.aerodrome, item.squadron, item.squadronName,
                 item.aircraft, item.event) for index, item in enumerate(records)]
        if not rows:
            return False
        with self._db.transaction():
            first = records[0]
            if first.event.casefold().startswith("enlisted"):
                # While a slot changes pilots, its file may be of the one before or after this career.
                career = self._fetch_one("SELECT enlisted FROM pilots WHERE id = ?", (pilot_id,))
                if career is not None and career[0] and career[0] != first.date:
                    log.warning("[TXT] PilotSquads of another enlistment left out: category=other-pilot")
                    return False
            stored = self._fetch_all(
                f"SELECT {_COLUMNS} FROM service_records WHERE pilotId = ? ORDER BY position", (pilot_id,))
            if [tuple(row) for row in stored] == rows:
                return False
            self._conn.execute("DELETE FROM service_records WHERE pilotId = ?", (pilot_id,))
            self._conn.executemany(
                f"INSERT INTO service_records (pilotId, {_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(pilot_id, *row) for row in rows])
        return True
