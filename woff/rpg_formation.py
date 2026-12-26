"""Flight companions: the men whom mission.log names beside the pilot, flight after flight.

Implements "Flight companions" of docs/architecture/rpg-encounters.md. The game gives these
men no birth date or number, so each one is a probable deduction by squadron and name.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date

from .rpg_events import (
    Draft,
    Event,
    Evidence,
    FlightRecord,
    World,
    current_events,
    plain_name,
)

FLIGHT_COMPANION = "flight companion"
FLIGHTS_NEEDED = 3
WITHIN_DAYS = 30
MAX_PRESENT = 4
PRESENT_DAYS = 14


def _days(first: str, last: str) -> int:
    return (date.fromisoformat(last) - date.fromisoformat(first)).days


def is_present(until: str, flown: Collection[str], day: str) -> bool:
    """Whether he flew with the pilot lately. ``until`` is when the Dossier detailed his name."""
    last = max((flight for flight in flown if flight <= day), default="")
    return bool(last) and _days(last, day) <= PRESENT_DAYS and not (until and day >= until)


def flights_together(events: Iterable[Event]) -> dict[str, list[str]]:
    """The dates on which each flight companion flew with the pilot, from his creation."""
    found: dict[str, list[str]] = {}
    for event in events:
        if event.event_type == "character_created" and event.facts["kind"] == FLIGHT_COMPANION:
            found.setdefault(event.aggregate_id, []).append(event.effective_at)
        elif event.event_type == "flown_together":
            found.setdefault(event.facts["person"], []).append(event.effective_at)
    return found


def whole_squadron(name: str) -> str:
    """The squadron without the letter of the flight, which the game adds in mission.log."""
    return re.sub(r"-[A-Za-z]$", "", name.strip())


def _person(world: World, squadron: str, name: str) -> str:
    identity = "\n".join((world.career_id, plain_name(whole_squadron(squadron)), plain_name(name)))
    return "airman:" + hashlib.sha256(identity.encode()).hexdigest()


@dataclass
class _Airman:
    name: str
    flights: list[tuple[str, ...]] = field(default_factory=list)
    """The key of each mission, with its date first."""
    created: str = ""

    def dates(self, day: str) -> set[str]:
        return {
            flight[0] for flight in self.flights
            if flight[0] <= day and _days(flight[0], day) <= WITHIN_DAYS
        }


def _named(flight: FlightRecord) -> list[str]:
    """The names that say who flew: one man for each, and none of the war's real pilots."""
    uses = Counter(plain_name(name) for name, _ in flight.airmen)
    return [
        name for name, historical in flight.airmen
        if name.strip() and not historical and uses[plain_name(name)] == 1
    ]


def _detailed(evidence: Evidence) -> dict[str, str]:
    """The pilots whom a Dossier details by name, with the date of the first one that does."""
    found: dict[str, str] = {}
    for dossier in evidence.dossiers:
        for companion in dossier.companions:
            # The names of a formation are those of its pilots.
            if not companion.observer and (name := plain_name(evidence.names.get(companion.person, ""))):
                found[name] = min(found.get(name, dossier.date), dossier.date)
    return found


def formation_drafts(world: World, evidence: Evidence, ledger: Iterable[Event]) -> list[Draft]:
    """The flight companions and their flights with the pilot, for the same reconciliation.

    Whoever is already in the ledger stays, on the date of his creation, unless the flights
    that made him a companion no longer count and the player never answered him.
    """
    detailed = _detailed(evidence)
    missions = evidence.single_missions()
    known: dict[str, _Airman] = {}
    historical: dict[str, str] = {}
    """The first flight that says so of each one."""
    for key, flight in sorted(evidence.flights.items()):
        for name, real in flight.airmen:
            if real:
                historical.setdefault(_person(world, flight.squadron, name), key[0])
    for key, flight in sorted(evidence.flights.items()):
        if key not in missions or key[0] <= world.activation:
            continue
        for name in _named(flight):
            person = _person(world, flight.squadron, name)
            if person in historical:
                continue  # One flight that says so is enough.
            known.setdefault(person, _Airman(" ".join(name.split()))).flights.append(key)
    events = current_events(ledger)
    answered = {event.facts.get("speaker") for event in events if event.event_type == "encounter_resolved"}
    for event in events:
        if event.event_type == "character_created" and event.facts["kind"] == FLIGHT_COMPANION:
            person = event.aggregate_id
            airman = known.setdefault(person, _Airman(event.facts["name"]))
            if person not in answered and len(airman.dates(event.effective_at)) < FLIGHTS_NEEDED:
                continue
            airman.name, airman.created = event.facts["name"], event.effective_at
    _create(known, detailed)

    drafts = []
    for person, airman in known.items():
        if not airman.created:
            continue
        # One whom the player had answered before he was known as a real pilot speaks no more.
        until = min(filter(None, (detailed.get(plain_name(airman.name)), historical.get(person))), default="")
        drafts.append(Draft(
            "character_created", (person,), airman.created,
            {
                "kind": FLIGHT_COMPANION, "known_at_activation": False, "name": airman.name,
                "until": max(until, airman.created) if until else "",
            },
            ("character", person), "Deduction", (("mission.log", airman.created),),
        ))
        drafts += [
            Draft(
                "flown_together", (person, *flight), flight[0],
                {"person": person, "missions": 1},
                ("relationship", "|".join(sorted((world.career_id, person)))), "Deduction",
                (("mission.log", *flight),), flight[1],
            )
            for flight in airman.flights
            if flight[0] > airman.created and not (until and flight[0] >= until)
        ]
    return drafts


def _create(known: Mapping[str, _Airman], detailed: Mapping[str, str]) -> None:
    """Give a creation date to each new man, while there is a place for him."""
    days = sorted({flight[0] for airman in known.values() for flight in airman.flights})
    qualified: dict[str, str] = {}
    for day in days:
        for person, airman in known.items():
            if (
                not airman.created and plain_name(airman.name) not in detailed
                and any(flight[0] == day for flight in airman.flights)
                and len(airman.dates(day)) >= FLIGHTS_NEEDED
            ):
                qualified.setdefault(person, day)
        places = MAX_PRESENT - sum(_present(airman, detailed, day) for airman in known.values())
        waiting = [
            person for person in qualified
            if not known[person].created and any(f[0] == day for f in known[person].flights)
            and len(known[person].dates(day)) >= FLIGHTS_NEEDED
        ]
        waiting.sort(key=lambda person: (qualified[person], plain_name(known[person].name), person))
        for person in waiting[:max(0, places)]:
            known[person].created = day


def _present(airman: _Airman, detailed: Mapping[str, str], day: str) -> bool:
    if not airman.created or airman.created > day:
        return False
    flown = [airman.created, *(f[0] for f in airman.flights if f[0] >= airman.created)]
    return is_present(detailed.get(plain_name(airman.name), ""), flown, day)


def companions_in_flight(
    world: World, evidence: Evidence, dates: Collection[str]
) -> dict[str, set[str]]:
    """Who flew on each date, for the dates on which the names of every formation are known."""
    # The formation does not say which of two men with one name flew, so it counts for both.
    people: dict[str, list[str]] = {}
    for person, name in evidence.names.items():
        people.setdefault(plain_name(name), []).append(person)
    keys: dict[str, list[Sequence[str]]] = {}
    for key in evidence.single_missions():
        if key[0] in dates:
            keys.setdefault(key[0], []).append(key)
    found: dict[str, set[str]] = {}
    for day, missions in keys.items():
        flights = [evidence.flights.get((key[0], key[1], key[2])) for key in missions]
        if None in flights:
            continue
        found[day] = {
            person for flight in flights if flight is not None for name, _ in flight.airmen
            for person in (_person(world, flight.squadron, name), *people.get(plain_name(name), ()))
        }
    return found
