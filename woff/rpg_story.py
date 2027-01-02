"""Why each state of the social RPG is where it is, from the trace of the rules.

Implements the causes of docs/ui/rpg-story-screens.md. It chooses and orders causes, and
writes no sentence. No amount leaves this module.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from .rpg_events import UNKNOWN, Event, normalize_service_status
from .rpg_outcomes import CAREER_ENDED, died
from .rpg_social import INFLUENCE
from .rpg_squadron import FOUND_ALIVE, HIGH, STEADY, SquadronChange

FLIGHTS = "flights"
RECOVERY = "recovery"
LIMIT = "limit"
ENCOUNTER = "encounter"
_TASKS = frozenset({"usual task", "quiet task", "unknown task"})
_REST = frozenset({"recovery", "return to rest"})
# Bands in which nothing needs an explanation.
AT_REST = frozenset({"Rested", "Steady", "Calm", "Neutral"})
_RAISED = frozenset({"Tired", "Worn", "Exhausted", "High", "Uneasy", "Strained", "Overwrought",
                     "Friendly", "Close"})


@dataclass(frozen=True)
class TracedChange:
    """One stored line of the trace of one state."""

    date: str
    rule: str
    amount: int
    basis: str = ""
    event_id: str = ""


@dataclass(frozen=True)
class Cause:
    """What moved a state, without how much."""

    kind: str
    raised: bool
    date: str = ""
    person: str = ""
    """The character whom the event is about, when it is not the pilot."""
    trait: str = ""
    held: bool = False
    """Whether the pilot still has the Trait."""
    count: int = 1
    """How many flights, the first one on ``date``."""


@dataclass
class _Item:
    cause: Cause
    amount: int
    latest: str


def _kind(change: TracedChange) -> str:
    if change.rule == "mission flown" or change.rule in _TASKS:
        return FLIGHTS
    if change.rule == "enemy contact":
        return f"{change.basis} enemy contact"
    return RECOVERY if change.rule in _REST else change.rule


def _cause(change: TracedChange, events: Mapping[str, Event], held: Iterable[str]) -> Cause:
    if change.rule in INFLUENCE:
        return Cause("trait", change.amount > 0, change.date, trait=change.rule,
                     held=change.rule in held)
    event = events.get(change.event_id)
    if change.rule == ENCOUNTER and event is not None:
        return Cause(ENCOUNTER, change.amount > 0, change.date, event.facts.get("speaker", ""))
    about = (event.aggregate_id if event is not None and event.aggregate_type == "character" else "")
    return Cause(_kind(change), change.amount > 0, change.date, about)


def _grouped(items: Iterable[tuple[TracedChange, int]], events: Mapping[str, Event],
             held: Iterable[str], by_kind: bool) -> list[_Item]:
    """The causes with what each one adds. What would be told with the same words is one cause."""
    groups: dict[object, _Item] = {}
    flights: dict[object, set[str]] = {}
    for change, amount in items:
        cause = _cause(change, events, held)
        # Each talk is told with its own date.
        together = (by_kind and cause.kind != ENCOUNTER) or cause.kind in {FLIGHTS, RECOVERY}
        key = ((cause.kind, cause.person, cause.trait, cause.raised) if together
               else (cause.kind, cause.person, cause.date))
        found = groups.setdefault(key, _Item(cause, 0, change.date))
        found.amount += amount
        found.latest = max(found.latest, change.date)
        if cause.kind == FLIGHTS:
            flights.setdefault(key, set()).add(change.event_id)
            first = min(found.cause.date, change.date)
            # Every flight since then, also one that no longer changed this state.
            flown = sum(event.event_type == "mission_flown" and event.effective_at >= first
                        for event in events.values())
            found.cause = replace(found.cause, date=first, count=max(flown, len(flights[key])))
    # The strongest first. Of two equal ones, the most recent.
    return sorted(sorted(groups.values(), key=lambda item: item.latest, reverse=True),
                  key=lambda item: -abs(item.amount))


class _Standing:
    """What still holds a state away from its resting value.

    A change first takes away what remains of the opposite ones, the oldest first.
    """

    def __init__(self) -> None:
        self.items: list[tuple[TracedChange, int]] = []
        self._pending: dict[str, int] = {}
        """What a Trait changed in the resting value and the state has not followed yet."""

    def _take(self, amount: int, *, newest: bool = False, resting: bool = False) -> int:
        """Use the amount against the opposite items, and return what is left of it."""
        order = range(len(self.items))
        for index in reversed(order) if newest else order:
            change, stands = self.items[index]
            if not amount or stands * amount >= 0:
                continue
            if change.rule in INFLUENCE:
                # Only a Trait whose effect was taken back gives way to the return to rest.
                room = self._pending.get(change.rule, 0) if resting else 0
                if room * amount <= 0:
                    continue
                used = min(abs(amount), abs(stands), abs(room))
                self._pending[change.rule] -= used if amount > 0 else -used
            else:
                used = min(abs(amount), abs(stands))
            step = used if amount > 0 else -used
            self.items[index] = change, stands + step
            amount -= step
        self.items = [item for item in self.items if item[1]]
        return amount

    def add(self, change: TracedChange) -> None:
        if change.rule in _REST:
            self._rest(change)
        elif change.rule == LIMIT:
            self._take(change.amount, newest=True)
        elif change.rule in INFLUENCE:
            # Known from the first day: the state began with it.
            self._pending[change.rule] = self._pending.get(change.rule, 0) - change.amount
            self.items.append((change, change.amount))
        else:
            left = self._take(change.amount)
            if left:
                self.items.append((change, left))

    def influence(self, change: TracedChange) -> None:
        if change.rule in INFLUENCE:
            self._pending[change.rule] = self._pending.get(change.rule, 0) + change.amount

    def _rest(self, change: TracedChange) -> None:
        amount = self._take(change.amount, resting=True)
        for trait, waiting in self._pending.items():
            if waiting * amount > 0:
                used = min(abs(waiting), abs(amount)) * (1 if amount > 0 else -1)
                self._pending[trait] -= used
                amount -= used
                self.items.append((TracedChange(change.date, trait, used), used))


def band_causes(
    band: str, changes: Iterable[TracedChange], events: Mapping[str, Event], limit: int,
    *, influences: Iterable[TracedChange] = (), held: Iterable[str] = (), by_kind: bool = False,
) -> tuple[Cause, ...]:
    """The causes that explain a band, the strongest first, or none for a band at rest.

    ``influences`` are the changes of the resting value that the Traits of the pilot made.
    """
    if band in AT_REST:
        return ()
    standing = _Standing()
    # On one date, a Trait comes after the other events.
    dated = [(change.date, 0, change) for change in changes]
    dated += [(change.date, 1, change) for change in influences]
    for _, resting, change in sorted(dated, key=lambda item: item[:2]):
        (standing.influence if resting else standing.add)(change)
    raised = band in _RAISED
    found = _grouped(((change, amount) for change, amount in standing.items
                      if (amount > 0) == raised), events, tuple(held), by_kind)
    return tuple(replace(item.cause, raised=raised) for item in found[:limit])


def moving_cause(
    before: int, after: int, changes: Iterable[TracedChange], events: Mapping[str, Event],
    *, by_kind: bool = False,
) -> Cause:
    """What moved a state most between two days, in the direction in which it changed.

    ``changes`` are those of the days compared. What they do not explain is the work of time.
    """
    raised = after > before
    own = [change for change in changes if change.rule not in _REST and change.rule not in INFLUENCE]
    time = after - before - sum(change.amount for change in own)
    found = [item for item in _grouped(((change, change.amount) for change in own), events, (), by_kind)
             if (item.amount > 0) == raised and item.cause.kind != LIMIT]
    if not found or (time if raised else -time) > abs(found[0].amount):
        return Cause(RECOVERY, raised)
    return found[0].cause


_LOST = {"killed": "companion killed", "missing": "companion missing", "prisoner": "companion captured",
         "wounded": "companion wounded"}


def traced(changes: Iterable[SquadronChange], pilot: str) -> list[TracedChange]:
    """The changes of the squadron as lines of a trace, with the kind of each cause.

    What a companion went through until he was lost for good is one line, with his last status.
    """
    found: list[TracedChange] = []
    lost: dict[str, int] = {}
    """The place of the line of each companion who is still a loss."""
    for change in changes:
        own = change.person == pilot
        line = TracedChange(change.date, change.rule if own else _LOST.get(change.rule, change.rule),
                            change.amount, "", change.event_id)
        if own or change.rule not in _LOST:
            lost.pop(change.person, None)
        elif change.person in lost:
            place = lost[change.person]
            line = replace(line, amount=line.amount + found[place].amount)
            found[place] = replace(found[place], amount=0)
            lost[change.person] = len(found)
        else:
            lost[change.person] = len(found)
        found.append(line)
    return [line for line in found if line.amount]


def squadron_causes(word: str, changes: Iterable[TracedChange], events: Mapping[str, Event],
                    limit: int) -> tuple[Cause, ...]:
    """What moved the squadron in the direction of its word, the largest first and then the latest."""
    if word == STEADY:
        return ()
    standing: list[TracedChange] = []
    for change in changes:
        if change.rule == FOUND_ALIVE and word != HIGH:
            man = events[change.event_id].aggregate_id
            standing = [one for one in standing if one.rule not in _LOST.values()
                        or events[one.event_id].aggregate_id != man]
        elif (change.amount > 0) == (word == HIGH):
            standing.append(change)
    found = _grouped(((change, change.amount) for change in standing), events, (), False)
    return tuple(item.cause for item in found[:limit])


@dataclass(frozen=True)
class Standing:
    """The latest status of one character."""

    status: str = UNKNOWN
    since: str = ""
    first_known: bool = False
    """Whether nothing was known about him before this status."""


def already_ended(status: str, results: Iterable[str]) -> bool:
    """Whether a career ended before it had a story, by its status and the results of its missions."""
    return normalize_service_status(status) in CAREER_ENDED or any(
        "died" in result or "kia" in result for result in map(str.casefold, results))


def standings(pilot: str, events: Sequence[Event]) -> dict[str, Standing]:
    """The status of everybody whom a Dossier or a mission report names."""
    found: dict[str, Standing] = {}
    fallen = False
    for event in events:
        if event.event_type == "mission_flown" and died(event):
            earlier = found.get(pilot, Standing())
            since = earlier.since if earlier.status in CAREER_ENDED else event.effective_at
            found[pilot], fallen = Standing("killed", since), True
        elif event.event_type == "status_changed" and not (fallen and event.aggregate_id == pilot):
            person, after, since = event.aggregate_id, event.facts["after"], event.effective_at
            earlier = found.get(person, Standing())
            if person == pilot and after in CAREER_ENDED and earlier.status in CAREER_ENDED:
                since = earlier.since  # The career had ended already.
            found[person] = Standing(after, since, event.facts["before"] == UNKNOWN)
    return found
