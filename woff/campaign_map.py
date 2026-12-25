"""The simulator's own map, front line and airfields, read from the installed game on request.

``uires/map`` holds the picture, ``missions/frontlineperiod`` one front line for each period of
the war and ``CampaignData/Targets`` the airfields of each region. Nothing is written, stored or copied.
"""
from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from html import unescape
from pathlib import Path

from .career_views import CampaignMap, FrontLine, MapPlace
from .normalization import normalize_place
from .squadron_history import read_bitmap

log = logging.getLogger("WoFFWatch")

_MAX_PICTURE_BYTES = 64 * 1024 * 1024  # The picture of the installation examined has 50 MB.
_MAX_TEXT_BYTES = 1024 * 1024
_PERIOD = re.compile(r"FrontlinesP4_(\d{4})(?:\+(\d{1,2}) ?Months?)?\.txt", re.IGNORECASE)
_POINT = re.compile(r'<Point\s+Lat="([^"]*)"\s+Lon="([^"]*)"')
_SAME_PLACE = 0.1  # Degrees; two sides may list one airfield that changed hands.
_ON_THE_FIELD = 0.005
_Airfields = dict[str, list[tuple[str, MapPlace]]]


def _text(path: Path) -> str:
    with path.open("rb") as file:
        data = file.read(_MAX_TEXT_BYTES + 1)
    if len(data) > _MAX_TEXT_BYTES:
        raise ValueError("oversized")
    return data.decode("cp1252", errors="replace")


def _place(latitude: str, longitude: str) -> MapPlace | None:
    place = normalize_place(unescape(latitude), unescape(longitude))
    return MapPlace(*place) if place is not None else None


def _close(one: MapPlace, other: MapPlace, within: float = _SAME_PLACE) -> bool:
    return (abs(one.latitude - other.latitude) <= within
            and abs(one.longitude - other.longitude) <= within)


def _airfields_of(path: Path) -> list[tuple[str, MapPlace]]:
    """Names and places. The header counts the records and the lines of each one."""
    lines = [line.strip() for line in _text(path).splitlines()]
    count, size = int(lines[0]), int(lines[1])
    if size < 4 or len(lines) < 2 + count * size:
        raise ValueError("unsupported layout")
    found = []
    for start in range(2, 2 + count * size, size):
        record = lines[start:start + size]
        if record[-1] != "EOR":
            raise ValueError("unsupported layout")
        place = _place(record[2], record[3])
        if place is not None:
            found.append((record[0].casefold(), place))
    return found


class CampaignGeography:
    """Answers where the simulator puts things, for the flights of a career."""

    def __init__(self, campaign_data: Path) -> None:
        self._targets = campaign_data / "Targets"
        game = campaign_data.parent.parent
        self._fronts = game / "missions" / "frontlineperiod"
        self._picture = game / "uires" / "map" / "Map_Background.bmp"
        self._known: _Airfields | None = None
        self._lines: dict[Path, FrontLine] = {}

    def picture(self) -> bytes | None:
        try:
            return read_bitmap(self._picture, _MAX_PICTURE_BYTES)
        except (OSError, ValueError):
            log.warning("campaign-map picture unavailable: unreadable-or-unsupported")
            return None

    def _airfields(self) -> _Airfields:
        """Every airfield by name, with the file that lists it."""
        if self._known is not None:
            return self._known
        known: _Airfields = {}
        complete = True
        try:
            paths = sorted(self._targets.glob("*Airfields*.txt"))
        except OSError:
            paths = []
        for path in paths:
            try:
                for name, place in _airfields_of(path):
                    known.setdefault(name, []).append((path.stem.casefold(), place))
            except (OSError, ValueError, IndexError):
                complete = False
                log.warning("campaign-map airfields skipped: unreadable-or-unsupported")
        if known and complete:
            self._known = known  # Otherwise asked again the next time: a file may only be busy.
        return known

    def _airfield(self, known: _Airfields, name: str, sector: str) -> MapPlace | None:
        """The airfield of that name in the region of the flight; one of another region is never taken for it."""
        places = [place for file, place in known.get(name.strip().casefold(), [])
                  if file.endswith(sector.strip().casefold())]
        if not places or not all(_close(one, places[0]) for one in places):
            return None
        return places[0]

    def _periods(self) -> list[tuple[date, Path]]:
        """The day on which each front line starts, oldest first."""
        periods = []
        try:
            for path in self._fronts.iterdir():
                named = _PERIOD.fullmatch(path.name)
                months = int(named[2] or 0) if named else 0
                if named and months < 12:
                    periods.append((date(int(named[1]), months + 1, 1), path))
        except (OSError, ValueError):
            log.warning("campaign-map front line unavailable: inaccessible-folder")
        return sorted(periods)

    def _front(self, periods: Sequence[tuple[date, Path]], on: date) -> FrontLine | None:
        """The line that the simulator uses on that day; an unreadable one is never replaced by another."""
        since, path = max((period for period in periods if period[0] <= on), default=(None, None))
        if since is None or path is None:
            return None
        if path not in self._lines:
            try:
                written = _text(path)
                points = [_place(*point) for point in _POINT.findall(written)]
                if "</FrontLine>" not in written or len(points) != written.count("<Point"):
                    points = []  # A line with a gap would show a front that never was.
            except (OSError, ValueError):
                points = []
            if len(points) < 2 or None in points:
                log.warning("campaign-map front line skipped: unreadable-or-unsupported")
                return None
            self._lines[path] = FrontLine(since, tuple(point for point in points if point is not None))
        return self._lines[path]

    def complete(self, career: CampaignMap) -> CampaignMap:
        """The same flights with their airfield and the front of their day."""
        known, periods = self._airfields(), self._periods()
        flights = []
        for flight in career.flights:
            airfield, route = self._airfield(known, flight.aerodrome, flight.sector), flight.route
            # The game's route often starts at its first point in the air. One that ends at home started there.
            if (airfield is not None and len(route) > 1 and _close(route[-1], airfield)
                    and not _close(route[0], airfield, _ON_THE_FIELD)):
                route = (airfield, *route)
            flights.append(replace(flight, route=route, airfield=airfield, front=self._front(periods, flight.on)))
        return replace(career, flights=tuple(flights))
