"""Grief: who mourns a companion, for how long, and what the squadron knows of a missing man.

Implements docs/architecture/rpg-grief.md. Nothing is stored. Everything is calculated from
the events, the relationships before the date of a death, and the answers of the player.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta

from .rpg_companions import familiarities_after, level
from .rpg_events import IN_SERVICE, UNKNOWN, Event, career_events
from .rpg_outcomes import CAREER_ENDED, died
from .rpg_social import SocialState, project_social

GRIEF_SINCE = 3
"""The first ruleset with grief."""
EASED_BY = 5
"""What an answer about the dead man takes from a grief."""
COMRADE, FRIEND = 10, 20
CLOSE = 60
"""From this Familiarity or Regard on, the loss of a man is more than bad news."""
COMPANION_DAYS = {"low": 5, "middle": 10, "high": 20}
MISSING = "missing"
ALIVE = frozenset({IN_SERVICE, "leave", "wounded", "prisoner"})


@dataclass(frozen=True)
class Grief:
    """One loss of one person. Its size is also its length in days."""

    mourner: str
    person: str
    cause: str
    """The key of the event that stated the death."""
    date: str
    size: int
    ends: str = ""
    """The date on which the man was known to be alive."""
    eased: tuple[tuple[str, int], ...] = ()
    """The date of each answer about him, and what it takes."""

    def remaining(self, day: str) -> int:
        if day < self.date or self.ends and day >= self.ends:
            return 0
        passed = (date.fromisoformat(day) - date.fromisoformat(self.date)).days
        return max(0, self.size - passed - sum(amount for given, amount in self.eased if given <= day))


@dataclass(frozen=True)
class Losses:
    griefs: tuple[Grief, ...] = ()
    deaths: tuple[Event, ...] = ()
    """The deaths of which the pilot was told, in campaign order, also those that nobody mourns."""
    news: frozenset[str] = frozenset()
    """The changes of status that bring the pilot good news of a missing man."""
    pilot_status: Mapping[str, str] = field(default_factory=dict)
    """His last status on each date on which it changed, since these rules apply.

    It decides what he is told on that date, in whatever order the events of the date come.
    """

    def mourned(self, mourner: str, day: str) -> list[Grief]:
        """What somebody mourns on a date, the largest first."""
        found = [grief for grief in self.griefs if grief.mourner == mourner and grief.remaining(day)]
        found.sort(key=lambda grief: grief.person)
        found.sort(key=lambda grief: (grief.remaining(day), grief.date), reverse=True)
        return found


def _applies(ledger: Iterable[Event], events: Iterable[Event]) -> str | None:
    """The last date of the older rules, empty without one, or nothing if the story still has them."""
    begun = [event.ruleset_version for event in ledger if event.event_type == "world_started"]
    if begun and min(begun) >= GRIEF_SINCE:
        return ""
    moves = [
        event.effective_at for event in events
        if event.event_type == "rules_changed" and event.facts["ruleset"] >= GRIEF_SINCE
    ]
    return min(moves, default=None)


def losses(ledger: Iterable[Event], until: str = "", social: SocialState | None = None) -> Losses:
    """Every grief, and the news of missing men, known on a campaign date.

    ``social`` is the result of ``project_social`` for the same arguments, when the caller has it.
    """
    ledger = list(ledger)
    pilot, events = career_events(ledger, until)
    since = _applies(ledger, events)
    if since is None:
        return Losses()
    on_date = {
        event.effective_at: event.facts["after"] for event in events
        if event.event_type == "status_changed" and event.aggregate_id == pilot and event.effective_at > since
    }
    status, fallen = UNKNOWN, False
    deaths: list[tuple[Event, bool]] = []
    """Each death, and whether the pilot heard of it."""
    found: list[Event] = []
    for event in events:
        if event.event_type == "mission_flown":
            fallen = fallen or died(event)
        elif event.event_type == "status_changed":
            before, after = event.facts["before"], event.facts["after"]
            hears = not fallen and on_date.get(event.effective_at, status) not in CAREER_ENDED
            if event.aggregate_id == pilot:
                status = after
            elif event.effective_at <= since or before == UNKNOWN:
                continue
            elif after == "killed":
                deaths.append((event, hears))
            elif before == MISSING and after in ALIVE and hears:
                found.append(event)
    if not deaths and not found:
        return Losses()

    social = social or project_social(ledger, until)
    known: dict[str, dict[tuple[str, str], int]] = {}

    def familiar(one: str, event: Event) -> bool:
        """Whether two people knew each other well before the date of the event."""
        day = (date.fromisoformat(event.effective_at) - timedelta(days=1)).isoformat()
        if day not in known:
            known[day] = familiarities_after([other for other in events if other.effective_at <= day])
        first, second = sorted((one, event.aggregate_id))
        return known[day].get((first, second), 0) >= CLOSE

    def closeness(event: Event) -> int:
        return familiar(pilot, event) + (social.lost.get(event.event_key, 0) >= CLOSE)

    griefs = []
    for event, hears in deaths:
        sizes = {pilot: {0: 0, 1: COMRADE, 2: FRIEND}[closeness(event)]} if hears else {}
        for person in social.learned.get(event.event_key, ()):
            if familiar(person, event):
                sizes[person] = COMPANION_DAYS[level(social.companions[person].personality.warmth)]
        griefs += [_grief(event, mourner, size, events, pilot) for mourner, size in sizes.items() if size]
    return Losses(
        tuple(griefs), tuple(event for event, hears in deaths if hears),
        frozenset(event.event_key for event in found if closeness(event)), on_date,
    )


def _grief(death: Event, mourner: str, size: int, events: Iterable[Event], pilot: str) -> Grief:
    person, ends, eased = death.aggregate_id, "", []
    for event in events:
        if event.effective_at < death.effective_at:
            continue
        facts = event.facts
        if (
            event.event_type == "status_changed" and event.aggregate_id == person
            and facts["after"] in ALIVE and not ends
        ):
            ends = event.effective_at
        elif (
            event.event_type == "encounter_resolved" and facts.get("grief") and facts["about"] == person
            and mourner in {pilot, facts["speaker"]}
        ):
            eased.append((event.effective_at, facts["grief"]))
    return Grief(mourner, person, death.event_key, death.effective_at, size, ends, tuple(eased))
