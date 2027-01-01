"""Companions of the social RPG: who they are, Personality and Familiarity.

Implements the first part of docs/architecture/rpg-character-social-state.md. What
events change, such as Values and Regard, is in rpg_social.py.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import combinations

from .rpg_events import GROUND_CREW, Event, career_events
from .rpg_observers import OBSERVER_COMPANION
from .rpg_outcomes import died

# The descriptors of each dimension when it is low and when it is high.
DESCRIPTORS = {
    "sociability": ("Reserved", "Outgoing"),
    "warmth": ("Distant", "Kind"),
    "discipline": ("Easygoing", "Methodical"),
    "boldness": ("Cautious", "Bold"),
}
MAX_DESCRIPTORS = 2

# Those whose only relationship is with the pilot.
KNOW_ONLY_PILOT = frozenset({"flight companion", OBSERVER_COMPANION})

KNOWN_AT_ACTIVATION = 20
DAYS_STOP_AT = 60
FAMILIARITY_BANDS = ((20, "Barely known"), (60, "Acquainted"), (101, "Well known"))


def level(value: int) -> str:
    """``low``, ``middle`` or ``high``, for a dimension or a value."""
    return "low" if value <= 30 else "middle" if value < 70 else "high"


@dataclass(frozen=True)
class Personality:
    sociability: int
    warmth: int
    discipline: int
    boldness: int

    def descriptors(self) -> tuple[str, ...]:
        """At most two words, the dimension furthest from the middle first."""
        marked = [
            (abs(getattr(self, name) - 50), words[level(getattr(self, name)) == "high"])
            for name, words in DESCRIPTORS.items()
            if level(getattr(self, name)) != "middle"
        ]
        # The sort is stable, so a tie follows the order of the table.
        marked.sort(key=lambda item: -item[0])
        return tuple(word for _, word in marked[:MAX_DESCRIPTORS])


@dataclass(frozen=True)
class Companion:
    person: str
    created_at: str
    personality: Personality
    priority: int
    """The value at creation: comrades first at 0, duty first at 100."""
    credit: int
    """The value at creation: the squadron at 0, his own name at 100."""
    known_at_activation: bool
    name: str = ""
    title: str = ""
    """The title is given only to the ground crew, whom WoFF Mate created."""
    kind: str = "companion"
    """``companion`` for a pilot of the Dossier, ``observer``, ``ground crew`` or ``flight companion``."""
    until: str = ""
    """When a Dossier detailed a man with the name of this flight companion."""

    @property
    def fictional(self) -> bool:
        return self.person in GROUND_CREW


def _companion(event: Event) -> Companion:
    facts = event.facts
    draws: Sequence[int] = facts["draws"]
    scores = [first + second for first, second in zip(draws[::2], draws[1::2], strict=True)]
    return Companion(
        event.aggregate_id, event.effective_at, Personality(*scores[:4]), *scores[4:],
        known_at_activation=facts["known_at_activation"],
        name=facts.get("name", ""), title=facts.get("title", ""),
        kind=facts["kind"], until=facts.get("until", ""),
    )


def companions(ledger: Iterable[Event], until: str = "") -> dict[str, Companion]:
    """The companions that exist on a campaign date, by identity."""
    return {
        event.aggregate_id: _companion(event)
        for event in career_events(ledger, until)[1]
        if event.event_type == "character_created"
    }


def familiarities(ledger: Iterable[Event], until: str = "") -> dict[tuple[str, str], int]:
    """How well each two people know each other, by pair in alphabetical order."""
    return familiarities_after(career_events(ledger, until)[1])


def familiarities_after(events: Sequence[Event]) -> dict[tuple[str, str], int]:
    """The same after some of the events of :func:`~woff.rpg_events.career_events`."""
    pilot = next((event.aggregate_id for event in events if event.event_type == "world_started"), "")
    created = [event for event in events if event.event_type == "character_created"]
    known = {event.aggregate_id: event.facts["known_at_activation"] for event in created}
    # A flight companion and an observer know only the pilot.
    fliers = {event.aggregate_id for event in created if event.facts["kind"] in KNOW_ONLY_PILOT}
    if pilot:
        known[pilot] = True
    days: dict[str, int] = {}
    missions: dict[str, int] = {}
    talks: dict[str, int] = {}
    # A mission that killed the pilot is final. What happens after a death that a Dossier states is
    # not in the events, unless a later Dossier corrects it.
    death = min((event.effective_at for event in events if event.event_type == "mission_flown" and died(event)),
                default="")
    for event in events:
        if death and event.effective_at > death and pilot in event.aggregate_id.split("|"):
            continue
        for kind, totals, fact in (
            ("days_together", days, "days"), ("shared_missions", missions, "missions"),
            ("flown_together", missions, "missions"), ("encounter_resolved", talks, "familiarity"),
        ):
            if event.event_type == kind:
                pair = event.aggregate_id
                totals[pair] = totals.get(pair, 0) + event.facts.get(fact, 0)
    result = {}
    for one, other in combinations(sorted(known), 2):
        if fliers & {one, other} and pilot not in {one, other}:
            continue
        start = KNOWN_AT_ACTIVATION if known[one] and known[other] else 0
        relationship = f"{one}|{other}"
        together = min(days.get(relationship, 0), DAYS_STOP_AT - start)
        result[one, other] = min(
            100, start + together + missions.get(relationship, 0) + talks.get(relationship, 0)
        )
    return result


def familiarity(ledger: Iterable[Event], one: str, other: str, until: str = "") -> int:
    """How well two people know each other, the same in both directions.

    One of them may be the career pilot. The other, or both, are companions.
    """
    first, second = sorted((one, other))
    try:
        return familiarities(ledger, until)[first, second]
    except KeyError:
        raise ValueError("familiarity needs two different people of this world") from None


def familiarity_band(value: int) -> str:
    """The words that the player sees."""
    return next(words for limit, words in FAMILIARITY_BANDS if value < limit)
