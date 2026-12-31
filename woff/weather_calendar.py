"""The simulator's weather calendar, read from the installed game on request.

``CampaignData/Weather/OFFHistoricalWeather<year>.txt`` splits a year into dated periods, each with a
sentence and how much air activity it allows. All ship with the game and are the same in every campaign.
Nothing is written, stored or copied.
"""
from __future__ import annotations

import logging
from collections.abc import Collection
from datetime import date, timedelta
from pathlib import Path

from .career_views import DaysWithoutFlying

log = logging.getLogger("WoFFWatch")

_MAX_BYTES = 1024 * 1024  # The largest file of the installation examined has 16 KB.
_RECORD_LINES = 12
_CANCELLED = "0"  # The other values, 1 to 3, are days with flights.
_DAY = timedelta(days=1)
_UNSUPPORTED = (OSError, ValueError, IndexError, OverflowError)


def _cancelled_periods(path: Path) -> tuple[DaysWithoutFlying, ...]:
    """The periods without operations; a file that is not whole is refused."""
    with path.open("rb") as file:
        data = file.read(_MAX_BYTES + 1)
    if len(data) > _MAX_BYTES:
        raise ValueError("oversized")
    lines = [line.strip() for line in data.decode("cp1252", errors="replace").splitlines()]
    count, size = int(lines[0]), int(lines[1])
    if size != _RECORD_LINES or count < 0 or len(lines) < 2 + count * size:
        raise ValueError("unsupported layout")
    periods = []
    for start in range(2, 2 + count * size, size):
        record = lines[start:start + size]
        if record[-1] != "EOR":
            raise ValueError("unsupported layout")
        if record[8] == _CANCELLED:
            day, month, year, last_day, last_month, last_year = (int(part) for part in record[:6])
            periods.append(DaysWithoutFlying(
                date(year, month, day), date(last_year, last_month, last_day), record[7]))
    return tuple(periods)


class WeatherCalendar:
    """Answers on which days the simulator cancels all operations."""

    def __init__(self, campaign_data: Path) -> None:
        self._folder = campaign_data / "Weather"
        self._years: dict[int, tuple[DaysWithoutFlying, ...]] = {}

    def _year(self, year: int) -> tuple[DaysWithoutFlying, ...]:
        if year not in self._years:
            try:
                self._years[year] = _cancelled_periods(self._folder / f"OFFHistoricalWeather{year}.txt")
            except FileNotFoundError:
                return ()
            except _UNSUPPORTED:
                # Asked again the next time: a file may only be busy.
                log.warning("weather-calendar year skipped: unreadable-or-unsupported")
                return ()
        return self._years[year]

    def without_flying(self, listed: Collection[date], flown: Collection[date] = (),
                       begins: date | None = None, ends: date | None = None) -> tuple[DaysWithoutFlying, ...]:
        """Cancelled days between the first and the last listed flight, newest first.

        `begins` and `ends`, the days of service, reach before the first flight and after the last one.
        A day with a flight is left out, also with one of `flown`, which the log cannot list.
        """
        if not listed:
            return ()
        start = min([*listed, begins] if begins else listed)
        end = max([*listed, ends] if ends else listed)
        flown = {*listed, *flown}
        found: set[DaysWithoutFlying] = set()
        # A period may begin in the file of the year before.
        for year in range(start.year - 1, end.year + 1):
            for period in self._year(year):
                day, last = max(period.first, start), min(period.last, end)
                since = None
                while day <= last:
                    if day in flown:
                        since = None
                    else:
                        since = since or day
                        if day == last or day + _DAY in flown:
                            found.add(DaysWithoutFlying(since, day, period.weather))
                    day += _DAY
        return tuple(sorted(found, key=lambda days: (days.first, days.last), reverse=True))
