"""Titles and names of the two fictional ground crew of the social RPG.

Sources and doubts are in docs/architecture/rpg-ground-crew.md.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

from .nation import NationCode, NationService, ServiceCode

MECHANIC = "ground-crew:mechanic"
ADJUTANT = "ground-crew:adjutant"
GROUND_CREW = (MECHANIC, ADJUTANT)


@dataclass(frozen=True)
class CrewList:
    mechanic: str
    adjutant: str
    names: tuple[str, ...]


_BRITISH_NAMES = (
    "Arthur Walker", "Thomas Green", "George Wright", "Ernest Hall", "Frederick Wood",
    "Harold Clark", "Albert Roberts", "Herbert Jackson", "Charles Thompson", "Alfred Davies",
)
_FRENCH_NAMES = (
    "Marcel Petit", "Henri Durand", "Louis Moreau", "Joseph Leroy", "Pierre Laurent",
    "Émile Fournier", "Georges Lefebvre", "Lucien Roux", "Paul Bertrand", "Jules Dubois",
)
_GERMAN_NAMES = (
    "Karl Schneider", "Wilhelm Becker", "Heinrich Weber", "Otto Schulz", "Paul Fischer",
    "Ernst Hoffmann", "Hermann Meyer", "Friedrich Wagner", "Walter Schmidt", "Gustav Müller",
)
_AMERICAN_NAMES = (
    "Frank Johnson", "Roy Williams", "Clarence Brown", "Harry Wilson", "Earl Jackson",
    "Walter Clark", "Joseph White", "Ralph Thompson", "Elmer Green", "Howard Wright",
)

FLYING_CORPS = CrewList("Air Mechanic", "Recording Officer", _BRITISH_NAMES)
NAVAL_AIR_SERVICE = CrewList("Air Mechanic", "Squadron Adjutant", _BRITISH_NAMES)
FRENCH = CrewList("Mécanicien", "Squadron Adjutant", _FRENCH_NAMES)
GERMAN = CrewList("Monteur", "Adjutant", _GERMAN_NAMES)
AMERICAN = CrewList("Mechanic", "Squadron Adjutant", _AMERICAN_NAMES)
UNKNOWN_SERVICE = CrewList("Mechanic", "Squadron Adjutant", _BRITISH_NAMES)


def crew_list(nation: str) -> CrewList:
    """The titles and names for the nation or service that the Dossier states."""
    evidence = NationService(nation)
    if evidence.service_code is ServiceCode.RNAS:
        return NAVAL_AIR_SERVICE
    if evidence.service_code is not None:
        return FLYING_CORPS
    if evidence.nation_code in {NationCode.FR, NationCode.BE}:
        return FRENCH
    if evidence.nation_code is NationCode.DE:
        return GERMAN
    if evidence.nation_code is NationCode.US:
        return AMERICAN
    return UNKNOWN_SERVICE


def _words(name: str) -> frozenset[str]:
    letters = (
        letter for letter in unicodedata.normalize("NFKD", name)
        if not unicodedata.combining(letter)
    )
    return frozenset(re.findall(r"\w+", "".join(letters).casefold()))


def free_names(names: Iterable[str], taken: Iterable[str]) -> tuple[str, ...]:
    """The names that nobody has, whatever the order, the accents or a rank before them."""
    used = [_words(name) for name in taken]
    return tuple(name for name in names if not any(_words(name) <= words for words in used))
