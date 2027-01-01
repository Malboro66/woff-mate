"""The badge and the paper with which a pilot begins his career.

WoFF Mate gives them; the simulator has none. Each is named by its picture in ``assets/items``, and
an empty name is an item that the pilot does not have. The dates and the gaps are explained in
docs/pilot-papers.md.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from .nation import NationCode, NationService
from .pilot_papers import RAF_BEGAN, flew_for_the_navy

_RFC_OFFICERS = ("2nd Lieutenant", "Lieutenant", "Captain", "Major")
_FRENCH_BADGE_BEGAN = date(1916, 9, 1)
_AMERICAN_WINGS_BEGAN = date(1917, 8, 1)
PRUSSIAN, BAVARIAN = "Prussian", "Bavarian"
_BAVARIAN_JASTAS = {16, 23, 32, 34, 35, 76, 77, 78, 79, 80}


@dataclass(frozen=True)
class StartingItems:
    badge: str = ""
    badge_name: str = ""
    paper: str = ""
    paper_name: str = ""


def suggested_kingdom(nation: str, first_rank: str, first_squadron: str) -> str:
    """The kingdom that gave a pilot of the German army his badge, by his first squadron; empty for the others.

    Bavarian units carry a small b: Jasta 16b. The Bavarian Jastas are also known without it.
    """
    if NationService(nation).nation_code is not NationCode.DE or flew_for_the_navy(nation, first_rank):
        return ""
    unit = first_squadron.strip()
    jasta = re.fullmatch(r"(?:royal bavarian )?jasta (\d+)", unit, re.IGNORECASE)
    marked = re.search(r"\d\s?b$", unit) is not None
    return BAVARIAN if marked or jasta is not None and int(jasta[1]) in _BAVARIAN_JASTAS else PRUSSIAN


def starting_items(nation: str, first_rank: str, document: str, joined: date | None, today: date | None,
                   kingdom: str, first_unit: str = "") -> StartingItems:
    """What the pilot has on ``today``; ``document`` is the name of the one that made him a pilot, and
    ``kingdom`` the one of a pilot of the German army."""
    code, naval = NationService(nation).nation_code, flew_for_the_navy(nation, first_rank, first_unit)
    day = today or joined
    if code is NationCode.FR:
        worn = day is not None and day >= _FRENCH_BADGE_BEGAN
        return StartingItems(*(("badge-france", "Military pilot's badge") if worn else ("", "")),
                             "paper-france", document)
    if code is NationCode.BE:
        return StartingItems("badge-belgium", "Military pilot's badge", "paper-belgium", "Pilot's brevet")
    if code is NationCode.US:
        worn = day is not None and day >= _AMERICAN_WINGS_BEGAN
        return StartingItems(*(("badge-usa", "Military Aviator's wings") if worn else ("", "")),
                             "paper-usa", "Aero Club of America certificate")
    if code is NationCode.DE:
        if naval:  # The paper is that of the army.
            return StartingItems("badge-german-navy", "Naval pilot's badge")
        badge = (("badge-bavaria", "Bavarian pilot's badge") if kingdom == BAVARIAN
                 else ("badge-prussia", "Prussian pilot's badge"))
        return StartingItems(*badge, "paper-germany", "Military pilot's certificate")
    if code is NationCode.GB:
        if document.startswith("RAF") or naval and joined is not None and joined >= RAF_BEGAN:
            badge = ("badge-raf", "Royal Air Force badge")
        else:
            badge = (("badge-rnas", "Royal Naval Air Service eagle") if naval
                     else ("badge-rfc", "Royal Flying Corps wings"))
        letter = ("paper-royal-aero-club", "Letter of the Royal Aero Club") if document.startswith("Royal Aero Club") else ()
        # The form is the one for officers, and not every officer without a date trained late enough for it.
        if document == "RFC graduation certificate" and joined is not None and first_rank in _RFC_OFFICERS:
            letter = ("paper-rfc", document)
        return StartingItems(*badge, *letter)
    return StartingItems()
