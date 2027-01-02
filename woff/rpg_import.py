"""The social RPG of a career: its activation, and its update with each import.

The rules are in the domain modules ``rpg_*`` and the tables in ``repositories.rpg_world``.
This module supplies what the rules never read by themselves: the evidence of the files,
the numbers drawn and the time of the computer. A career without a Campaign World is not
affected.
"""
from __future__ import annotations

import logging
import random
import sqlite3
from collections.abc import Callable, Iterable, Sequence
from datetime import datetime, timedelta, timezone

from .database import DatabaseManager
from .models import WoFFClaimConfirmation, WoFFMission, WoFFVictory
from .normalization import normalize_date
from .parsers.pilot_data_parser import WoFFPilotDataParser
from .repositories.career_reader import CareerReader
from .repositories.rpg_world import latest_campaign_date
from .rpg_events import (
    ClaimRecord,
    ConfirmationRecord,
    Draw,
    Evidence,
    FlightRecord,
    MissionKey,
    MissionRecord,
    World,
    mission_key,
    plain_name,
    unmarked,
)
from .rpg_formation import whole_squadron
from .rpg_story import already_ended

log = logging.getLogger("WoFFWatch")
_chance = random.SystemRandom()
# Errors of sqlite3 that a wrong value or statement causes, and not the database itself.
_MISTAKES = (sqlite3.IntegrityError, sqlite3.DataError, sqlite3.ProgrammingError, sqlite3.InterfaceError)


def _draw(key: str, count: int, highest: int) -> list[int]:
    return [_chance.randint(0, highest) for _ in range(count)]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def mission_record(mission: WoFFMission) -> MissionRecord:
    """What the report states. The rest stays unknown, and denies nothing known before."""
    return MissionRecord(
        mission.date, mission.time, mission.aircraft, mission.rawMissionType,
        result=mission.result if mission.resultStated else "",
        damaged=mission.damageReceived or None,
        landed_home=mission.landedHome,
        took_off=mission.formationTookOff,
        landed=mission.formationLanded,
        shot_down_enemy=mission.formationShotDownEnemy or None,
    )


def claim_record(claim: WoFFVictory) -> ClaimRecord:
    return ClaimRecord(claim.date, claim.time, claim.aircraft, claim.enemyType, claim.confirmed)


def confirmation_record(item: WoFFClaimConfirmation) -> ConfirmationRecord:
    return ConfirmationRecord(
        item.missionDate, item.missionTime, item.aircraft, item.enemyType, item.date, item.time
    )


class RpgImport:
    def __init__(
        self, db_manager: DatabaseManager, draw: Draw = _draw, now: Callable[[], str] = _now
    ) -> None:
        self._db = db_manager
        self._draw = draw
        self._now = now
        self.real_pilots: Callable[[str], Sequence[str]] | None = None
        """The pilots of the war whom the game knows in the service of a squadron, or none
        when its files cannot be read. Without them no formation is read."""

    def activate(self, pilot_id: str, squadron_names: Iterable[str] = ()) -> World:
        """Begin the social RPG of one career, on its latest known campaign date.

        The ground crew take no name of the career, nor one of ``squadron_names``, those of
        the squadron files of the game.
        """
        with self._db.transaction(immediate=True) as connection:
            latest = latest_campaign_date(connection, pilot_id)
            if not latest:
                raise ValueError("this career has no known campaign date")
            reader = CareerReader(connection)
            pilot = reader.pilot(pilot_id)
            status = reader.dossier_status(pilot_id) or str(pilot["status"] or "" if pilot else "")
            if already_ended(status, (str(row["result"] or "") for row in reader.missions(pilot_id))):
                raise ValueError("this career has already ended")
            nation = self._db.get_pilot_nation_service(pilot_id)
            world = self._db.rpg_worlds.create(
                pilot_id, latest, nation.nation_raw if nation else "", self._moment(pilot_id)
            )
            flown = max((
                (day, str(time or ""), str(aircraft))
                for stated, time, aircraft in connection.execute(
                    "SELECT date, time, aircraft FROM missions WHERE pilotId = ? AND aircraft <> ''", (pilot_id,))
                if (day := normalize_date(str(stated or "")))
            ), default=None)

            def read(evidence: Evidence) -> None:
                # What the squadron flies today says whether its observers take part.
                if flown is not None:
                    evidence.read_log([MissionRecord(*flown)])

            self._db.rpg_worlds.update(
                pilot_id, read, self._draw, self._moment(pilot_id),
                (*self._career_names(connection, pilot_id), *squadron_names),
            )
        return world

    def adopt_ruleset(self, pilot_id: str, squadron_names: Iterable[str] = ()) -> None:
        """Move an active career to the rules of this application."""
        with self._db.transaction(immediate=True) as connection:
            self._db.rpg_worlds.adopt_ruleset(
                pilot_id, self._draw, self._moment(pilot_id),
                (*self._career_names(connection, pilot_id), *squadron_names),
            )

    @staticmethod
    def _career_names(connection: sqlite3.Connection, pilot_id: str) -> list[str]:
        return [
            name for [name] in connection.execute(
                "SELECT name FROM pilots WHERE id = :pilot "
                "UNION ALL SELECT fName || ' ' || sName FROM squad_members "
                "WHERE pilotId = :pilot AND fName IS NOT NULL AND sName IS NOT NULL",
                {"pilot": pilot_id},
            )
        ]

    def dossier_added(self, pilot_id: str) -> None:
        """Call it in the transaction that adds a row to ``dossier_records``."""
        self._update_or_wait(pilot_id, None)

    def read_pilot_file(self, pilot_id: str, parser: WoFFPilotDataParser, *, posted: bool = False) -> None:
        """Call it in the transaction that stores what a file of the pilot states.

        ``posted`` says that PilotSquads brought something new.
        """
        def read(evidence: Evidence) -> None:
            evidence.read_log(
                map(mission_record, parser.missions),
                map(confirmation_record, parser.confirmations),
            )
            evidence.read_claims(map(claim_record, parser.victories))

        if parser.missions or parser.confirmations or parser.victories:
            self._update_or_wait(pilot_id, read)
        if posted:
            self._update_or_wait(pilot_id, None)

    def flight_recorded(self, day: str, time: str) -> None:
        """Call it after mission.log is stored. The file names no career."""
        errors = []
        for pilot_id in self._db.rpg_worlds.careers_flying(day, time):
            try:
                self._update_or_wait(pilot_id, lambda evidence: None)
            except Exception as error:  # noqa: BLE001 - one career never stops the others
                errors.append(error)
        if errors:
            raise errors[0]

    def answer(self, pilot_id: str, offer: str, number: int) -> None:
        """Keep the final answer of the player to an open encounter."""
        # Another career may have made a flight ambiguous since the last import. What that
        # changes is kept also when it closes the encounter.
        self._update(pilot_id, lambda evidence: None)
        self._db.rpg_worlds.answer(pilot_id, offer, number, self._moment(pilot_id))

    def set_goal(self, pilot_id: str, name: str) -> None:
        """Keep the goal that the player sets, after what the files already say is read."""
        self._update(pilot_id, lambda evidence: None)
        self._db.rpg_worlds.set_goal(pilot_id, name, self._moment(pilot_id))

    def give_up_goal(self, pilot_id: str, key: str) -> None:
        """Keep that the player gives up his open goal."""
        self._update(pilot_id, lambda evidence: None)
        self._db.rpg_worlds.give_up_goal(pilot_id, key, self._moment(pilot_id))

    def _moment(self, pilot_id: str) -> str:
        """The time now, always after that of the last events: each reading can be told from every other."""
        now, last = self._now(), self._db.rpg_worlds.last_recorded(pilot_id)
        if not last or datetime.fromisoformat(now) > datetime.fromisoformat(last):
            return now
        return (datetime.fromisoformat(last) + timedelta(microseconds=1)).isoformat()

    def _update_or_wait(self, pilot_id: str, read: Callable[[Evidence], None] | None) -> None:
        """Update the story. If its rules fail, it waits, and the records of the game are kept.

        WoFF writes over its Dossier, so an import refused for the story would lose it for
        good. What the file states is kept for the story too, because the next import may be of
        another file. A failure of the database is another matter: then nothing can be trusted.
        """
        with self._db.transaction(immediate=True):
            if self._tried(pilot_id, read, advance=True):
                return
            self._tried(pilot_id, read, advance=False)
            self._db.rpg_worlds.wait(pilot_id)

    def _tried(self, pilot_id: str, read: Callable[[Evidence], None] | None, *, advance: bool) -> bool:
        """Whether the rules did their work. If they failed, nothing of it stays."""
        try:
            with self._db.savepoint():
                self._update(pilot_id, read, advance=advance)
        except Exception as error:  # noqa: BLE001 - whatever it is, the import goes on
            if isinstance(error, sqlite3.Error) and not isinstance(error, _MISTAKES):
                raise
            # The text of the error could hold a name, so only its kind is written.
            log.error("the squadron story waits for the next import: %s", type(error).__name__)
            return False
        return True

    def _update(self, pilot_id: str, read: Callable[[Evidence], None] | None, *, advance: bool = True) -> None:
        with self._db.transaction(immediate=True) as connection:
            stored = self._db.rpg_worlds.find(pilot_id)
            if stored is None:
                return
            flights, unclear = self._new_flights(connection, stored.world)

            def read_all(evidence: Evidence) -> None:
                if read is not None:
                    read(evidence)
                evidence.flights.update(flights)
                for key in unclear:
                    evidence.flights.pop(key, None)  # Two missions may have one key.

            self._db.rpg_worlds.update(
                pilot_id, read_all if read is not None or flights or unclear else None, self._draw,
                self._moment(pilot_id), advance=advance,
            )

    def _new_flights(
        self, connection: sqlite3.Connection, world: World
    ) -> tuple[dict[MissionKey, FlightRecord], list[MissionKey]]:
        """The formations that the evidence does not have yet, and those that no longer count.

        A name is only used after the files of the game say whether it is that of a real pilot.
        A formation that is known only grows, or learns that a man is historical: other names at the same moment are of a flight
        whose career is not known yet, and when it is, the flight counts for nobody.
        """
        reader = CareerReader(connection)
        known = self._db.rpg_worlds.flights(world.world_id)
        found: dict[MissionKey, FlightRecord] = {}
        unclear = []
        for mission in self._db.rpg_worlds.missions_with_formation(world):
            rows = reader.mission_companions(mission[0])
            key = mission_key(*mission[1:])
            if not rows:
                if key in known:
                    unclear.append(key)
                continue
            written = [str(row["name"]) for row in rows if row["name"]]
            names = [unmarked(name) for name in written]
            stored = dict(known[key].airmen) if key in known else {}
            marked = {name for name, as_written in zip(names, written, strict=True) if name != as_written}
            if not names or self.real_pilots is None or stored and not (
                stored.keys() < set(names)
                or stored.keys() == set(names) and any(not stored[name] for name in marked)
            ):
                continue
            squadron = str(rows[0]["squadron"])
            real = {plain_name(name) for name in self.real_pilots(whole_squadron(squadron))}
            if real:
                found[key] = FlightRecord(
                    squadron, tuple(
                        (name, name != as_written or plain_name(name) in real)
                        for name, as_written in zip(names, written, strict=True)
                    )
                )
        return found, unclear
