"""The days on which the campaign stood, from the simulator's own log, ``Logs/OFFLog.txt``.

The log starts again with the game, so it only tells about the last session.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

from ..normalization import normalize_date

log = logging.getLogger("WoFFWatch")

CAMPAIGN_LOG = "OFFLog.txt"
_MAX_BYTES = 32 * 1024 * 1024
_FOLDERS_UP = 6  # From CampaignData\Pilots to the folder that also holds Logs.
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_STANDS = re.compile(
    r"^--Campaign Player Stats: (\S.*?)(?: in \S.*?)? Date: (\d{1,2}) ([A-Za-z]{3,9})\.? (\d{4})(?: |$)", re.MULTILINE)

Steps = dict[tuple[str, str], frozenset[str]]
"""For a squadron, as the log names it in lower case, and a day: the days that came next."""


def campaign_steps(data: bytes) -> Steps:
    """Where the campaign of each squadron went from each day. More than one answer means that it was played twice."""
    found: dict[tuple[str, str], set[str]] = {}
    stood: dict[str, str] = {}
    for squadron, number, month, year in _STANDS.findall(data.decode("cp1252", errors="replace").replace("\r", "")):
        name = month[:3].casefold()
        day = normalize_date(f"{number}/{_MONTHS.index(name) + 1}/{year}") if name in _MONTHS else ""
        if not day:
            continue
        unit = squadron.strip().casefold()
        before, stood[unit] = stood.get(unit, day), day
        if before < day:  # Going back is another career, or the same one begun again.
            found.setdefault((unit, before), set()).add(day)
    return {key: frozenset(days) for key, days in found.items()}


def steps_beside(dossier: str) -> Steps:
    """The steps of the log that belongs to the same game as this Dossier; none if it cannot be read."""
    for folder in list(Path(dossier).parents)[:_FOLDERS_UP]:
        source = folder / "Logs" / CAMPAIGN_LOG
        try:
            if source.is_file():
                with source.open("rb") as file:
                    data = file.read(_MAX_BYTES + 1)
                return campaign_steps(data) if len(data) <= _MAX_BYTES else {}
        except OSError:
            log.debug("Campaign log not read: category=unreadable")
            return {}
    return {}
