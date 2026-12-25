"""When headquarters confirmed each claim, as PilotLog reports it."""
from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from ..models import WoFFClaimConfirmation
from .base import BaseRepository


class ClaimConfirmationRepository(BaseRepository):
    """Confirmations by the claim that they repeat.

    PilotLog may be read before PilotClaims, so a row names no claim. Whoever
    reads them looks for it.
    """

    def record(self, pilot_id: str, confirmations: Sequence[WoFFClaimConfirmation]) -> None:
        """Keep each confirmation once; equal claims of one mission are told apart by their order."""
        seen: Counter[tuple[str, ...]] = Counter()
        rows = []
        for item in confirmations:
            claim = (item.missionDate, item.missionTime, item.aircraft, item.enemyType, item.account)
            rows.append((pilot_id, *claim, seen[claim], item.date, item.time))
            seen[claim] += 1
        if rows:
            with self._db.transaction():
                self._conn.executemany(
                    "INSERT OR REPLACE INTO claim_confirmations (pilotId, missionDate, missionTime, aircraft, "
                    "enemyType, account, position, date, time) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
