"""Events of the social RPG: from evidence to an append-only list, in memory.

Implements docs/architecture/rpg-events.md. Nothing here reads a file, a clock or
a database, and nothing draws a number: the caller supplies both.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections.abc import Callable, Collection, Iterable, Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import date
from functools import cached_property
from itertools import combinations, pairwise
from typing import Any, TypeGuard

from .maps import MISSION_TYPE_MAP
from .normalization import normalize_mission_type, status_group
from .rpg_ground_crew import GROUND_CREW, MECHANIC, crew_list, free_names
from .rpg_observers import OBSERVER_COMPANION, first_two_seater
from .rpg_ranks import is_promotion

EVENT_SCHEMA_VERSION = 1
RULESET_VERSION = 5
SQUADRON_SINCE = 4
"""The first ruleset with the morale of the squadron, and with the transfers of the pilot as events."""
GOALS_SINCE = 5
"""The first ruleset with the personal goals of the pilot."""

# The order of the types within one date and time.
EVENT_TYPES = (
    "world_started", "character_created", "mission_flown", "claim_submitted",
    "claim_decided", "encounter_resolved", "days_together", "shared_missions",
    "flown_together", "rank_changed", "medal_received", "status_changed", "squadron_changed", "trait_changed",
    "goal_given_up", "goal_ended", "goal_set", "rules_changed", "encounter_considered",
)
# Traits come from the other events, and the end of a goal from them and the evidence.
# Encounters are offered once and lived by the player, and he chooses his goals, so nothing
# withdraws them.
TRAIT_EVENTS = frozenset({"trait_changed"})
GOAL_EVENTS = frozenset({"goal_ended"})
EVIDENCE_EVENTS = frozenset(EVENT_TYPES) - TRAIT_EVENTS - GOAL_EVENTS - {
    "rules_changed", "encounter_considered", "encounter_resolved", "goal_set", "goal_given_up",
}
# Task names that the game writes and that need no entry in MISSION_TYPE_MAP.
_UNMAPPED_TASKS = ("Test Flight", "Free Flight")

IN_SERVICE = "in service"
TRANSFERRED = "transferred"
UNKNOWN = "unknown"

Part = str | int
Draw = Callable[[str, int, int], Sequence[int]]
"""Given what the numbers are for, how many and the highest one, returns the draws.

What they are for is an event key, or an event key and ``:name`` for a name.
"""


# ── Evidence ──────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class MissionRecord:
    """One PilotLog mission. Dates are ``YYYY-MM-DD`` and times ``HH:MM``.

    ``None`` or an empty text means that the report does not say it.
    """

    date: str
    time: str
    aircraft: str
    raw_type: str = ""
    result: str = ""
    damaged: bool | None = None
    landed_home: bool | None = None
    """The report says that the pilot landed at the home field."""
    took_off: int | None = None
    landed: int | None = None
    shot_down_enemy: bool | None = None
    """The report says that the formation shot down enemy aircraft."""


@dataclass(frozen=True)
class ClaimRecord:
    """One PilotClaims row. ``confirmed`` is ``None`` without a decision."""

    date: str
    time: str
    aircraft: str
    enemy: str
    confirmed: bool | None = None


@dataclass(frozen=True)
class ConfirmationRecord:
    """A claim that PilotLog reports as confirmed, with the date of that report."""

    mission_date: str
    mission_time: str
    aircraft: str
    enemy: str
    date: str
    time: str


@dataclass(frozen=True)
class CompanionRecord:
    """A companion with complete identity, as one Dossier states him."""

    person: str
    status: str | None = None
    rank: str | None = None
    missions: int | None = None
    observer: bool = False


@dataclass(frozen=True)
class DossierRecord:
    date: str
    missions: int | None = None
    status: str | None = None
    rank: str | None = None
    companions: tuple[CompanionRecord, ...] = ()
    medals: tuple[str, ...] | None = None
    """The medals of the pilot, or ``None`` when the record does not keep them."""


@dataclass(frozen=True)
class FlightRecord:
    """The formation of one mission of the pilot, as mission.log names it."""

    squadron: str
    airmen: tuple[tuple[str, bool], ...] = ()
    """Each name, and whether mission.log or the game's files say that he is a real pilot."""


def plain_name(value: str) -> str:
    """A name as it is compared, without the differences of case and spaces."""
    return " ".join(_text(unmarked(value)).split())


def unmarked(name: str) -> str:
    """A name without the mark that mission.log gives to a historical pilot."""
    return re.sub(r"\s*\(HA\)\s*$", "", name, flags=re.IGNORECASE)


def _text(value: str) -> str:
    return unicodedata.normalize("NFC", value.strip()).casefold()


def _is_stated(value: str | None) -> TypeGuard[str]:
    return value is not None and _text(value) not in {"", UNKNOWN}


MissionKey = tuple[str, str, str]
ClaimGroup = tuple[str, str, str, str]


def mission_key(day: str, time: str, aircraft: str) -> MissionKey:
    return _text(day), _text(time), _text(aircraft)


@dataclass
class Evidence:
    """Everything the files of one career have stated so far.

    A record that a later reading no longer has is kept. A record that a later
    reading states in another way is replaced.
    """

    # Two or more different records with one key in the same reading are ambiguous.
    missions: dict[MissionKey, tuple[MissionRecord, ...]] = field(default_factory=dict)
    claims: dict[ClaimGroup, list[ClaimRecord]] = field(default_factory=dict)
    confirmations: dict[ClaimGroup, list[ConfirmationRecord]] = field(default_factory=dict)
    dossiers: list[DossierRecord] = field(default_factory=list)
    flights: dict[MissionKey, FlightRecord] = field(default_factory=dict)
    transfers: tuple[str, ...] = ()
    """The dates at whose end PilotSquads states another squadron than before them."""
    names: dict[str, str] = field(default_factory=dict)
    """The full name of each companion of the Dossiers."""
    # When a decision was first read, by claim and decision. Never calculated again.
    first_observed: dict[tuple[ClaimGroup, int, bool], str] = field(default_factory=dict)

    def read_log(
        self,
        missions: Iterable[MissionRecord],
        confirmations: Iterable[ConfirmationRecord] = (),
    ) -> None:
        """Add one complete reading of PilotLog."""
        read: dict[MissionKey, list[MissionRecord]] = {}
        for mission in missions:
            same = read.setdefault(
                mission_key(mission.date, mission.time, mission.aircraft), []
            )
            if mission not in same:
                same.append(mission)
        for key, records in read.items():
            known = self.missions.get(key, ())
            if len(records) == len(known) == 1:
                # What a reading does not state denies nothing.
                stated = {
                    name: value for name, value in asdict(records[0]).items()
                    if (_is_stated(value) if isinstance(value, str) else value is not None)
                }
                records = [replace(known[0], **stated)]
            self.missions[key] = tuple(records)

        groups: dict[ClaimGroup, list[ConfirmationRecord]] = {}
        for item in confirmations:
            key = mission_key(item.mission_date, item.mission_time, item.aircraft)
            groups.setdefault((*key, _text(item.enemy)), []).append(item)
        for group, items in groups.items():
            self.confirmations[group] = items + self.confirmations.get(group, [])[len(items):]

    def read_claims(self, claims: Iterable[ClaimRecord]) -> None:
        """Add one complete reading of PilotClaims, in the order of the file."""
        groups: dict[ClaimGroup, list[ClaimRecord]] = {}
        for claim in claims:
            key = mission_key(claim.date, claim.time, claim.aircraft)
            groups.setdefault((*key, _text(claim.enemy)), []).append(claim)
        for group, items in groups.items():
            known = self.claims.get(group, [])
            # A claim that states no decision does not deny the one already read.
            items = [
                replace(item, confirmed=known[index].confirmed)
                if item.confirmed is None and index < len(known) else item
                for index, item in enumerate(items)
            ]
            self.claims[group] = items + known[len(items):]
        today = self.latest_date()
        for group in groups:
            for number, claim in enumerate(self.claims[group], start=1):
                if claim.confirmed is not None:
                    self.first_observed.setdefault((group, number, claim.confirmed), today)

    def add_dossier(self, dossier: DossierRecord) -> None:
        if dossier not in self.dossiers:
            self.dossiers.append(dossier)

    def latest_date(self) -> str:
        """The latest campaign date that any evidence states."""
        return max(self.dates(), default="")

    def dates(self) -> set[str]:
        """Every campaign date that the evidence states."""
        return {
            *(key[0] for key in self.missions),
            *(group[0] for group in self.claims),
            *(item.date for items in self.confirmations.values() for item in items),
            *(dossier.date for dossier in self.dossiers),
        }

    def stated_by_pilot(self) -> Stated:
        """What the Dossiers state about the career pilot."""
        return _stated((dossier, dossier) for dossier in self.dossiers)

    def stated_by_companion(self, person: str) -> Stated:
        """What the Dossiers state about one companion."""
        return _stated(
            (dossier, companion) for dossier in self.dossiers for companion in dossier.companions
            if companion.person == person
        )

    def single_missions(self) -> dict[MissionKey, MissionRecord]:
        """The missions whose identity is not in doubt."""
        timed = {(day, aircraft) for day, time, aircraft in self.missions if time}
        return {
            key: records[0]
            for key, records in self.missions.items()
            if len(records) == 1 and (key[1] or (key[0], key[2]) not in timed)
        }

    def decisions(
        self, group: ClaimGroup
    ) -> list[tuple[bool | None, ConfirmationRecord | None]]:
        """The decision of each equal claim, and the PilotLog record that dates it."""
        claims = self.claims[group]
        records = self.confirmations.get(group, [])
        # PilotLog does not say which of several equal claims it confirms.
        stated = [index for index, claim in enumerate(claims) if claim.confirmed is True]
        silent = [index for index, claim in enumerate(claims) if claim.confirmed is None]
        if len(records) > len(stated) + len(silent):
            return [(None, None)] * len(claims)
        result: list[tuple[bool | None, ConfirmationRecord | None]] = [
            (claim.confirmed, None) for claim in claims
        ]
        for index, record in zip([*stated, *silent], records, strict=False):
            result[index] = (True, record)
        return result


# ── Events ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class World:
    """One Campaign World. ``world_id`` is random and created once, elsewhere."""

    world_id: str
    career_id: str
    activation: str
    nation: str = ""
    """The nation or service at activation, as the source writes it."""
    taken_names: tuple[str, ...] = ()
    """Names in the Dossier and in the squadron files at activation."""


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def _digest(prefix: str, values: Sequence[Part]) -> str:
    normalized = [_text(value) if isinstance(value, str) else value for value in values]
    return prefix + hashlib.sha256(_json(normalized).encode()).hexdigest()


def event_key(world_id: str, event_type: str, parts: Sequence[Part]) -> str:
    """The identity shared by all revisions of one event."""
    return _digest("evk-v1:", [world_id, event_type, *parts])


def event_id(key: str, revision: int) -> str:
    return _digest("evt-v1:", [key, revision])


@dataclass(frozen=True)
class Draft:
    """An event that the evidence supports, still without draws or revision."""

    event_type: str
    parts: tuple[Part, ...]
    date: str
    payload: dict[str, Any]
    aggregate: tuple[str, str]
    origin: str
    evidence: tuple[tuple[Part, ...], ...] = ()
    time: str = ""
    names: tuple[str, ...] = ()
    """The names among which one is drawn once, for the ground crew."""


@dataclass(frozen=True)
class Event:
    event_id: str
    event_key: str
    revision: int
    withdrawn: bool
    campaign_world_id: str
    aggregate_type: str
    aggregate_id: str
    event_type: str
    payload: str
    """Canonical JSON, with the stored draws under ``draws``."""
    effective_at: str
    effective_time: str
    recorded_at: str
    event_origin: str
    source_evidence: tuple[tuple[Part, ...], ...]
    causal_parent_ids: tuple[str, ...]
    key_parts: tuple[Part, ...]
    event_schema_version: int = EVENT_SCHEMA_VERSION
    ruleset_version: int = RULESET_VERSION

    @cached_property
    def facts(self) -> dict[str, Any]:
        """The payload, read once. Nobody changes it."""
        return json.loads(self.payload)

    @property
    def order(self) -> tuple:
        """Position in the campaign, taken only from the evidence."""
        place = {
            "character_created": 0, "trait_changed": 2, "goal_given_up": 3, "goal_ended": 3, "goal_set": 3,
            "rules_changed": 4, "encounter_considered": 5,
        }
        return (
            self.event_type != "world_started",
            self.effective_at,
            place.get(self.event_type, 1),
            not self.effective_time,
            self.effective_time,
            EVENT_TYPES.index(self.event_type),
            self.key_parts,
        )


def normalize_service_status(raw: str) -> str:
    """The status group used by the rules, or the stated words when none applies."""
    value = " ".join(_text(raw).split())
    if value in {"in service", "active"}:
        return IN_SERVICE
    group = status_group(raw)
    if group is not None:
        return group
    words = set(value.replace("-", " ").split())
    if "leave" in words:
        return "leave"
    if value in {"missing in action", "mia"}:
        return "missing"
    if words & {"pow", "prisoner", "captured"}:
        return "prisoner"
    if words & {"retired", "invalided", "discharged", "survived"} or "end of war" in value:
        return "retired"
    return value


@dataclass(frozen=True)
class Stated:
    """What the Dossiers state about one person, one value for each date."""

    status: dict[str, str]
    rank: dict[str, str]
    missions: dict[str, int]


def _dated(stated: Iterable[tuple[str, int, Any]]) -> dict[str, Any]:
    """One value for each date: the one from the Dossier with most missions flown.

    ``stated`` holds date, mission count of the pilot and value. When Dossiers with
    the same count disagree, the value of that date is unknown.
    """
    best: dict[str, tuple[int, set[Any]]] = {}
    for day, count, value in stated:
        if day not in best or count > best[day][0]:
            best[day] = (count, {value})
        elif count == best[day][0]:
            best[day][1].add(value)
    return {day: next(iter(values)) for day, (_, values) in sorted(best.items()) if len(values) == 1}


def _stated(records: Iterable[tuple[DossierRecord, DossierRecord | CompanionRecord]]) -> Stated:
    status, rank, missions = [], [], []
    for dossier, person in records:
        count = -1 if dossier.missions is None else dossier.missions
        if _is_stated(person.status):
            status.append((dossier.date, count, normalize_service_status(person.status)))
        if _is_stated(person.rank):
            rank.append((dossier.date, count, person.rank.strip()))
        if person.missions is not None:
            missions.append((dossier.date, count, person.missions))
    return Stated(_dated(status), _dated(rank), _dated(missions))


def derive(world: World, evidence: Evidence, ledger: Iterable[Event] = ()) -> list[Draft]:
    """The events that the evidence supports now, except encounters and Traits.

    ``ledger`` tells which observers the player has already answered. They stay.

    Those of the flight companions are in :mod:`woff.rpg_formation`.
    """
    start = world.activation
    career = ("career", world.career_id)
    drafts = [Draft(
        "world_started", (), start, {"activation": start, "career": world.career_id},
        career, "Player choice",
    )]
    crew = crew_list(world.nation)
    names = free_names(crew.names, world.taken_names)
    if len(names) < len(GROUND_CREW):
        # A repeated name is still another person, but the two crew must differ.
        names = crew.names
    drafts += [
        Draft(
            "character_created", (person,), start,
            {
                "kind": "ground crew", "known_at_activation": True,
                "title": crew.mechanic if person == MECHANIC else crew.adjutant,
            },
            ("character", person), "Random draw", names=names,
        )
        for person in GROUND_CREW
    ]
    missions = {
        key: record for key, record in evidence.single_missions().items() if key[0] > start
    }
    drafts += _missions_and_claims(world, evidence, missions)

    people = {world.career_id: evidence.stated_by_pilot()}
    baseline = max((item.date for item in evidence.dossiers if item.date <= start), default="")
    seen: dict[str, list[tuple[DossierRecord, CompanionRecord]]] = {}
    for dossier in evidence.dossiers:
        for companion in dossier.companions:
            # Someone without an identity takes no part in the simulation.
            if companion.person.strip():
                seen.setdefault(companion.person, []).append((dossier, companion))
    answered: dict[str, str] = {}
    for event in current_events(ledger):
        if event.event_type == "encounter_resolved":
            answered.setdefault(event.facts.get("speaker", ""), event.effective_at)
    observers: dict[str, Stated] = {}
    created: dict[str, str] = {}
    for person, records in seen.items():
        first = min(dossier.date for dossier, _ in records)
        begins = max(start, first)
        observer = any(record.observer for _, record in records)
        if observer:
            joined = first_two_seater(evidence.single_missions(), begins)
            if person in answered and (not joined or answered[person] < joined):
                joined = begins
            if not joined:
                continue  # He waits until the squadron flies two-seaters.
            begins = joined
            observers[person] = _stated(records)
        else:
            people[person] = _stated(records)
        created[person] = begins
        drafts.append(Draft(
            "character_created", (person,), begins,
            {
                "kind": OBSERVER_COMPANION if observer else "companion",
                "known_at_activation": begins == start
                and any(item.date == baseline for item, _ in records),
            },
            ("character", person), "Random draw", (("Dossier", first),),
        ))
    for person, stated in (people | observers).items():
        begins = created[person] if person in observers else start
        left = _left_behind(evidence, seen.get(person, []), stated.status)
        drafts += _changes(begins, person, "status_changed", stated.status | left, left)
        drafts += _changes(begins, person, "rank_changed", stated.rank)
    drafts += _days_together(start, people, evidence)
    drafts += _medals(world, evidence)
    pilot = {world.career_id: people[world.career_id]}
    for person, stated in observers.items():
        drafts += _days_together(created[person], pilot | {person: stated}, evidence, crew=())
    drafts += _shared_missions(world, people, missions)
    known = list(ledger)
    # A story that begins now has the rules of this application.
    since = rules_since(known, current_events(known), SQUADRON_SINCE) if known else ""
    if since is not None:
        drafts += [
            Draft("squadron_changed", (world.career_id, moved), moved, {}, ("character", world.career_id),
                  "WoFF", (("PilotSquads", moved),))
            for moved in sorted(set(evidence.transfers)) if moved > max(start, since)
        ]
    return drafts


def first_with_medals(evidence: Evidence) -> str:
    """The date of the first Dossier whose record keeps the medals of the pilot, or nothing."""
    return min((dossier.date for dossier in evidence.dossiers if dossier.medals is not None), default="")


def _medals(world: World, evidence: Evidence) -> list[Draft]:
    """Each new medal, on the date of the first Dossier that states it. Those of the first record are old."""
    first: dict[str, tuple[str, str]] = {}
    for dossier in evidence.dossiers:
        for name in dossier.medals or ():
            key = plain_name(name)
            first[key] = min(first.get(key, (dossier.date, name)), (dossier.date, name))
    begins = max(world.activation, first_with_medals(evidence))
    return [
        Draft("medal_received", (world.career_id, key), day, {"name": name}, ("character", world.career_id),
              "WoFF", (("Dossier", day),))
        for key, (day, name) in sorted(first.items()) if day > begins
    ]


def _not_returned(record: MissionRecord) -> int | None:
    """Machines of the others that probably did not return, or None if unknown."""
    if record.took_off is None or record.landed is None:
        return None
    # Unless the report says that the pilot landed at home, his own machine may be
    # one of the missing.
    others = record.took_off - record.landed - (not record.landed_home)
    return max(0, others)


def _missions_and_claims(
    world: World, evidence: Evidence, missions: dict[MissionKey, MissionRecord]
) -> list[Draft]:
    career = ("career", world.career_id)
    claims: dict[MissionKey, list[tuple[Part, ...]]] = {}
    for group, records in evidence.claims.items():
        claims.setdefault(group[:3], []).extend(
            ("PilotClaims", *group, number) for number in range(1, len(records) + 1)
        )
    drafts = []
    for key, record in missions.items():
        linked = claims.get(key, [])
        task = normalize_mission_type(record.raw_type)
        recognized = task in {*MISSION_TYPE_MAP.values(), *_UNMAPPED_TASKS}
        drafts.append(Draft(
            "mission_flown", key, key[0],
            {
                "task": task if recognized else UNKNOWN,
                "result": record.result if _is_stated(record.result) else UNKNOWN,
                "damaged": bool(record.damaged),
                "contact": (
                    "certain" if linked else "probable" if record.shot_down_enemy else UNKNOWN
                ),
                "not_returned": _not_returned(record),
            },
            career, "WoFF", (("PilotLog", *key), *linked), key[1],
        ))
    for group in evidence.claims:
        key = group[:3]
        if key not in missions:
            continue
        flown = event_key(world.world_id, "mission_flown", key)
        for number, (confirmed, record) in enumerate(evidence.decisions(group), start=1):
            parts = (*group, number)
            source = ("PilotClaims", *parts)
            drafts.append(Draft(
                "claim_submitted", parts, key[0], {"mission": flown}, career, "WoFF",
                (source,), key[1],
            ))
            if confirmed is None:
                continue
            payload = {"decision": "confirmed" if confirmed else "rejected"}
            if record is not None:
                drafts.append(Draft(
                    "claim_decided", parts, record.date, payload, career, "WoFF",
                    (source, ("PilotLog", record.date, record.time)), record.time,
                ))
            else:
                # Neither file dates this decision. That it was made about when it
                # was first read is a probable deduction.
                observed = evidence.first_observed[group, number, confirmed]
                drafts.append(Draft(
                    "claim_decided", parts, max(observed, key[0]), payload, career,
                    "Deduction", (source,),
                ))
    return drafts


def _left_behind(
    evidence: Evidence, records: list[tuple[DossierRecord, CompanionRecord]], status: dict[str, str]
) -> dict[str, str]:
    """When a companion stayed in the squadron that the pilot left, a probable deduction.

    PilotSquads states the transfer, and a later Dossier details other men and not him. A line
    that is missing without a transfer says nothing.
    """
    if not records or status and status[max(status)] in {"killed", "prisoner", "retired"}:
        return {}
    listed = {dossier.date for dossier, _ in records}
    first, last = min(listed), max(listed)
    dates = [
        dossier.date for dossier in evidence.dossiers if dossier.companions and dossier.date > last
        and any(first < moved and last <= moved <= dossier.date for moved in evidence.transfers)
    ]
    return {min(dates): TRANSFERRED} if dates else {}


def _changes(
    start: str, person: str, event_type: str, values: dict[str, str], deduced: Collection[str] = ()
) -> list[Draft]:
    """The first known value, then each change between two known values.

    ``deduced`` are the dates whose value no Dossier states by itself.
    """
    earlier = [day for day in values if day <= start]
    # The date of the event, and that of the Dossier that states the value.
    timeline = [(start, max(earlier))] if earlier else []
    timeline += [(day, day) for day in values if day > start]
    drafts = []
    before = UNKNOWN
    for day, stated in timeline:
        after = values[stated]
        if after == before:
            continue
        payload: dict[str, Any] = {"before": before, "after": after}
        if event_type == "rank_changed":
            payload["promotion"] = is_promotion(before, after)
        drafts.append(Draft(
            event_type, (person, day), day, payload, ("character", person),
            "Deduction" if stated in deduced else "WoFF",
            (("Dossier", stated), *((("PilotSquads",),) if stated in deduced else ())),
        ))
        before = after
    return drafts


def _elapsed(first: str, last: str) -> int:
    return (date.fromisoformat(last) - date.fromisoformat(first)).days


def _days_together(
    start: str, people: dict[str, Stated], evidence: Evidence,
    crew: Iterable[str] = GROUND_CREW,
) -> list[Draft]:
    """Intervals between Dossiers at whose ends both people are in service."""
    statuses: dict[str, dict[str, str]] = {
        person: stated.status for person, stated in people.items()
    }
    # Ground crew are always in service, on every date that somebody else has a
    # status. Between themselves, the dates are activation and every Dossier.
    dossiers = {dossier.date for dossier in evidence.dossiers}
    dates = {start, *dossiers}
    drafts = []
    for pair in combinations(sorted([*people, *crew]), 2):
        known = [statuses[person] for person in pair if person in statuses]
        common = sorted(set(dates).intersection(*known))
        for first, last in pairwise(common):
            if last <= start or any(
                values[day] != IN_SERVICE for values in known for day in (first, last)
            ):
                continue
            begin = max(first, start)
            drafts.append(Draft(
                "days_together", (*pair, begin, last), last,
                {"days": _elapsed(begin, last)}, ("relationship", "|".join(pair)), "Rule",
                tuple(("Dossier", day) for day in (first, last) if day in dossiers),
            ))
    return drafts


def _shared_missions(
    world: World, people: dict[str, Stated], missions: dict[MissionKey, MissionRecord]
) -> list[Draft]:
    """Missions that the pilot and a companion probably flew together."""
    pilot = people[world.career_id].status
    drafts = []
    for person, stated in people.items():
        if person == world.career_id:
            continue
        dates = sorted(
            day for day in stated.missions
            if day >= world.activation and day in stated.status and day in pilot
        )
        for first, last in pairwise(dates):
            if any(
                value != IN_SERVICE
                for values in (pilot, stated.status)
                for day, value in values.items()
                if first <= day <= last
            ):
                continue
            flown = sum(first < key[0] <= last for key in missions)
            shared = min(stated.missions[last] - stated.missions[first], flown)
            if shared > 0:
                drafts.append(Draft(
                    "shared_missions", (person, first, last), last, {"missions": shared},
                    ("relationship", "|".join(sorted((world.career_id, person)))), "Deduction",
                    (("Dossier", first), ("Dossier", last)),
                ))
    return drafts


# ── Ledger ────────────────────────────────────────────────────────────────


# How many numbers an event stores, and the highest one.
_DRAWS = {"mission_flown": (2, 99), "character_created": (12, 50)}


def _drawn(draw: Draw, key: str, count: int, highest: int) -> list[int]:
    numbers = list(draw(key, count, highest))
    if len(numbers) != count or not all(0 <= number <= highest for number in numbers):
        raise ValueError("the supplied draws are outside their range")
    return numbers


def latest_revisions(ledger: Iterable[Event]) -> dict[str, Event]:
    """The last revision of each event, withdrawn ones included."""
    latest: dict[str, Event] = {}
    for event in ledger:
        known = latest.get(event.event_key)
        if known is None or event.revision > known.revision:
            latest[event.event_key] = event
    return latest


def current_events(ledger: Iterable[Event]) -> list[Event]:
    """The events that count now, in campaign order."""
    return sorted(
        (event for event in latest_revisions(ledger).values() if not event.withdrawn),
        key=lambda event: event.order,
    )


def career_events(ledger: Iterable[Event], until: str = "") -> tuple[str, list[Event]]:
    """The career pilot, and the events that count up to a campaign date, in order.

    An event without a date has no effect until its date is known.
    """
    events = [
        event for event in current_events(ledger)
        if event.effective_at and (not until or event.effective_at <= until)
    ]
    started = (event.aggregate_id for event in events if event.event_type == "world_started")
    return next(started, ""), events


def rules_since(ledger: Iterable[Event], events: Iterable[Event], ruleset: int) -> str | None:
    """The last date before the rules of a ruleset, empty when the story began with them.

    Nothing when the story still has older rules. ``events`` are the current ones of the ledger.
    """
    begun = [event.ruleset_version for event in ledger if event.event_type == "world_started"]
    if begun and min(begun) >= ruleset:
        return ""
    moves = [
        event.effective_at for event in events
        if event.event_type == "rules_changed" and event.facts["ruleset"] >= ruleset
    ]
    return min(moves, default=None)


def reconcile(
    world: World,
    ledger: Iterable[Event],
    drafts: Iterable[Draft],
    draw: Draw,
    recorded_at: str = "",
    event_types: frozenset[str] = EVIDENCE_EVENTS,
) -> list[Event]:
    """The events to add so that the ledger agrees with the drafts.

    ``event_types`` are those that the drafts state completely. An event of one of these
    types that no draft supports is withdrawn.

    Nothing in the ledger changes. ``draw`` is called once for each new event that
    needs numbers, once more for a name, and never for a revision.
    """
    latest = latest_revisions(ledger)
    if any(event.campaign_world_id != world.world_id for event in latest.values()):
        raise ValueError("the ledger belongs to another Campaign World")
    added = []
    supported = set()
    names = {
        event.facts["name"] for event in latest.values() if "name" in event.facts
    }
    for draft in drafts:
        key = event_key(world.world_id, draft.event_type, draft.parts)
        if key in supported:
            raise ValueError(f"two {draft.event_type} events have the same key")
        supported.add(key)
        previous = latest.get(key)
        payload = dict(draft.payload)
        if draft.event_type in _DRAWS:
            if previous is not None:
                payload["draws"] = previous.facts["draws"]
            else:
                count, highest = _DRAWS[draft.event_type]
                payload["draws"] = _drawn(draw, key, count, highest)
        if draft.names:
            if previous is not None:
                # The title is kept too, so a person never changes after creation.
                payload["name"] = previous.facts["name"]
                payload["title"] = previous.facts["title"]
            else:
                free = [name for name in draft.names if name not in names]
                [choice] = _drawn(draw, f"{key}:name", 1, len(free) - 1)
                payload["name"] = free[choice]
                names.add(payload["name"])
        text = _json(payload)
        if previous is not None and not previous.withdrawn and (
            previous.effective_at, previous.effective_time, previous.payload,
            previous.event_origin,
        ) == (draft.date, draft.time, text, draft.origin):
            continue
        revision = 1 if previous is None else previous.revision + 1
        added.append(Event(
            event_id=event_id(key, revision),
            event_key=key,
            revision=revision,
            withdrawn=False,
            campaign_world_id=world.world_id,
            aggregate_type=draft.aggregate[0],
            aggregate_id=draft.aggregate[1],
            event_type=draft.event_type,
            payload=text,
            effective_at=draft.date,
            effective_time=draft.time,
            recorded_at=recorded_at,
            event_origin=draft.origin,
            source_evidence=draft.evidence,
            causal_parent_ids=() if previous is None else (previous.event_id,),
            key_parts=tuple(
                _text(part) if isinstance(part, str) else part for part in draft.parts
            ),
        ))
    for key, previous in latest.items():
        if key in supported or previous.withdrawn or previous.event_type not in event_types:
            continue
        added.append(replace(
            previous,
            event_id=event_id(key, previous.revision + 1),
            revision=previous.revision + 1,
            withdrawn=True,
            recorded_at=recorded_at,
            causal_parent_ids=(previous.event_id,),
            event_schema_version=EVENT_SCHEMA_VERSION,
            ruleset_version=RULESET_VERSION,
        ))
    return sorted(added, key=lambda event: event.order)


def move_rules(
    world: World, ledger: Iterable[Event], ruleset: int, day: str, recorded_at: str
) -> list[Event]:
    """The event of a story that moves to newer rules on the latest known campaign date."""
    draft = Draft("rules_changed", (ruleset,), day, {"ruleset": ruleset}, ("career", world.career_id), "Rule")
    return reconcile(world, ledger, [draft], no_draw, recorded_at, frozenset())


def no_draw(key: str, count: int, highest: int) -> Sequence[int]:
    """For an event that needs no numbers, or brings its own."""
    raise ValueError("this event needs no draws")
