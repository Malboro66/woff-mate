"""The insignia of a rank, each named by its drawing in ``assets/insignia``.

The ranks are the ones that the game gives to pilots, and those of its historical pilots. The sources and the gaps are in
docs/rank-insignia.md.
"""
from __future__ import annotations

import re
from datetime import date

from .nation import NationCode, NationService
from .rpg_ranks import RANK_ORDER

_RNAS_STARS_BEGAN = date(1917, 6, 1)  # The order is of June 1917; its day is not known.
_BEFORE_THE_STARS = {"rnas-flight-commander": "rnas-flight-lieutenant",
                     "rnas-squadron-commander": "rnas-squadron-commander-early"}

# "Leutnant d R", "Leutnant d R d MI": an officer of the German reserve or Landwehr wore the insignia of his rank.
_RESERVE = re.compile(r" d\.? ?[rl]\b.*")


def _drawings(service: str, prefix: str) -> dict[str, str]:
    return {rank.casefold(): f"{prefix}-{rank.casefold().replace(' ', '-').replace('.', '')}"
            for ranks in RANK_ORDER[service] for rank in ranks}


_DRAWINGS = {
    NationCode.GB: _drawings("British RFC and RAF", "rfc") | _drawings("British RNAS", "rnas") | {
        "second lieutenant": "rfc-2nd-lieutenant", "flight sergeant": "rfc-flight-sergeant",
        "lieutenant colonel": "rfc-lieutenant-colonel", "colonel": "rfc-colonel"},
    # The file of the aces has "2nd Lieutenant" too, so its "Lieutenant" is read as the 1st.
    NationCode.US: _drawings("American", "usa") | {
        "lieutenant": "usa-1st-lieutenant", "first lieutenant": "usa-1st-lieutenant",
        "lieutenant colonel": "usa-lt-colonel"},
    NationCode.FR: _drawings("French", "fra") | {
        "brigadier": "fra-caporal", "marechal-des-logis": "fra-sergent", "adjudant": "fra-adjutant",
        "adjudant chef": "fra-adjudant-chef", "adjudant-chef": "fra-adjudant-chef", "aspirant": "fra-aspirant",
        "chef de bataillon": "fra-commandant", "chef d'escadron": "fra-commandant",
        "chef d'escadrons": "fra-commandant"},
    NationCode.BE: _drawings("Belgian", "bel"),
    NationCode.DE: _drawings("German", "ger") | _drawings("German naval", "ger") | {
        "rittmeister": "ger-hauptmann", "sergeant": "ger-sergeant",
        "offizierstellvertreter": "ger-offizierstellvertreter", "flugobermaat": "ger-oberflugmaat",
        "oberleutenant": "ger-oberleutnant"},  # The last one is a misspelling of the game.
}


def rank_insignia(nation: str, rank: str, day: date | None) -> str:
    """The drawing of what he wore on ``day``; empty when there is none for his rank.

    No rank is in both lists of a nation with two services, so the rank alone tells the service.
    """
    code = NationService(nation).nation_code
    drawing = _DRAWINGS.get(code, {}).get(_RESERVE.sub("", rank.strip().casefold()), "") if code is not None else ""
    early = day is not None and day < _RNAS_STARS_BEGAN
    return _BEFORE_THE_STARS.get(drawing, drawing) if early else drawing
