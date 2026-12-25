"""What PilotSquads states about the career: squadrons, bases and aircraft, by date."""
from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from ..models import WoFFServiceRecord
from .base import BaseRepository


class ServiceRecordRepository(BaseRepository):
    """Every record is kept, in the order of the file; none is ever updated or removed."""

    def record(self, pilot_id: str, records: Sequence[WoFFServiceRecord]) -> None:
        """Keep each record once; equal records of one file are told apart by their count."""
        seen: Counter[WoFFServiceRecord] = Counter()
        rows = []
        for item in records:
            rows.append((pilot_id, item.date, item.time, item.region, item.aerodrome, item.squadron,
                         item.squadronName, item.aircraft, item.event, seen[item]))
            seen[item] += 1
        if rows:
            with self._db.transaction():
                self._conn.executemany(
                    "INSERT OR IGNORE INTO service_records (pilotId, date, time, region, aerodrome, squadron, "
                    "squadronName, aircraft, event, position) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
