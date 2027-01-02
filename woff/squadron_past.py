"""What a squadron really did in the war, name by name, up to a day.

The game tells only the period of the day, so this record is of the project: docs/squadron-past.md has
the source and the rules. For now it holds one squadron, the French escadrille 112.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

Entry = tuple[str, str]  # A day, or a month when that is all that is known, and what began on it.


@dataclass(frozen=True)
class DatedName:
    """A commander or a base, with the day on which he took over or the squadron arrived."""

    name: str
    since: date
    whole_day: bool


@dataclass(frozen=True)
class Chapter:
    """The squadron under one of its names; ``ends_on`` is absent while it still has it."""

    name: str
    starts_on: date
    whole_start: bool
    ends_on: date | None
    whole_end: bool
    work: str
    commanders: tuple[DatedName, ...]
    bases: tuple[DatedName, ...]


@dataclass(frozen=True)
class SquadronPast:
    chapters: tuple[Chapter, ...]  # The last one is that of the day asked for.
    emblem: str  # The file of the project's own drawing; empty before the squadron had an emblem.
    emblem_text: str
    source: str


@dataclass(frozen=True)
class _Record:
    names: re.Pattern[str]
    chapters: tuple[Entry, ...]
    work: tuple[Entry, ...]
    commanders: tuple[Entry, ...]
    bases: tuple[Entry, ...]
    emblem_since: str
    emblem: str
    emblem_text: str
    source: str


_RECORDS = (
    _Record(
        names=re.compile(r"\besc(?:adrille)?[ .]*(?:(?:VB|N|SPA)?[ .]*112|V[ .]*29)\b", re.IGNORECASE),
        chapters=(("1914-09-01", "V 29"), ("1915-05-15", "VB 112"), ("1916-06-11", "N 112"), ("1917-12", "SPA 112")),
        work=(
            ("1914-09-01", "Two-seaters. Voisin L."),
            ("1914-11", "Two-seaters. Voisin L and LA."),
            ("1915-05-15", "Bombers. Voisin."),
            ("1916-02", "Bombers. Voisin, then Nieuport XIV."),
            ("1916-06-11", "Fighters. Nieuport XI and 16."),
            ("1916-09", "Fighters. Nieuport XI to 21."),
            ("1916-12", "Fighters. Nieuport XI to 24."),
            ("1917-01", "Fighters. Nieuport XI to 24, SPAD VII."),
            ("1917-12", "Fighters. SPAD VII."),
            ("1918-01", "Fighters. SPAD VII and, in 1918, XII and XIII."),
        ),
        commanders=(
            ("1914-09-01", "Cne Alexandre Sourdeau"),
            ("1914-12", "Cne Gaston Ludmann"),
            ("1915-05-17", "Cne Lucien Magnin"),
            ("1915-07-27", "Cne Gaston Ludmann"),
            ("1915-10-26", "Ltt Georges Vincens"),
            ("1917-05-04", "Cne Pierre M\u00e9rat"),
        ),
        bases=(
            ("1914-09", "Bois d'Arcy, Issy, St-Cyr"),
            ("1914-10", "Herlin-le-Sec"),
            ("1915-01-21", "Ferme de Neuville, Bryas"),
            ("1915-05-29", "Croisette"),
            ("1915-10-01", "Matouges"),
            ("1915-11-04", "Plateau de Malz\u00e9ville"),
            ("1916-07-16", "Lemmes"),
            ("1916-09-25", "Chipilly"),
            ("1916-12", "Moreuil"),
            ("1916-12-16", "Grivesnes"),
            ("1917-03-05", "La Cheppe"),
            ("1917-04-12", "La Noblette"),
            ("1917-07-27", "Beauz\u00e9e-sur-Aire"),
            ("1918-01-12", "Chaux"),
            ("1918-03-29", "Thiers"),
            ("1918-04-07", "Bresles"),
            ("1918-04-23", "Auvillers"),
            ("1918-07-06", "Mouchy-le-Ch\u00e2tel"),
            ("1918-09-08", "Vaucouleurs"),
            ("1918-09-25", "Tr\u00e9con"),
            ("1918-10-30", "Les Hautes-Marzelles, Bergnicourt"),
            ("1918-11-01", "Lh\u00e9ry"),
            ("1918-11-10", "Ch\u00e2telet-sur-Retourne"),
        ),
        emblem_since="1916-06-11",
        emblem="esc-112.svg",
        emblem_text="Emblem: two vertical red bands on the fuselage, beside each pilot's own mark.",
        source="Source: Albin Denis, Les escadrilles fran\u00e7aises, albindenis.free.fr",
    ),
)


def _day(text: str) -> date:
    """The day, or the first one of the month."""
    return date.fromisoformat(text if len(text) == 10 else f"{text}-01")


def _within(entries: tuple[Entry, ...], starts_on: date, last: date) -> tuple[DatedName, ...]:
    """Those that began up to ``last``, from the one that was in force when the chapter began."""
    found = [DatedName(name, _day(day), len(day) == 10) for day, name in entries if _day(day) <= last]
    in_force = max((index for index, one in enumerate(found) if one.since <= starts_on), default=0)
    return tuple(found[in_force:])


def squadron_past(name: str, on: date) -> SquadronPast | None:
    """The real history of the squadron with this name, never beyond ``on``; absent for the others."""
    record = next((one for one in _RECORDS if one.names.search(name)), None)
    if record is None or on < _day(record.chapters[0][0]):
        return None
    chapters = []
    for index, (day, title) in enumerate(record.chapters):
        starts_on = _day(day)
        if starts_on > on:
            break
        following = record.chapters[index + 1][0] if index + 1 < len(record.chapters) else ""
        ended = bool(following) and _day(following) <= on
        whole_end = len(following) == 10
        # Of a change known only by its month, the month is all that can be said of the end.
        ends_on = (_day(following) - timedelta(days=1) if whole_end else _day(following)) if ended else None
        last = _day(following) - timedelta(days=1) if ended else on
        chapters.append(Chapter(
            title, starts_on, len(day) == 10, ends_on, whole_end,
            [work for since, work in record.work if _day(since) <= last][-1],
            _within(record.commanders, starts_on, last), _within(record.bases, starts_on, last)))
    worn = _day(record.emblem_since) <= on
    return SquadronPast(tuple(chapters), record.emblem if worn else "", record.emblem_text if worn else "",
                        record.source)
