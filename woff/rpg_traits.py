"""What the career pilot has become known for, earned from the events.

Implements "Pilot Traits" of docs/architecture/rpg-character-social-state.md. Call
:func:`reconcile_traits` after the evidence is reconciled, because the Traits come from
the events and not from the evidence.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from itertools import groupby

from .rpg_condition import DANGEROUS_TASKS, fatal_missions, landing_of
from .rpg_events import (
    TRAIT_EVENTS,
    UNKNOWN,
    Draft,
    Event,
    World,
    career_events,
    reconcile,
)

VETERAN = "Veteran"
ACE = "Ace"
SURVIVOR = "Survivor"
HARDENED = "Hardened"
BRAGGART = "Braggart"
GOOD_COMRADE = "Good Comrade"
ALOOF = "Aloof"

# Traits that are never lost, and how many of their events they need.
LASTING = {VETERAN: 50, ACE: 5, SURVIVOR: 5}


@dataclass(frozen=True)
class _Window:
    """A Trait that depends on the last events of one kind."""

    size: int
    gained_from: int
    lost_from: int
    """Lost when this many or fewer of the last ones are of the kind."""


WINDOWS = {
    HARDENED: _Window(10, 5, 2),
    BRAGGART: _Window(5, 4, 2),
    GOOD_COMRADE: _Window(10, 7, 4),
    ALOOF: _Window(10, 7, 4),
}

# Whether an event counts for a Trait: None when it is not looked at.
_Counted = dict[str, Callable[[Event], bool | None]]


def _choice(event: Event, wanted: str) -> bool | None:
    choice = event.facts.get("choice")
    return None if choice is None else choice == wanted


def _counted(fatal: frozenset[str]) -> dict[str, _Counted]:
    """For each type of event, the Traits that it may count for."""
    return {
        "mission_flown": {
            VETERAN: lambda event: True,
            SURVIVOR: lambda event: (
                bool(landing_of(event.facts["result"])) and event.event_key not in fatal
            ),
            HARDENED: lambda event: (
                None if event.facts["task"] == UNKNOWN
                else event.facts["task"] in DANGEROUS_TASKS
            ),
        },
        "claim_decided": {
            ACE: lambda event: event.facts["decision"] == "confirmed",
            BRAGGART: lambda event: event.facts["decision"] == "rejected",
        },
        "encounter_resolved": {
            GOOD_COMRADE: lambda event: _choice(event, "supportive"),
            ALOOF: lambda event: _choice(event, "dismissive"),
        },
    }


def _derive(ledger: Iterable[Event]) -> list[Draft]:
    """The Traits gained and lost, evaluated at the end of each campaign date."""
    pilot, events = career_events(ledger)
    counted = _counted(fatal_missions(pilot, events))
    seen: dict[str, list[tuple[bool, str]]] = {trait: [] for trait in (*LASTING, *WINDOWS)}
    held: set[str] = set()
    drafts = []
    for day, group in groupby(events, key=lambda event: event.effective_at):
        for event in group:
            for trait, counts in counted.get(event.event_type, {}).items():
                matches = counts(event)
                if matches is not None:
                    seen[trait].append((matches, event.event_key))
        for trait, found in seen.items():
            causes = _causes(trait, found, trait in held)
            if not causes:
                continue
            change = "lost" if trait in held else "gained"
            held ^= {trait}
            drafts.append(Draft(
                "trait_changed", (trait, day), day,
                {"trait": trait, "change": change, "causes": causes},
                ("career", pilot), "Rule",
            ))
    return drafts


def _causes(trait: str, found: list[tuple[bool, str]], held: bool) -> list[str]:
    """The events that make the Trait change now, or nothing when it does not."""
    if trait in LASTING:
        if held:
            return []
        keys = [key for matches, key in found if matches][:LASTING[trait]]
        return keys if len(keys) == LASTING[trait] else []
    window = WINDOWS[trait]
    last = found[-window.size:]
    count = sum(matches for matches, _ in last)
    changes = count <= window.lost_from if held else count >= window.gained_from
    return [key for _, key in last] if len(last) == window.size and changes else []


def reconcile_traits(
    world: World, ledger: Iterable[Event], recorded_at: str = ""
) -> list[Event]:
    """The events to add so that the Traits agree with the other events."""
    ledger = list(ledger)
    return reconcile(world, ledger, _derive(ledger), _no_draw, recorded_at, TRAIT_EVENTS)


def _no_draw(key: str, count: int, highest: int) -> list[int]:
    raise AssertionError("a Trait is never drawn")


def held_traits(ledger: Iterable[Event], until: str = "") -> dict[str, Event]:
    """The Traits held on the campaign date ``until``, with the event that gave each."""
    held: dict[str, Event] = {}
    for event in career_events(ledger, until)[1]:
        if event.event_type == "trait_changed":
            if event.facts["change"] == "gained":
                held[event.facts["trait"]] = event
            else:
                held.pop(event.facts["trait"], None)
    return held
