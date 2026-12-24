"""Companions of the social RPG: who they are, Personality and Familiarity.

Implements the first part of docs/architecture/rpg-character-social-state.md. Values
are drawn with the Personality, but nothing changes them here yet.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from .rpg_events import GROUND_CREW, Event, current_events

# The descriptors of each dimension when it is low and when it is high.
DESCRIPTORS = {
    "sociability": ("Reserved", "Outgoing"),
    "warmth": ("Distant", "Kind"),
    "discipline": ("Easygoing", "Methodical"),
    "boldness": ("Cautious", "Bold"),
}
MAX_DESCRIPTORS = 2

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
    """Name and title are given only to the ground crew, whom WoFF Mate created."""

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
    )


def companions(ledger: Iterable[Event], until: str = "") -> dict[str, Companion]:
    """The companions that exist on a campaign date, by identity."""
    return {
        event.aggregate_id: _companion(event)
        for event in current_events(ledger)
        if event.event_type == "character_created"
        and (not until or event.effective_at <= until)
    }


def familiarity(ledger: Iterable[Event], one: str, other: str, until: str = "") -> int:
    """How well two people know each other, the same in both directions.

    One of them may be the career pilot. The other, or both, are companions.
    """
    events = [
        event for event in current_events(ledger) if not until or event.effective_at <= until
    ]
    pilot = next(
        (event.aggregate_id for event in events if event.event_type == "world_started"), ""
    )
    people = {
        event.aggregate_id: event.facts["known_at_activation"]
        for event in events if event.event_type == "character_created"
    }
    pair = {one, other}
    if len(pair) != 2 or not pair <= {*people, pilot}:
        raise ValueError("familiarity needs two different people of this world")
    start = KNOWN_AT_ACTIVATION if all(people.get(person, True) for person in pair) else 0
    relationship = "|".join(sorted(pair))
    days = missions = 0
    for event in events:
        if event.aggregate_type != "relationship" or event.aggregate_id != relationship:
            continue
        if event.event_type == "days_together":
            days += event.facts["days"]
        elif event.event_type == "shared_missions":
            missions += event.facts["missions"]
    return min(100, start + min(days, DAYS_STOP_AT - start) + missions)


def familiarity_band(value: int) -> str:
    """The words that the player sees."""
    return next(words for limit, words in FAMILIARITY_BANDS if value < limit)
