"""The spirits of the squadron: what moves them, and what they weigh on the pilot.

Implements docs/architecture/rpg-squadron-morale.md. Nothing is stored. The value of each date is
calculated from the events, and nobody outside these rules sees the number.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta

from .rpg_events import SQUADRON_SINCE, UNKNOWN, Event, career_events, rules_since
from .rpg_goals import GOALS, MET
from .rpg_outcomes import CAREER_ENDED, died

RESTING = 70
SHAKEN, SUBDUED, STEADY, HIGH = "Shaken", "Subdued", "Steady", "In high spirits"
WORDS = ((35, SHAKEN), (60, SUBDUED), (80, STEADY), (101, HIGH))
WEIGHTS = {SHAKEN: 10, SUBDUED: 5, STEADY: 0, HIGH: -5}
"""How far each word moves the resting morale of the pilot down."""
LOSSES = {"wounded": 5, "missing": 8, "prisoner": 8, "killed": 15}
ALIVE = frozenset({"in service", "leave", "wounded", "prisoner"})
FOUND, VICTORY, FORMATION = 5, 8, 3
FOUND_ALIVE = "missing man alive"
FAREWELL = 21
"""The encounter about a dead man, whose answer belongs to the squadron in which he died."""


def word(value: int) -> str:
    """What the player sees of a value."""
    return next(name for limit, name in WORDS if value < limit)


def after_a_day(value: int) -> int:
    """One day toward the resting value, by 5% of the distance rounded up."""
    distance = RESTING - value
    step = -(-abs(distance) * 5 // 100)
    return value + step if distance > 0 else value - step


@dataclass(frozen=True)
class SquadronChange:
    """Why the value moved on a date."""

    date: str
    rule: str
    amount: int
    event_id: str
    person: str = ""


@dataclass(frozen=True)
class SquadronMorale:
    begins: str = ""
    """The first date with a value, or nothing in a story without these rules."""
    values: tuple[int, ...] = ()
    """The value at the end of each date, from the first one to that of the last change."""
    changes: tuple[SquadronChange, ...] = ()

    def value(self, day: str) -> int | None:
        if not self.begins or day < self.begins:
            return None
        passed = (date.fromisoformat(day) - date.fromisoformat(self.begins)).days
        found = self.values[min(passed, len(self.values) - 1)]
        for _ in range(passed - len(self.values) + 1):
            if found == RESTING:
                break
            found = after_a_day(found)
        return found

    def word(self, day: str) -> str:
        """The word of a date, or nothing without a value."""
        found = self.value(day)
        return "" if found is None else word(found)

    def weight(self, day: str) -> int:
        """What it takes from the resting morale of the pilot. Below 0, it lifts him."""
        return WEIGHTS.get(self.word(day), 0)

    def standing(self, day: str) -> list[SquadronChange]:
        """The changes since the value was last at rest, or on the other side of it."""
        now = self.value(day)
        if now is None or now == RESTING:
            return []
        first = date.fromisoformat(day)
        while True:
            value = self.value((first - timedelta(1)).isoformat())
            if value is None or (value - RESTING) * (now - RESTING) <= 0:
                break
            first -= timedelta(1)
        return [change for change in self.changes if first.isoformat() <= change.date <= day]

    def days_low(self, day: str) -> int:
        """The days passed since the squadron stopped being steady, or -1 if it is steady."""
        passed, today = -1, date.fromisoformat(day)
        while self.word((today - timedelta(passed + 1)).isoformat()) in {SHAKEN, SUBDUED}:
            passed += 1
        return passed


def project_squadron(ledger: Iterable[Event], until: str = "") -> SquadronMorale:
    """The spirits of the squadron of the career pilot, up to a campaign date."""
    ledger = list(ledger)
    pilot, events = career_events(ledger, until)
    since = rules_since(ledger, events, SQUADRON_SINCE)
    if since is None or not events:
        return SquadronMorale()
    begins = since or events[0].effective_at
    changes = _changes(pilot, events, since)
    moved = {event.effective_at for event in events if event.event_type == "squadron_changed"}
    amounts: dict[str, int] = {}
    for change in changes:
        amounts[change.date] = amounts.get(change.date, 0) + change.amount
    today, last = date.fromisoformat(begins), max([begins, *amounts, *moved])
    value, values = RESTING, []
    while (day := today.isoformat()) <= last:
        if values:
            value = after_a_day(value)
        # The spirits of the old squadron stay there, whatever else the date holds.
        value = RESTING if day in moved else min(100, max(0, value + amounts.get(day, 0)))
        values.append(value)
        today += timedelta(1)
    return SquadronMorale(begins, tuple(values), tuple(changes))


def _changes(pilot: str, events: list[Event], since: str) -> list[SquadronChange]:
    """Every event that the pilot is told and that moves the squadron, in campaign order."""
    on_date = {
        event.effective_at: event.facts["after"] for event in events
        if event.event_type == "status_changed" and event.aggregate_id == pilot
    }
    fallen = min((event.effective_at for event in events
                  if event.event_type == "mission_flown" and died(event)), default="")
    told, status = {}, UNKNOWN
    for day in sorted({event.effective_at for event in events}):
        status = on_date.get(day, status)
        told[day] = status not in CAREER_ENDED and not (fallen and day >= fallen)
    found = []
    for event in events:
        day = event.effective_at
        if event.event_type == "encounter_resolved":
            # The player answered under these rules, perhaps still on the date of the move.
            rule, amount = "encounter", _said(event, events)
        elif day <= since:
            continue
        else:
            rule, amount = _effect(event, pilot)
        if amount and told[day]:
            person = event.aggregate_id if event.event_type == "status_changed" else ""
            found.append(SquadronChange(day, rule, amount, event.event_id, person))
    return found


def _effect(event: Event, pilot: str) -> tuple[str, int]:
    facts = event.facts
    if event.event_type == "status_changed":
        before, after = facts["before"], facts["after"]
        if before == UNKNOWN:
            return "", 0
        if event.aggregate_id == pilot:
            return ("wounded", -LOSSES["wounded"]) if after == "wounded" and before not in LOSSES else ("", 0)
        if before == "missing" and after in ALIVE:
            return FOUND_ALIVE, FOUND
        # Only the difference counts when a man goes from one loss to a worse one.
        return after, -max(0, LOSSES.get(after, 0) - LOSSES.get(before, 0))
    if event.event_type == "claim_decided" and facts["decision"] == "confirmed":
        return "claim confirmed", VICTORY
    if event.event_type == "goal_ended" and facts["end"] == MET:
        return "goal met", GOALS[facts["goal"]].squadron
    # Probable contact is the word of the report, and the pilot has no claim in the mission.
    if event.event_type == "mission_flown" and facts["contact"] == "probable":
        return "formation victory", FORMATION
    return "", 0


def _said(event: Event, events: list[Event]) -> int:
    """What an answer gives the squadron, unless the dead man belonged to the one before."""
    facts = event.facts
    amount = facts.get("squadron", 0)
    if amount and facts["encounter"] == FAREWELL:
        died_on = max((
            other.effective_at for other in events
            if other.event_type == "status_changed" and other.aggregate_id == facts["about"]
            and other.facts["after"] == "killed" and other.effective_at <= event.effective_at
        ), default="")
        if died_on and any(
            other.event_type == "squadron_changed" and died_on <= other.effective_at <= event.effective_at
            for other in events
        ):
            return 0
    return amount
