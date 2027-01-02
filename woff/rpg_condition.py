"""Fatigue, morale, stress and recovery, calculated from the events of the social RPG.

Implements docs/architecture/rpg-psychological-state.md, and what a grief changes in the pilot
from docs/architecture/rpg-grief.md and his goals from docs/architecture/rpg-personal-goals.md. The state is always rebuilt
from the events, so a correction or late evidence needs no special treatment.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from .rpg_events import RULESET_VERSION, UNKNOWN, Event, career_events
from .rpg_goals import LIFT, LIFT_DAYS, MET, Goal, outcomes
from .rpg_grief import Grief, Losses, losses
from .rpg_outcomes import CAREER_ENDED, DANGEROUS_TASKS, QUIET_TASKS, died, landing_of
from .rpg_squadron import SquadronMorale, project_squadron

# What each cause adds to fatigue, morale and stress.
EFFECTS = {
    "mission flown": (12, 0, 0),
    "quiet task": (0, 0, 0),
    "usual task": (0, 0, 2),
    "dangerous task": (0, 0, 5),
    "unknown task": (0, 0, 0),
    "shot down": (5, -10, 25),
    "crash landing": (5, -5, 15),
    "forced landing": (3, -2, 8),
    "aircraft damaged": (0, -3, 5),
    "claim submitted": (0, 5, 0),
    "claim confirmed": (0, 3, 0),
    "claim rejected": (0, -5, 0),
    "enemy contact": (0, 0, 4),
    "machine not returned": (0, -2, 3),
    "minor injury": (10, -3, 0),
    "companion killed": (0, -8, 10),
    "missing man alive": (0, 5, 0),
    "wounded": (0, -20, 20),
    "a good night's rest": (-10, 0, 0),
    "a sleepless night": (15, 0, 0),
    "good news or good company": (0, 8, 0),
    "bad news": (0, -8, 0),
    "the danger comes back to mind": (0, 0, 10),
    "goal met, within reach": (0, 5, 0),
    "goal met, demanding": (0, 10, 0),
    "goal missed, within reach": (0, -3, 0),
    "goal missed, demanding": (0, -8, 0),
    "goal given up, within reach": (0, -3, 0),
    "goal given up, demanding": (0, -8, 0),
}
MAX_NOT_RETURNED = 3
# The first draw that no longer means an injury, for each hard landing.
INJURY_BELOW = {"shot down": 40, "crash landing": 30, "forced landing": 10}
# The last draw of each aftermath. Higher draws bring nothing notable.
AFTERMATH = (
    (4, "a good night's rest"),
    (9, "a sleepless night"),
    (17, "good news or good company"),
    (24, "bad news"),
    (34, "the danger comes back to mind"),
)
AFTERMATH_STRESS = 25

RESTING_MORALE = 75
MAX_ENCOUNTER_EFFECT = 10
BANDS = {
    "fatigue": ((25, "Rested"), (50, "Tired"), (75, "Worn"), (101, "Exhausted")),
    "morale": ((25, "Broken"), (50, "Low"), (85, "Steady"), (101, "High")),
    "stress": ((25, "Calm"), (50, "Uneasy"), (75, "Strained"), (101, "Overwrought")),
}


def band(state: str, value: int) -> str:
    """The word that the player sees for a value."""
    return next(word for limit, word in BANDS[state] if value < limit)


@dataclass(frozen=True)
class Condition:
    fatigue: int = 0
    morale: int = RESTING_MORALE
    stress: int = 0

    def changed(self, fatigue: int, morale: int, stress: int) -> Condition:
        return Condition(*(
            min(100, max(0, value))
            for value in (self.fatigue + fatigue, self.morale + morale, self.stress + stress)
        ))


@dataclass(frozen=True)
class Change:
    """One line of the trace: why the condition changed."""

    date: str
    rule: str
    before: Condition
    after: Condition
    event_id: str = ""
    """Empty for recovery, which comes from the days and not from an event."""
    basis: str = ""
    """How certain a deduction is, or the status during a recovery."""
    ruleset_version: int = RULESET_VERSION


def recover(
    condition: Condition, status: str, days: int, weights: Sequence[int] = (), lifts: Sequence[int] = ()
) -> Condition:
    """The condition after some days, the same as advancing them one by one.

    ``weights`` are what the first day of each step takes from the resting morale. Below 0, it rises.
    ``lifts`` are what a goal that was met adds to it on the same days.
    """
    if status in CAREER_ENDED:
        return condition
    for day in range(days):
        weight = weights[day] if day < len(weights) else 0
        lift = lifts[day] if day < len(lifts) else 0
        before = condition
        for step in range(2 if status == "leave" else 1):
            condition = _rested(condition, status, weight, lift, falls=not (step and weight > 0))
        if condition == before and not any(weights[day:]) and not any(lifts[day:]):
            break
    return condition


def _rested(condition: Condition, status: str, weight: int, lift: int, *, falls: bool) -> Condition:
    """One step of recovery. The second one of a leave does not lower morale under a weight."""
    # Every fraction is rounded up, in whole numbers.
    distance = 0 if status == "wounded" else RESTING_MORALE - weight + lift - condition.morale
    step = -(-abs(distance) // 10)
    return Condition(
        condition.fatigue - -(-condition.fatigue * 30 // 100),
        condition.morale + (step if distance > 0 else -step if falls else 0),
        condition.stress - -(-condition.stress * 20 // 100),
    )


@dataclass
class _Projection:
    condition: Condition = field(default_factory=Condition)
    griefs: tuple[Grief, ...] = ()
    squadron: SquadronMorale = field(default_factory=SquadronMorale)
    goals: Mapping[str, tuple[str, Goal]] = field(default_factory=dict)
    """The ends of his goals that count, by the id of the event."""
    lifted: tuple[str, ...] = ()
    """The dates on which he met a demanding goal."""
    news: frozenset[str] = frozenset()
    """The changes of status by which a missing man is known to be alive."""
    on_date: Mapping[str, str] = field(default_factory=dict)
    """The last status of each date that decides what the pilot is told on it."""
    status: str = UNKNOWN
    died_in_mission: bool = False
    date: str = ""
    changes: list[Change] = field(default_factory=list)

    def advance(self, day: str) -> None:
        if self.date and day > self.date:
            first = date.fromisoformat(self.date)
            days = (date.fromisoformat(day) - first).days
            resting = [
                self._resting((first + timedelta(passed)).isoformat()) for passed in range(days)
            ] if self.griefs or self.squadron.changes or self.lifted else []
            weights, lifts = [weight for weight, _ in resting], [lift for _, lift in resting]
            self._record(
                Change(day, "recovery", self.condition,
                       recover(self.condition, self.status, days, weights, lifts), basis=self.status)
            )
        self.date = max(self.date, day)

    def _resting(self, day: str) -> tuple[int, int]:
        """What is taken from the resting morale, and what a goal that was met adds to it.

        Of the grief and the squadron only the larger counts, because one death is often behind both.
        A goal lifts nobody who mourns, and high spirits of the squadron add nothing to it.
        """
        grief = max((one.remaining(day) for one in self.griefs), default=0)
        squadron = self.squadron.weight(day)
        if grief:
            return max(grief, squadron), 0
        if any(met <= day < (date.fromisoformat(met) + timedelta(LIFT_DAYS)).isoformat() for met in self.lifted):
            return max(0, squadron), LIFT
        return squadron, 0

    def apply(self, rule: str, event: Event, basis: str = "", times: int = 1) -> None:
        after = self.condition.changed(*(value * times for value in EFFECTS[rule]))
        self._record(
            Change(event.effective_at, rule, self.condition, after, event.event_id, basis),
            keep=True,
        )

    def talk(self, event: Event) -> None:
        """What the answer of the pilot in an encounter costs or gives him."""
        amounts = event.facts.get("pilot", (0, 0, 0))
        if any(abs(amount) > MAX_ENCOUNTER_EFFECT for amount in amounts):
            raise ValueError("an encounter exceeds the limits of its effects")
        after = self.condition.changed(*amounts)
        self._record(Change(event.effective_at, "encounter", self.condition, after, event.event_id))

    def _record(self, change: Change, keep: bool = False) -> None:
        if keep or change.after != change.before:
            self.changes.append(change)
        self.condition = change.after


@dataclass(frozen=True)
class CharacterCondition:
    condition: Condition
    status: str
    changes: tuple[Change, ...]


def project_condition(
    ledger: Iterable[Event], until: str = "", character: str = "", lost: Losses | None = None
) -> CharacterCondition:
    """The condition of one character on the campaign date ``until``.

    Without a date, the state is that of the last event. Without a character, it is
    the career pilot. A companion receives only what names him. ``lost`` is the result of
    ``losses`` for the same arguments, when the caller has it.
    """
    ledger = list(ledger)
    pilot, events = career_events(ledger, until)
    character = character or pilot
    claims: dict[str, list[Event]] = {}
    for event in events:
        if event.event_type == "claim_submitted":
            claims.setdefault(event.facts["mission"], []).append(event)
    statuses = [
        event for event in events
        if event.event_type == "status_changed" and event.aggregate_id == character
    ]
    stated = {(event.effective_at, event.facts["after"]) for event in statuses}

    state = _Projection()
    if character == pilot:
        lost = lost or losses(ledger, until)
        state.griefs = tuple(grief for grief in lost.griefs if grief.mourner == pilot)
        state.squadron = project_squadron(ledger, until)
        state.news, state.on_date = lost.news, lost.pilot_status
        state.goals = outcomes(events)
        state.lifted = tuple(
            event.effective_at for event in events
            if (found := state.goals.get(event.event_id)) and found[0] == MET and found[1].demanding)
    for event in events:
        state.advance(event.effective_at)
        if event.event_type == "status_changed":
            _apply_status(state, event, character, pilot)
        elif character != pilot:
            continue
        elif event.event_type == "mission_flown":
            if state.status not in CAREER_ENDED:
                _apply_mission(
                    state, event, claims.get(event.event_key, []),
                    wounded=(event.effective_at, "wounded") in stated,
                    killed=(event.effective_at, "killed") in stated,
                )
            if died(event):
                # Final even when an earlier Dossier had already ended the career.
                state.status = "killed"
                state.died_in_mission = True
        elif state.status in CAREER_ENDED:
            continue
        elif event.event_type == "encounter_resolved":
            state.talk(event)
        elif event.event_id in state.goals:
            end, goal = state.goals[event.event_id]
            state.apply(f"goal {end}, {goal.size}", event)
        elif event.event_type == "claim_decided":
            state.apply(
                f"claim {event.facts['decision']}", event,
                "probable" if event.event_origin == "Deduction" else "",
            )
    if until:
        state.advance(until)
    return CharacterCondition(state.condition, state.status, tuple(state.changes))


def _apply_status(state: _Projection, event: Event, character: str, pilot: str) -> None:
    before, after = event.facts["before"], event.facts["after"]
    if state.died_in_mission:
        return
    if event.aggregate_id == character:
        state.status = after
        if after == "wounded" and before != UNKNOWN:
            state.apply("wounded", event)
    elif (
        character == pilot and state.on_date.get(event.effective_at, state.status) not in CAREER_ENDED
        and after == "killed" and before != UNKNOWN
    ):
        state.apply("companion killed", event)
    elif event.event_key in state.news:
        state.apply("missing man alive", event)


def _apply_mission(
    state: _Projection, event: Event, claims: list[Event], *, wounded: bool, killed: bool
) -> None:
    """One mission, in the order of the specification."""
    facts = event.facts
    task = facts["task"]
    state.apply("mission flown", event)
    if task == UNKNOWN:
        state.apply("unknown task", event, UNKNOWN)
    elif task in QUIET_TASKS:
        state.apply("quiet task", event, "certain")
    else:
        state.apply(
            "dangerous task" if task in DANGEROUS_TASKS else "usual task", event, "certain"
        )

    landing = landing_of(facts["result"])
    if landing:
        state.apply(landing, event)
    if facts["damaged"] and landing not in {"shot down", "crash landing"}:
        state.apply("aircraft damaged", event)
    for claim in claims:
        state.apply("claim submitted", claim)

    # Being shot down already includes the contact.
    if facts["contact"] != UNKNOWN and landing != "shot down":
        state.apply("enemy contact", event, facts["contact"])
    if facts["not_returned"]:
        state.apply(
            "machine not returned", event, "probable",
            min(facts["not_returned"], MAX_NOT_RETURNED),
        )

    if killed or died(event):
        # Nothing is simulated for a pilot who may not have survived.
        return
    injury, aftermath = facts["draws"]
    # A wound stated for the same date replaces the simulated injury.
    if landing and injury < INJURY_BELOW[landing] and not wounded:
        state.apply("minor injury", event, "simulated")
    rule = next((rule for last, rule in AFTERMATH if aftermath <= last), "")
    if rule and (
        rule != "the danger comes back to mind" or state.condition.stress >= AFTERMATH_STRESS
    ):
        state.apply(rule, event, "simulated")
