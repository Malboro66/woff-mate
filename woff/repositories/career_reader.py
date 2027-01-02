"""Read-only queries for one stored career; the caller owns the connection."""
from __future__ import annotations

import sqlite3

from ..rpg_events import Event, Evidence, World
from .rpg_world import Row as StoredRow
from .rpg_world import latest_campaign_date, read_evidence, read_ledger, world_rows
from .wingman import WingmanRepository

Row = dict[str, object]


def _same_flight(told: str, flown: str) -> str:
    """SQL: whether a row of mission.log is of a stored mission, both at the same moment.

    PilotLog writes `Airco DH.2` and `RFC-11` where mission.log writes `DH2_Sqd`
    and `RFC-11-B`, the squadron with the letter of the flight. One of them agreeing is enough.
    """
    return f"""({told}.aircraft = {flown}.aircraft OR ({flown}.squadron <> '' AND (
        {told}.squadron = {flown}.squadron
        OR ({told}.squadron GLOB '*-[A-Z]'
            AND substr({told}.squadron, 1, length({told}.squadron) - 2) = {flown}.squadron))))"""


class CareerReader:
    """Plain rows from an open connection. Nothing here writes, migrates or repairs."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def _rows(self, sql: str, *parameters: str) -> list[Row]:
        cursor = self._connection.execute(sql, parameters)
        names = [column[0] for column in cursor.description]
        return [dict(zip(names, row)) for row in cursor.fetchall()]

    def pilots(self) -> list[Row]:
        return self._rows("SELECT id, name, nation, squadron, last_updated FROM pilots ORDER BY id")

    def pilot(self, pilot_id: str) -> Row | None:
        rows = self._rows(
            """
            SELECT id, name, rank, nation, squadron, birthDate, birthPlace, startDate, enlisted, status, missions, claimsCount,
                   killsCount, skill, reputation, photo, last_updated
            FROM pilots WHERE id = ?
            """, pilot_id)
        return rows[0] if rows else None

    def _has_table(self, name: str) -> bool:
        """An older database that the watchdog has not migrated yet lacks the newest tables."""
        return bool(self._rows("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", name))

    def _has_bindings(self) -> bool:
        return self._has_table("pilot_slot_bindings")

    def slot(self, pilot_id: str) -> int | None:
        if not self._has_bindings():
            return None
        value = self._rows(
            "SELECT MIN(slot) AS slot FROM pilot_slot_bindings WHERE pilotId = ?", pilot_id)[0]["slot"]
        return value if isinstance(value, int) else None

    def missions(self, pilot_id: str) -> list[Row]:
        return self._rows(
            "SELECT id, date, time, missionType, aircraft, duration, result, claimsCount, squadron FROM missions "
            "WHERE pilotId = ?",
            pilot_id)

    def flights(self) -> list[Row]:
        return self._rows("SELECT id, pilotId FROM missions")

    def mission(self, pilot_id: str, mission_id: str) -> Row | None:
        """Every stored column; a database not migrated yet lacks the newest ones."""
        rows = self._rows("SELECT * FROM missions WHERE pilotId = ? AND id = ?", pilot_id, mission_id)
        return rows[0] if rows else None

    def mission_places(self, pilot_id: str) -> list[Row]:
        """Every stored column; a database not migrated yet lacks the coordinates."""
        return self._rows("SELECT * FROM missions WHERE pilotId = ? ORDER BY date, time, id", pilot_id)

    def routed_flights(self) -> set[tuple[object, object]]:
        """The moments of the flights with a stored route."""
        if not self._has_table("mission_route_points"):
            return set()
        return {(row["date"], row["time"]) for row in self._rows(
            "SELECT DISTINCT date, time FROM mission_route_points")}

    def mission_claims(self, pilot_id: str, mission_id: str) -> list[Row]:
        return self._rows(
            "SELECT enemyType, confirmed FROM victories WHERE pilotId = ? AND missionId = ? ORDER BY time, id",
            pilot_id, mission_id)

    def mission_companions(self, mission_id: str) -> list[Row]:
        return self._of_flight("mission_companions", mission_id, "position")

    def mission_other_airmen(self, mission_id: str) -> list[Row]:
        return self._of_flight("mission_other_airmen", mission_id, "position")

    def mission_plan(self, mission_id: str) -> list[Row]:
        return self._of_flight("mission_plans", mission_id, "squadron")

    def mission_route(self, mission_id: str) -> list[Row]:
        return self._of_flight("mission_route_points", mission_id, "position")

    def _of_flight(self, table: str, mission_id: str, order: str) -> list[Row]:
        """Nothing while two stored missions, or two flights of mission.log, could be the same one."""
        if not self._has_table(table):
            return []
        # Every flight has a plan, also one without companions or route. One read by an
        # earlier version may have only its companions.
        rivals = [name for name in sorted({table, "mission_companions", "mission_plans"}) if self._has_table(name)]
        unrivalled = " ".join(f"""AND NOT EXISTS (
                SELECT 1 FROM {name} AS rival
                WHERE rival.date = kept.date AND rival.time = kept.time
                  AND (rival.aircraft <> kept.aircraft OR rival.squadron <> kept.squadron)
                  AND {_same_flight("rival", "flown")})""" for name in rivals)
        return self._rows(
            f"""
            SELECT kept.*
            FROM missions AS flown JOIN {table} AS kept
              ON kept.date = flown.date AND kept.time = flown.time AND {_same_flight("kept", "flown")}
            WHERE flown.id = ? AND NOT EXISTS (
                SELECT 1 FROM missions AS other
                WHERE other.id <> flown.id AND other.date = flown.date AND other.time = flown.time
                  AND {_same_flight("kept", "other")})
              {unrivalled}
            ORDER BY kept.{order}
            """, mission_id)

    def mission_records(self, pilot_id: str) -> list[Row]:
        """What mission.log gave, of every career: short tables, and the rows name none."""
        kept = [row for table in ("mission_companions", "mission_other_airmen", "mission_plans", "mission_route_points")
                if self._has_table(table) for row in self._rows(f"SELECT * FROM {table}")]
        return (kept + self._rows("SELECT * FROM missions WHERE pilotId = ? ORDER BY id", pilot_id)
                + self.claim_records(pilot_id) + self.claim_confirmations(pilot_id))

    def claim_records(self, pilot_id: str) -> list[Row]:
        """Every stored column; a database not migrated yet lacks the newest ones."""
        return self._rows("SELECT * FROM victories WHERE pilotId = ? ORDER BY id", pilot_id)

    def claim_confirmations(self, pilot_id: str) -> list[Row]:
        if not self._has_table("claim_confirmations"):
            return []
        return self._rows("SELECT * FROM claim_confirmations WHERE pilotId = ? ORDER BY date, time, position", pilot_id)

    def service_records(self, pilot_id: str) -> list[Row]:
        """As the game listed them; records of one moment keep the order of the file."""
        if not self._has_table("service_records"):
            return []
        return self._rows("SELECT * FROM service_records WHERE pilotId = ? ORDER BY date, time, position", pilot_id)

    def leaves(self, pilot_id: str) -> list[Row]:
        if not self._has_table("leaves"):
            return []
        return self._rows("SELECT firstDay, back FROM leaves WHERE pilotId = ? ORDER BY firstDay", pilot_id)

    def papers(self, pilot_id: str) -> Row | None:
        """What the player wrote about his pilot, if he did."""
        if not self._has_table("pilot_papers"):
            return None
        rows = self._rows("SELECT * FROM pilot_papers WHERE pilotId = ?", pilot_id)
        return rows[0] if rows else None

    def ranks(self, pilot_id: str) -> list[Row]:
        """The rank that each dated Dossier states, oldest first."""
        if not self._has_table("dossier_records"):
            return []
        return self._rows("SELECT campaign_date AS date, rank FROM dossier_records "
                          "WHERE pilotId = ? AND rank <> '' ORDER BY campaign_date, rowid", pilot_id)

    def claims(self, pilot_id: str) -> list[Row]:
        return self._rows("SELECT missionId, date, time, confirmed FROM victories WHERE pilotId = ?", pilot_id)

    def decorations(self, pilot_id: str) -> list[Row]:
        return self._rows(
            "SELECT name, date FROM decorations WHERE pilotId = ? ORDER BY date, name", pilot_id)

    def diary(self, pilot_id: str) -> list[Row]:
        """Newest first; a life event has no mission and follows the missions of its day."""
        return self._rows(
            """
            SELECT d.id, d.missionId, d.entry_date, d.narrative, m.time AS mission_time
            FROM diary_entries AS d
            LEFT JOIN missions AS m ON m.id = d.missionId AND m.pilotId = d.pilotId
            WHERE d.pilotId = ?
            ORDER BY d.entry_date DESC, m.time DESC, d.id
            """, pilot_id)

    def members(self, pilot_id: str) -> list[Row]:
        """Every stored column; a database not migrated yet lacks the role and the medals."""
        retired = WingmanRepository.load_retired_wingman_ids(self._connection, pilot_id)
        rows = self._rows(
            """
            SELECT * FROM squad_members WHERE pilotId = ? ORDER BY sName, fName, id
            """, pilot_id)
        return [row for row in rows if row["id"] not in retired]

    def companion_deaths(self, pilot_id: str) -> list[Row]:
        """The companions whose death a Dossier of this career stated, with the campaign day of that Dossier."""
        return self._rows(
            """
            SELECT member.id, member.rank, member.fName, member.sName, meta.value AS date
            FROM squad_members AS member JOIN meta ON meta.key = 'companion_death:' || member.id
            WHERE member.pilotId = ? ORDER BY meta.value, member.sName, member.fName, member.id
            """, pilot_id)

    def companion_statuses(self, pilot_id: str) -> list[Row]:
        """What each dated Dossier of this career states about each companion, oldest first."""
        if not self._has_table("dossier_record_members"):
            return []
        return self._rows(
            """
            SELECT member.wingmanId, member.status, record.campaign_date AS date
            FROM dossier_record_members AS member JOIN dossier_records AS record ON record.id = member.recordId
            WHERE record.pilotId = ? ORDER BY record.campaign_date, record.rowid
            """, pilot_id)

    def roster_is_partial(self, pilot_id: str) -> bool:
        """Whether the Dossier now bound to this career listed only part of its squadron."""
        return self._has_bindings() and bool(self._rows(
            """
            SELECT 1 FROM meta JOIN pilot_slot_bindings AS binding ON binding.dossier_digest = meta.value
            WHERE meta.key = ? AND binding.pilotId = ?
            """, "dossier_partial_digest:" + pilot_id, pilot_id))

    def has_stories(self) -> bool:
        return self._has_table("rpg_worlds")

    def story_world(self, pilot_id: str) -> Row | None:
        """The Campaign World of this career, and how many events it has.

        A story that waits for its next update is told up to its last event.
        """
        rows = self._rows(
            """
            SELECT id, activation, nation, rulesetVersion,
                   COALESCE(projectedAt, (SELECT MAX(effectiveAt) FROM rpg_events WHERE worldId = rpg_worlds.id))
                       AS projectedAt,
                   (SELECT COUNT(*) FROM rpg_events WHERE worldId = rpg_worlds.id) AS events
            FROM rpg_worlds WHERE pilotId = ?
            """, pilot_id)
        return rows[0] if rows else None

    def story_events(self, world_id: str) -> list[Event]:
        return read_ledger(self._connection, world_id)

    def story_evidence(self, world: World) -> Evidence:
        return read_evidence(self._connection, world)

    def story_evidence_key(self, pilot_id: str, world_id: str) -> tuple[object, ...]:
        """What changes when the files state something about a goal that gives no event."""
        return tuple(tuple(self._rows(sql, owner)[0].values()) for sql, owner in (
            ("SELECT COUNT(*), TOTAL(landedHome), TOTAL(tookOff), TOTAL(landed) FROM rpg_mission_records "
             "WHERE worldId = ?", world_id),
            ("SELECT COUNT(*) AS every, COUNT(confirmed) AS decided, TOTAL(confirmed) FROM rpg_claim_records "
             "WHERE worldId = ?", world_id),
            ("SELECT COUNT(*) AS every, COUNT(medals) AS stated FROM dossier_records WHERE pilotId = ?", pilot_id)))

    def story_rows(self, table: str, world_id: str, order: str) -> list[StoredRow]:
        return world_rows(self._connection, table, world_id, order)

    def latest_campaign_date(self, pilot_id: str) -> str:
        return latest_campaign_date(self._connection, pilot_id)

    def dossier_status(self, pilot_id: str) -> str:
        """What the latest dated Dossier states about the pilot."""
        rows = self._rows("SELECT status FROM dossier_records WHERE pilotId = ? AND status <> '' "
                          "ORDER BY campaign_date DESC, id DESC LIMIT 1", pilot_id)
        return str(rows[0]["status"]) if rows else ""

    def names(self, pilot_id: str) -> list[Row]:
        """Everybody whom a Dossier of this career ever detailed, also who left the squadron."""
        return self._rows("SELECT id, fName, sName FROM squad_members WHERE pilotId = ? ORDER BY id", pilot_id)
