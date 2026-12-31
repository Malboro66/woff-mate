"""The days on which the campaign stood, from the simulator's own log, ``Logs/OFFLog.txt``.

The log starts again with the game, so it only tells about the last session.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

from ..normalization import normalize_date

log = logging.getLogger("WoFFWatch")

CAMPAIGN_LOG = "OFFLog.txt"
_MAX_BYTES = 32 * 1024 * 1024
_FOLDERS_UP = 6  # From CampaignData\Pilots to the folder that also holds Logs.
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_LINES = re.compile(
    r"^--Campaign(?:: (Entering) State| Player Stats: (\S.*?)(?: in \S.*?)? "
    r"Date: (\d{1,2}) ([A-Za-z]{3,9})\.? (\d{4})(?: |$))", re.MULTILINE)


@dataclass(frozen=True)
class CampaignRun:
    """One time that a career was played: its squadron, as the log names it, and the days it stood on, in order."""

    squadron: str
    days: tuple[str, ...]


def campaign_runs(data: bytes) -> tuple[CampaignRun, ...]:
    """The careers played since the game started. The log does not say which career each one was."""
    runs: list[tuple[str, list[str]]] = []
    entered = True
    for entering, squadron, number, month, year in _LINES.findall(
            data.decode("cp1252", errors="replace").replace("\r", "")):
        if entering:
            entered = True
            continue
        name = month[:3].casefold()
        day = normalize_date(f"{number}/{_MONTHS.index(name) + 1}/{year}") if name in _MONTHS else ""
        if not day:
            continue
        unit = squadron.strip()
        if entered or runs[-1][0] != unit or day < runs[-1][1][-1]:
            runs.append((unit, []))
            entered = False
        if day not in runs[-1][1][-1:]:
            runs[-1][1].append(day)
    return tuple(CampaignRun(unit, tuple(days)) for unit, days in runs)


def day_after(runs: tuple[CampaignRun, ...], squadron: str, first: str, today: str) -> str | None:
    """The day that followed `first` in the career that also stood on `today`, or None when in doubt."""
    found = {after for run in runs if run.squadron.casefold() == squadron.casefold() and today in run.days
             for before, after in zip(run.days, run.days[1:]) if before == first and after <= today}
    return found.pop() if len(found) == 1 else None


def runs_beside(dossier: str) -> tuple[CampaignRun, ...]:
    """The careers in the log of the same game as this Dossier; none if it cannot be read."""
    for folder in list(Path(dossier).parents)[:_FOLDERS_UP]:
        source = folder / "Logs" / CAMPAIGN_LOG
        try:
            if source.is_file():
                with source.open("rb") as file:
                    data = file.read(_MAX_BYTES + 1)
                return campaign_runs(data) if len(data) <= _MAX_BYTES else ()
        except OSError:
            log.debug("Campaign log not read: category=unreadable")
            return ()
    return ()
