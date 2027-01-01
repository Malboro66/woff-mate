"""The medals of the best known historical aces, with the day of each.

The game lists none for them, so this list is of the project: docs/ace-medals.md has the sources and
the rules. A medal is named as the game names its picture, without accents. One whose day no source
states is left out, never guessed.
"""
from __future__ import annotations

from calendar import monthrange
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class AceMedal:
    """A medal of a historical ace, with its day; the last of the month when only the month is known."""

    name: str
    day: date
    whole_day: bool


_BLUE_MAX = "Orden Pour le Merite"
_HOHENZOLLERN = "Kreuz der Ritter des Koniglichen Hausordens von Hohenzollern"
_IRON_CROSS_1 = "Eisernes Kreuz 1 Klasse"
_IRON_CROSS_2 = "Eisernes Kreuz 2 Klasse"
_ST_HENRY = "Militar St Heinrich-Orden"
_MILITARY_MEDAL = "Medaille Militaire"
_KNIGHT = "Chevalier de la Legion d'Honneur"
_OFFICER = "Officier de la Legion d'Honneur"
_DSO = "Distinguished Service Order"
_MC = "Military Cross"
_VC = "Victoria Cross"
_DSC = "Distinguished Service Cross"
_DFC = "Distinguished Flying Cross"
_BAR, _SECOND_BAR = " with the 1st bar", " with the 2nd bar"

# By the identifier and the surname in the game's files. A day, or a month when that is all that is known.
_MEDALS: dict[tuple[str, str], tuple[tuple[str, str], ...]] = {
    ("GermanAce01", "Richthofen"): (
        ("1914-09-23", _IRON_CROSS_2),
        ("1916-04-10", _IRON_CROSS_1),
        ("1916-11-11", _HOHENZOLLERN),
        ("1917-01-12", _BLUE_MAX),
        ("1917-04-16", _ST_HENRY),
        ("1918-04-02", "Roter Adler-Orden 3 Klasse mit Krone und Schwertern"),
    ),
    ("GermanAce02", "Udet"): (
        ("1918-04", _BLUE_MAX),
    ),
    ("GermanAce03", "Lowenhardt"): (
        ("1914-10-30", _IRON_CROSS_2),
        ("1918-05-11", _HOHENZOLLERN),
        ("1918-05-31", _BLUE_MAX),
    ),
    ("GermanAce04", "Jacobs"): (
        ("1917-08", _HOHENZOLLERN),
        ("1918-07", _BLUE_MAX),
    ),
    ("GermanAce05", "Voss"): (
        ("1916-12-19", _IRON_CROSS_1),
        ("1917-03-17", _HOHENZOLLERN),
        ("1917-04-08", _BLUE_MAX),
    ),
    ("GermanAce07", "Berthold"): (
        ("1914-09-13", _IRON_CROSS_2),
        ("1914-10-04", _IRON_CROSS_1),
        ("1916-04-15", _ST_HENRY),
        ("1916-08-27", _HOHENZOLLERN),
        ("1916-10-12", _BLUE_MAX),
    ),
    ("GermanAce10", "Boelcke"): (
        ("1914-10", _IRON_CROSS_2),
        ("1915-02", _IRON_CROSS_1),
        ("1915-11-01", _HOHENZOLLERN),
        ("1916-01-12", _BLUE_MAX),
    ),
    ("GermanAce12", "Richthofen"): (
        ("1914-10", _IRON_CROSS_2),
        ("1916-12", _IRON_CROSS_1),
        ("1917-05-10", _HOHENZOLLERN),
        ("1917-05-14", _BLUE_MAX),
    ),
    ("GermanAce13", "Gontermann"): (
        ("1916-01-27", _IRON_CROSS_2),
        ("1917-03-05", _IRON_CROSS_1),
        ("1917-05-06", _HOHENZOLLERN),
        ("1917-05-12", _BLUE_MAX),
    ),
    ("GermanAce21", "Schleich"): (
        ("1917-12", _BLUE_MAX),
    ),
    ("GermanAce26", "Wolff"): (
        ("1917-04-26", _HOHENZOLLERN),
        ("1917-05-04", _BLUE_MAX),
    ),
    ("GermanAce34", "Schafer"): (
        ("1914-09", _IRON_CROSS_2),
        ("1917-04", _BLUE_MAX),
    ),
    ("GermanAce53", "Bohme"): (
        ("1917-03-12", _HOHENZOLLERN),
        ("1917-11-24", _BLUE_MAX),
    ),
    ("GermanAce56", "Goring"): (
        ("1914-09-15", _IRON_CROSS_2),
        ("1915-03-22", _IRON_CROSS_1),
        ("1918-06-02", _BLUE_MAX),
    ),
    ("GermanAce69", "Frankl"): (
        ("1916-08-12", _BLUE_MAX),
    ),
    ("GermanAce78", "Wintgens"): (
        ("1916-07-01", _BLUE_MAX),
    ),
    ("GermanAce86", "Immelmann"): (
        ("1915-06-03", _IRON_CROSS_2),
        ("1915-08-01", _IRON_CROSS_1),
        ("1915-09-21", _ST_HENRY),
        ("1915-11", _HOHENZOLLERN),
        ("1916-01-12", _BLUE_MAX),
    ),
    ("GermanAce99", "Dossenbach"): (
        ("1916-11-11", _BLUE_MAX),
    ),
    ("GermanAce116", "Buddecke"): (
        ("1916-04-14", _BLUE_MAX),
    ),
    ("GermanAce134", "Hohndorf"): (
        ("1916-07-20", _BLUE_MAX),
    ),
    ("GermanAce163", "Berr"): (
        ("1916-12-04", _BLUE_MAX),
    ),
    ("GermanAce171", "Mulzer"): (
        ("1916-07-08", _BLUE_MAX),
    ),
    ("GermanAce178", "Althaus"): (
        ("1916-07-21", _BLUE_MAX),
    ),
    ("GermanAce180", "Leffers"): (
        ("1916-11-05", _BLUE_MAX),
    ),
    ("GermanAce200", "Parschau"): (
        ("1916-07-10", _BLUE_MAX),
    ),
    ("FrenchAce01", "Fonck"): (
        ("1916-08", _MILITARY_MEDAL),
        ("1917-12", _KNIGHT),
    ),
    ("FrenchAce02", "Guynemer"): (
        ("1915-07-21", _MILITARY_MEDAL),
        ("1915-12-24", _KNIGHT),
        ("1917-06-11", _OFFICER),
    ),
    ("FrenchAce03", "Nungesser"): (
        ("1915-12-04", _KNIGHT),
        ("1918-06-06", _OFFICER),
    ),
    ("FrenchAce09", "Dorme"): (
        ("1916-08-04", _MILITARY_MEDAL),
        ("1916-10-18", _KNIGHT),
    ),
    ("FrenchAce37", "Navarre"): (
        ("1915-04-06", _MILITARY_MEDAL),
        ("1915-08-02", _KNIGHT),
    ),
    ("BritishAce01", "Bishop"): (
        ("1917-05-26", _MC),
        ("1917-06-18", _DSO),
        ("1917-08-10", _VC),
        ("1918-01-09", _DSO + _BAR),
        ("1918-08-03", _DFC),
    ),
    ("BritishAce02", "Collishaw"): (
        ("1917-07-20", _DSC),
        ("1917-08-11", _DSO),
        ("1918-08-03", _DFC),
        ("1918-09-21", _DSO + _BAR),
    ),
    ("BritishAce03", "Mannock"): (
        ("1917-09-17", _MC),
        ("1917-10-18", _MC + _BAR),
        ("1918-05-09", _DSO),
        ("1918-05-29", _DSO + _BAR),
        ("1918-08-03", _DSO + _SECOND_BAR),
        ("1919-07-18", _VC),
    ),
    ("BritishAce04", "McCudden"): (
        ("1916-01-21", "Croix de Guerre"),
        ("1917-03-12", _MC),
        ("1917-10-06", _MC + _BAR),
        ("1917-12", _DSO),
        ("1917-12", _DSO + _BAR),
        ("1918-04-02", _VC),
    ),
    ("BritishAce05", "Beauchamp Proctor"): (
        ("1918-06-22", _MC),
        ("1918-08-03", _DFC),
        ("1918-09-16", _MC + _BAR),
        ("1918-11-02", _DSO),
        ("1918-11-30", _VC),
    ),
    ("BritishAce08", "Little"): (
        ("1917-02-16", _DSC),
        ("1917-06-29", _DSC + _BAR),
        ("1917-07-11", "Croix de Guerre"),
        ("1917-08-11", _DSO),
        ("1917-09-14", _DSO + _BAR),
    ),
    ("BritishAce10", "Ball"): (
        ("1916-07-25", _MC),
        ("1916-09-26", _DSO),
        ("1916-09-26", _DSO + _BAR),
        ("1916-11-25", _DSO + _SECOND_BAR),
        ("1917-06-08", _VC),
    ),
    ("BritishAce46", "Rhys Davids"): (
        ("1917-07-18", _MC),
        ("1917-09-17", _MC + _BAR),
        ("1918-03-18", _DSO),
    ),
    ("BritishAce251", "Hawker"): (
        ("1915-05-08", _DSO),
        ("1915-08-24", _VC),
    ),
}


def medals_of(identifier: str, surname: str, on: date) -> tuple[AceMedal, ...]:
    """What this ace had received by that day, oldest first; empty for a man who is not in the list."""
    medals = (_medal(day, name) for day, name in _MEDALS.get((identifier, surname), ()))
    return tuple(medal for medal in medals if medal.day <= on)


def _medal(day: str, name: str) -> AceMedal:
    if len(day) == len("1916-01"):
        # Known by its month: it is shown only when the month is over.
        year, month = map(int, day.split("-"))
        return AceMedal(name, date(year, month, monthrange(year, month)[1]), False)
    return AceMedal(name, date.fromisoformat(day), True)
