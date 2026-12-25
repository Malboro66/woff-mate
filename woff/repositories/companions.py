"""Who flew in the player's formation and in the other flights of the squadron, kept because the game overwrites mission.log at the next flight."""
from __future__ import annotations

from collections.abc import Sequence

from ..models import MissionCompanion, OtherAirman, WoFFMission
from .base import BaseRepository


class MissionCompanionRepository(BaseRepository):
    """Companions by date, time, aircraft and squadron of the player's flight.

    mission.log names no career and may be read before the pilot's log, so the
    rows belong to a flight. Whoever reads them looks for the mission.
    """

    def record(self, mission: WoFFMission, companions: Sequence[MissionCompanion],
               others: Sequence[OtherAirman] = ()) -> bool:
        """Keep the newest statement about one flight; False when nothing identifies the flight."""
        # The parser of mission.log keeps the name of the squadron in the sector.
        flight = (mission.date, mission.time, mission.aircraft.strip(), mission.sector.strip())
        if not all(flight[:3]):
            return False
        with self._db.transaction():
            self._replace("mission_companions", "name, companionAircraft", flight,
                          [(airman.name or None, airman.aircraft or None) for airman in companions])
            self._replace("mission_other_airmen", "formation, name, companionAircraft", flight,
                          [(airman.formation, airman.name or None, airman.aircraft or None) for airman in others])
        return True

    def _replace(self, table: str, columns: str, flight: tuple[str, ...],
                 rows: list[tuple[str | None, ...]]) -> None:
        # Reading first keeps a known flight free of the write lock.
        stored = self._fetch_all(
            f"SELECT {columns} FROM {table} "
            "WHERE date = ? AND time = ? AND aircraft = ? AND squadron = ? ORDER BY position", flight)
        if [tuple(row) for row in stored] == rows:
            return
        self._query(f"DELETE FROM {table} WHERE date = ? AND time = ? AND aircraft = ? AND squadron = ?", flight)
        self._conn.executemany(
            f"INSERT INTO {table} (date, time, aircraft, squadron, position, {columns}) "
            f"VALUES (?, ?, ?, ?, ?{', ?' * len(columns.split(', '))})",
            [(*flight, position, *row) for position, row in enumerate(rows)])
