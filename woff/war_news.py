"""The game's own newspaper, read from the installed game on request.

``CampaignData/News/News<year>.txt`` holds dated stories in plain text, at most one for each day of the
war, and ``News/Pictures`` their photographs. The stories are the same for every nation; only the page
of the paper, ``News/<Country>/<Country>.jpg``, changes. Nothing is written, stored or copied.
"""
from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from datetime import date, timedelta
from pathlib import Path

from .career_views import AcePilot, FallenAirman, Masthead, NewsStory, WarWeek
from .nation import NationCode, NationService
from .squadron_history import (
    SquadronHistory,
    read_bitmap,
    read_day,
    read_photograph,
    read_records,
)

log = logging.getLogger("WoFFWatch")

_FIRST_DAY = date(1914, 6, 1)  # Of the earliest story, a Monday.
_STORY_LINES = 9
_PICTURE = re.compile(r"[\w' ().&-]+\.(jpg|bmp)", re.IGNORECASE)  # The name comes from file content: never a path.
_UNREADABLE = (OSError, ValueError, IndexError, OverflowError)
# Each page has the name of the paper elsewhere; these are its left, top, right and bottom edges, as
# shares of the page. The advertisements around the name stay out.
_MASTHEADS = {
    NationCode.GB: ("Britain", (0.255, 0.084, 0.581, 0.157)),
    NationCode.FR: ("France", (0.257, 0.084, 0.581, 0.160)),
    NationCode.DE: ("Germany", (0.255, 0.045, 0.579, 0.176)),
    NationCode.BE: ("Belgium", (0.205, 0.070, 0.628, 0.131)),
}


class WarNews:
    """Answers what the game's newspaper says between two days."""

    def __init__(self, campaign_data: Path) -> None:
        self._folder = campaign_data / "News"
        self._years: dict[int, list[list[str]]] = {}

    def stories(self, first: date, last: date) -> tuple[NewsStory, ...] | None:
        """Oldest first; None when a file of these days cannot be read."""
        found: list[NewsStory] = []
        for year in range(first.year, last.year + 1):
            try:
                if year not in self._years:
                    self._years[year] = read_records(self._folder / f"News{year}.txt", _STORY_LINES)
            except _UNREADABLE:
                log.warning("war-news unavailable: unreadable-or-unsupported")
                return None
            for record in self._years[year]:
                try:
                    day = read_day(record[:3])
                except _UNREADABLE:
                    continue  # One bad date hides its own story only.
                if first <= day <= last:
                    found.append(NewsStory(day, " ".join(record[4].split()), " ".join(record[5].split()),
                                           self._picture(record[6].strip())))
        return tuple(sorted(found, key=lambda story: story.day))

    def week(self, pilot: AcePilot, companions: Sequence[FallenAirman], history: SquadronHistory,
             starts_on: date | None) -> WarWeek:
        """The week from that Monday on, never past the day of the career; the newest one without a day."""
        newest = pilot.on - timedelta(days=pilot.on.weekday())
        monday = min(starts_on or newest, newest)
        until = min(monday + timedelta(days=6), pilot.on)
        code = NationService(pilot.nation).nation_code
        return WarWeek(
            monday, until, "" if code is None else "German" if code is NationCode.DE else "Allied",
            self._masthead(code), self.stories(monday, until),
            history.fallen(code, monday, until) if code is not None else (),
            tuple(airman for airman in companions if monday <= airman.died_on <= until),
            monday > _FIRST_DAY, monday < newest, pilot.fallen)

    def _picture(self, name: str) -> bytes | None:
        if not _PICTURE.fullmatch(name):
            return None  # Some stories have none.
        path = self._folder / "Pictures" / name
        try:
            if not path.is_file():
                return None
            return (read_bitmap if path.suffix.casefold() == ".bmp" else read_photograph)(path)
        except _UNREADABLE:
            log.warning("war-news picture skipped: unreadable-or-unsupported")
            return None

    def _masthead(self, code: NationCode | None) -> Masthead | None:
        """The name of the nation's paper; the game has none for the United States."""
        if code is None or code not in _MASTHEADS:
            return None
        country, edges = _MASTHEADS[code]
        try:
            return Masthead(read_photograph(self._folder / country / f"{country}.jpg"), edges)
        except _UNREADABLE:
            log.warning("war-news masthead skipped: unreadable-or-unsupported")
            return None
