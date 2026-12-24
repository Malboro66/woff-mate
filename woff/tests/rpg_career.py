"""An invented career for the tests of the social RPG rules."""
from __future__ import annotations

import random

from woff.rpg_events import (
    ClaimRecord,
    CompanionRecord,
    ConfirmationRecord,
    DossierRecord,
    Event,
    Evidence,
    MissionRecord,
    World,
    current_events,
    derive,
    reconcile,
)

PILOT = "career-1"


def day(number: int) -> str:
    return f"1916-09-{number + 1:02d}"


def mission(number: int, time: str = "10:00", **values) -> MissionRecord:
    values = {"raw_type": "Offensive Patrol", "result": "Completed", **values}
    return MissionRecord(day(number), time, "Nieuport 11", **values)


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

    def __init__(
        self, world_id: str = "world-1", activation: int = 0, seed: int = 1, **world
    ) -> None:
        self.world = World(world_id, PILOT, day(activation), **world)
        self.evidence = Evidence()
        self.ledger: list[Event] = []
        self.random = random.Random(seed)

    def draw(self, key: str, count: int, highest: int) -> list[int]:
        return [self.random.randint(0, highest) for _ in range(count)]

    def update(self) -> list[Event]:
        added = reconcile(
            self.world, self.ledger, derive(self.world, self.evidence), self.draw, "import"
        )
        self.ledger += added
        return added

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
