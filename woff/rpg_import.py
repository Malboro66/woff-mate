"""The social RPG of a career: its activation, and its update with each import.

The rules are in the domain modules ``rpg_*`` and the tables in ``repositories.rpg_world``.
This module supplies what the rules never read by themselves: the evidence of the files,
the numbers drawn and the time of the computer. A career without a Campaign World is not
affected.
"""
from __future__ import annotations

import random
import sqlite3
from collections.abc import Callable, Iterable
from datetime import datetime, timezone

from .database import DatabaseManager
from .models import WoFFClaimConfirmation, WoFFMission, WoFFVictory
from .parsers.pilot_data_parser import WoFFPilotDataParser
from .repositories.rpg_world import latest_campaign_date
from .rpg_events import (
    ClaimRecord,
    ConfirmationRecord,
    Draw,
    Evidence,
    MissionRecord,
    World,
)

_chance = random.SystemRandom()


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

    def activate(self, pilot_id: str, squadron_names: Iterable[str] = ()) -> World:
        """Begin the social RPG of one career, on its latest known campaign date.

        The ground crew take no name of the career, nor one of ``squadron_names``, those of
        the squadron files of the game.
        """
        with self._db.transaction(immediate=True) as connection:
            latest = latest_campaign_date(connection, pilot_id)
            if not latest:
                raise ValueError("this career has no known campaign date")
            nation = self._db.get_pilot_nation_service(pilot_id)
            world = self._db.rpg_worlds.create(
                pilot_id, latest, nation.nation_raw if nation else "", self._now()
            )
            self._db.rpg_worlds.update(
                pilot_id, None, self._draw, self._now(),
                (*self._career_names(connection, pilot_id), *squadron_names),
            )
        return world

    def adopt_ruleset(self, pilot_id: str, squadron_names: Iterable[str] = ()) -> None:
        """Move an active career to the rules of this application."""
        with self._db.transaction(immediate=True) as connection:
            self._db.rpg_worlds.adopt_ruleset(
                pilot_id, self._draw, self._now(),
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
        self._update(pilot_id, None)

    def read_pilot_file(self, pilot_id: str, parser: WoFFPilotDataParser) -> None:
        """Call it in the transaction that stores what PilotLog or PilotClaims states."""
        def read(evidence: Evidence) -> None:
            evidence.read_log(
                map(mission_record, parser.missions),
                map(confirmation_record, parser.confirmations),
            )
            evidence.read_claims(map(claim_record, parser.victories))

        if parser.missions or parser.confirmations or parser.victories:
            self._update(pilot_id, read)

    def _update(self, pilot_id: str, read: Callable[[Evidence], None] | None) -> None:
        if self._db.rpg_worlds.find(pilot_id) is not None:
            self._db.rpg_worlds.update(pilot_id, read, self._draw, self._now())
