"""The insignia of a pilot's rank, each named by its drawing in ``assets/insignia``.

The ranks are the ones that the game gives to British and American pilots. The sources and the gaps
are in docs/rank-insignia.md.
"""
from __future__ import annotations

from datetime import date

from .nation import NationCode, NationService
from .rpg_ranks import RANK_ORDER

_RNAS_STARS_BEGAN = date(1917, 6, 1)  # The order is of June 1917; its day is not known.
_BEFORE_THE_STARS = {"rnas-flight-commander": "rnas-flight-lieutenant",
                     "rnas-squadron-commander": "rnas-squadron-commander-early"}


def _drawings(service: str, prefix: str) -> dict[str, str]:
    return {rank.casefold(): f"{prefix}-{rank.casefold().replace(' ', '-')}"
            for ranks in RANK_ORDER[service] for rank in ranks}


_DRAWINGS = {
    NationCode.GB: _drawings("British RFC and RAF", "rfc") | _drawings("British RNAS", "rnas"),
    NationCode.US: _drawings("American", "usa"),
}


def rank_insignia(nation: str, rank: str, day: date | None) -> str:
    """The drawing of what he wore on ``day``; empty when there is none for his rank.

    No rank is in both British lists, so the rank alone tells the service.
    """
    code = NationService(nation).nation_code
    drawing = _DRAWINGS.get(code, {}).get(rank.strip().casefold(), "") if code is not None else ""
    early = day is not None and day < _RNAS_STARS_BEGAN
    return _BEFORE_THE_STARS.get(drawing, drawing) if early else drawing
