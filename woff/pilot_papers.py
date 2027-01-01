"""The document that made a man a pilot, as his nation gave it.

France, the Royal Aero Club and the Royal Flying Corps numbered theirs in one sequence, so a
number can be worked out from the day. The points are real documents; their sources are in
docs/pilot-papers.md. Where no number is known, none is invented.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from hashlib import sha256
from itertools import pairwise

from .nation import NationCode, NationService, ServiceCode
from .normalization import normalize_date
from .rpg_ranks import RANK_ORDER


@dataclass(frozen=True)
class Document:
    """What the document is called, and the word that stands for a number when it has none."""

    name: str
    word: str
    number: str
    date: str  # As it is shown: a day, or only a month where nothing better is known.
    series: str = ""  # The register that numbered it, if one did.

    def number_on(self, written: str) -> str:
        """The number that fits a date in the player's words; empty when none is known for it."""
        read = read_day(written)
        return _number(self.series, read[0]) if read is not None else ""


def read_day(written: str) -> tuple[date, bool] | None:
    """A date in the player's words, and whether it names the day; a month alone stands for its middle."""
    written = re.sub(r"\bSept\b", "Sep", written)
    month_only = re.fullmatch(r"\s*([^\W\d]+)[.,]?\s+(\d{4})\s*", written)
    day = normalize_date(f"15 {month_only[1]} {month_only[2]}" if month_only else written)
    return (date.fromisoformat(day), month_only is None) if day else None


def _points(*known: tuple[str, int]) -> tuple[tuple[date, int], ...]:
    return tuple((date.fromisoformat(day), number) for day, number in known)


SERIES: dict[str, tuple[tuple[date, int], ...]] = {
    "France": _points(
        ("1914-04-03", 453), ("1915-02-27", 700), ("1915-04-21", 846), ("1915-05-24", 968), ("1915-06-08", 1165),
        ("1915-08-31", 1481), ("1915-11-28", 2018), ("1915-12-14", 2078), ("1916-01-20", 2289), ("1916-03-06", 2827),
        ("1916-03-17", 2996), ("1916-05-19", 3462), ("1916-07-12", 3907), ("1916-08-08", 4190), ("1916-08-20", 4267),
        ("1916-09-23", 4584), ("1916-10-11", 4741), ("1916-11-23", 4960), ("1916-12-15", 5041), ("1917-01-26", 5254),
        ("1917-02-28", 5484), ("1917-03-18", 5726), ("1917-04-13", 5922), ("1917-05-09", 6294), ("1917-05-21", 6474),
        ("1917-06-09", 6889), ("1917-07-09", 7370), ("1917-08-17", 7961), ("1917-09-11", 8536), ("1917-09-26", 8938),
        ("1917-10-10", 9286), ("1917-10-24", 9514), ("1917-11-10", 9824), ("1917-12-25", 10677), ("1918-02-12", 11519),
        ("1918-03-06", 11911), ("1918-03-24", 12509), ("1918-05-14", 13338), ("1918-06-24", 14191),
        ("1918-09-10", 15829), ("1918-10-30", 16802)),
    "Royal Aero Club": _points(
        ("1915-06-04", 1304), ("1915-10-08", 1869), ("1916-01-16", 2287), ("1916-03-09", 2551), ("1916-04-16", 2745),
        ("1916-06-21", 3109), ("1916-11-28", 3895), ("1916-12-06", 3950)),
    "Royal Flying Corps": _points(("1916-05-18", 1255), ("1916-06-23", 1516), ("1917-06-26", 5321)),
}
# From the document to the squadron, in days: the shortest, and how much longer it may be. Pilots of the
# Royal Flying Corps had already trained on the types of the front when they graduated.
_AFTER, _SPREAD = 75, 31
_AFTER_GRADUATION, _GRADUATION_SPREAD = 28, 15
_GRADUATION_BEGAN = SERIES["Royal Flying Corps"][0][0]
RAF_BEGAN = date(1918, 4, 1)
_AVIATOR_RATING_BEGAN = date(1917, 6, 3)
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_BRITISH_NAVY, _GERMAN_NAVY = ({rank.casefold() for ranks in RANK_ORDER[navy] for rank in ranks}
                               for navy in ("British RNAS", "German naval"))
_NAVAL_UNIT = re.compile(r"\bRNAS\b|^(?:Defence|War) Flight\b", re.IGNORECASE)


def _number(series: str, day: date) -> str:
    for (before, low), (after, high) in pairwise(SERIES.get(series, ())):
        if before <= day <= after:
            return str(low + round((high - low) * (day - before).days / (after - before).days))
    return ""


def _month(day: date) -> str:
    return f"{_MONTHS[day.month - 1]} {day.year}"


def _day(day: date) -> str:
    return f"{day.day} {_month(day)}"


def flew_for_the_navy(nation: str, first_rank: str, first_unit: str = "") -> bool:
    """By the rank, or by the unit: the RNAS flights that defended Britain hold army ranks in the game."""
    service, rank = NationService(nation), first_rank.strip().casefold()
    if service.nation_code is NationCode.GB:
        return service.service_code is ServiceCode.RNAS or rank.startswith("flight ") or rank in _BRITISH_NAVY \
            or _NAVAL_UNIT.search(first_unit) is not None
    return service.nation_code is NationCode.DE and rank in _GERMAN_NAVY


def suggested_document(nation: str, first_rank: str, joined: date | None, career: str,
                       first_unit: str = "") -> Document | None:
    """The document of a pilot who joined his squadron on that day, the same at every reading.

    ``first_rank`` is the rank with which he came. None when no document is known for him.
    """
    service = NationService(nation)
    # Two numbers that belong to this career, so that two pilots of one day do not share a document.
    drawn = sha256(career.encode()).digest()
    day = joined - timedelta(days=_AFTER + drawn[0] % _SPREAD) if joined is not None else None
    rank = first_rank.strip().casefold()
    if service.nation_code is NationCode.GB:
        return _british(flew_for_the_navy(nation, first_rank, first_unit), rank == "sergeant", day, joined, drawn[1])
    if service.nation_code is NationCode.FR:
        return Document("Military pilot's brevet", "Granted", _number("France", day) if day else "",
                        _day(day) if day else "", "France")
    month = _month(day) if day else ""
    if service.nation_code is NationCode.DE:
        return Document("Naval pilot's badge" if flew_for_the_navy(nation, first_rank) else "Military pilot's badge",
                        "Awarded", "", month)
    if service.nation_code is NationCode.BE:
        return Document("Military pilot's brevet", "Granted", "", month)
    if service.nation_code is NationCode.US and (day is None or day >= _AVIATOR_RATING_BEGAN):
        return Document("Reserve Military Aviator", "Rated", "", month)
    return None


def _british(naval: bool, sergeant: bool, day: date | None, joined: date | None, drawn: int) -> Document:
    graduated = joined - timedelta(days=_AFTER_GRADUATION + drawn % _GRADUATION_SPREAD) if joined else None
    if naval or (graduated is not None and graduated < _GRADUATION_BEGAN):
        return Document("Royal Aero Club certificate", "Awarded", _number("Royal Aero Club", day) if day else "",
                        _day(day) if day else "", "Royal Aero Club")
    force = "RAF" if graduated is not None and graduated >= RAF_BEGAN else "RFC"
    # The sergeants had a series of their own, of which only one number is known.
    series = "" if sergeant else "Royal Flying Corps"
    number = _number(series, graduated) if graduated else ""
    return Document(f"{force} {'flying' if sergeant else 'graduation'} certificate", "Awarded", number,
                    _day(graduated) if graduated else "", series)
