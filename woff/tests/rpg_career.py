"""An invented career for the tests of the social RPG rules."""
from __future__ import annotations

import json
import random
from datetime import date, timedelta
from typing import TypeVar

from woff.rpg_encounters import consider
from woff.rpg_events import (
    ClaimRecord,
    CompanionRecord,
    ConfirmationRecord,
    DossierRecord,
    Draft,
    Event,
    Evidence,
    MissionRecord,
    World,
    current_events,
    derive,
    event_id,
    event_key,
    reconcile,
)
from woff.rpg_formation import companions_in_flight, formation_drafts
from woff.rpg_goals import reconcile_goals
from woff.rpg_social import SocialState, project_social
from woff.rpg_traits import reconcile_traits

PILOT = "career-1"


def day(number: int) -> str:
    return (date(1916, 9, 1) + timedelta(days=number)).isoformat()


def mission(number: int, time: str = "10:00", aircraft: str = "Nieuport 11", **values) -> MissionRecord:
    values = {"raw_type": "Offensive Patrol", "result": "Completed", **values}
    return MissionRecord(day(number), time, aircraft, **values)


def claim(number: int, confirmed: bool | None = None, enemy: str = "Fokker E.III") -> ClaimRecord:
    return ClaimRecord(day(number), "10:00", "Nieuport 11", enemy, confirmed)


def confirmation(mission_day: int, number: int) -> ConfirmationRecord:
    return ConfirmationRecord(
        day(mission_day), "10:00", "Nieuport 11", "Fokker E.III", day(number), "18:00"
    )


def dossier(number: int, *companions: CompanionRecord, **values) -> DossierRecord:
    values = {"status": "In Service", **values}
    return DossierRecord(day(number), companions=companions, **values)


def companion(
    person: str = "A", status: str | None = "In Service", **values
) -> CompanionRecord:
    return CompanionRecord(person, status, **values)


def drawn_by_key(key: str, count: int, highest: int) -> list[int]:
    """Draws that depend only on what they are for, whatever the import order."""
    return [random.Random(f"{key} {index}").randint(0, highest) for index in range(count)]


class Career:
    """One career whose ledger is updated by hand after each reading."""

    encounters = False
    """Whether an update also considers the encounters, as the application does."""

    def __init__(
        self, world_id: str = "world-1", activation: int = 0, seed: int = 1, **world
    ) -> None:
        self.world = World(world_id, PILOT, day(activation), **world)
        self.evidence = Evidence()
        self.ledger: list[Event] = []
        self.random = random.Random(seed)

    def draw(self, key: str, count: int, highest: int) -> list[int]:
        return [self.random.randint(0, highest) for _ in range(count)]

    def drafts(self) -> list[Draft]:
        return derive(self.world, self.evidence, self.ledger) + formation_drafts(
            self.world, self.evidence, self.ledger
        )

    def recorded_at(self) -> str:
        return "import"

    def update(self) -> list[Event]:
        recorded_at = self.recorded_at()
        added = reconcile(self.world, self.ledger, self.drafts(), self.draw, recorded_at)
        self.ledger += added
        traits = reconcile_traits(self.world, self.ledger, recorded_at)
        self.ledger += traits
        goals = reconcile_goals(self.world, self.ledger, self.evidence, recorded_at)
        self.ledger += goals
        if self.encounters:
            offered = consider(
                self.world, self.ledger, self.draw, recorded_at,
                companions_in_flight(self.world, self.evidence, {key[0] for key in self.evidence.flights}),
            )
            self.ledger += offered
            added += offered
        return added + traits + goals

    def log(self, *records: MissionRecord | ConfirmationRecord) -> list[Event]:
        self.evidence.read_log(
            [item for item in records if isinstance(item, MissionRecord)],
            [item for item in records if isinstance(item, ConfirmationRecord)],
        )
        return self.update()

    def claims(self, *records: ClaimRecord) -> list[Event]:
        self.evidence.read_claims(records)
        return self.update()

    def dossiers(self, *records: DossierRecord) -> list[Event]:
        for record in records:
            self.evidence.add_dossier(record)
        return self.update()

    def current(self, event_type: str) -> list[Event]:
        return [event for event in current_events(self.ledger) if event.event_type == event_type]

    def decisions(self) -> list[tuple]:
        return [
            (event.key_parts[-1], event.facts["decision"], event.effective_at)
            for event in self.current("claim_decided")
        ]

    def changes(self, person: str, event_type: str = "status_changed") -> list[tuple]:
        return [
            (event.effective_at, event.facts["before"], event.facts["after"])
            for event in self.current(event_type)
            if event.key_parts[0] == person.casefold()
        ]

    def together(self, *people: str) -> list[tuple]:
        pair = tuple(sorted(person.casefold() for person in people))
        return [
            (*event.key_parts[2:], event.facts["days"])
            for event in self.current("days_together")
            if event.key_parts[:2] == pair
        ]

    def shared(self) -> list[tuple]:
        return [
            (*event.key_parts, event.facts["missions"])
            for event in self.current("shared_missions")
        ]


SCORES = ("sociability", "warmth", "discipline", "boldness", "priority", "credit")


class Mess(Career):
    """A career in which everybody has 50 in every score that is not given."""

    def __init__(self, scores: dict[str, dict[str, int]] | None = None, **world) -> None:
        super().__init__(**world)
        self.scores = scores or {}

    def draw(self, key: str, count: int, highest: int) -> list[int]:
        if count != 2 * len(SCORES):
            return drawn_by_key(key, count, highest)
        people = {
            event_key(self.world.world_id, draft.event_type, draft.parts): draft.aggregate[1]
            for draft in self.drafts()
        }
        wanted = self.scores.get(people[key], {})
        values = [wanted.get(name, 50) for name in SCORES]
        return [part for value in values for part in (value // 2, value - value // 2)]

    def encounter(self, number: int, owner: str, person: str, regard: int = 0, **effect) -> None:
        """An encounter of the date. Its payload is only what this step needs."""
        rest = regard
        while rest or effect:
            amount = max(-8, min(8, rest))
            rest -= amount
            self.resolve(number, [{"owner": owner, "person": person, "regard": amount, **effect}])
            effect = {}

    def resolve(self, number: int, effects: list[dict], **facts) -> None:
        parts = (f"encounter-{len(self.ledger)}",)
        key = event_key(self.world.world_id, "encounter_resolved", parts)
        self.ledger.append(Event(
            event_id(key, 1), key, 1, False, self.world.world_id, "encounter", parts[0],
            "encounter_resolved", json.dumps({"effects": effects, **facts}), day(number), "",
            "test", "rule", (), (), parts,
        ))
        self.ledger += reconcile_traits(self.world, self.ledger, "test")

    def on(self, number: int) -> SocialState:
        return project_social(self.ledger, day(number))


def in_mess(**scores: dict[str, int]) -> Mess:
    """P, A and B are in the Dossier of day 0, the activation date."""
    career = Mess(scores)
    career.dossiers(dossier(0, companion("A"), companion("B")))
    return career


SomeMess = TypeVar("SomeMess", bound=Mess)


def killed_on(career: SomeMess, number: int, *names: str, **values) -> SomeMess:
    career.dossiers(dossier(number, *(companion(name, "Killed") for name in names), **values))
    return career


def remembered(state: SocialState, owner: str = "A") -> list[tuple[str, int]]:
    return [
        (memory.kind, memory.strength(state.date))
        for memory in state.memories if memory.owner == owner
    ]


def random_career(seed: int) -> list[tuple[str, tuple]]:
    chance = random.Random(seed)
    steps: list[tuple[str, tuple]] = []
    for number in range(1, 28):
        if chance.random() < 0.6:
            result = chance.choice(["Completed", "Completed", "Shot Down"])
            steps.append(("log", (mission(number, result=result),)))
            # Only a dated decision is independent of the order of the readings.
            if chance.random() < 0.5:
                steps.append(("claims", (claim(number),)))
                steps.append(("log", (
                    mission(number, result=result), confirmation(number, number + 1)
                )))
    for number in range(0, 28, 3):
        people = [
            companion(
                name,
                chance.choice(["In Service", "In Service", "Wounded", None]),
                rank=chance.choice(["Lieutenant", "Captain", ""]),
            )
            for name in "ABC" if chance.random() < 0.8
        ]
        pilot = {
            "status": chance.choice(["In Service", "In Service", "Wounded", "Prisoner of War"]),
            "rank": chance.choice(["Lieutenant", "Captain", None]),
        }
        if number == 21:
            people.append(companion("D", "Killed"))
        elif number < 21:
            people.append(companion("D"))
        steps.append(("dossiers", (dossier(number, *people, missions=number, **pilot),)))
    return steps
