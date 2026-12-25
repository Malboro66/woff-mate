"""Orders, weather and planned route of a flight, kept because the game overwrites them at the next one."""
from __future__ import annotations

from ..models import FlightPlan, WoFFMission
from .base import BaseRepository


class FlightPlanRepository(BaseRepository):
    """Plans by date, time, aircraft and squadron of the player's flight, like its companions."""

    def record(self, mission: WoFFMission, plan: FlightPlan) -> bool:
        """Keep the newest statement about one flight; False when nothing identifies the flight."""
        flight = (mission.date, mission.time, mission.aircraft.strip(), mission.sector.strip())
        if not all(flight[:3]):
            return False
        route = [(point.kind, point.altitude, point.minutes, point.latitude, point.longitude)
                 for point in plan.route]
        with self._db.transaction():
            # Reading first keeps a known flight free of the write lock.
            known = self._fetch_all(
                "SELECT orders, weather FROM mission_plans "
                "WHERE date = ? AND time = ? AND aircraft = ? AND squadron = ?", flight)
            points = self._fetch_all(
                "SELECT kind, altitude, minutes, latitude, longitude FROM mission_route_points "
                "WHERE date = ? AND time = ? AND aircraft = ? AND squadron = ? ORDER BY position", flight)
            # The weather file is gone once the next flight is prepared. What was read of it stays
            # for the same plan only: the same moment with another plan is another flight.
            same = bool(known) and known[0][0] == (plan.orders or None) and [tuple(row) for row in points] == route
            told = (plan.orders or None, plan.weather or (known[0][1] if same else None))
            if [tuple(row) for row in known] != [told]:
                self._query(
                    "INSERT OR REPLACE INTO mission_plans (date, time, aircraft, squadron, orders, weather) "
                    "VALUES (?, ?, ?, ?, ?, ?)", (*flight, *told))
            if [tuple(row) for row in points] != route:
                self._query("DELETE FROM mission_route_points "
                            "WHERE date = ? AND time = ? AND aircraft = ? AND squadron = ?", flight)
                self._conn.executemany(
                    "INSERT INTO mission_route_points "
                    "(date, time, aircraft, squadron, position, kind, altitude, minutes, latitude, longitude) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [(*flight, position, *point) for position, point in enumerate(route)])
        return True
