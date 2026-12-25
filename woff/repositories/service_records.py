"""What PilotSquads states about the career: squadrons, bases and aircraft, by date."""
from __future__ import annotations

from collections.abc import Sequence

from ..models import WoFFServiceRecord
from .base import BaseRepository

_COLUMNS = "position, date, time, region, aerodrome, squadron, squadronName, aircraft, event"


class ServiceRecordRepository(BaseRepository):
    """The records of the last complete file, in its order.

    Each file repeats the whole career, so a new one takes the place of the old one. Adding
    to it would keep for good what a file cut short, or one of the slot's earlier pilot, had said.
    """

    def record(self, pilot_id: str, records: Sequence[WoFFServiceRecord]) -> None:
        rows = [(index, item.date, item.time, item.region, item.aerodrome, item.squadron, item.squadronName,
                 item.aircraft, item.event) for index, item in enumerate(records)]
        if not rows:
            return
        with self._db.transaction():
            stored = self._fetch_all(
                f"SELECT {_COLUMNS} FROM service_records WHERE pilotId = ? ORDER BY position", (pilot_id,))
            if [tuple(row) for row in stored] == rows:
                return
            self._conn.execute("DELETE FROM service_records WHERE pilotId = ?", (pilot_id,))
            self._conn.executemany(
                f"INSERT INTO service_records (pilotId, {_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(pilot_id, *row) for row in rows])
