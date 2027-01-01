"""Order of the ranks that the game writes, used only to recognize a promotion.

Sources and doubts are in docs/architecture/rpg-rank-order.md.
"""
from __future__ import annotations

# Lowest first. Ranks in one group are equal. The names are the exact words of
# the game's rank lists, as in parsers/dossier_parser.py.
RANK_ORDER: dict[str, tuple[tuple[str, ...], ...]] = {
    "British RFC and RAF": (
        ("Sergeant",), ("2nd Lieutenant",), ("Lieutenant",), ("Captain",), ("Major",),
    ),
    "British RNAS": (
        ("Flight Sub-Lieutenant",), ("Flight Lieutenant",), ("Flight Commander",),
        ("Squadron Commander",),
    ),
    "French": (
        ("Caporal",), ("Sergent",), ("Adjutant",), ("Sous Lieutenant",), ("Lieutenant",),
        ("Capitaine",),
    ),
    "Belgian": (
        ("Caporal",), ("Sergent",), ("Adjudant",), ("Sous Lieutenant",), ("1.eme Lieutenant",),
        ("Capitaine",),
    ),
    "German": (
        ("Gefreiter",), ("Unteroffizier",), ("Vizefeldwebel",), ("Feldwebel",),
        ("Leutnant",), ("Oberleutnant",), ("Hauptmann", "Rittmeister"),
    ),
    "German naval": (
        ("Flugmaat",), ("Oberflugmaat",), ("Vizeflugmeister",), ("Flugmeister",),
        ("Oberflugmeister",), ("Leutnant zur See",), ("Oberleutnant zur See",),
    ),
    "American": (
        ("2nd Lieutenant",), ("1st Lieutenant",), ("Captain",), ("Major",), ("Lt Colonel",),
    ),
}

_LEVELS = [
    {rank.casefold(): level for level, ranks in enumerate(order) for rank in ranks}
    for order in RANK_ORDER.values()
]


def is_promotion(before: str, after: str) -> bool:
    """Whether some service lists both ranks, with the second one higher.

    The service itself is not needed: no two lists disagree about a pair of ranks.
    Ranks that no single list holds together, such as RNAS and RAF ones, cannot be
    compared, so a change between them is not a promotion.
    """
    old, new = before.strip().casefold(), after.strip().casefold()
    return any(
        old in levels and new in levels and levels[old] < levels[new] for levels in _LEVELS
    )
