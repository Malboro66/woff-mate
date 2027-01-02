"""The personal goals of the pilot: what can be chosen, how each one ends, and what that is worth.

Implements docs/architecture/rpg-personal-goals.md. The player chooses, and the evidence of the game
decides. The end of a goal is calculated from the events and the evidence together, so late evidence
corrects it by a revision, like a Trait.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from .nation import NationCode, NationService
from .normalization import normalize_mission_type
from .rpg_events import (
    GOAL_EVENTS,
    IN_SERVICE,
    UNKNOWN,
    Draft,
    Event,
    Evidence,
    MissionRecord,
    Part,
    World,
    career_events,
    first_with_medals,
    no_draw,
    reconcile,
)
from .rpg_outcomes import CAREER_ENDED, QUIET_TASKS, died, landing_of
from .rpg_ranks import RANK_ORDER, comparable, has_higher

VICTORIES, MEDAL, PROMOTION, COMPANIONS, OWN_MACHINE, FORMATION = (
    "victories", "medal", "promotion", "companions", "own machine", "formation")
MET, MISSED, GIVEN_UP, CLOSED = "met", "missed", "given up", "closed"
REPEAT_DAYS = 30
WAIT_DAYS = 30
"""How long a goal waits for a record after its last day."""
IN_A_ROW = 10
FEWEST_MEN = 3
LIFT_DAYS, LIFT = 10, 10
"""For how many daily steps a demanding goal lifts the pilot, and how far above his resting morale."""
AWAY = frozenset({"wounded", "leave"})
LOST = frozenset({"killed", "missing", "prisoner"})
KNOWN_ALIVE = frozenset({IN_SERVICE, "leave", "wounded"})
_NEVER_FLEW = "never got going"
_ORDERS = {
    NationCode.GB: ("British RFC and RAF", "British RNAS"), NationCode.FR: ("French",),
    NationCode.BE: ("Belgian",), NationCode.DE: ("German", "German naval"), NationCode.US: ("American",),
}


@dataclass(frozen=True)
class Goal:
    kind: str
    term: int
    count: int = 0
    demanding: bool = True
    squadron: int = 0
    """What meeting it gives the spirits of the squadron."""

    @property
    def size(self) -> str:
        return "demanding" if self.demanding else "within reach"


GOALS: dict[str, Goal] = {
    "one victory": Goal(VICTORIES, 30, 1, demanding=False),
    "three victories": Goal(VICTORIES, 60, 3),
    "five victories": Goal(VICTORIES, 90, 5),
    "a medal": Goal(MEDAL, 90),
    "a promotion": Goal(PROMOTION, 90),
    "no companion lost, 15 days": Goal(COMPANIONS, 15, demanding=False),
    "no companion lost, 30 days": Goal(COMPANIONS, 30, squadron=4),
    "his own machine home": Goal(OWN_MACHINE, 45, demanding=False),
    "the whole formation home": Goal(FORMATION, 45, squadron=4),
}


def _later(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days)).isoformat()


# ── What the player chose ─────────────────────────────────────────────────


@dataclass(frozen=True)
class Chosen:
    """One goal that the player set, and how it ended, if it did."""

    key: str
    name: str
    date: str
    men: tuple[str, ...] = ()
    end: str = ""
    ended: str = ""
    """The date of its end."""
    event: Event | None = None
    """The event that ended it."""

    @property
    def goal(self) -> Goal:
        return GOALS[self.name]

    @property
    def free(self) -> bool:
        """Whether he changed his mind on the date of the choice itself, which counts for nothing."""
        return self.end == GIVEN_UP and self.ended == self.date


def chosen(events: Iterable[Event]) -> list[Chosen]:
    """Every goal that the player set, in order, from the current events of a career."""
    events = list(events)
    given = {str(event.key_parts[0]): event for event in events if event.event_type == "goal_given_up"}
    ended = {str(event.key_parts[0]): event for event in events if event.event_type == "goal_ended"}
    found = []
    for event in events:
        if event.event_type != "goal_set":
            continue
        key = event.event_key
        last = ended.get(key) or given.get(key)
        end = "" if last is None else GIVEN_UP if last.event_type == "goal_given_up" else last.facts["end"]
        found.append(Chosen(key, event.facts["goal"], event.effective_at, tuple(event.facts["men"]), end,
                            last.effective_at if last else "", last))
    return found


def outcomes(events: Iterable[Event]) -> dict[str, tuple[str, Goal]]:
    """The ends that count for something, by the id of their event: the end and the goal."""
    return {
        one.event.event_id: (one.end, one.goal) for one in chosen(events)
        if one.event is not None and one.end != CLOSED and not one.free
    }


def _statuses(pilot: str, events: Iterable[Event]) -> dict[str, str]:
    """The last status of the pilot on each date on which it changed. Nobody comes back from a fatal mission."""
    found: dict[str, str] = {}
    fallen = ""
    for event in events:
        if event.event_type == "status_changed" and event.aggregate_id == pilot:
            found[event.effective_at] = event.facts["after"]
        elif event.event_type == "mission_flown" and died(event):
            fallen = fallen or event.effective_at
    if fallen:
        found = {day: status for day, status in found.items() if day < fallen} | {fallen: "killed"}
    return found


def _status(statuses: dict[str, str], day: str) -> str:
    return statuses[max(known)] if (known := [stated for stated in statuses if stated <= day]) else UNKNOWN


def last_day(one: Chosen, pilot: str, events: Iterable[Event], today: str) -> str:
    """The last day of a goal, as it is known on a date: one day more for each that began wounded or on leave."""
    return _last_day(one, _statuses(pilot, events), today)


def _last_day(one: Chosen, statuses: dict[str, str], today: str) -> str:
    last, day = _later(one.date, one.goal.term), _later(one.date, 1)
    while day <= min(last, today):
        if _status(statuses, _later(day, -1)) in AWAY:
            last = _later(last, 1)
        day = _later(day, 1)
    return last


# ── How a goal ends ───────────────────────────────────────────────────────


@dataclass(frozen=True)
class _End:
    date: str
    place: int
    """The order of the ends on one date."""
    end: str
    why: str
    events: tuple[str, ...] = ()
    evidence: tuple[tuple[Part, ...], ...] = ()


def _closed(day: str, why: str, *events: str, evidence: Iterable[tuple[Part, ...]] = ()) -> _End:
    return _End(day, 0, CLOSED, why, events, tuple(evidence))


def _met(day: str, why: str, *events: str, evidence: Iterable[tuple[Part, ...]] = ()) -> _End:
    return _End(day, 1, MET, why, events, tuple(evidence))


def _missed(day: str, why: str, *events: str, evidence: Iterable[tuple[Part, ...]] = ()) -> _End:
    return _End(day, 2, MISSED, why, events, tuple(evidence))


@dataclass(frozen=True)
class _Case:
    """What the rules look at for one goal."""

    one: Chosen
    pilot: str
    events: Sequence[Event]
    evidence: Evidence
    last: str
    known: Sequence[str]
    """The known campaign dates after the last day, in order."""

    @property
    def limit(self) -> str:
        return _later(self.last, WAIT_DAYS)

    def after_the_limit(self) -> str:
        return next((day for day in self.known if day > self.limit), "")

    def since_the_choice(self, event_type: str) -> list[Event]:
        return [event for event in self.events
                if event.event_type == event_type and event.effective_at > self.one.date]


@dataclass(frozen=True)
class _Claims:
    """The claims of the missions in the term. Each one may be decided until the wait is over.

    A claim whose mission is not in the log, or is in doubt, has no event. It waits too, unless it was rejected.
    """

    submitted: list[tuple[Part, ...]]
    decided: dict[tuple[Part, ...], Event]
    without_mission: list[tuple[Part, ...]]
    confirmed: list[Event]

    def won(self, until: str) -> list[str]:
        return [event.event_key for event in self.confirmed if event.effective_at <= until]

    def waiting(self, until: str) -> list[tuple[Part, ...]]:
        return [parts for parts in self.submitted
                if parts not in self.decided or self.decided[parts].effective_at > until] + self.without_mission


def _claims(case: _Case) -> _Claims:
    decided = {event.key_parts: event for event in case.since_the_choice("claim_decided")}
    claims = [event.key_parts for event in case.since_the_choice("claim_submitted")
              if event.effective_at <= case.last]
    without_mission: list[tuple[Part, ...]] = [
        (*group, number) for group, records in sorted(case.evidence.claims.items())
        if case.one.date < group[0] <= case.last
        for number, record in enumerate(records, start=1)
        if record.confirmed is not False and (*group, number) not in claims
    ]
    confirmed = sorted(
        (event for parts in claims if (event := decided.get(parts)) and event.facts["decision"] == "confirmed"
         and event.effective_at <= case.limit), key=lambda event: event.order)
    return _Claims(claims, decided, without_mission, confirmed)


def _victories(case: _Case) -> list[_End]:
    wanted, claims = case.one.goal.count, _claims(case)
    if len(claims.confirmed) >= wanted:
        return [_met(claims.confirmed[wanted - 1].effective_at, "victories",
                     *(event.event_key for event in claims.confirmed[:wanted]))]
    for day in case.known:
        until = min(day, case.limit)
        won, waiting = claims.won(until), claims.waiting(until)
        if len(won) + len(waiting) < wanted:
            return [_missed(day, "too few victories", *won)]
        if day > case.limit:
            return [_closed(day, "claims without a decision", *won,
                            evidence=(("PilotClaims", *parts) for parts in waiting))]
    return []


def _from_a_dossier(case: _Case, dates: Iterable[str], events: Iterable[Event]) -> list[_End]:
    """A medal or a promotion. ``dates`` are those of the Dossiers that state his medals, or his rank."""
    final = min((day for day in dates if day >= case.last), default="")
    final = final if final and final <= case.limit else ""
    for event in events:
        if event.effective_at <= (final or case.last):
            return [_met(event.effective_at, case.one.goal.kind, event.event_key)]
    if final:
        return [_missed(final, f"no {case.one.goal.kind}", evidence=[("Dossier", final)])]
    day = case.after_the_limit()
    return [_closed(day, "no Dossier")] if day else []


def _medal(case: _Case) -> list[_End]:
    dates = (dossier.date for dossier in case.evidence.dossiers if dossier.medals is not None)
    return _from_a_dossier(case, dates, case.since_the_choice("medal_received"))


def _promotion(case: _Case) -> list[_End]:
    changes = [event for event in case.since_the_choice("rank_changed") if event.aggregate_id == case.pilot]
    ends = _from_a_dossier(
        case, case.evidence.stated_by_pilot().rank, (event for event in changes if event.facts["promotion"]))
    return ends + [
        _closed(event.effective_at, "ranks that cannot be compared", event.event_key) for event in changes
        if not comparable(event.facts["before"], event.facts["after"])
    ]


def _companions(case: _Case) -> list[_End]:
    proved: dict[str, str] = {}
    for person in case.one.men:
        stated = case.evidence.stated_by_companion(person).status
        proved[person] = min((day for day, status in stated.items()
                              if case.last <= day <= case.limit and status in KNOWN_ALIVE), default="")
    ends = [
        _closed(event.effective_at, "a companion was lost", event.event_key)
        for event in case.since_the_choice("status_changed")
        if event.aggregate_id in proved and event.facts["after"] in LOST
        and not (proved[event.aggregate_id] and event.effective_at > proved[event.aggregate_id])
    ]
    if all(proved.values()):
        ends.append(_met(max(proved.values()), COMPANIONS,
                         evidence=(("Dossier", day) for day in sorted(set(proved.values())))))
    elif day := case.after_the_limit():
        ends.append(_closed(day, "a companion is not known to be alive"))
    return ends


def _good(record: MissionRecord, kind: str) -> bool | None:
    """Whether a mission counts for the row, or ends it. None when the report does not decide."""
    if record.result.casefold().startswith(_NEVER_FLEW):
        return None
    if kind == OWN_MACHINE:
        return False if landing_of(record.result) else True if record.landed_home else None
    if record.took_off is None or record.landed is None or record.took_off < 2 or record.landed > record.took_off:
        return None
    return record.landed == record.took_off


def _flying_days(case: _Case) -> dict[str, bool | None]:
    """Each date of the term with a mission, in order: good, bad or silent."""
    certain = case.evidence.single_missions()
    found: dict[str, list[bool | None]] = {}
    for key, records in case.evidence.missions.items():
        if not case.one.date < key[0] <= case.last or all(
            normalize_mission_type(record.raw_type) in QUIET_TASKS for record in records
        ):
            continue
        record = certain.get(key)
        found.setdefault(key[0], []).append(None if record is None else _good(record, case.one.goal.kind))
    return {day: False if False in found[day] else True if True in found[day] else None for day in sorted(found)}


def _row(case: _Case) -> tuple[list[str], int]:
    """The flying days in a row at the end of the term, or the first ten, and how many the silent ones could have made."""
    row: list[str] = []
    perhaps = longest = 0
    for day, good in _flying_days(case).items():
        perhaps = 0 if good is False else perhaps + 1
        longest = max(longest, perhaps)
        row = [] if good is False else [*row, day] if good else row
        if len(row) == IN_A_ROW:
            break
    return row, longest


def _in_a_row(case: _Case) -> list[_End]:
    row, longest = _row(case)
    if len(row) == IN_A_ROW:
        return [_met(row[-1], case.one.goal.kind, evidence=(("PilotLog", flown) for flown in row))]
    if not case.known:
        return []
    return [_closed(case.known[0], "silent reports") if longest >= IN_A_ROW
            else _missed(case.known[0], "too few flying days in a row")]


_RULES = {
    VICTORIES: _victories, MEDAL: _medal, PROMOTION: _promotion, COMPANIONS: _companions,
    OWN_MACHINE: _in_a_row, FORMATION: _in_a_row,
}


def _first_end(case: _Case, statuses: dict[str, str], newer: str) -> _End | None:
    """The first end by date, which is the only one."""
    one = case.one
    ends = _RULES[one.goal.kind](case)
    over = [day for day, status in statuses.items() if day > one.date and status in CAREER_ENDED]
    if _status(statuses, one.date) in CAREER_ENDED:
        over = [one.date]
    if over:
        ends.append(_closed(min(over), "prisoner, or the career ended"))
    if one.goal.kind in {COMPANIONS, FORMATION}:
        ends += [_closed(event.effective_at, "transfer", event.event_key)
                 for event in case.since_the_choice("squadron_changed")]
    given = next((event for event in case.events
                  if event.event_type == "goal_given_up" and event.key_parts[0] == one.key), None)
    if given is not None:
        ends.append(_End(given.effective_at, 3, GIVEN_UP, ""))
    if newer:
        ends.append(_End(newer, 4, CLOSED, "a newer choice"))
    return min(ends, key=lambda end: (end.date, end.place, end.why, end.events), default=None)


def reconcile_goals(world: World, ledger: Iterable[Event], evidence: Evidence, recorded_at: str = "") -> list[Event]:
    """The events to add so that the ends of the goals agree with the other events and the evidence."""
    ledger = list(ledger)
    pilot, events = career_events(ledger)
    statuses = _statuses(pilot, events)
    dates = sorted(evidence.dates())
    drafts, goals = [], chosen(events)
    for index, one in enumerate(goals):
        last = _last_day(one, statuses, dates[-1] if dates else one.date)
        case = _Case(one, pilot, events, evidence, last, [day for day in dates if day > last])
        newer = goals[index + 1].date if index + 1 < len(goals) else ""
        end = _first_end(case, statuses, newer)
        if end is not None and end.end != GIVEN_UP:
            drafts.append(Draft(
                "goal_ended", (one.key,), end.date,
                {"goal": one.name, "end": end.end, "why": end.why, "by": list(end.events),
                 "records": [list(record) for record in end.evidence]},
                ("character", pilot), "Rule", end.evidence,
            ))
    return reconcile(world, ledger, drafts, no_draw, recorded_at, GOAL_EVENTS)


@dataclass(frozen=True)
class Progress:
    """How far an open goal is, for the screen."""

    count: int = 0
    """The victories confirmed, or the flying days in a row."""
    waiting: int = 0
    """The claims without a decision."""


def progress(one: Chosen, pilot: str, events: Sequence[Event], evidence: Evidence, today: str) -> Progress:
    """What the current events and the evidence say of a goal until a date."""
    case = _Case(one, pilot, events, evidence, last_day(one, pilot, events, today), ())
    if one.goal.kind == VICTORIES:
        claims, until = _claims(case), min(today, case.limit)
        return Progress(len(claims.won(until)), len(claims.waiting(until)))
    return Progress(len(_row(case)[0])) if one.goal.kind in {OWN_MACHINE, FORMATION} else Progress()


# ── What can be chosen ────────────────────────────────────────────────────


@dataclass(frozen=True)
class Possible:
    """A goal that the player can set now."""

    name: str
    last_day: str
    men: tuple[str, ...] = ()


def _in_service(pilot: str, events: Iterable[Event]) -> tuple[str, ...]:
    """The companions of the Dossier who are in the story and in service."""
    found = {event.aggregate_id: event.facts["after"] for event in events
             if event.event_type == "status_changed" and event.aggregate_id != pilot}
    return tuple(sorted(person for person, status in found.items() if status == IN_SERVICE))


def _can_rise(world: World, evidence: Evidence, day: str) -> bool:
    ranks = {stated: rank for stated, rank in evidence.stated_by_pilot().rank.items() if stated <= day}
    nation = NationService(world.nation).nation_code
    return bool(ranks) and has_higher(ranks[max(ranks)], RANK_ORDER if nation is None else _ORDERS[nation])


def possible_goals(world: World, ledger: Iterable[Event], evidence: Evidence, day: str) -> list[Possible]:
    """The goals of the card on the latest known campaign date, or none while another one is open."""
    pilot, events = career_events(ledger, day)
    status, goals = _status(_statuses(pilot, events), day), chosen(events)
    if status in AWAY or status in CAREER_ENDED or any(not one.end for one in goals):
        return []
    resting = {one.name for one in goals if not one.free and _later(one.ended, REPEAT_DAYS) > day}
    men = _in_service(pilot, events)
    first = first_with_medals(evidence)
    able = {
        VICTORIES: True, OWN_MACHINE: True,
        MEDAL: bool(first) and first <= day,
        PROMOTION: _can_rise(world, evidence, day),
        COMPANIONS: len(men) >= FEWEST_MEN,
        FORMATION: any(world.activation < key[0] <= day and record.took_off is not None and record.landed is not None
                       for key, record in evidence.single_missions().items()),
    }
    return [Possible(name, _later(day, goal.term), men if goal.kind == COMPANIONS else ())
            for name, goal in GOALS.items() if able[goal.kind] and name not in resting]


def set_goal(world: World, ledger: Iterable[Event], evidence: Evidence, name: str, day: str,
             recorded_at: str = "") -> list[Event]:
    """The choice of the player, on the latest known campaign date."""
    ledger = list(ledger)
    wanted = next((one for one in possible_goals(world, ledger, evidence, day) if one.name == name), None)
    if wanted is None:
        raise ValueError("this goal is not possible now")
    number = 1 + sum(one.date == day for one in chosen(career_events(ledger)[1]))
    draft = Draft("goal_set", (world.career_id, day, number), day,
                  {"goal": name, "term": GOALS[name].term, "men": list(wanted.men)},
                  ("character", world.career_id), "Player choice")
    return reconcile(world, ledger, [draft], no_draw, recorded_at, frozenset())


def give_up_goal(world: World, ledger: Iterable[Event], key: str, day: str, recorded_at: str = "") -> list[Event]:
    """The player gives up an open goal, also one that only waits for a record."""
    ledger = list(ledger)
    if not any(one.key == key and not one.end for one in chosen(career_events(ledger, day)[1])):
        raise ValueError("this goal is not open")
    draft = Draft("goal_given_up", (key,), day, {}, ("character", world.career_id), "Player choice")
    return reconcile(world, ledger, [draft], no_draw, recorded_at, frozenset())
