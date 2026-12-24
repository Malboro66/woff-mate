"""Who flew in the player's formation, kept because the game overwrites mission.log at the next flight."""
from __future__ import annotations

from collections.abc import Sequence

from ..models import MissionCompanion, WoFFMission
from .base import BaseRepository


class MissionCompanionRepository(BaseRepository):
    """Companions by date, time, aircraft and squadron of the player's flight.

    mission.log names no career and may be read before the pilot's log, so the
    rows belong to a flight. Whoever reads them looks for the mission.
    """

    def record(self, mission: WoFFMission, companions: Sequence[MissionCompanion]) -> bool:
        """Keep the newest statement about one flight; False when nothing identifies the flight."""
        # The parser of mission.log keeps the name of the squadron in the sector.
        flight = (mission.date, mission.time, mission.aircraft.strip(), mission.sector.strip())
        if not all(flight[:3]):
            return False
        rows = [(companion.name or None, companion.aircraft or None) for companion in companions]
        with self._db.transaction():
            # Reading first keeps a known flight free of the write lock.
            stored = self._fetch_all(
                "SELECT name, companionAircraft FROM mission_companions "
                "WHERE date = ? AND time = ? AND aircraft = ? AND squadron = ? ORDER BY position", flight)
            if [tuple(row) for row in stored] == rows:
                return True
            self._query("DELETE FROM mission_companions "
                        "WHERE date = ? AND time = ? AND aircraft = ? AND squadron = ?", flight)
            self._conn.executemany(
                "INSERT INTO mission_companions (date, time, aircraft, squadron, position, name, companionAircraft) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(*flight, position, *row) for position, row in enumerate(rows)])
        return True
