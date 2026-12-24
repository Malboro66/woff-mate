"""Values, Regard and Memory of the companions, calculated from the events.

Implements docs/architecture/rpg-character-social-state.md. All events of one date read
the state from before that date, and their changes are applied together. The state is
always rebuilt from the events, so corrections and late evidence need nothing special.
"""
from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import dataclass, field
from datetime import date
from itertools import groupby

from .rpg_companions import Companion, companions, level
from .rpg_condition import CAREER_ENDED, died, landing_of
from .rpg_events import IN_SERVICE, RULESET_VERSION, UNKNOWN, Event, career_events

RESTING_REGARD = {"low": 45, "middle": 50, "high": 55}
DAYS_PER_POINT = 10
# Events other than encounters never take regard beyond these.
REGARD_LIMITS = (35, 75)
FRIEND = 60
COLD = 45
VALUE_LIMIT = 15
MAX_ENCOUNTER_REGARD = 8
MAX_ENCOUNTER_MEMORY = 60
SUBJECTIVE = 10
RECALLED = 3

REGARD_BANDS = (
    (25, "Hostile"), (45, "Cold"), (60, "Neutral"), (80, "Friendly"), (101, "Close"),
)
MEMORY_BANDS = ((1, "Forgotten"), (30, "Faint"), (60, "Clear"), (101, "Vivid"))

# Initial strength, how much it fades in a day, and the lower limit.
MEMORIES = {
    "companion killed": (90, 1, 50),
    "own wound": (70, 1, 40),
    "companion wounded": (60, 1, 20),
    "pilot wounded": (60, 1, 20),
    "pilot shot down": (60, 1, 20),
    "own promotion": (50, 1, 20),
    "claim confirmed": (40, 2, 0),
    "encounter": (0, 2, 0),
}


def _band(bands: tuple[tuple[int, str], ...], value: int) -> str:
    return next(word for limit, word in bands if value < limit)


def regard_band(value: int) -> str:
    """The word that the player sees for a regard."""
    return _band(REGARD_BANDS, value)


def memory_band(strength: int) -> str:
    return _band(MEMORY_BANDS, strength)


def _days(first: str, last: str) -> int:
    return (date.fromisoformat(last) - date.fromisoformat(first)).days


def _between(lowest: int, value: int, highest: int) -> int:
    return max(lowest, min(value, highest))


@dataclass(frozen=True)
class Memory:
    """What one companion remembers of one event. It holds no text."""

    owner: str
    kind: str
    person: str
    """The person whom the event is about, who may be the owner."""
    date: str
    initial: int
    event_key: str

    def strength(self, day: str) -> int:
        _, fades, lowest = MEMORIES[self.kind]
        return max(self.initial - fades * _days(self.date, day), min(self.initial, lowest))


@dataclass(frozen=True)
class SocialChange:
    """One line of the trace.

    The amounts of a state add up to the difference between its first and its latest
    stored value. The return to rest since then is calculated when it is read.
    """

    date: str
    rule: str
    owner: str
    state: str
    """``regard``, ``priority`` or ``credit``."""
    amount: int
    person: str = ""
    """The other person of a regard."""
    event_id: str = ""
    """Empty for the return to rest and for a limit."""
    basis: str = ""
    """``probable`` when the rule deduces that the companion heard of the event."""
    ruleset_version: int = RULESET_VERSION


@dataclass
class _Regard:
    value: int
    resting: int
    since: str
    frozen: bool = False

    def on(self, day: str) -> int:
        if self.frozen:
            return self.value
        steps = _days(self.since, day) // DAYS_PER_POINT
        distance = self.resting - self.value
        return self.value + _between(-steps, distance, steps)


@dataclass
class _Values:
    """The current Values, which stay near the ones drawn at creation."""

    baseline: dict[str, int]
    current: dict[str, int]


@dataclass
class _Effects:
    """What the events of one date do, before it is applied."""

    changes: list[SocialChange] = field(default_factory=list)
    encounters: list[SocialChange] = field(default_factory=list)
    memories: list[Memory] = field(default_factory=list)


class SocialState:
    """The state on one campaign date. Build it with :func:`project_social`."""

    def __init__(self, pilot: str, day: str) -> None:
        self.pilot = pilot
        self.date = day
        self.companions: dict[str, Companion] = {}
        self.statuses: dict[str, str] = {}
        self.memories: list[Memory] = []
        self.changes: list[SocialChange] = []
        self._values: dict[str, _Values] = {}
        self._regards: dict[tuple[str, str], _Regard] = {}
        self._ended = False
        self._died_in_mission = False

    # ── What the rest of the application reads ──

    def priority(self, person: str) -> int:
        return self._values[person].current["priority"]

    def credit(self, person: str) -> int:
        return self._values[person].current["credit"]

    def regard(self, owner: str, person: str) -> int:
        """How much the owner likes and trusts the other person."""
        return self._regards[owner, person].on(self.date)

    def recall(self, owner: str, participants: Collection[str]) -> list[Memory]:
        """The strongest memories about the owner or the other people of an encounter.

        An encounter about a lost companion names him too, although he is absent.
        """
        if self.statuses.get(owner) == "killed":
            return []
        found = [
            memory for memory in self.memories
            if memory.owner == owner and memory.strength(self.date) > 0
            and memory.person in {owner, *participants}
        ]
        found.sort(
            key=lambda memory: (memory.strength(self.date), memory.date, memory.event_key),
            reverse=True,
        )
        return found[:RECALLED]

    # ── Projection ──

    def _advance(self, day: str, events: list[Event], people: dict[str, Companion]) -> None:
        self.date = day
        for person in (e.aggregate_id for e in events if e.event_type == "character_created"):
            self._create(people[person])
        ended_before = self._ended
        self._update_statuses(events)
        # A pilot who is back from captivity takes part again from this date.
        self._freeze(False)
        if not (ended_before and self._ended):
            self._apply(self._effects(events))
        self._freeze(True)

    def _freeze(self, frozen: bool) -> None:
        """Freeze the relationships that ended, or release those that did not."""
        for (owner, person), regard in self._regards.items():
            ended = self._ended or "killed" in {
                self.statuses.get(owner), self.statuses.get(person)
            }
            if ended == frozen != regard.frozen:
                self._store(regard, owner, person, regard.on(self.date))
                regard.frozen = frozen

    def _create(self, companion: Companion) -> None:
        person = companion.person
        values = {"priority": companion.priority, "credit": companion.credit}
        self._values[person] = _Values(values, dict(values))
        for other in [self.pilot, *self.companions]:
            self._regards[person, other] = self._new_regard(companion)
            if other != self.pilot:
                self._regards[other, person] = self._new_regard(self.companions[other])
        self.companions[person] = companion
        if companion.fictional:
            self.statuses[person] = IN_SERVICE

    def _new_regard(self, owner: Companion) -> _Regard:
        resting = RESTING_REGARD[level(owner.personality.warmth)]
        return _Regard(resting, resting, self.date)

    def _update_statuses(self, events: list[Event]) -> None:
        for event in events:
            if event.event_type == "status_changed":
                self.statuses[event.aggregate_id] = event.facts["after"]
            elif event.event_type == "mission_flown" and died(event):
                self._died_in_mission = True
        if self._died_in_mission:
            self.statuses[self.pilot] = "killed"
        self._ended = self.statuses.get(self.pilot) in CAREER_ENDED

    def _effects(self, events: list[Event]) -> _Effects:
        effects = _Effects()
        for event in events:
            facts = event.facts
            person = event.aggregate_id
            if event.event_type == "claim_decided":
                self._about_claim(effects, event, facts["decision"] == "confirmed")
            elif event.event_type == "mission_flown":
                # When only a Dossier states his death on the date, this mission may be
                # the one that killed him.
                survived = not died(event) and (
                    self._died_in_mission or self.statuses.get(self.pilot) != "killed"
                )
                if survived and landing_of(facts["result"]) == "shot down":
                    for owner in self._informed(self.pilot):
                        self._regard(effects, event, "pilot shot down", owner, self.pilot, 3)
                        self._remember(effects, event, "pilot shot down", owner, self.pilot)
            elif event.event_type == "rank_changed" and facts["promotion"]:
                self._about_promotion(effects, event, person)
            elif event.event_type == "status_changed" and facts["before"] != UNKNOWN:
                if facts["after"] == "wounded":
                    self._about_wound(effects, event, person)
                elif facts["after"] == "killed" and person != self.pilot:
                    self._about_death(effects, event, person)
            elif event.event_type == "encounter_resolved":
                self._about_encounter(effects, event)
        return effects

    def _informed(self, about: str) -> list[str]:
        """The companions who probably heard of an event about somebody else."""
        return [
            person for person in self.companions
            if person != about and self.statuses.get(person) == IN_SERVICE
        ]

    def _proud(self, owner: str) -> bool:
        return level(self.credit(owner)) == "high"

    def _about_claim(self, effects: _Effects, event: Event, confirmed: bool) -> None:
        for owner in self._informed(self.pilot):
            if confirmed:
                amount = 0 if self._proud(owner) else 2
                self._regard(effects, event, "claim confirmed", owner, self.pilot, amount)
                self._remember(effects, event, "claim confirmed", owner, self.pilot)
            else:
                self._regard(effects, event, "claim rejected", owner, self.pilot, -2)

    def _about_promotion(self, effects: _Effects, event: Event, person: str) -> None:
        for owner in self._informed(person):
            amount = -3 if self._proud(owner) else 2
            self._regard(effects, event, "promotion", owner, person, amount)
        if person in self.companions and self.statuses.get(person) != "killed":
            self._value(effects, event, "own promotion", person, "priority", 3)
            self._remember(effects, event, "own promotion", person, person)

    def _about_wound(self, effects: _Effects, event: Event, person: str) -> None:
        kind = "pilot wounded" if person == self.pilot else "companion wounded"
        for owner in self._informed(person):
            self._regard(effects, event, kind, owner, person, 3)
            self._remember(effects, event, kind, owner, person)
        if person in self.companions:
            self._value(effects, event, "own wound", person, "credit", -3)
            self._remember(effects, event, "own wound", person, person)

    def _about_death(self, effects: _Effects, event: Event, person: str) -> None:
        for owner in self._informed(person):
            for other in [self.pilot, *self.companions]:
                if other not in {owner, person}:
                    self._regard(effects, event, "companion killed", owner, other, 4)
            if self.regard(owner, person) >= FRIEND:
                self._value(
                    effects, event, "companion killed", owner, "priority", -5, "probable"
                )
            self._remember(effects, event, "companion killed", owner, person)

    def _about_encounter(self, effects: _Effects, event: Event) -> None:
        pairs = set()
        for effect in event.facts["effects"]:
            owner, person = effect["owner"], effect["person"]
            amount, strength = effect.get("regard", 0), effect.get("memory", 0)
            if abs(amount) > MAX_ENCOUNTER_REGARD or not 0 <= strength <= MAX_ENCOUNTER_MEMORY:
                raise ValueError("an encounter exceeds the limits of its effects")
            if (owner, person) in pairs:
                raise ValueError("an encounter has two effects between the same people")
            pairs.add((owner, person))
            if amount:
                effects.encounters.append(SocialChange(
                    self.date, "encounter", owner, "regard", amount, person, event.event_id
                ))
            if strength and self.statuses.get(owner) != "killed":
                self._remember(effects, event, "encounter", owner, person, strength)

    def _regard(
        self, effects: _Effects, event: Event, rule: str, owner: str, person: str, amount: int
    ) -> None:
        effects.changes.append(SocialChange(
            self.date, rule, owner, "regard", amount, person, event.event_id, "probable"
        ))

    def _value(
        self, effects: _Effects, event: Event, rule: str, owner: str, state: str, amount: int,
        basis: str = "",
    ) -> None:
        effects.changes.append(SocialChange(
            self.date, rule, owner, state, amount, event_id=event.event_id, basis=basis
        ))

    def _remember(
        self, effects: _Effects, event: Event, kind: str, owner: str, person: str,
        strength: int | None = None,
    ) -> None:
        initial = MEMORIES[kind][0] if strength is None else strength
        if person != owner:
            regard = self.regard(owner, person)
            initial += SUBJECTIVE if regard >= FRIEND else -SUBJECTIVE if regard < COLD else 0
        effects.memories.append(Memory(
            owner, kind, person, self.date, _between(0, initial, 100), event.event_key
        ))

    def _apply(self, effects: _Effects) -> None:
        self.memories += effects.memories
        for person, values in self._values.items():
            for state, before in values.current.items():
                changes = [
                    change for change in effects.changes
                    if change.owner == person and change.state == state
                ]
                if not changes:
                    continue
                baseline = values.baseline[state]
                total = before + sum(change.amount for change in changes)
                near = _between(baseline - VALUE_LIMIT, total, baseline + VALUE_LIMIT)
                values.current[state] = _between(0, near, 100)
                self._trace(changes, values.current[state] - total)
        regards: dict[tuple[str, str], tuple[list[SocialChange], list[SocialChange]]] = {}
        for index, changes in enumerate((effects.changes, effects.encounters)):
            for change in changes:
                if change.state == "regard":
                    pair = change.owner, change.person
                    regards.setdefault(pair, ([], []))[index].append(change)
        for pair, (events, encounters) in regards.items():
            self._apply_regard(self._regards[pair], events, encounters)

    def _apply_regard(
        self, regard: _Regard, events: list[SocialChange], encounters: list[SocialChange]
    ) -> None:
        if regard.frozen:
            return
        before = regard.on(self.date)
        lowest, highest = REGARD_LIMITS
        total = before + sum(change.amount for change in events)
        # An encounter may already have taken it beyond the limits of the events.
        limited = _between(min(before, lowest), total, max(before, highest))
        final = limited + sum(change.amount for change in encounters)
        after = _between(0, final, 100)
        if after != before:
            first = (events or encounters)[0]
            self._store(regard, first.owner, first.person, before)
            regard.value = after
        # Otherwise nothing changed, so the days to the next point keep counting.
        self._trace(events, limited - total)
        self._trace(encounters, after - final)

    def _store(self, regard: _Regard, owner: str, person: str, value: int) -> None:
        """Store the value after the return to rest, and restart its count."""
        if value != regard.value:
            self.changes.append(SocialChange(
                self.date, "return to rest", owner, "regard", value - regard.value, person
            ))
        regard.value, regard.since = value, self.date

    def _trace(self, changes: list[SocialChange], limited: int) -> None:
        self.changes += changes
        if limited:
            first = changes[0]
            self.changes.append(SocialChange(
                self.date, "limit", first.owner, first.state, limited, first.person
            ))


def project_social(ledger: Iterable[Event], until: str = "") -> SocialState:
    """Values, Regard and Memory of every companion on the campaign date ``until``.

    Without a date, the state is that of the last event.
    """
    ledger = list(ledger)
    pilot, events = career_events(ledger, until)
    people = companions(ledger, until)
    state = SocialState(pilot, until)
    for day, group in groupby(events, key=lambda event: event.effective_at):
        state._advance(day, list(group), people)
    state.date = until or state.date
    return state
