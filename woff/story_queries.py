"""The social RPG of a stored career, as the views of the window. Nothing is written.

The states, the trace and the memories are those that the last import stored. Only the
comparison with the day before the last flight is calculated here, from the stored events.
"""
from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import date, timedelta

from .career_views import (
    CareerStory,
    CompanionStory,
    HeldTrait,
    OpenGoal,
    PilotCondition,
    PilotGoals,
    SquadronSpirits,
    StoryBand,
    StoryCause,
    StoryChange,
    StoryEncounter,
    StoryGoal,
    StoryMemory,
    StoryOwner,
    StoryState,
    StorySubject,
)
from .repositories.career_reader import CareerReader, Row
from .rpg_companions import Companion, companions, familiarity_band, level
from .rpg_condition import band, project_condition
from .rpg_encounters import ANSWERED, OPEN, closed_by, offers
from .rpg_events import (
    GOALS_SINCE,
    RULESET_VERSION,
    SQUADRON_SINCE,
    World,
    career_events,
    unmarked,
)
from .rpg_formation import FLIGHT_COMPANION, flights_together, is_present
from .rpg_goals import (
    CLOSED,
    MET,
    MISSED,
    Chosen,
    chosen,
    last_day,
    possible_goals,
    progress,
)
from .rpg_grief import GRIEF_SINCE, MISSING, losses
from .rpg_ground_crew import GROUND_CREW, MECHANIC
from .rpg_observers import OBSERVER_COMPANION
from .rpg_outcomes import CAREER_ENDED
from .rpg_social import RESTING_REGARD, Memory, memory_band, project_social, regard_band
from .rpg_squadron import SquadronMorale, project_squadron
from .rpg_squadron import word as squadron_word
from .rpg_story import (
    ENCOUNTER,
    Cause,
    Standing,
    TracedChange,
    already_ended,
    band_causes,
    moving_cause,
    squadron_causes,
    standings,
    traced,
)
from .rpg_traits import held_traits
from .ui_contracts import PilotId

log = logging.getLogger("WoFFWatch")
_STATES = (StorySubject.STRESS, StorySubject.MORALE, StorySubject.FATIGUE)
_CONDITION_CAUSES = 2
_REGARD_CAUSES = 3
_MEMORIES = 3
_SQUADRON_CAUSES = 3
_GAINS = (("grief", GRIEF_SINCE), ("squadron", SQUADRON_SINCE), ("goals", GOALS_SINCE))
_BEGUN = {StoryState.ACTIVE, StoryState.NEWER_RULES}

_Trace = dict[tuple[str, str, str], list[TracedChange]]


def story(reader: CareerReader, career: PilotId) -> CareerStory | None:
    """None for a database without the social RPG or without this career."""
    pilot = reader.pilot(career.value)
    if pilot is None or not reader.has_stories():
        return None
    world = reader.story_world(career.value)
    if world is None:
        return _without_story(reader, career, pilot)
    return _Telling(reader, career, world).story()


def story_key(reader: CareerReader, career: PilotId) -> object | None:
    """What the story of an active career is made of. While it is the same, so is the story."""
    world = reader.story_world(career.value) if reader.has_stories() else None
    if world is None:
        return None
    # The progress of a goal also follows evidence that gives no event.
    stated = (reader.story_evidence_key(career.value, str(world["id"]))
              if world["rulesetVersion"] == RULESET_VERSION else ())
    return world, reader.names(career.value), [row["id"] for row in reader.members(career.value)], stated


def _without_story(reader: CareerReader, career: PilotId, pilot: Row) -> CareerStory:
    results = [str(row["result"] or "") for row in reader.missions(career.value)]
    # The rules follow the dated Dossiers too; the status of the career is only for one without them.
    status = reader.dossier_status(career.value) or str(pilot["status"] or "")
    if already_ended(status, results):
        return CareerStory(career, StoryState.ENDED_BEFORE)
    day = reader.latest_campaign_date(career.value)
    if not day:
        return CareerStory(career, StoryState.NO_DATE)
    return CareerStory(career, StoryState.CAN_BEGIN, date.fromisoformat(day))


class _Telling:
    """One reading of one Campaign World."""

    def __init__(self, reader: CareerReader, career: PilotId, world: Row) -> None:
        self._reader = reader
        self._career = career.value
        self._world = str(world["id"])
        self._activation = date.fromisoformat(str(world["activation"]))
        self._nation = str(world["nation"])
        self._today = str(world["projectedAt"] or world["activation"])
        ruleset = world["rulesetVersion"]
        self._own_rules = ruleset == RULESET_VERSION
        self._older_rules = isinstance(ruleset, int) and ruleset < RULESET_VERSION
        self._gains = tuple(name for name, since in _GAINS if isinstance(ruleset, int) and ruleset < since)
        self._owner = StoryOwner(career, self._world)
        self._ledger = reader.story_events(self._world)
        self._pilot, self._events = career_events(self._ledger, self._today)
        self._by_id = {event.event_id: event for event in self._events}
        self._values: dict[tuple[str, str, str], int] = {
            (owner, person, state): value
            for _, owner, person, state, value in reader.story_rows("rpg_states", self._world, "owner")}
        self._trace: _Trace = {}
        for _, _, day, owner, person, state, amount, rule, basis, event_id, _ in reader.story_rows(
                "rpg_changes", self._world, "number"):
            self._trace.setdefault((owner, person, state), []).append(
                TracedChange(day, rule, amount, basis, event_id or ""))
        self._standings = standings(self._pilot, self._events)
        self._held = held_traits(self._ledger, self._today)
        self._losses = losses(self._ledger, self._today)
        # What newer rules say of the squadron cannot be calculated here.
        self._squadron = project_squadron(self._ledger, self._today) if self._own_rules else SquadronMorale()
        self._people = companions(self._ledger, self._today)
        self._names = {person: made.name for person, made in self._people.items() if made.name}
        for row in reader.names(self._career):
            self._names[str(row["id"])] = unmarked(" ".join(f"{row['fName'] or ''} {row['sName'] or ''}".split()))
        flown = flights_together(self._events)
        self._flying = {
            person: is_present(made.until, flown.get(person, ()), self._today)
            for person, made in self._people.items()
            # From the day when a Dossier details his name, the man of the Dossier takes his place.
            if made.kind == FLIGHT_COMPANION and not (made.until and self._today >= made.until)}

    def story(self) -> CareerStory:
        ended = self._standing(self._pilot).status in CAREER_ENDED
        shown = [str(row["id"]) for row in self._reader.members(self._career)]
        flying = sorted(self._flying, key=lambda person: (not self._flying[person], self._names[person], person))
        told = [self._companion(self._people[person])
                for person in (*shown, *GROUND_CREW, *flying) if person in self._people]
        return CareerStory(
            self._owner.career,
            StoryState.ENDED if ended else StoryState.NEWER_RULES if self._older_rules else StoryState.ACTIVE,
            self._activation, self._owner,
            None if ended else self._condition(),
            () if ended else self._changes(told),
            tuple(HeldTrait(self._owner, trait, date.fromisoformat(event.effective_at))
                  for trait, event in sorted(self._held.items(), key=lambda item: item[1].effective_at)),
            tuple(told), self._encounters(), None if ended else self._spirits(), self._gains,
            None if ended or not self._own_rules else self._goals())

    def _spirits(self) -> SquadronSpirits | None:
        word = self._squadron.word(self._today)
        if not word:
            return None
        causes = squadron_causes(
            word, traced(self._squadron.standing(self._today), self._pilot), self._by_id, _SQUADRON_CAUSES)
        return SquadronSpirits(self._owner, StoryBand(word, self._causes(causes)))

    # ── What he has set himself ──

    def _goals(self) -> PilotGoals:
        world = World(self._world, self._career, self._activation.isoformat(), self._nation)
        evidence, set_by_him = self._reader.story_evidence(world), chosen(self._events)
        last = set_by_him[-1] if set_by_him else None
        if last is not None and not last.end:
            until = last_day(last, self._pilot, self._events, self._today)
            so_far = progress(last, self._pilot, self._events, evidence, self._today)
            return PilotGoals(self._owner, OpenGoal(
                self._goal(last.name, until, last.men), last.key, last.goal.kind, so_far.count, so_far.waiting,
                until < self._today, last.date == self._today))
        return PilotGoals(
            self._owner, None,
            tuple(self._goal(one.name, one.last_day, one.men)
                  for one in possible_goals(world, self._ledger, evidence, self._today)),
            last.name if last is not None and last.end == CLOSED else "")

    def _goal(self, name: str, last: str, men: Sequence[str]) -> StoryGoal:
        named = [self._names.get(person, "") for person in men]
        if not all(named):
            log.warning("a companion of a goal is not shown, because he has no name")
        return StoryGoal(name, date.fromisoformat(last), tuple(sorted(filter(None, named))))

    def _goal_changes(self, first: str) -> list[StoryChange]:
        ended: list[Chosen] = [one for one in chosen(self._events) if one.end in {MET, MISSED} and one.ended >= first]
        return [StoryChange(self._owner, StorySubject.GOAL, one.name, one.end) for one in ended]

    def _weighs(self) -> str:
        """What he notices of the squadron. A grief is said instead, and a wound stops his spirits."""
        weight = self._squadron.weight(self._today)
        if not weight or self._losses.mourned(self._pilot, self._today) or (
                self._standing(self._pilot).status == "wounded"):
            return ""
        return "weighs" if weight > 0 else "lifts"

    def _encounters(self) -> tuple[StoryEncounter, ...]:
        """The answers are of the rules of this application, so an older story shows none."""
        if not self._own_rules:
            return ()
        condition = project_condition(self._ledger, self._today, lost=self._losses).condition
        answers = {event.facts["offer"]: event.facts for event in self._events
                   if event.event_type == "encounter_resolved" and "offer" in event.facts}
        found = []
        for offer, state in offers(self._ledger, self._today):
            name, about = self._names.get(offer.speaker, ""), self._names.get(offer.about, "")
            if state not in {OPEN, ANSWERED}:
                continue
            if not name or (offer.about and not about):
                log.warning("encounter left out, because its person has no name: %s", offer.encounter)
                continue
            one, two, three = (closed_by(offer.encounter, number, condition) for number in (1, 2, 3))
            given = answers.get(offer.key, {})
            found.append(StoryEncounter(
                self._owner, offer.key, offer.speaker, name, self._origin(offer.speaker), offer.encounter,
                offer.opening, about, (one, two, three), given.get("answer", 0), bool(given.get("own_way"))))
        return tuple(found)

    @staticmethod
    def _role(person: str) -> str:
        return "" if person not in GROUND_CREW else "mechanic" if person == MECHANIC else "adjutant"

    def _origin(self, person: str) -> str:
        made = self._people.get(person)
        return "observer" if made is not None and made.kind == OBSERVER_COMPANION else self._role(person)

    def _standing(self, person: str) -> Standing:
        return self._standings.get(person, Standing())

    def _causes(self, causes: Sequence[Cause], owner: str = "") -> tuple[StoryCause, ...]:
        return tuple(shown for cause in causes if (shown := self._shown(cause, owner)) is not None)

    def _shown(self, cause: Cause, owner: str = "") -> StoryCause | None:
        """``owner`` is the companion whose regard moved. He may have heard of a talk with another."""
        about = "" if cause.person in {"", self._pilot} else self._names.get(cause.person, "")
        if cause.person not in {"", self._pilot} and not about:
            log.warning("story cause left out, because its person has no name: %s", cause.kind)
            return None
        kind = "overheard" if cause.kind == ENCOUNTER and owner and cause.person != owner else cause.kind
        return StoryCause(kind, cause.raised, date.fromisoformat(cause.date) if cause.date else None,
                          about, cause.trait, cause.held,
                          self._role(cause.person), cause.count)

    def _condition(self) -> PilotCondition:
        def told(state: str) -> StoryBand:
            place = self._pilot, "", state
            word = band(state, self._values[place])
            return StoryBand(word, self._causes(band_causes(
                word, self._trace.get(place, ()), self._by_id, _CONDITION_CAUSES)))

        return PilotCondition(self._owner, told("fatigue"), told("morale"), told("stress"),
                              self._mourned(self._pilot), self._weighs())

    def _mourned(self, mourner: str) -> str:
        """The man of the largest grief. One without a name is never shown."""
        for grief in self._losses.mourned(mourner, self._today):
            if name := self._names.get(grief.person, ""):
                return name
            log.warning("grief left out, because its person has no name")
        return ""

    # ── Companions ──

    def _companion(self, person: Companion) -> CompanionStory:
        identity, standing = person.person, self._standing(person.person)
        role = self._role(identity)
        dead = standing.status == "killed"
        if dead and standing.first_known:
            return CompanionStory(self._owner, identity, self._names.get(identity, ""), dead=True)
        career = self._standing(self._pilot)
        ends = [found.since for found in (standing if dead else None,
                                          career if career.status in CAREER_ENDED else None) if found is not None]
        return CompanionStory(
            self._owner, identity, self._names.get(identity, ""), role, person.personality.descriptors(),
            self._regard(person),
            familiarity_band(self._familiarity(identity)),
            () if dead else self._memories(identity), dead,
            date.fromisoformat(min(ends)) if ends else None,
            identity in self._flying, not self._flying.get(identity, True),
            "" if ends or standing.status in {MISSING, "prisoner"} else self._mourned(identity))

    def _familiarity(self, person: str) -> int:
        one, other = sorted((person, self._pilot))
        return self._values[one, other, "familiarity"]

    def _regard(self, person: Companion) -> StoryBand:
        place = person.person, self._pilot, "regard"
        value, trace = self._values[place], self._trace.get(place, [])
        # The trace does not store the return to rest since its last line.
        since = value - RESTING_REGARD[level(person.personality.warmth)] - sum(change.amount for change in trace)
        if since:
            trace = [*trace, TracedChange(self._today, "return to rest", since)]
        word = regard_band(value)
        return StoryBand(word, self._causes(band_causes(
            word, trace, self._by_id, _REGARD_CAUSES,
            influences=self._trace.get((person.person, self._pilot, "resting regard"), ()),
            held=self._held, by_kind=True), person.person))

    def _memories(self, person: str) -> tuple[StoryMemory, ...]:
        kept = [
            Memory(owner, kind, about, day, initial, event_key)
            for _, owner, event_key, about, kind, day, initial in self._reader.story_rows(
                "rpg_memories", self._world, "date, eventKey")
            if owner == person]
        strengths = [(memory.strength(self._today), memory) for memory in kept]
        strengths.sort(key=lambda item: (item[0], item[1].date, item[1].event_key), reverse=True)
        told: list[StoryMemory] = []
        seen: set[tuple[str, str, str]] = set()
        for strength, memory in strengths:
            about = "" if memory.person in {person, self._pilot} else self._names.get(memory.person, "")
            kind = "overheard" if self._overheard(memory) else memory.kind
            same = kind, memory.person, memory.date
            if strength <= 0 or same in seen:
                continue  # Two victories confirmed on one day would be told with the same words.
            seen.add(same)
            if not about and memory.person not in {person, self._pilot}:
                log.warning("story memory left out, because its person has no name: %s", memory.kind)
                continue
            told.append(StoryMemory(kind, about, date.fromisoformat(memory.date), memory_band(strength)))
        return tuple(told[:_MEMORIES])

    def _overheard(self, memory: Memory) -> bool:
        return memory.kind == ENCOUNTER and any(
            event.event_key == memory.event_key and event.facts["speaker"] != memory.owner
            for event in self._events)

    # ── Since the last flight ──

    def _changes(self, told: Sequence[CompanionStory]) -> tuple[StoryChange, ...]:
        flown = [event.effective_at for event in self._events if event.event_type == "mission_flown"]
        if not flown or not self._own_rules:
            return ()  # The states of a day before need the rules that gave the stored ones.
        first = max(flown)
        before = (date.fromisoformat(first) - timedelta(days=1)).isoformat()
        return (*self._goal_changes(first), *self._trait_changes(before, first), *self._state_changes(before, first),
                *self._squadron_changes(before, first),
                *self._regard_changes(before, first, told))

    def _trait_changes(self, before: str, first: str) -> list[StoryChange]:
        earlier = held_traits(self._ledger, before)
        gained = [
            StoryChange(self._owner, StorySubject.TRAIT, "", trait,
                        StoryCause("trait gained", True, date.fromisoformat(event.effective_at), trait=trait, held=True))
            for trait, event in self._held.items() if trait not in earlier]
        lost = [StoryChange(self._owner, StorySubject.TRAIT, trait, "") for trait in earlier if trait not in self._held]
        return gained + lost

    def _since(self, place: tuple[str, str, str], first: str) -> list[TracedChange]:
        return [change for change in self._trace.get(place, ()) if change.date >= first]

    def _state_changes(self, before: str, first: str) -> list[StoryChange]:
        earlier = project_condition(self._ledger, before).condition
        found = []
        for subject in _STATES:
            place = self._pilot, "", subject.value
            was, now = getattr(earlier, subject.value), self._values[place]
            words = band(subject.value, was), band(subject.value, now)
            if words[0] != words[1]:
                cause = moving_cause(was, now, self._since(place, first), self._by_id)
                found.append(StoryChange(self._owner, subject, *words, self._shown(cause)))
        return found

    def _squadron_changes(self, before: str, first: str) -> list[StoryChange]:
        was, now = self._squadron.value(before), self._squadron.value(self._today)
        if was is None or now is None or squadron_word(was) == squadron_word(now) or any(
                event.event_type == "squadron_changed" and event.effective_at >= first for event in self._events):
            return []  # Two squadrons are not compared.
        since = traced((change for change in self._squadron.changes if change.date >= first), self._pilot)
        return [StoryChange(self._owner, StorySubject.SQUADRON, squadron_word(was), squadron_word(now),
                            self._shown(moving_cause(was, now, since, self._by_id)))]

    def _regard_changes(self, before: str, first: str, told: Sequence[CompanionStory]) -> list[StoryChange]:
        earlier = project_social(self._ledger, before)
        found = []
        for companion in told:
            if companion.dead or companion.regard is None or companion.person not in earlier.companions:
                continue
            was = earlier.regard(companion.person, self._pilot)
            place = companion.person, self._pilot, "regard"
            word = regard_band(was)
            if word != companion.regard.band:
                cause = moving_cause(was, self._values[place], self._since(place, first), self._by_id, by_kind=True)
                found.append(StoryChange(self._owner, StorySubject.REGARD, word, companion.regard.band,
                                         self._shown(cause, companion.person), companion.person))
        return found
