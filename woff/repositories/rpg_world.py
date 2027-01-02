"""Campaign Worlds of the social RPG: their evidence, events and projections.

The rules are in the domain modules ``rpg_*``. This repository keeps what they read and
what they calculate, each update in one transaction.
"""
from __future__ import annotations

import json
import re
import sqlite3
import uuid
from collections.abc import Callable, Iterable, Sequence
from copy import deepcopy
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from itertools import groupby
from typing import Any

from ..models import OBSERVER
from ..normalization import normalize_date
from ..rpg_companions import familiarities
from ..rpg_condition import project_condition
from ..rpg_encounters import begin_encounters, consider, resolve
from ..rpg_events import (
    RULESET_VERSION,
    ClaimGroup,
    ClaimRecord,
    CompanionRecord,
    ConfirmationRecord,
    DossierRecord,
    Draw,
    Event,
    Evidence,
    FlightRecord,
    MissionKey,
    MissionRecord,
    World,
    derive,
    move_rules,
    plain_name,
    reconcile,
)
from ..rpg_formation import companions_in_flight, formation_drafts
from ..rpg_goals import (
    Possible,
    give_up_goal,
    possible_goals,
    reconcile_goals,
    set_goal,
)
from ..rpg_grief import losses
from ..rpg_social import project_social
from ..rpg_traits import reconcile_traits
from .base import BaseRepository
from .rpg_tables import PROJECTIONS, RPG_TABLES

Row = tuple[Any, ...]
_ENCOUNTERS_SINCE = 2  # The first ruleset with encounters.


@dataclass(frozen=True)
class StoredWorld:
    world: World
    ruleset_version: int
    projected_at: str | None
    """The campaign date of the stored states, or ``None`` before the first update."""


def _bool(value: int | None) -> bool | None:
    return None if value is None else bool(value)


@lru_cache(maxsize=4096)
def _tuples(text: str) -> tuple:
    """A JSON array as nested tuples, the form that events use."""
    def convert(value: object) -> object:
        return tuple(map(convert, value)) if isinstance(value, list) else value

    return tuple(map(convert, json.loads(text)))


def _unit(squadron: str) -> str:
    """The same for the names of one British squadron: the RNAS had its numbers raised by 200 in the RAF."""
    british = re.fullmatch(r"(rfc|raf|rnas)-(\d+)", name := plain_name(squadron))
    return f"raf-{int(british[2]) + 200 * (british[1] == 'rnas')}" if british else name


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def world_rows(connection: sqlite3.Connection, table: str, world_id: str, order: str) -> list[Row]:
    """The rows of one world, with the columns in the order of ``RPG_TABLES``."""
    columns = ", ".join(RPG_TABLES[table].columns)
    return [tuple(row) for row in connection.execute(
        f"SELECT {columns} FROM {table} WHERE worldId = ? ORDER BY {order}", (world_id,)
    )]


def read_ledger(connection: sqlite3.Connection, world_id: str) -> list[Event]:
    """Every event of one world, in the order in which they were recorded."""
    return [
        Event(
            event_id=row[0], campaign_world_id=row[1], event_key=row[2], revision=row[3],
            withdrawn=bool(row[4]), aggregate_type=row[5], aggregate_id=row[6],
            event_type=row[7], payload=row[8], effective_at=row[9], effective_time=row[10],
            recorded_at=row[11], event_origin=row[12], source_evidence=_tuples(row[13]),
            causal_parent_ids=_tuples(row[14]), key_parts=_tuples(row[15]),
            event_schema_version=row[16], ruleset_version=row[17],
        )
        for row in world_rows(connection, "rpg_events", world_id, "rowid")
    ]


def latest_campaign_date(connection: sqlite3.Connection, pilot_id: str) -> str:
    """The latest campaign date that any record of a career states, or nothing."""
    return max((
        normalize_date(str(stated or "")) or "" for [stated] in connection.execute(
            "SELECT campaign_date FROM dossier_records WHERE pilotId = :pilot "
            "UNION SELECT startDate FROM pilots WHERE id = :pilot "
            "UNION SELECT date FROM missions WHERE pilotId = :pilot "
            "UNION SELECT date FROM victories WHERE pilotId = :pilot",
            {"pilot": pilot_id},
        )
    ), default="")


def read_evidence(connection: sqlite3.Connection, world: World) -> Evidence:
    """Everything that the files of the career have stated so far."""
    evidence = Evidence()
    world_id = world.world_id
    order = "recordKey, number"
    for text, rows in groupby(
        world_rows(connection, "rpg_mission_records", world_id, order), key=lambda row: row[1]
    ):
        day, time, aircraft = _tuples(text)
        evidence.missions[day, time, aircraft] = tuple(
            MissionRecord(
                *row[3:8], damaged=_bool(row[8]), landed_home=_bool(row[9]),
                took_off=row[10], landed=row[11], shot_down_enemy=_bool(row[12]),
            )
            for row in rows
        )
    for _, text, number, *values, confirmed, confirmation, rejection in world_rows(
        connection, "rpg_claim_records", world_id, order
    ):
        group = _group(text)
        evidence.claims.setdefault(group, []).append(
            ClaimRecord(*values, confirmed=_bool(confirmed))
        )
        for decision, seen in ((True, confirmation), (False, rejection)):
            if seen is not None:
                evidence.first_observed[group, number, decision] = seen
    for _, text, _, *values in world_rows(connection, "rpg_confirmation_records", world_id, order):
        evidence.confirmations.setdefault(_group(text), []).append(
            ConfirmationRecord(*values)
        )
    evidence.flights = _flights(connection, world_id)
    evidence.transfers = _transfers(connection, world.career_id)
    evidence.names = {
        person: f"{first or ''} {last or ''}" for person, first, last in connection.execute(
            "SELECT id, fName, sName FROM squad_members WHERE pilotId = ?", (world.career_id,)
        )
    }
    for dossier in _dossiers(connection, world.career_id):
        evidence.add_dossier(dossier)
    return evidence


def _transfers(connection: sqlite3.Connection, pilot_id: str) -> tuple[str, ...]:
    """The dates at whose end PilotSquads states another squadron than before them.

    A squadron that only changed its name, with the birth of the RAF, is the same.
    """
    found: dict[str, str] = {}
    """The squadron before each of those dates."""
    before = ""
    for day, squadron in connection.execute(
        "SELECT date, squadron FROM service_records WHERE pilotId = ? ORDER BY position", (pilot_id,)
    ):
        name = _unit(str(squadron or ""))
        if before and name and name != before and day:
            if found.setdefault(str(day), before) == name:
                del found[str(day)]
        before = name or before
    return tuple(found)


def _flights(connection: sqlite3.Connection, world_id: str) -> dict[MissionKey, FlightRecord]:
    """The formations read so far."""
    found: dict[MissionKey, FlightRecord] = {}
    for text, rows in groupby(
        world_rows(connection, "rpg_flight_records", world_id, "recordKey, number"), key=lambda row: row[1]
    ):
        day, time, aircraft = _tuples(text)
        airmen = list(rows)
        found[day, time, aircraft] = FlightRecord(
            airmen[0][3], tuple((row[4], bool(row[5])) for row in airmen)
        )
    return found


def _group(text: str) -> ClaimGroup:
    day, time, aircraft, enemy = _tuples(text)
    return day, time, aircraft, enemy


def _dossiers(connection: sqlite3.Connection, pilot_id: str) -> list[DossierRecord]:
    members: dict[str, list[CompanionRecord]] = {}
    for record_id, person, status, rank, missions, role in connection.execute(
        "SELECT member.recordId, member.wingmanId, member.status, member.rank, "
        "member.missions, squad.role FROM dossier_record_members AS member "
        "LEFT JOIN squad_members AS squad ON squad.id = member.wingmanId "
        "JOIN dossier_records AS record ON record.id = member.recordId "
        "WHERE record.pilotId = ? ORDER BY member.wingmanId", (pilot_id,),
    ):
        members.setdefault(record_id, []).append(CompanionRecord(
            person, status, rank, missions, role == OBSERVER))
    return [
        DossierRecord(
            *values, companions=tuple(members.get(record_id, ())),
            medals=None if medals is None else tuple(medals.splitlines()),
        )
        for record_id, *values, medals in connection.execute(
            "SELECT id, campaign_date, missions, status, rank, medals FROM dossier_records "
            "WHERE pilotId = ? ORDER BY campaign_date, id", (pilot_id,),
        )
    ]


class RpgWorldRepository(BaseRepository):
    """One world for each career that the player activates."""

    # ── Worlds ──

    def create(self, pilot_id: str, activation: str, nation: str, recorded_at: str) -> World:
        """Begin the world of a career. Its first events come with the first update."""
        if date.fromisoformat(activation).isoformat() != activation:
            raise ValueError("the activation date must be written as YYYY-MM-DD")
        world = World(uuid.uuid4().hex, pilot_id, activation, nation)
        with self._db.transaction(immediate=True):
            if self.find(pilot_id) is not None:
                raise ValueError("this career already has a Campaign World")
            self._query(
                "INSERT INTO rpg_worlds (id, pilotId, activation, nation, rulesetVersion, "
                "projectedAt, recordedAt) VALUES (?, ?, ?, ?, ?, NULL, ?)",
                (world.world_id, pilot_id, activation, nation, RULESET_VERSION, recorded_at),
            )
        return world

    def find(self, pilot_id: str, taken_names: tuple[str, ...] = ()) -> StoredWorld | None:
        row = self._fetch_one(
            "SELECT id, activation, nation, rulesetVersion, projectedAt FROM rpg_worlds "
            "WHERE pilotId = ?", (pilot_id,),
        )
        if row is None:
            return None
        world_id, activation, nation, ruleset, projected_at = row
        world = World(world_id, pilot_id, activation, nation, taken_names)
        return StoredWorld(world, ruleset, projected_at)

    def _required(self, pilot_id: str, taken_names: tuple[str, ...] = ()) -> StoredWorld:
        stored = self.find(pilot_id, taken_names)
        if stored is None:
            raise ValueError("this career has no Campaign World")
        return stored

    # ── Updates ──

    def update(
        self,
        pilot_id: str,
        read: Callable[[Evidence], None] | None,
        draw: Draw,
        recorded_at: str,
        taken_names: tuple[str, ...] = (),
        *,
        advance: bool = True,
    ) -> list[Event]:
        """Add what the files state, and bring the events and the states up to date.

        ``read`` adds the new readings to the evidence, and nothing is calculated again
        when they state nothing new. The Dossiers come from their own table: whoever adds
        one there calls this in the same transaction, with ``None`` for ``read``.

        A world of another ruleset only keeps the evidence: its story waits until
        :meth:`adopt_ruleset`. So does any world without ``advance``.
        """
        with self._db.transaction(immediate=True):
            stored = self._required(pilot_id, taken_names)
            evidence = self.evidence(stored.world)
            if read is not None:
                before = deepcopy(evidence)
                read(evidence)
                if evidence.dossiers != before.dossiers:
                    raise ValueError("a Dossier is read from dossier_records, never given here")
                if evidence == before and stored.projected_at is not None:
                    return []
                self._save_evidence(stored.world.world_id, evidence)
            if stored.ruleset_version != RULESET_VERSION or not advance:
                return []
            return self._advance(stored.world, evidence, draw, recorded_at)

    def adopt_ruleset(
        self,
        pilot_id: str,
        draw: Draw,
        recorded_at: str,
        taken_names: tuple[str, ...] = (),
    ) -> list[Event]:
        """Move one world to the rules of this application. Old events stay as they are."""
        with self._db.transaction(immediate=True):
            stored = self._required(pilot_id, taken_names)
            if stored.ruleset_version > RULESET_VERSION:
                raise ValueError("this world uses newer rules than the application")
            if stored.ruleset_version == RULESET_VERSION:
                return []
            self._query(
                "UPDATE rpg_worlds SET rulesetVersion = ? WHERE id = ?",
                (RULESET_VERSION, stored.world.world_id),
            )
            evidence = self.evidence(stored.world)
            ledger = self.ledger(stored.world.world_id)
            today = max(stored.world.activation, evidence.latest_date())
            self._add_events(move_rules(stored.world, ledger, RULESET_VERSION, today, recorded_at))
            if stored.ruleset_version < _ENCOUNTERS_SINCE:
                self._add_events(begin_encounters(stored.world, ledger, today, recorded_at))
            return self._advance(stored.world, evidence, draw, recorded_at)

    def answer(self, pilot_id: str, offer: str, number: int, recorded_at: str) -> list[Event]:
        """Keep the final answer of the player to an open encounter, and what it changes."""
        with self._db.transaction(immediate=True):
            world, today = self._current(pilot_id)
            ledger = self.ledger(world.world_id)
            added = resolve(world, ledger, offer, number, today, recorded_at)
            added += reconcile_traits(world, [*ledger, *added], recorded_at)
            self._add_events(added)
            self._save_projections(world.world_id, [*ledger, *added], today)
            return added

    def possible_goals(self, pilot_id: str) -> list[Possible]:
        """The goals that the player can set now, on the latest known campaign date."""
        world, today = self._current(pilot_id)
        return possible_goals(world, self.ledger(world.world_id), self.evidence(world), today)

    def set_goal(self, pilot_id: str, name: str, recorded_at: str) -> list[Event]:
        """Keep the goal that the player sets for his pilot."""
        return self._choose(pilot_id, recorded_at, lambda world, ledger, evidence, today: set_goal(
            world, ledger, evidence, name, today, recorded_at))

    def give_up_goal(self, pilot_id: str, key: str, recorded_at: str) -> list[Event]:
        """Keep that the player gives up his open goal."""
        return self._choose(pilot_id, recorded_at, lambda world, ledger, evidence, today: give_up_goal(
            world, ledger, key, today, recorded_at))

    def _choose(
        self, pilot_id: str, recorded_at: str,
        choice: Callable[[World, list[Event], Evidence, str], list[Event]],
    ) -> list[Event]:
        with self._db.transaction(immediate=True):
            world, today = self._current(pilot_id)
            ledger, evidence = self.ledger(world.world_id), self.evidence(world)
            added = choice(world, ledger, evidence, today)
            added += reconcile_goals(world, [*ledger, *added], evidence, recorded_at)
            self._add_events(added)
            self._save_projections(world.world_id, [*ledger, *added], today)
            return added

    def _current(self, pilot_id: str) -> tuple[World, str]:
        """A world with the rules of this application, and its latest known campaign date."""
        stored = self._required(pilot_id)
        if stored.ruleset_version != RULESET_VERSION or stored.projected_at is None:
            raise ValueError("this world uses other rules than the application")
        return stored.world, stored.projected_at

    def wait(self, pilot_id: str) -> None:
        """Have the next update calculate the story again, also if the files state nothing new."""
        self._query("UPDATE rpg_worlds SET projectedAt = NULL WHERE pilotId = ?", (pilot_id,))

    def waits(self, pilot_id: str) -> bool:
        return bool(self._fetch_one(
            "SELECT 1 FROM rpg_worlds WHERE pilotId = ? AND projectedAt IS NULL", (pilot_id,)))

    def last_recorded(self, pilot_id: str) -> str:
        """The time that the last event of a career has, or nothing."""
        row = self._fetch_one(
            "SELECT recordedAt FROM rpg_events WHERE worldId = (SELECT id FROM rpg_worlds WHERE pilotId = ?) "
            "ORDER BY rowid DESC LIMIT 1", (pilot_id,))
        return row[0] if row else ""

    def rebuild(self, pilot_id: str) -> None:
        """Calculate the states again from the stored events, adding none."""
        with self._db.transaction(immediate=True):
            stored = self._required(pilot_id)
            if stored.ruleset_version != RULESET_VERSION:
                raise ValueError("this world uses other rules than the application")
            world_id = stored.world.world_id
            for table in PROJECTIONS:
                self._query(f"DELETE FROM {table} WHERE worldId = ?", (world_id,))
            if stored.projected_at is not None:
                self._save_projections(world_id, self.ledger(world_id), stored.projected_at)

    def _advance(
        self, world: World, evidence: Evidence, draw: Draw, recorded_at: str
    ) -> list[Event]:
        ledger = self.ledger(world.world_id)
        drafts = derive(world, evidence, ledger) + formation_drafts(world, evidence, ledger)
        added = reconcile(world, ledger, drafts, draw, recorded_at)
        added += reconcile_traits(world, [*ledger, *added], recorded_at)
        added += reconcile_goals(world, [*ledger, *added], evidence, recorded_at)
        dates = {key[0] for key in evidence.flights}
        added += consider(
            world, [*ledger, *added], draw, recorded_at,
            companions_in_flight(world, evidence, dates),
        )
        self._add_events(added)
        today = max(world.activation, evidence.latest_date())
        self._save_projections(world.world_id, [*ledger, *added], today)
        self._query(
            "UPDATE rpg_worlds SET projectedAt = ? WHERE id = ? AND projectedAt IS NOT ?",
            (today, world.world_id, today),
        )
        return added

    def _sync(self, table: str, world_id: str, rows: Iterable[Row]) -> None:
        """Make the rows of one world equal to the given ones, writing only the difference."""
        columns = list(RPG_TABLES[table].columns)
        key = RPG_TABLES[table].key
        places = [columns.index(column) for column in key]
        wanted = {tuple(row[place] for place in places): row for row in rows}
        stored = {
            tuple(row[place] for place in places): tuple(row)
            for row in self._fetch_all(
                f"SELECT {', '.join(columns)} FROM {table} WHERE worldId = ?", (world_id,)
            )
        }
        self._conn.executemany(
            f"DELETE FROM {table} WHERE " + " AND ".join(f"{column} = ?" for column in key),
            [identity for identity in stored if identity not in wanted],
        )
        self._insert(
            table, [row for identity, row in wanted.items() if stored.get(identity) != row],
            "INSERT OR REPLACE",
        )

    def _insert(self, table: str, rows: Sequence[Row], verb: str = "INSERT") -> None:
        columns = list(RPG_TABLES[table].columns)
        self._conn.executemany(
            f"{verb} INTO {table} ({', '.join(columns)}) "
            f"VALUES ({', '.join('?' * len(columns))})", rows,
        )

    def _rows(self, table: str, world_id: str, order: str) -> list[Row]:
        return world_rows(self._conn, table, world_id, order)

    # ── Evidence ──

    def evidence(self, world: World) -> Evidence:
        """Everything that the files of the career have stated so far."""
        return read_evidence(self._conn, world)

    def flights(self, world_id: str) -> dict[MissionKey, FlightRecord]:
        """The formations read so far."""
        return _flights(self._conn, world_id)

    def missions_with_formation(self, world: World) -> list[Row]:
        """Identity, date, time and aircraft of the missions that mission.log may describe."""
        return [tuple(row) for row in self._fetch_all(
            "SELECT id, date, time, aircraft FROM missions AS flown "
            "WHERE pilotId = ? AND date > ? AND EXISTS (SELECT 1 FROM mission_companions AS kept "
            "WHERE kept.date = flown.date AND kept.time = flown.time)",
            (world.career_id, world.activation),
        )]

    def careers_flying(self, day: str, time: str) -> list[str]:
        """The careers with a Campaign World and a mission at that moment."""
        return [pilot for [pilot] in self._fetch_all(
            "SELECT DISTINCT world.pilotId FROM rpg_worlds AS world "
            "JOIN missions ON missions.pilotId = world.pilotId "
            "WHERE missions.date = ? AND missions.time = ?", (day, time),
        )]

    def _save_evidence(self, world_id: str, evidence: Evidence) -> None:
        self._sync("rpg_mission_records", world_id, (
            (
                world_id, _json(key), number, item.date, item.time, item.aircraft,
                item.raw_type, item.result, item.damaged, item.landed_home, item.took_off,
                item.landed, item.shot_down_enemy,
            )
            for key, records in evidence.missions.items()
            for number, item in enumerate(records, start=1)
        ))
        self._sync("rpg_claim_records", world_id, (
            (
                world_id, _json(group), number, item.date, item.time, item.aircraft,
                item.enemy, item.confirmed,
                evidence.first_observed.get((group, number, True)),
                evidence.first_observed.get((group, number, False)),
            )
            for group, records in evidence.claims.items()
            for number, item in enumerate(records, start=1)
        ))
        self._sync("rpg_flight_records", world_id, (
            (world_id, _json(key), number, flight.squadron, name, historical)
            for key, flight in evidence.flights.items()
            for number, (name, historical) in enumerate(flight.airmen, start=1)
        ))
        self._sync("rpg_confirmation_records", world_id, (
            (
                world_id, _json(group), number, item.mission_date, item.mission_time,
                item.aircraft, item.enemy, item.date, item.time,
            )
            for group, records in evidence.confirmations.items()
            for number, item in enumerate(records, start=1)
        ))

    # ── Events ──

    def ledger(self, world_id: str) -> list[Event]:
        return read_ledger(self._conn, world_id)

    def _add_events(self, events: Iterable[Event]) -> None:
        self._insert("rpg_events", [
            (
                event.event_id, event.campaign_world_id, event.event_key, event.revision,
                event.withdrawn, event.aggregate_type, event.aggregate_id, event.event_type,
                event.payload, event.effective_at, event.effective_time, event.recorded_at,
                event.event_origin, _json(event.source_evidence),
                _json(event.causal_parent_ids), _json(event.key_parts),
                event.event_schema_version, event.ruleset_version,
            )
            for event in events
        ])

    # ── Projections ──

    def _save_projections(self, world_id: str, ledger: list[Event], day: str) -> None:
        social = project_social(ledger, day)
        condition = project_condition(ledger, day, lost=losses(ledger, day, social))
        pilot = social.pilot
        states: list[Row] = [
            (world_id, pilot, "", state, getattr(condition.condition, state))
            for state in ("fatigue", "morale", "stress")
        ]
        for person in social.companions:
            states += [
                (world_id, person, "", "priority", social.priority(person)),
                (world_id, person, "", "credit", social.credit(person)),
            ]
            states += [
                (world_id, person, other, "regard", social.regard(person, other))
                for other in (pilot, *social.companions) if social.knows(person, other)
            ]
        # Familiarity is the same in both directions, so each pair has one row.
        states += [
            (world_id, one, other, "familiarity", value)
            for (one, other), value in familiarities(ledger, day).items()
        ]
        self._sync("rpg_states", world_id, states)
        self._sync("rpg_memories", world_id, (
            (
                world_id, memory.owner, memory.event_key, memory.person, memory.kind,
                memory.date, memory.initial,
            )
            for memory in social.memories
        ))
        changes = [
            (
                change.date, pilot, "", state,
                getattr(change.after, state) - getattr(change.before, state),
                change.rule, change.basis, change.event_id or None, change.ruleset_version,
            )
            for change in condition.changes for state in ("fatigue", "morale", "stress")
        ] + [
            (
                change.date, change.owner, change.person, change.state, change.amount,
                change.rule, change.basis, change.event_id or None, change.ruleset_version,
            )
            for change in social.changes
        ]
        self._sync("rpg_changes", world_id, (
            (world_id, number, *change)
            for number, change in enumerate((row for row in changes if row[4]), start=1)
        ))
