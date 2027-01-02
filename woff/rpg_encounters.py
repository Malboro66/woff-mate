"""Encounters: when a companion speaks to the pilot, and what each answer changes.

Implements docs/architecture/rpg-encounters.md. An offer is stored on the campaign date on
which it was considered, and an answer when the player gives it. Nothing here holds a line
of dialogue, reads a file or a clock, or draws a number.
"""
from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from functools import cached_property
from itertools import groupby

from .rpg_companions import Companion, companions, level
from .rpg_condition import Condition, band, project_condition
from .rpg_events import (
    GROUND_CREW,
    IN_SERVICE,
    UNKNOWN,
    Draft,
    Draw,
    Event,
    World,
    career_events,
    current_events,
    no_draw,
    reconcile,
)
from .rpg_formation import FLIGHT_COMPANION, flights_together, is_present
from .rpg_goals import MET, MISSED, Chosen, chosen, last_day
from .rpg_grief import ALIVE, EASED_BY, Losses, losses
from .rpg_ground_crew import ADJUTANT, MECHANIC
from .rpg_observers import OBSERVER_COMPANION, flies_two_seaters
from .rpg_outcomes import CAREER_ENDED, died, fatal_missions, landing_of
from .rpg_social import project_social
from .rpg_squadron import HIGH, SHAKEN, SUBDUED, SquadronMorale, project_squadron

SUPPORTIVE, NEUTRAL, DISMISSIVE = "supportive", "neutral", "dismissive"
FAMILIARITY = 3
MEMORY = 60
OPEN_DAYS = 14
MAX_OPEN = 3
DAYS_BETWEEN_OFFERS = 2
RETURN_DAYS, RETURN_MISSIONS = 30, 20
EVENT_WAITS = 14
MEMORY_DAYS = (5, 20)
HIGHEST_DRAW = 9999
EVERYDAY_BELOW = 5000
# The same limit after a date that brought nobody, and on the first date: somebody always comes.
EVERYDAY_AFTER_SILENCE = HIGHEST_DRAW + 1
SOCIABLE_WEIGHT = {"high": 4, "middle": 2, "low": 1}
# An answer with one of these marks is closed while the state is in the band.
MARKS = {"E": ("fatigue", "Exhausted"), "O": ("stress", "Overwrought"), "B": ("morale", "Broken")}
AWAY = frozenset({"wounded", "leave"})

EMPTY_BED, BACK, NEW_RANK, HARD_LANDING, SHORT_TABLE, CONFIRMED, REFUSED = range(1, 8)
NEW_COMRADE = 8
FAVOUR, WHAT_YOU_SAID, AS_YOU_TOLD, WHOSE_SIDE = range(9, 13)
STILL_HANDS, SIT_DOWN, QUIET_MAN = range(13, 16)
ALL_DAY, IN_A_FIGHT, BETWEEN_TWO, AWAKE, REPORTS = EVERYDAY = tuple(range(16, 21))
FEW_WORDS, HIS_THINGS, HIS_GLASS, HIS_NAME = GRIEF = tuple(range(21, 25))
WORDS_AT_DINNER, WHISTLE, GRAMOPHONE = SQUADRON = tuple(range(25, 28))
YOU_DID_IT, HARD_THING, WORTH_IT = GOAL = tuple(range(28, 31))
# The groups before everyday life, in their order.
FIRST = (*range(EMPTY_BED, NEW_COMRADE), *GRIEF, *SQUADRON, *GOAL, *range(NEW_COMRADE, ALL_DAY))
DAYS_BETWEEN_GRIEFS = 5
NAME_WAITS = 5
_ABOUT_A_GOAL = frozenset({"goal_set", "goal_given_up", "goal_ended", "status_changed", "mission_flown"})
QUIET_DAYS = 5
"""The mechanic speaks when the squadron has been low for more days than these."""


@dataclass(frozen=True)
class Answer:
    choice: str
    regard: int
    fatigue: int = 0
    morale: int = 0
    stress: int = 0
    mark: str = ""
    remembered: bool = False
    eases: bool = False
    """Whether it shortens the grief for the man whom the opening names."""
    squadron: int = 0
    """What it gives the spirits of the squadron."""


@dataclass(frozen=True)
class Encounter:
    answers: tuple[Answer, Answer, Answer]
    score: str
    """The dimension or value whose end makes the exception apply."""
    end: str
    exception: Mapping[int, int]
    """The regard of the answers that the exception changes, by number."""


def _s(regard: int, f: int = 0, m: int = 0, s: int = 0, mark: str = "", memory: bool = False,
       eases: bool = False, q: int = 0) -> Answer:
    return Answer(SUPPORTIVE, regard, f, m, s, mark, memory, eases, q)


def _n(regard: int, f: int = 0, m: int = 0, s: int = 0, mark: str = "", memory: bool = False) -> Answer:
    return Answer(NEUTRAL, regard, f, m, s, mark, memory)


def _d(regard: int, f: int = 0, m: int = 0, s: int = 0, mark: str = "", memory: bool = False,
       q: int = 0) -> Answer:
    return Answer(DISMISSIVE, regard, f, m, s, mark, memory, squadron=q)


ENCOUNTERS: dict[int, Encounter] = {
    EMPTY_BED: Encounter(
        (_s(8, m=5, s=5, mark="O", memory=True), _n(0), _d(-4, s=-3, memory=True)),
        "priority", "low", {3: -8}),
    BACK: Encounter((_s(6, f=5, m=5, mark="E"), _n(1), _d(-4)), "discipline", "high", {2: 3}),
    NEW_RANK: Encounter(
        (_s(5, memory=True), _n(2), _d(-5, m=5, memory=True)), "priority", "high", {2: 5}),
    HARD_LANDING: Encounter(
        (_s(6, f=5, s=-5, mark="E"), _n(2), _d(-6, f=-3, memory=True)), "discipline", "high", {2: -1}),
    SHORT_TABLE: Encounter(
        (_s(6, f=5, s=-3, mark="E", memory=True), _n(0, f=-3), _d(-6, f=-3, memory=True)),
        "priority", "high", {2: 2}),
    CONFIRMED: Encounter((_s(5), _n(1, m=3), _d(-5, m=6)), "credit", "high", {1: 1, 3: 0}),
    REFUSED: Encounter(
        (_s(5, mark="O"), _n(-1, m=3), _d(-6, m=5, memory=True)), "discipline", "high", {2: 2}),
    NEW_COMRADE: Encounter(
        (_s(6, f=3, m=3, mark="E"), _n(0), _d(-5, memory=True)), "sociability", "low", {2: 3}),
    FAVOUR: Encounter((_s(4, f=-8), _s(6, f=3, s=-3, mark="E"), _d(-5)), "warmth", "low", {2: 3}),
    WHAT_YOU_SAID: Encounter((_s(7, m=-3, s=-3, mark="B"), _n(2), _d(-7)), "boldness", "high", {3: -4}),
    AS_YOU_TOLD: Encounter((_s(5, m=3), _n(3, mark="O"), _d(-6)), "discipline", "high", {1: 7}),
    WHOSE_SIDE: Encounter((_s(6, f=3, mark="E"), _n(0), _d(-5, s=-2)), "boldness", "high", {2: 3}),
    STILL_HANDS: Encounter(
        (_s(6, s=-10), _n(0), _d(-6, s=-3, memory=True)), "priority", "high", {1: 2}),
    SIT_DOWN: Encounter((_s(5, f=-8), _n(1, f=3), _d(-6, memory=True)), "discipline", "high", {2: 3}),
    QUIET_MAN: Encounter((_s(6, m=8), _n(0, m=2), _d(-6, memory=True)), "warmth", "low", {1: 3}),
    ALL_DAY: Encounter((_s(6, f=3, mark="E"), _n(0), _d(-5, memory=True)), "sociability", "low", {1: 3}),
    IN_A_FIGHT: Encounter(
        (_s(5, memory=True), _n(2, memory=True), _d(-5, memory=True)), "boldness", "high", {1: -1, 2: 6}),
    # What the adjutant feels, and who gains less, is in _between_two.
    BETWEEN_TWO: Encounter((_s(6, memory=True), _n(-2), _d(-5, memory=True)), "priority", "high", {1: 4}),
    AWAKE: Encounter(
        (_s(6, f=8, m=3, mark="E", memory=True), _n(0), _d(-4, f=-3)), "discipline", "high", {3: 0}),
    REPORTS: Encounter(
        (_s(6, f=6, mark="E"), _n(2, f=3), _d(-6, f=-3, memory=True)), "credit", "high", {2: 0}),
    FEW_WORDS: Encounter(
        (_s(5, f=3, mark="E", eases=True, q=4), _n(1), _d(-5, s=-3)), "sociability", "low", {2: 3}),
    HIS_THINGS: Encounter(
        (_s(6, s=5, mark="O", eases=True), _n(0), _d(-3, s=-3)), "priority", "high", {2: 2}),
    HIS_GLASS: Encounter((_s(6, f=5, mark="E", eases=True), _n(2), _d(-6)), "warmth", "low", {3: 0}),
    HIS_NAME: Encounter((_s(6, s=5, mark="O", eases=True), _n(2), _d(-6)), "discipline", "high", {3: 2}),
    WORDS_AT_DINNER: Encounter((_s(5, f=3, mark="B", q=6), _n(0), _d(-4, q=-3)), "sociability", "low", {2: 3}),
    WHISTLE: Encounter((_s(6, f=3, mark="E", q=4), _n(1), _d(-5, q=-2)), "discipline", "high", {3: -1}),
    GRAMOPHONE: Encounter((_s(5, f=8, mark="E", q=3), _n(0), _d(-6, q=-5)), "discipline", "high", {3: 0}),
    YOU_DID_IT: Encounter((_s(5), _n(1, m=2), _d(-5)), "credit", "high", {3: 0}),
    HARD_THING: Encounter((_s(5, m=3, mark="B"), _n(1), _d(-5)), "discipline", "high", {2: 3}),
    WORTH_IT: Encounter((_s(5, m=3, mark="B"), _n(0), _d(-5)), "sociability", "low", {2: 3}),
}
# The answers of the mechanic's encounter that also reach the adjutant.
_ADJUTANT_REGARD = {1: -4, 3: 5}


# ── Offers ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Offer:
    key: str
    date: str
    encounter: int
    speaker: str
    about: str = ""
    """The man whom the opening names, when it names one."""
    cause: str = ""
    """The key of the event or of the answer behind the encounter."""
    opening: int = 1
    """2 when the encounter had already been offered."""
    closes: tuple[str, ...] = ()
    """The oldest open offer, which this one closed because there were too many."""


ANSWERED, CLOSED, SUSPENDED, OPEN = "answered", "closed", "suspended", "open"


def _days(first: str, last: str) -> int:
    return (date.fromisoformat(last) - date.fromisoformat(first)).days


def _offer(event: Event) -> Offer | None:
    facts = event.facts
    if not facts["encounter"]:
        return None
    return Offer(
        event.event_key, event.effective_at, facts["encounter"], facts["speaker"],
        facts["about"], facts["cause"], facts["opening"], tuple(facts["closes"]),
    )


@dataclass
class _Trigger:
    """What makes an encounter possible: who speaks, and about what."""

    speaker: str
    cause: str = ""
    about: str = ""


@dataclass
class _Campaign:
    """The events of one career, as the rules of the encounters read them."""

    ledger: list[Event]
    until: str = ""
    pilot: str = field(init=False)
    events: list[Event] = field(init=False)
    people: dict[str, Companion] = field(init=False)
    offers: list[Offer] = field(init=False)
    answers: dict[str, Event] = field(init=False)
    """The answer to each offer."""

    def __post_init__(self) -> None:
        self.pilot, self.events = career_events(self.ledger, self.until)
        self.people = companions(self.ledger, self.until)
        self.offers, self.answers = [], {}
        for event in self.events:
            if event.event_type == "encounter_considered" and (offer := _offer(event)):
                self.offers.append(offer)
            elif event.event_type == "encounter_resolved" and "offer" in event.facts:
                self.answers[event.facts["offer"]] = event
        self._fatal = fatal_missions(self.pilot, self.events)
        self.flown = flights_together(self.events)
        self.missions = [event for event in self.events if event.event_type == "mission_flown"]
        self.flights = [tuple(map(str, event.key_parts)) for event in self.missions]

    @cached_property
    def losses(self) -> Losses:
        return losses(self.ledger, self.until)

    @cached_property
    def squadron(self) -> SquadronMorale:
        return project_squadron(self.ledger, self.until)

    @cached_property
    def goals(self) -> list[Chosen]:
        return chosen(self.events)

    # ── People ──

    def status(self, person: str, day: str) -> str:
        found, fallen = UNKNOWN, False
        for event in self.events:
            if event.effective_at > day:
                break
            if event.event_type == "status_changed" and event.aggregate_id == person:
                found = event.facts["after"]
            elif event.event_type == "mission_flown" and person == self.pilot and died(event):
                fallen = True
        return "killed" if fallen else found

    def present(self, person: str, day: str) -> bool:
        companion = self.people.get(person)
        if companion is None or companion.created_at > day:
            return False
        if companion.fictional:
            return True
        if companion.kind == FLIGHT_COMPANION:
            return is_present(companion.until, self.flown.get(person, ()), day)
        if companion.kind == OBSERVER_COMPANION and not flies_two_seaters(self.flights, day):
            return False
        return self.status(person, day) == IN_SERVICE

    def fliers(self, day: str) -> list[str]:
        return [
            person for person in sorted(self.people)
            if person not in GROUND_CREW and self.present(person, day)
        ]

    # ── What each encounter needs ──

    def serves(self, encounter: int, event: Event) -> bool:
        """Whether an event can bring one of the first encounters, whatever its date."""
        kind, facts, own = event.event_type, event.facts, event.aggregate_id == self.pilot
        if encounter == EMPTY_BED:
            return (kind == "status_changed" and not own and facts["after"] == "killed"
                    and facts["before"] != UNKNOWN)
        if encounter == BACK:
            return (kind == "status_changed" and own and facts["before"] == "wounded"
                    and facts["after"] == IN_SERVICE)
        if encounter == NEW_RANK:
            return kind == "rank_changed" and own and bool(facts["promotion"])
        if encounter == HARD_LANDING:
            return (kind == "mission_flown" and bool(landing_of(facts["result"]))
                    and event.event_key not in self._fatal)
        if encounter == SHORT_TABLE:
            return kind == "mission_flown" and bool(facts["not_returned"])
        if encounter in {YOU_DID_IT, HARD_THING}:
            return kind == "goal_ended" and facts["end"] == (MET if encounter == YOU_DID_IT else MISSED)
        wanted = {CONFIRMED: "confirmed", REFUSED: "rejected"}.get(encounter)
        return kind == "claim_decided" and facts["decision"] == wanted

    def triggers(
        self, encounter: int, day: str, begins: str, condition: Condition,
        formations: Mapping[str, Collection[str]],
    ) -> list[_Trigger]:
        """Everybody who could speak now, each with the latest thing to speak about."""
        if encounter in GRIEF:
            return self._about_the_dead(encounter, day, begins)
        if encounter in SQUADRON:
            return [_Trigger(person) for person in self._about_the_squadron(encounter, day)]
        if encounter in GOAL:
            return self._about_the_goal(encounter, day, begins)
        # A death that the group Grief told still serves encounter 1.
        used = {offer.cause for offer in self.offers if offer.encounter not in GRIEF}
        if encounter <= REFUSED:
            waits = 0 if encounter == SHORT_TABLE else EVENT_WAITS
            causes = [
                event for event in self.events
                if begins < event.effective_at <= day and event.event_key not in used
                and _days(event.effective_at, day) <= waits and self.serves(encounter, event)
            ]
            if not causes:
                return []
            cause = causes[-1]
            about = cause.aggregate_id if encounter == EMPTY_BED else ""
            return [
                _Trigger(person, cause.event_key, about)
                for person in self._speakers(encounter, day, formations)
            ]
        if encounter == NEW_COMRADE:
            spoken = {offer.speaker for offer in self.offers if not self._withdrawn(offer)}
            created = {
                event.aggregate_id: event.event_key for event in self.events
                if event.event_type == "character_created"
            }
            return [
                _Trigger(person, created[person]) for person in self.fliers(day)
                if self.people[person].kind == FLIGHT_COMPANION and person not in spoken
            ]
        if encounter <= WHOSE_SIDE:
            return self._remembered(encounter, day, used)
        if encounter <= QUIET_MAN:
            state, words = {
                STILL_HANDS: ("stress", {"Strained", "Overwrought"}),
                SIT_DOWN: ("fatigue", {"Worn", "Exhausted"}),
                QUIET_MAN: ("morale", {"Low", "Broken"}),
            }[encounter]
            if band(state, getattr(condition, state)) not in words:
                return []
        return [
            _Trigger(person) for person in self._speakers(encounter, day, formations)
            if encounter not in EVERYDAY or not self.losses.mourned(person, day)
        ]

    def _about_the_dead(self, encounter: int, day: str, begins: str) -> list[_Trigger]:
        told = [offer for offer in self.offers if offer.encounter in GRIEF]
        if any(_days(offer.date, day) < DAYS_BETWEEN_GRIEFS for offer in told):
            return []
        over = {offer.about for offer in told if offer.encounter == encounter}
        if encounter == FEW_WORDS:
            dead = [
                event for event in self.losses.deaths
                if begins < event.effective_at <= day and event.aggregate_id not in over
                and _days(event.effective_at, day) <= EVENT_WAITS
                and self.status(event.aggregate_id, day) == "killed"
            ]
            if not dead:
                return []
            latest = max(event.effective_at for event in dead)
            about = min((event for event in dead if event.effective_at == latest), key=lambda event: event.aggregate_id)
            return [
                _Trigger(person, about.event_key, about.aggregate_id)
                for person in self.fliers(day) or [ADJUTANT]
            ]
        mourners = {ADJUTANT: self.pilot} if encounter == HIS_THINGS else {
            person: person for person in (*self.fliers(day), MECHANIC)}
        waits = NAME_WAITS if encounter == HIS_NAME else 0
        found = []
        for speaker, mourner in mourners.items():
            griefs = [
                grief for grief in self.losses.mourned(mourner, day)
                if grief.person not in over and _days(grief.date, day) >= waits
            ]
            if griefs:
                found.append(_Trigger(speaker, griefs[0].cause, griefs[0].person))
        return found

    def _about_the_squadron(self, encounter: int, day: str) -> list[str]:
        word = self.squadron.word(day)
        if encounter == WORDS_AT_DINNER:
            return [ADJUTANT] if word == SHAKEN else []
        if encounter == WHISTLE:
            return [MECHANIC] if word == SUBDUED and self.squadron.days_low(day) > QUIET_DAYS else []
        if word != HIGH or self.losses.mourned(self.pilot, day) or any(
            event.effective_at == day and self._killed(event) for event in self.events
        ):
            return []
        return [person for person in self.fliers(day) if not self.losses.mourned(person, day)]

    def _about_the_goal(self, encounter: int, day: str, begins: str) -> list[_Trigger]:
        if self.losses.mourned(self.pilot, day):
            return []
        # What was missed by the records of one day may turn out to be met, so each encounter counts for itself.
        told = {offer.cause for offer in self.offers if offer.encounter == encounter}
        if encounter == WORTH_IT:
            return [
                _Trigger(ADJUTANT, one.key) for one in self.goals
                if one.date < day and one.key not in told and not (one.end and one.ended <= day)
                and day <= (last := last_day(one, self.pilot, self.events, day))
                and 2 * _days(one.date, day) >= _days(one.date, last)
            ][-1:]
        causes = [
            event for event in self.events
            if begins < event.effective_at <= day and event.event_key not in told
            and _days(event.effective_at, day) <= EVENT_WAITS and self.serves(encounter, event)
        ]
        people = [MECHANIC] if encounter == HARD_THING else [
            person for person in self.fliers(day) if not self.losses.mourned(person, day)] or [MECHANIC]
        return [_Trigger(person, causes[-1].event_key) for person in people] if causes else []

    def _killed(self, event: Event) -> bool:
        """Whether an event states the death of a companion, as encounter 1 reads it."""
        return self.serves(EMPTY_BED, event)

    def _speakers(
        self, encounter: int, day: str, formations: Mapping[str, Collection[str]]
    ) -> list[str]:
        if encounter in {BACK, HARD_LANDING, SIT_DOWN, ALL_DAY, BETWEEN_TWO}:
            return [MECHANIC]
        if encounter in {NEW_RANK, REFUSED, QUIET_MAN, REPORTS}:
            return [ADJUTANT]
        fliers = self.fliers(day)
        if encounter in {SHORT_TABLE, IN_A_FIGHT}:
            # mission.log never names an observer, and he does not choose where the machine goes.
            fliers = [person for person in fliers if self.people[person].kind != OBSERVER_COMPANION]
        if encounter == SHORT_TABLE:
            # Without the names of a formation, nobody is known to have stayed on the ground.
            flew = formations.get(day)
            fliers = [] if flew is None else [person for person in fliers if person not in flew]
        otherwise = {EMPTY_BED: ADJUTANT, SHORT_TABLE: MECHANIC, STILL_HANDS: MECHANIC}
        return fliers or ([otherwise[encounter]] if encounter in otherwise else [])

    def _remembered(self, encounter: int, day: str, used: Collection[str]) -> list[_Trigger]:
        found: dict[str, _Trigger] = {}
        for event in self.answers.values():
            facts = event.facts
            first, last = MEMORY_DAYS
            if not first <= _days(event.effective_at, day) <= last or event.event_key in used:
                continue
            told, number, speaker = facts["encounter"], facts["answer"], facts["speaker"]
            answer = ENCOUNTERS[told].answers[number - 1]
            if not answer.remembered:
                continue
            if encounter == WHOSE_SIDE and told == BETWEEN_TWO:
                speaker = ADJUTANT if number == 1 else MECHANIC
            elif not (
                (encounter == FAVOUR and told in {SHORT_TABLE, AWAKE} and answer.choice == SUPPORTIVE)
                or (encounter == AS_YOU_TOLD and told == IN_A_FIGHT)
                or (encounter == WHAT_YOU_SAID and answer.choice == DISMISSIVE
                    and told not in {IN_A_FIGHT, BETWEEN_TWO})
            ):
                continue
            if self.present(speaker, day):
                found[speaker] = _Trigger(speaker, event.event_key)
        return [found[person] for person in sorted(found)]

    def may_return(self, encounter: int, day: str) -> bool:
        last = max((offer.date for offer in self.offers if offer.encounter == encounter), default="")
        if encounter == NEW_COMRADE or not last:
            return True
        flown = sum(last < mission.effective_at <= day for mission in self.missions)
        return _days(last, day) >= RETURN_DAYS and flown >= RETURN_MISSIONS

    # ── The state of an offer ──

    def state(self, offer: Offer, day: str) -> str:
        if offer.key in self.answers:
            return ANSWERED
        if (
            _days(offer.date, day) > OPEN_DAYS
            or any(offer.key in other.closes for other in self.offers)
            or offer.speaker not in self.people
            or self._left(offer, day)
            or not self._holds(offer)
            or offer.encounter in GRIEF and self._alive(offer, day)
            or offer.encounter in SQUADRON and self._over(offer, day)
            or offer.encounter == WORTH_IT and self._decided(offer, day)
        ):
            return CLOSED
        return SUSPENDED if self.status(self.pilot, day) in AWAY else OPEN

    def _left(self, offer: Offer, day: str) -> bool:
        """Whether the career ended or the companion left since the offer, even for a while.

        A file read later may correct what closed the offer, but the offer stays closed. So what
        was known is looked at again after each reading, whose events have one time of recording.
        """
        speaker = self.people[offer.speaker]
        until = speaker.until
        if self._withdrawn(offer) or until and day >= until:
            return True
        made = self.ledger[self._made(offer)].recorded_at
        known: dict[str, Event] = {}
        since = False
        for recorded_at, read in groupby(self.ledger, key=lambda event: event.recorded_at):
            relevant = [
                event for event in read if event.event_type in {"status_changed", "mission_flown"}
                and event.effective_at <= day
            ]
            known.update((event.event_key, event) for event in relevant)
            first = not since and recorded_at == made
            since = since or first
            if not since or not (relevant or first):
                continue
            current = [event for event in known.values() if not event.withdrawn]
            if (
                any(event.event_type == "mission_flown" and died(event) for event in current)
                or speaker.kind == OBSERVER_COMPANION and _in_single_seaters(current, offer.date)
                or not CAREER_ENDED.isdisjoint(_statuses(current, self.pilot, offer.date))
                or speaker.kind in {"companion", OBSERVER_COMPANION}
                and _statuses(current, offer.speaker, offer.date) != {IN_SERVICE}
            ):
                return True
        return False

    def _withdrawn(self, offer: Offer) -> bool:
        """Whether the flights that made the speaker a companion once stopped counting."""
        return any(
            event.withdrawn and event.event_type == "character_created"
            and event.aggregate_id == offer.speaker for event in self.ledger[self._made(offer):]
        )

    def _made(self, offer: Offer) -> int:
        return next(index for index, event in enumerate(self.ledger) if event.event_key == offer.key)

    def _holds(self, offer: Offer) -> bool:
        """Whether the evidence never took back what brought the offer."""
        if offer.encounter > REFUSED and offer.encounter not in {*GRIEF, YOU_DID_IT, HARD_THING}:
            return True
        served = EMPTY_BED if offer.encounter in GRIEF else offer.encounter
        latest = [event for event in self.events if event.event_key == offer.cause]
        later = [event for event in self.ledger[self._made(offer):] if event.event_key == offer.cause]
        return bool(latest) and all(
            not event.withdrawn and self.serves(served, event) for event in latest + later
        )

    def _alive(self, offer: Offer, day: str) -> bool:
        """Whether what was known at the offer, or read after it, ever said that its man is alive."""
        death = next(event.effective_at for event in self.ledger if event.event_key == offer.cause)
        made = self._made(offer)
        return any(
            event.event_type == "status_changed" and event.aggregate_id == offer.about and not event.withdrawn
            and death < event.effective_at <= day and event.facts["after"] in ALIVE
            for event in [*current_events(self.ledger[:made]), *self.ledger[made:]]
        )

    def _over(self, offer: Offer, day: str) -> bool:
        """Whether what was known at the offer, or read after it, ever ended its occasion."""
        made = self._made(offer)
        return any(
            not event.withdrawn and offer.date <= event.effective_at <= day
            and (event.event_type == "squadron_changed" or offer.encounter == GRAMOPHONE and self._killed(event))
            for event in [*current_events(self.ledger[:made]), *self.ledger[made:]]
        )

    def _decided(self, offer: Offer, day: str) -> bool:
        """Whether what was known at the offer, or after any later reading, ever said that its goal was over."""
        made = self.ledger[self._made(offer)].recorded_at
        known: dict[str, Event] = {}
        since, latest = False, ""
        for recorded_at, read in groupby(self.ledger, key=lambda event: event.recorded_at):
            seen = [event for event in read if event.effective_at <= day]
            relevant = [event for event in seen if event.event_type in _ABOUT_A_GOAL]
            before, latest = latest, max([latest, *(event.effective_at for event in seen)])
            known.update((event.event_key, event) for event in relevant)
            since = since or recorded_at == made
            if since and (relevant or latest > before) and self._ended(known.values(), offer.cause, latest):
                return True
        return self._ended(known.values(), offer.cause, day)

    def _ended(self, known: Iterable[Event], goal: str, day: str) -> bool:
        events = sorted((event for event in known if not event.withdrawn), key=lambda event: event.order)
        one = next((one for one in chosen(events) if one.key == goal), None)
        return one is None or bool(one.end) or day > last_day(one, self.pilot, events, day)


def _in_single_seaters(events: Iterable[Event], day: str) -> bool:
    """Whether the squadron flew single-seaters on any date from this one on."""
    flights = [tuple(map(str, event.key_parts)) for event in events if event.event_type == "mission_flown"]
    return any(not flies_two_seaters(flights, flown[0]) for flown in flights if flown[0] >= day)


def _statuses(events: Iterable[Event], person: str, day: str) -> set[str]:
    """The status of one character on a date and every one after it."""
    changes = sorted(
        (event for event in events
         if event.event_type == "status_changed" and event.aggregate_id == person),
        key=lambda event: event.effective_at,
    )
    before = [event for event in changes if event.effective_at <= day][-1:]
    return {event.facts["after"] for event in before + [e for e in changes if e.effective_at > day]}


def offers(ledger: Iterable[Event], day: str) -> list[tuple[Offer, str]]:
    """Every offer up to a campaign date, the oldest first, with its state on that date."""
    campaign = _Campaign(list(ledger), day)
    return [(offer, campaign.state(offer, day)) for offer in campaign.offers]


# ── When an encounter happens ─────────────────────────────────────────────


def begin_encounters(world: World, ledger: Iterable[Event], day: str, recorded_at: str) -> list[Event]:
    """For a career that receives these rules later: no encounter is about a date up to ``day``."""
    return _record(world, ledger, day, {"begins": True, "draws": [], "encounter": 0}, recorded_at)


def _record(
    world: World, ledger: Iterable[Event], day: str, payload: dict, recorded_at: str
) -> list[Event]:
    draft = Draft("encounter_considered", (day,), day, payload, ("career", world.career_id), "Rule")
    return reconcile(world, ledger, [draft], no_draw, recorded_at, frozenset())


def _choose(draw: int, weights: Sequence[int]) -> int:
    place, total = draw * sum(weights) // (HIGHEST_DRAW + 1), 0
    for index, weight in enumerate(weights):
        total += weight
        if total > place:
            return index
    raise ValueError("nothing to choose")


def consider(
    world: World,
    ledger: Iterable[Event],
    draw: Draw,
    recorded_at: str = "",
    formations: Mapping[str, Collection[str]] | None = None,
) -> list[Event]:
    """The offers of every campaign date with a mission that was not considered yet.

    ``formations`` has, for each date whose formation is known, the companions who flew.
    """
    ledger, added = list(ledger), []
    campaign = _Campaign(ledger)
    considered = [event for event in campaign.events if event.event_type == "encounter_considered"]
    begins = max(
        (event.effective_at for event in considered if event.facts.get("begins")),
        default=world.activation,
    )
    latest = max((event.effective_at for event in considered), default=begins)
    dates = sorted({mission.effective_at for mission in campaign.missions})
    waiting = [day for day in dates if day > latest]
    if not waiting:
        return []
    quiet = not considered or not max(considered, key=lambda event: event.effective_at).facts["encounter"]
    changes = project_condition(ledger, lost=campaign.losses).changes
    for day in waiting:
        previous = max((earlier for earlier in dates if earlier < day), default="")
        last_offer = max((offer.date for offer in campaign.offers), default="")
        status = campaign.status(campaign.pilot, day)
        if status in CAREER_ENDED or status in AWAY or last_offer and (
            last_offer == previous or _days(last_offer, day) < DAYS_BETWEEN_OFFERS
        ):
            continue
        condition = next(
            (change.after for change in reversed(changes) if change.date <= day), Condition()
        )
        payload = _considered(world, campaign, day, begins, condition, formations or {}, draw, quiet)
        events = _record(world, ledger, day, payload, recorded_at)
        quiet = not payload["encounter"]
        added += events
        ledger += events
        campaign.offers += [offer for event in events if (offer := _offer(event))]
    return added


def _considered(
    world: World, campaign: _Campaign, day: str, begins: str, condition: Condition,
    formations: Mapping[str, Collection[str]], draw: Draw, quiet: bool,
) -> dict:
    draws = list(draw(f"{world.world_id}:encounter:{day}", 3, HIGHEST_DRAW))
    if len(draws) != 3 or not all(0 <= number <= HIGHEST_DRAW for number in draws):
        raise ValueError("the supplied draws are outside their range")
    chance, which, who = draws

    def able(encounter: int) -> list[_Trigger]:
        if not campaign.may_return(encounter, day):
            return []
        return campaign.triggers(encounter, day, begins, condition, formations)

    chosen, people = 0, []
    for encounter in FIRST:
        if people := able(encounter):
            chosen = encounter
            break
    if not chosen and chance < (EVERYDAY_AFTER_SILENCE if quiet else EVERYDAY_BELOW):
        everyday = [(encounter, found) for encounter in EVERYDAY if (found := able(encounter))]
        if everyday:
            chosen, people = everyday[_choose(which, [1] * len(everyday))]
    if not chosen:
        return {"draws": draws, "encounter": 0}
    trigger = people[_choose(who, [
        SOCIABLE_WEIGHT[level(campaign.people[item.speaker].personality.sociability)]
        for item in people
    ])]
    still_open = [offer for offer in campaign.offers if campaign.state(offer, day) in {OPEN, SUSPENDED}]
    # After the third answer the mechanic heard the choice himself, which only fits the second one.
    heard_it = chosen == WHOSE_SIDE and trigger.speaker == MECHANIC
    again = heard_it or any(offer.encounter == chosen for offer in campaign.offers)
    return {
        "draws": draws, "encounter": chosen, "speaker": trigger.speaker, "about": trigger.about,
        "cause": trigger.cause, "opening": 2 if again else 1,
        "closes": [offer.key for offer in still_open[:max(0, len(still_open) - MAX_OPEN + 1)]],
    }


# ── What an answer changes ────────────────────────────────────────────────


def closed_by(encounter: int, number: int, condition: Condition) -> str:
    """The mark that closes an answer now, if any."""
    mark = ENCOUNTERS[encounter].answers[number - 1].mark
    if mark:
        state, word = MARKS[mark]
        if band(state, getattr(condition, state)) == word:
            return mark
    return ""


def resolve(
    world: World, ledger: Iterable[Event], offer_key: str, number: int, day: str,
    recorded_at: str = "",
) -> list[Event]:
    """The final answer of the player to an open offer, on the latest known campaign date."""
    ledger = list(ledger)
    campaign = _Campaign(ledger, day)
    offer = next((offer for offer in campaign.offers if offer.key == offer_key), None)
    if offer is None or campaign.state(offer, day) != OPEN:
        raise ValueError("this encounter is not open")
    if number not in {1, 2, 3}:
        raise ValueError("this encounter has no such answer")
    if closed_by(offer.encounter, number, project_condition(ledger, day, lost=campaign.losses).condition):
        raise ValueError("this answer is closed")
    encounter = ENCOUNTERS[offer.encounter]
    answer = encounter.answers[number - 1]
    social = project_social(ledger, day)

    def score(person: str, name: str) -> str:
        if name in {"priority", "credit"}:
            return level(getattr(social, name)(person))
        return level(getattr(campaign.people[person].personality, name))

    own_way = number in encounter.exception and score(offer.speaker, encounter.score) == encounter.end
    regards = {offer.speaker: encounter.exception[number] if own_way else answer.regard}
    if offer.encounter == BETWEEN_TWO and number in _ADJUTANT_REGARD:
        regard = _ADJUTANT_REGARD[number]
        regards[ADJUTANT] = regard - 2 * (regard > 0 and score(ADJUTANT, "priority") == "high")
    memory = MEMORY if answer.remembered else 0
    payload = {
        "offer": offer.key, "encounter": offer.encounter, "speaker": offer.speaker,
        "answer": number, "choice": answer.choice, "own_way": own_way,
        "effects": [
            {"owner": person, "person": campaign.pilot, "regard": regard, "memory": memory}
            for person, regard in regards.items()
        ],
        "pilot": [answer.fatigue, answer.morale, answer.stress], "familiarity": FAMILIARITY,
    }
    if offer.encounter in GRIEF:
        payload["about"] = offer.about
        if answer.eases:
            payload["grief"] = EASED_BY
    if offer.encounter in {FEW_WORDS, *SQUADRON}:
        payload["squadron"] = answer.squadron
    draft = Draft(
        "encounter_resolved", (offer.key,), day, payload,
        ("relationship", "|".join(sorted((campaign.pilot, offer.speaker)))), "Player choice",
    )
    return reconcile(world, ledger, [draft], no_draw, recorded_at, frozenset())
