"""Values, Regard and Memory of the companions, calculated from the events.

Implements docs/architecture/rpg-character-social-state.md. All events of one date read
the state from before that date, and their changes are applied together. The state is
always rebuilt from the events, so corrections and late evidence need nothing special.
"""
from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta
from itertools import groupby

from .rpg_companions import KNOW_ONLY_PILOT, Companion, companions, level
from .rpg_events import IN_SERVICE, RULESET_VERSION, UNKNOWN, Event, career_events
from .rpg_formation import FLIGHT_COMPANION, flights_together, is_present
from .rpg_observers import OBSERVER_COMPANION, is_two_seater
from .rpg_outcomes import CAREER_ENDED, died, fatal_missions, landing_of
from .rpg_traits import ACE, ALOOF, BRAGGART, GOOD_COMRADE, HARDENED, SURVIVOR, VETERAN

RESTING_REGARD = {"low": 45, "middle": 50, "high": 55}
RESTING_LIMITS = (35, 65)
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


# How each Trait of the pilot changes the resting value of a regard for him.
INFLUENCE = {
    VETERAN: 3, ACE: 5, SURVIVOR: 3, HARDENED: 0, BRAGGART: -5, GOOD_COMRADE: 5, ALOOF: -5,
}
# The same for a companion whose dimension or value is at one end of its scale.
INFLUENCE_EXCEPTIONS = {
    (ACE, "credit", "high"): -3,
    (HARDENED, "boldness", "high"): 5,
    (HARDENED, "boldness", "low"): -3,
    (GOOD_COMRADE, "priority", "low"): 8,
    (ALOOF, "priority", "low"): -8,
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

    The amounts of a state add up to the difference between its latest stored value and the
    one that it has without any event or Trait. The return to rest since then is calculated
    when it is read.
    """

    date: str
    rule: str
    owner: str
    state: str
    """``regard``, ``resting regard``, ``priority`` or ``credit``."""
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
    influence: dict[str, int] = field(default_factory=dict)
    """What each Trait, and the limit, add to the resting value."""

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

    def __init__(self, pilot: str, day: str, fatal: frozenset[str] = frozenset(),
                 flights: Mapping[str, Collection[str]] | None = None) -> None:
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
        self._fatal = fatal
        self._flights = flights or {}
        """The dates on which each flight companion flew with the pilot."""
        self._last_mission: tuple[str, ...] = ()
        """Date, time and aircraft of the last mission of the pilot."""
        self._traits: dict[str, Event] = {}
        """The latest change of each Trait that the pilot has or had."""
        self.lost: dict[str, int] = {}
        """What each man felt for the pilot before the date of a change of his status, by event."""
        self.learned: dict[str, list[str]] = {}
        """The companions who learned of each death, by event."""
        self._heard: dict[str, dict[str, Event]] = {}
        """The Traits that each companion knows, with the event that gave each."""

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
        yesterday = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
        for event in events:
            if event.event_type == "status_changed" and self.knows(event.aggregate_id, self.pilot):
                self.lost[event.event_key] = self._regards[event.aggregate_id, self.pilot].on(yesterday)
        self.date = day
        created = {e.aggregate_id for e in events if e.event_type == "character_created"}
        for person in sorted(created):
            self._create(people[person])
        ended_before = self._ended
        self._update_statuses(events)
        # A pilot who is back from captivity takes part again from this date.
        self._freeze(False)
        if not (ended_before and self._ended):
            self._apply(self._effects(events))
        self._hear(events, created)
        self._freeze(True)

    def _held(self) -> dict[str, Event]:
        return {
            trait: event for trait, event in self._traits.items()
            if event.facts["change"] == "gained"
        }

    def _hear(self, events: list[Event], created: Collection[str]) -> None:
        """Traits come last on a date. Then they reach whoever is in service."""
        for event in events:
            if event.event_type == "trait_changed":
                self._traits[event.facts["trait"]] = event
        held = self._held()
        for person, companion in self.companions.items():
            if person in created or self._in_touch(person):
                self._heard[person] = held
            regard = self._regards[person, self.pilot]
            if not regard.frozen:
                self._set_influence(companion, regard)

    def _influence(self, companion: Companion) -> dict[str, int]:
        scores = {
            "boldness": companion.personality.boldness,
            **self._values[companion.person].current,
        }
        influence = {}
        for trait in sorted(self._heard[companion.person]):
            exceptions = (
                amount for (name, score, end), amount in INFLUENCE_EXCEPTIONS.items()
                if name == trait and level(scores[score]) == end
            )
            influence[trait] = next(exceptions, INFLUENCE[trait])
        total = RESTING_REGARD[level(companion.personality.warmth)] + sum(influence.values())
        influence["limit"] = _between(RESTING_LIMITS[0], total, RESTING_LIMITS[1]) - total
        return influence

    def _set_influence(self, companion: Companion, regard: _Regard) -> None:
        before, after = regard.influence, self._influence(companion)
        regard.influence = after
        change = sum(after.values()) - sum(before.values())
        if change:
            # The return to rest up to today was toward the old value.
            self._store(regard, companion.person, self.pilot, regard.on(self.date))
            regard.resting += change
        for trait in sorted({*before, *after}):
            amount = after.get(trait, 0) - before.get(trait, 0)
            if amount:
                event_id, basis = self._cause(trait, companion.person, trait in before)
                self.changes.append(SocialChange(
                    self.date, trait, companion.person, "resting regard", amount, self.pilot,
                    event_id, basis,
                ))

    def _cause(self, trait: str, person: str, known: bool) -> tuple[str, str]:
        """The event that changed what a Trait means to a companion, and its basis."""
        if trait == "limit":
            return "", ""
        heard = self._heard[person].get(trait)
        if known and heard:
            # He knew it already, so what changed is one of his Values.
            scores = {score for name, score, _ in INFLUENCE_EXCEPTIONS if name == trait}
            for change in reversed(self.changes):
                if change.date != self.date:
                    break
                if change.owner == person and change.state in scores and change.event_id:
                    return change.event_id, change.basis
        return (heard or self._traits[trait]).event_id, "probable"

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
        for other in self._acquaintances(companion):
            self._regards[person, other] = self._new_regard(companion)
            if other != self.pilot:
                self._regards[other, person] = self._new_regard(self.companions[other])
        # He already knows the reputation of the pilot, so his regard starts from it.
        self._heard[person] = self._held()
        toward_pilot = self._regards[person, self.pilot]
        toward_pilot.influence = self._influence(companion)
        for trait, amount in toward_pilot.influence.items():
            if amount:
                event_id, basis = self._cause(trait, person, known=False)
                self.changes += [
                    SocialChange(
                        self.date, trait, person, state, amount, self.pilot, event_id, basis
                    )
                    for state in ("resting regard", "regard")
                ]
        toward_pilot.resting += sum(toward_pilot.influence.values())
        toward_pilot.value = toward_pilot.resting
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
            elif event.event_type == "mission_flown":
                if event.key_parts[2]:
                    self._last_mission = max(self._last_mission, tuple(map(str, event.key_parts)))
                self._died_in_mission = self._died_in_mission or died(event)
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
                survived = event.event_key not in self._fatal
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
            if person != about and self._in_touch(person)
        ]

    def _in_touch(self, person: str) -> bool:
        """Whether he is with the squadron, or lately flew with the pilot."""
        companion = self.companions[person]
        if companion.kind == FLIGHT_COMPANION:
            return is_present(companion.until, self._flights.get(person, ()), self.date)
        if companion.kind == OBSERVER_COMPANION and self._last_mission and not is_two_seater(self._last_mission[2]):
            return False  # Before the first mission, he is there because the squadron flies two-seaters.
        return self.statuses.get(person) == IN_SERVICE

    def _acquaintances(self, companion: Companion) -> list[str]:
        """The pilot, and the companions with whom he has a relationship."""
        if companion.kind in KNOW_ONLY_PILOT:
            return [self.pilot]
        return [self.pilot, *(
            other for other, known in self.companions.items() if known.kind not in KNOW_ONLY_PILOT
        )]

    def knows(self, owner: str, person: str) -> bool:
        return (owner, person) in self._regards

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
            if not self.knows(owner, person):
                continue
            amount = -3 if self._proud(owner) else 2
            self._regard(effects, event, "promotion", owner, person, amount)
        if person in self.companions and self.statuses.get(person) != "killed":
            self._value(effects, event, "own promotion", person, "priority", 3)
            self._remember(effects, event, "own promotion", person, person)

    def _about_wound(self, effects: _Effects, event: Event, person: str) -> None:
        kind = "pilot wounded" if person == self.pilot else "companion wounded"
        for owner in self._informed(person):
            if self.knows(owner, person):
                self._regard(effects, event, kind, owner, person, 3)
            self._remember(effects, event, kind, owner, person)
        if person in self.companions:
            self._value(effects, event, "own wound", person, "credit", -3)
            self._remember(effects, event, "own wound", person, person)

    def _about_death(self, effects: _Effects, event: Event, person: str) -> None:
        self.learned[event.event_key] = self._informed(person)
        for owner in self.learned[event.event_key]:
            for other in [self.pilot, *self.companions]:
                if other not in {owner, person} and self.knows(owner, other):
                    self._regard(effects, event, "companion killed", owner, other, 4)
            if self.knows(owner, person) and self.regard(owner, person) >= FRIEND:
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
        if self.knows(owner, person):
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
    state = SocialState(pilot, until, fatal_missions(pilot, events), flights_together(events))
    for day, group in groupby(events, key=lambda event: event.effective_at):
        state._advance(day, list(group), people)
    state.date = until or state.date
    return state
