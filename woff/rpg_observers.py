"""The observers of a two-seater squadron, as characters of the social RPG.

Implements "Observers" of docs/architecture/rpg-encounters.md. The Dossier lists them apart
from the pilots, and also in squadrons that fly single-seaters.
"""
from __future__ import annotations

import re
from collections.abc import Iterable

OBSERVER_COMPANION = "observer"

# Every aircraft of the game with a gun for an observer, except the airships: the name on
# screen and the code of the game. A few variants of these names have one seat only.
_TWO_SEATERS = (
    "Aviatik BI", "Aviatik BII", "Aviatik CI", "Breguet 14 A2", "Bristol F2b", "Caudron G4",
    "DFW C.V.", "Airco DH.4", "DH4", "F.E.2b", "Gotha GIV", "Morane Saulnier 'L'", "Morane_L",
    "Nieuport 12", "Pfalz AI", "B.E.2c", "RAF_BE2c", "B.E.2c Early", "RAF_BE2c_Early", "R.E.8",
    "Re", "Roland CII", "Rumpler CIV", "Sopwith Strutter", "Hannover C.LIII", "hannover",
)


def _plain(aircraft: str) -> str:
    return re.sub(r"[^a-z0-9]", "", aircraft.casefold())


_PLAIN_TWO_SEATERS = frozenset(map(_plain, _TWO_SEATERS))


def is_two_seater(aircraft: str) -> bool:
    return _plain(aircraft) in _PLAIN_TWO_SEATERS


def flies_two_seaters(missions: Iterable[tuple[str, ...]], day: str) -> bool:
    """Whether the last mission of the pilot up to a date was in a two-seater.

    ``missions`` are the keys of his missions: date, time and aircraft. That his squadron
    flies what he flies is a deduction. A mission without a stated aircraft says nothing.
    """
    last = max((key for key in missions if "" < key[0] <= day and key[2]), default=None)
    return last is not None and is_two_seater(last[2])


def first_two_seater(missions: Iterable[tuple[str, ...]], start: str) -> str:
    """The first date, from ``start`` on, when the pilot flies a two-seater, or nothing."""
    keys = list(missions)
    if flies_two_seaters(keys, start):
        return start
    return min((key[0] for key in keys if key[0] > start and is_two_seater(key[2])), default="")
