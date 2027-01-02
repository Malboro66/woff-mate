#!/usr/bin/env python3
"""
Gestor de Base de Dados (database.py)
══════════════════════════════════════════════════════════════════
Responsável por armazenar e gerir os dados extraídos dos ficheiros
do WoFF BHaH II usando SQLite.

Inclui tabelas para dados do jogo (Pilotos, Missões, etc.),
tabelas para a camada de RPG (Estados, Diário) e tabelas para
o Sistema 3P (Personalidades e Memória de Wingmen).
══════════════════════════════════════════════════════════════════
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import sqlite3
import threading
import time
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from contextlib import AbstractContextManager, ExitStack, contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, NoReturn, overload

from .campaign_namespace import (
    LEGACY_CAMPAIGN_NAMESPACE,
    is_campaign_namespace,
)
from .identity import (
    PilotIdentityError,
    PilotIdentityEvidence,
    PilotSlotBinding,
    WingmanIdentityResolutionError,
    pilot_slot,
)
from .models import (
    FlightPlan,
    MissionCompanion,
    OtherAirman,
    WoFFClaimConfirmation,
    WoFFDecoration,
    WoFFMission,
    WoFFPilot,
    WoFFServiceRecord,
    WoFFVictory,
    WoFFWingman,
)
from .nation import NationService
from .normalization import split_claim_text
from .repositories import (
    ClaimConfirmationRepository,
    DossierRecordRepository,
    FlightPlanRepository,
    LeaveRepository,
    MissionCompanionRepository,
    MissionRepository,
    PilotPapersRepository,
    PilotRepository,
    RpgRepository,
    RpgWorldRepository,
    ServiceRecordRepository,
    WingmanRepository,
)
from .repositories.mission import is_pilot_claims
from .repositories.rpg_tables import RPG_TABLES
from .version import SCHEMA_VERSION, __version__

log = logging.getLogger("WoFFWatch")
_DOSSIER_ROSTER_META_PREFIX = "dossier_roster:"
_DOSSIER_PARTIAL_DIGEST_PREFIX = "dossier_partial_digest:"
_COMPANION_DEATH_PREFIX = "companion_death:"
SQLITE_BUSY_TIMEOUT_SECONDS = 5.0
_SQUAD_INDEX_SQL = (
    "CREATE INDEX IF NOT EXISTS idx_squad_members_pilot "
    "ON squad_members(pilotId COLLATE BINARY ASC)"
)
_WINGMAN_NAME_KEY_COLLATIONS = frozenset({"BINARY", "NOCASE", "RTRIM"})


class UnsupportedSchemaVersion(RuntimeError):
    """Raised before opening a database created by a newer schema."""


class SchemaCompatibilityError(RuntimeError):
    """Raised when a database layout cannot be safely certified or migrated."""


class MigrationBackupUnavailableError(RuntimeError):
    """Raised when a recorded migration backup disappears before restoration."""


class TransactionRollbackError(RuntimeError):
    """Raised when caught nested failure makes an outer transaction rollback-only."""


@dataclass(frozen=True)
class DossierWingmanState:
    """Roster fields needed to derive one Dossier generation's diary effects."""

    first_name: str
    last_name: str
    status: str
    wingman_id: str | None = None


@dataclass(frozen=True)
class DossierRosterCandidate:
    """One roster with unconfirmed absences awaiting a matching observation."""

    squadron: str
    wingmen: tuple[DossierWingmanState, ...]


@dataclass(frozen=True)
class DossierState:
    """Persisted pilot and roster-generation view for one Dossier import."""

    pilot_id: str
    status: str | None
    rank: str | None
    squadron: str
    dossier_digest: str | None
    roster_squadron: str
    roster_baseline_pending: bool
    wingmen: tuple[DossierWingmanState, ...]
    roster_candidate: DossierRosterCandidate | None
    retired_wingman_ids: frozenset[str] = frozenset()
    roster_metadata_present: bool = True
    roster_format_version: int = 0


@dataclass(frozen=True)
class MergeWriteOutcome:
    """Pilot identity plus missions changed by one committed merge."""

    pilot_id: str
    updated_mission_ids: frozenset[str]
    inserted_mission_ids: frozenset[str] = frozenset()
    linked_victory_ids: frozenset[str] = frozenset()
    # What each corrected mission said before.
    corrected_from: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)


def _version_tuple(version: str) -> tuple[int, ...]:
    try:
        return tuple(int(part) for part in version.split("."))
    except ValueError as exc:
        raise UnsupportedSchemaVersion(
            f"Invalid SQLite schema version: {version!r}."
        ) from exc

# ── Whitelist de migrações schema (proteção contra SQL Injection) ──
ALLOWED_MIGRATIONS: dict[str, dict[str, str]] = {
    "pilots": {
        "fName": "TEXT", "sName": "TEXT", "photo": "TEXT", "birthDate": "TEXT",
        "birthPlace": "TEXT", "missions": "INTEGER", "flminutes": "INTEGER",
        "claimsCount": "INTEGER", "killsCount": "INTEGER", "skill": "INTEGER", "reputation": "INTEGER",
        "enlisted": "TEXT"
    },
    "missions": {
        "time": "TEXT", "squadron": "TEXT", "enemyContacts": "INTEGER",
        "claimsCount": "INTEGER", "aerodrome": "TEXT", "targetType": "TEXT",
        "targetName": "TEXT", "targetLatitude": "TEXT", "targetLongitude": "TEXT"
    },
    "squad_members": {
        "skill": "INTEGER", "morale": "INTEGER", "missions": "INTEGER",
        "flminutes": "INTEGER", "birthDate": "TEXT",
        "evidenceDate": "TEXT", "evidenceLocation": "TEXT", "role": "TEXT",
        "medals": "TEXT"
    },
    "pilot_papers": {"kingdom": "TEXT"},
    "dossier_records": {"medals": "TEXT"},
    "victories": {
        "sector": "TEXT", "aircraft": "TEXT", "account": "TEXT",
        "enemyUnit": "TEXT", "enemyAirman": "TEXT"
    }
}

# Canonical schema 3.4 contract. SQLite integrity checks cannot detect missing
# application columns or constraints, so certification verifies these explicitly.
SCHEMA_TABLES: dict[str, dict[str, str]] = {
    "meta": {"key": "TEXT", "value": "TEXT"},
    "pilots": {"id": "TEXT", "name": "TEXT", "fName": "TEXT", "sName": "TEXT", "nation": "TEXT", "rank": "TEXT", "squadron": "TEXT", "aircraft": "TEXT", "aerodrome": "TEXT", "sector": "TEXT", "startDate": "TEXT", "enlisted": "TEXT", "status": "TEXT", "notes": "TEXT", "photo": "TEXT", "birthDate": "TEXT", "birthPlace": "TEXT", "missions": "INTEGER", "flminutes": "INTEGER", "claimsCount": "INTEGER", "killsCount": "INTEGER", "skill": "INTEGER", "reputation": "INTEGER", "source_file": "TEXT", "last_updated": "TEXT"},
    "pilot_slot_bindings": {"campaign_namespace": "TEXT", "slot": "INTEGER", "pilotId": "TEXT", "dossier_digest": "TEXT", "last_updated": "TEXT"},
    "missions": {"id": "TEXT", "pilotId": "TEXT", "date": "TEXT", "time": "TEXT", "missionType": "TEXT", "aircraft": "TEXT", "duration": "TEXT", "altitude": "TEXT", "sector": "TEXT", "squadron": "TEXT", "weather": "TEXT", "enemyContacts": "INTEGER", "claimsCount": "INTEGER", "result": "TEXT", "damageReceived": "INTEGER", "woundsReceived": "INTEGER", "notes": "TEXT", "source_file": "TEXT", "aerodrome": "TEXT", "targetType": "TEXT", "targetName": "TEXT", "targetLatitude": "TEXT", "targetLongitude": "TEXT"},
    "victories": {"id": "TEXT", "pilotId": "TEXT", "date": "TEXT", "time": "TEXT", "missionId": "TEXT", "enemyType": "TEXT", "victoryType": "TEXT", "location": "TEXT", "confirmed": "INTEGER", "witnesses": "TEXT", "notes": "TEXT", "sector": "TEXT", "aircraft": "TEXT", "source_file": "TEXT", "account": "TEXT", "enemyUnit": "TEXT", "enemyAirman": "TEXT"},
    "claim_confirmations": {"pilotId": "TEXT", "missionDate": "TEXT", "missionTime": "TEXT", "aircraft": "TEXT", "enemyType": "TEXT", "account": "TEXT", "position": "INTEGER", "date": "TEXT", "time": "TEXT"},
    "leaves": {"pilotId": "TEXT", "firstDay": "TEXT", "back": "TEXT"},
    "pilot_papers": {"pilotId": "TEXT", "number": "TEXT", "date": "TEXT", "biography": "TEXT", "kingdom": "TEXT"},
    "service_records": {"pilotId": "TEXT", "date": "TEXT", "time": "TEXT", "region": "TEXT", "aerodrome": "TEXT", "squadron": "TEXT", "squadronName": "TEXT", "aircraft": "TEXT", "event": "TEXT", "position": "INTEGER"},
    "victory_source_records": {"pilotId": "TEXT", "source_record_key": "TEXT", "victoryId": "TEXT"},
    "decorations": {"id": "TEXT", "pilotId": "TEXT", "name": "TEXT", "date": "TEXT", "citation": "TEXT", "source_file": "TEXT"},
    "squad_members": {"id": "TEXT", "pilotId": "TEXT", "rank": "TEXT", "fName": "TEXT", "sName": "TEXT", "skill": "INTEGER", "morale": "INTEGER", "status": "TEXT", "missions": "INTEGER", "flminutes": "INTEGER", "bio": "TEXT", "birthDate": "TEXT", "evidenceDate": "TEXT", "evidenceLocation": "TEXT", "role": "TEXT", "medals": "TEXT"},
    "medals_catalog": {"id": "TEXT", "country": "TEXT", "name": "TEXT", "filename": "TEXT"},
    "squadrons": {"id": "TEXT", "name": "TEXT", "raw_data": "BLOB", "source_file": "TEXT"},
    "dossier_records": {"id": "TEXT", "pilotId": "TEXT", "campaign_date": "TEXT", "content_digest": "TEXT", "missions": "INTEGER", "status": "TEXT", "rank": "TEXT", "medals": "TEXT"},
    "dossier_record_members": {"recordId": "TEXT", "wingmanId": "TEXT", "rank": "TEXT", "status": "TEXT", "missions": "INTEGER"},
    "mission_companions": {"date": "TEXT", "time": "TEXT", "aircraft": "TEXT", "squadron": "TEXT", "position": "INTEGER", "name": "TEXT", "companionAircraft": "TEXT"},
    "mission_other_airmen": {"date": "TEXT", "time": "TEXT", "aircraft": "TEXT", "squadron": "TEXT", "position": "INTEGER", "formation": "TEXT", "name": "TEXT", "companionAircraft": "TEXT"},
    "mission_plans": {"date": "TEXT", "time": "TEXT", "aircraft": "TEXT", "squadron": "TEXT", "orders": "TEXT", "weather": "TEXT"},
    "mission_route_points": {"date": "TEXT", "time": "TEXT", "aircraft": "TEXT", "squadron": "TEXT", "position": "INTEGER", "kind": "TEXT", "altitude": "INTEGER", "minutes": "INTEGER", "latitude": "REAL", "longitude": "REAL"},
    "pilot_rpg_stats": {"pilotId": "TEXT", "fatigue": "INTEGER", "morale": "INTEGER", "stress": "INTEGER", "last_updated": "TEXT"},
    "diary_entries": {"id": "TEXT", "pilotId": "TEXT", "missionId": "TEXT", "entry_date": "TEXT", "narrative": "TEXT"},
    "wingmen_personalities": {"wingmanId": "TEXT", "pilotId": "TEXT", "aerial_skill": "INTEGER", "aggression": "INTEGER", "charisma": "INTEGER", "intelligence": "INTEGER", "physicality": "INTEGER", "professionalism": "INTEGER", "personality_trait": "TEXT"},
    "wingmen_memory": {"id": "TEXT", "wingmanId": "TEXT", "event_type": "TEXT", "event_date": "TEXT", "description": "TEXT", "impact_morale": "INTEGER", "impact_stress": "INTEGER"},
}

# Only constraints whose absence changes application-level behavior are
# required here. Nullable optional source fields remain nullable.
SCHEMA_REQUIRED_NOT_NULL: dict[str, tuple[str, ...]] = {
    "pilot_slot_bindings": ("campaign_namespace", "slot", "pilotId", "last_updated"),
    "victory_source_records": ("pilotId", "source_record_key", "victoryId"),
    "diary_entries": ("pilotId",),
    "dossier_records": ("pilotId", "campaign_date", "content_digest"),
    "dossier_record_members": ("recordId", "wingmanId"),
    "claim_confirmations": ("pilotId", "missionDate", "missionTime", "aircraft", "enemyType", "account",
                            "position", "date", "time"),
    "leaves": ("pilotId", "firstDay"),
    "pilot_papers": ("pilotId", "biography"),
    "service_records": ("pilotId", "date", "time", "region", "aerodrome", "squadron", "squadronName",
                        "aircraft", "event", "position"),
    "mission_companions": ("date", "time", "aircraft", "squadron", "position"),
    "mission_other_airmen": ("date", "time", "aircraft", "squadron", "position", "formation"),
    "mission_plans": ("date", "time", "aircraft", "squadron"),
    "mission_route_points": ("date", "time", "aircraft", "squadron", "position", "kind"),
}

# An unknown status is represented by SQL NULL in repository write paths.
# A NOT NULL constraint without a default can pass default certification,
# but then rejects legitimate source generations with unknown status.
SCHEMA_REQUIRED_NULLABLE: dict[str, tuple[str, ...]] = {
    "pilots": ("status",),
    "squad_members": ("status",),
    "dossier_records": ("missions", "status", "rank", "medals"),
    "dossier_record_members": ("missions", "status", "rank"),
    "leaves": ("back",),
    "pilot_papers": ("number", "date", "kingdom"),
    "mission_companions": ("name", "companionAircraft"),
    "mission_other_airmen": ("name", "companionAircraft"),
    "mission_plans": ("orders", "weather"),
    "mission_route_points": ("altitude", "minutes", "latitude", "longitude"),
}

# A None expected default means the source must leave the value unknown.
# Explicit SQL DEFAULT NULL has identical SQLite insert behavior.
SCHEMA_REQUIRED_DEFAULTS: dict[str, dict[str, int | None]] = {
    "pilots": {"status": None},
    "squad_members": {"status": None},
    "pilot_rpg_stats": {"fatigue": 0, "morale": 75, "stress": 0},
    "wingmen_personalities": {
        "aerial_skill": 50, "aggression": 50, "charisma": 50,
        "intelligence": 50, "physicality": 50, "professionalism": 50,
    },
    "wingmen_memory": {"impact_morale": 0, "impact_stress": 0},
}


def _normalize_schema_default(value: object) -> object:
    """Normalize semantically equivalent integer and NULL SQLite defaults.

    Quoted strings are deliberately not numbers; REAL literals such as 0.0
    also differ from integer defaults by SQLite storage class.
    """
    if value is None:
        return None
    expression = str(value).strip()
    while expression.startswith("(") and expression.endswith(")"):
        depth = 0
        encloses_all = True
        for offset, character in enumerate(expression):
            if character == "(":
                depth += 1
            elif character == ")":
                depth -= 1
                if depth == 0 and offset != len(expression) - 1:
                    encloses_all = False
                    break
            if depth < 0:
                encloses_all = False
                break
        if not encloses_all or depth != 0:
            break
        expression = expression[1:-1].strip()
    if expression.upper() == "NULL":
        return None
    if re.fullmatch(r"[+-]?[0-9]+", expression):
        return int(expression)
    return expression


SCHEMA_PRIMARY_KEYS: dict[str, tuple[str, ...]] = {
    table: (
        ("pilotId",)
        if table == "pilot_rpg_stats"
        else ("wingmanId",)
        if table == "wingmen_personalities"
        else ("key",)
        if table == "meta"
        else ("campaign_namespace", "slot")
        if table == "pilot_slot_bindings"
        else ("pilotId", "source_record_key")
        if table == "victory_source_records"
        else ("recordId", "wingmanId")
        if table == "dossier_record_members"
        else ("date", "time", "aircraft", "squadron", "position")
        if table in ("mission_companions", "mission_other_airmen", "mission_route_points")
        else ("date", "time", "aircraft", "squadron")
        if table == "mission_plans"
        else ("pilotId", "missionDate", "missionTime", "aircraft", "enemyType", "account", "position")
        if table == "claim_confirmations"
        else ("pilotId", "firstDay")
        if table == "leaves"
        else ("pilotId",)
        if table == "pilot_papers"
        else ("pilotId", "position")
        if table == "service_records"
        else ("id",)
    )
    for table in SCHEMA_TABLES
}
SCHEMA_UNIQUES = {
    "missions": [("pilotId", "date", "time", "missionType", "aircraft")],
    "decorations": [("pilotId", "name")],
    "medals_catalog": [("country", "name")],
    "dossier_records": [("pilotId", "campaign_date", "content_digest")],
}
_SQUAD_PILOT_FOREIGN_KEY = ("pilotId", "pilots", "id")
SCHEMA_FOREIGN_KEYS = {
    "pilot_slot_bindings": {("pilotId", "pilots", "id")},
    "missions": {("pilotId", "pilots", "id")},
    "victories": {("pilotId", "pilots", "id")},
    "claim_confirmations": {("pilotId", "pilots", "id")},
    "leaves": {("pilotId", "pilots", "id")},
    "pilot_papers": {("pilotId", "pilots", "id")},
    "service_records": {("pilotId", "pilots", "id")},
    "victory_source_records": {
        ("pilotId", "pilots", "id"),
        ("victoryId", "victories", "id"),
    },
    "decorations": {("pilotId", "pilots", "id")},
    "squad_members": {_SQUAD_PILOT_FOREIGN_KEY},
    "dossier_records": {("pilotId", "pilots", "id")},
    "dossier_record_members": {
        ("recordId", "dossier_records", "id"),
        ("wingmanId", "squad_members", "id"),
    },
    "pilot_rpg_stats": {("pilotId", "pilots", "id")},
    "diary_entries": {("pilotId", "pilots", "id"), ("missionId", "missions", "id")},
    "wingmen_personalities": {("wingmanId", "squad_members", "id")},
    "wingmen_memory": {("wingmanId", "squad_members", "id")},
}
for _name, _table in RPG_TABLES.items():
    SCHEMA_TABLES[_name] = _table.types()
    SCHEMA_REQUIRED_NOT_NULL[_name] = _table.not_null()
    SCHEMA_REQUIRED_NULLABLE[_name] = _table.nullable()
    SCHEMA_PRIMARY_KEYS[_name] = _table.key
    if _table.unique:
        SCHEMA_UNIQUES[_name] = [_table.unique]
    SCHEMA_FOREIGN_KEYS[_name] = _table.foreign_keys()


class DatabaseManager:
    def __init__(
        self,
        db_path: str,
        *,
        campaign_namespaces: Sequence[str] | None = None,
    ):
        self.db_path = Path(db_path)
        self.schema_version = SCHEMA_VERSION
        self._configured_campaign_namespaces = tuple(campaign_namespaces or ())
        invalid_namespace = any(
            not is_campaign_namespace(namespace)
            for namespace in self._configured_campaign_namespaces
        )
        if (
            invalid_namespace
            or len(self._configured_campaign_namespaces)
            != len(set(self._configured_campaign_namespaces))
        ):
            raise ValueError("campaign_namespaces must contain unique root identifiers")
        self._lock = threading.RLock()
        self._local = threading.local()

        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        with self._lock:
            self._migration_backup_path: Path | None = None
            stored_version = self._read_schema_version()
            if stored_version is not None and _version_tuple(stored_version) > _version_tuple(SCHEMA_VERSION):
                raise UnsupportedSchemaVersion(
                    f"Database uses future schema {stored_version}; "
                    f"this application supports up to {SCHEMA_VERSION}."
                )

            try:
                self._migrate_schema()
            except Exception:
                try:
                    self._restore_migration_backup()
                except Exception as restore_error:
                    if self._migration_backup_path is not None:
                        if not isinstance(restore_error, MigrationBackupUnavailableError):
                            log.error(
                                "Migration failed and the automatic restore failed too. "
                                "Backup kept at: %s",
                                self._migration_backup_path,
                            )
                    raise
                raise

        self._pilots = PilotRepository(self)
        self._missions = MissionRepository(self)
        self._rpg = RpgRepository(self)
        self.rpg_worlds = RpgWorldRepository(self)
        self._wingmen = WingmanRepository(self)
        self._dossiers = DossierRecordRepository(self)
        self._companions = MissionCompanionRepository(self)
        self._plans = FlightPlanRepository(self)
        self._confirmations = ClaimConfirmationRepository(self)
        self._service = ServiceRecordRepository(self)
        self._leaves = LeaveRepository(self)
        self._papers = PilotPapersRepository(self)

    def _read_schema_version(self) -> str | None:
        """Read schema metadata without creating or changing the database."""
        if not self.db_path.exists():
            return None
        uri = f"{self.db_path.resolve().as_uri()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        try:
            try:
                has_meta = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='meta'"
                ).fetchone()
                if not has_meta:
                    return None
                row = conn.execute(
                    "SELECT value FROM meta WHERE key='schema_version'"
                ).fetchone()
                return str(row[0]) if row is not None else None
            except sqlite3.OperationalError:
                # A stale/crashed journal may require recovery, which a read-only
                # probe cannot perform. The transactional validation below remains
                # authoritative and will run before any application DDL.
                return None
        finally:
            conn.close()

    # ── Thread-Local Connection Pooling ──
    def _open_conn(self) -> sqlite3.Connection:
        """Cria uma conexão SQLite com todas as opções exigidas pelo gestor."""
        conn = sqlite3.connect(
            self.db_path,
            timeout=SQLITE_BUSY_TIMEOUT_SECONDS,
            check_same_thread=False,
        )
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _get_conn(self) -> sqlite3.Connection:
        """Devolve a conexão da thread atual, recriando-a se tiver sido fechada."""
        if not hasattr(self._local, 'conn') or self._local.conn is None:
            self._local.conn = self._open_conn()
            return self._local.conn

        try:
            self._local.conn.execute("SELECT 1")
        except sqlite3.ProgrammingError:
            self._local.conn = self._open_conn()

        return self._local.conn

    @contextmanager
    def savepoint(self):
        """Inside a transaction, work that can fail without losing what came before it.

        The error still reaches the caller, who decides whether the transaction goes on. If
        SQLite itself ended the transaction, nothing of it can be kept, and it stays lost.
        """
        with self._lock:
            conn = self._get_conn()
            if getattr(self._local, "transaction_depth", 0) == 0:
                raise RuntimeError("a savepoint needs a transaction")
            lost_before = self._local.transaction_rollback_only
            conn.execute("SAVEPOINT part")
            try:
                yield conn
            except BaseException:
                self._local.transaction_rollback_only = True
                if conn.in_transaction:
                    conn.execute("ROLLBACK TO part")
                    conn.execute("RELEASE part")
                    self._local.transaction_rollback_only = lost_before
                raise
            conn.execute("RELEASE part")

    @contextmanager
    def transaction(
        self,
        *,
        commit_fence: Callable[[], AbstractContextManager[None]] | None = None,
        immediate: bool = False,
    ):
        """Run a composable transaction with an optional outer-commit fence.

        The fence is entered only at the outermost SQLite COMMIT, under the
        existing DB lock, and held until that COMMIT returns. Ordinary callers
        and nested transactions keep their original contract.

        ``immediate`` takes the SQLite write lock before the first read, so
        another connection cannot commit between a caller's reads and writes.
        A nested call joins the outer transaction and cannot upgrade it. An import needs it
        for another reason too: a transaction that reads first fails at once when another
        connection is writing, and never uses the busy timeout.
        """
        with self._lock:
            conn = self._get_conn()
            depth = getattr(self._local, "transaction_depth", 0)
            outermost = depth == 0
            if outermost:
                conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
                self._local.transaction_rollback_only = False
                self._local.transaction_commit_fences = []
            self._local.transaction_depth = depth + 1
            # An inner pilot import may run inside a caller's transaction;
            # its fence must still protect the eventual outermost COMMIT.
            if commit_fence is not None:
                self._local.transaction_commit_fences.append(commit_fence)
            exception_propagating = False
            try:
                yield conn
            except BaseException:
                exception_propagating = True
                self._local.transaction_rollback_only = True
                raise
            finally:
                self._local.transaction_depth = depth
                if outermost:
                    try:
                        if self._local.transaction_rollback_only:
                            try:
                                conn.rollback()
                            except Exception:
                                self._discard_failed_connection(conn)
                                if exception_propagating:
                                    log.exception(
                                        "Rollback failed while preserving "
                                        "transaction exception"
                                    )
                                else:
                                    raise
                            if not exception_propagating:
                                raise TransactionRollbackError(
                                    "Transaction rolled back after a nested failure "
                                    "marked it rollback-only"
                                )
                        else:
                            try:
                                # A source can be invalidated after a caller's
                                # final validation but before this COMMIT.
                                # Keep its inventory lock and final proof live
                                # across the actual SQLite commit boundary.
                                with ExitStack() as fences:
                                    for guard in self._local.transaction_commit_fences:
                                        fences.enter_context(guard())
                                    conn.commit()
                            except Exception:
                                try:
                                    conn.rollback()
                                except Exception:
                                    log.exception("Rollback failed after commit failure")
                                    self._discard_failed_connection(conn)
                                raise
                    finally:
                        self._local.transaction_rollback_only = False
                        self._local.transaction_commit_fences = []

    def _discard_failed_connection(self, conn: sqlite3.Connection) -> None:
        """Discard a connection whose transactional state is uncertain."""
        if getattr(self._local, "conn", None) is conn:
            self._local.conn = None
        try:
            conn.close()
        except Exception:
            log.exception("Failed to close connection after rollback failure")

    def close(self) -> None:
        """Fecha a conexão da thread atual. Chamar no shutdown."""
        if hasattr(self._local, 'conn') and self._local.conn:
            try:
                self._local.conn.close()
            finally:
                self._local.conn = None

    def _init_db(self):
        """Cria as tabelas se não existirem."""
        conn = self._get_conn()
        try:
            cursor = conn.cursor()

            cursor.execute(
                "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)"
            )

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS pilots (
                    id TEXT PRIMARY KEY,
                    name TEXT,
                    fName TEXT,
                    sName TEXT,
                    nation TEXT,
                    rank TEXT,
                    squadron TEXT,
                    aircraft TEXT,
                    aerodrome TEXT,
                    sector TEXT,
                    startDate TEXT,
                    enlisted TEXT,
                    status TEXT,
                    notes TEXT,
                    photo TEXT,
                    birthDate TEXT,
                    birthPlace TEXT,
                    missions INTEGER,
                    flminutes INTEGER,
                    claimsCount INTEGER,
                    killsCount INTEGER,
                    skill INTEGER,
                    reputation INTEGER,
                    source_file TEXT,
                    last_updated TEXT
                )
            """)
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_pilots_name ON pilots(name)")

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS pilot_slot_bindings (
                    campaign_namespace TEXT NOT NULL
                        CHECK(length(campaign_namespace) > 0),
                    slot INTEGER NOT NULL CHECK(slot > 0),
                    pilotId TEXT NOT NULL,
                    dossier_digest TEXT,
                    last_updated TEXT NOT NULL,
                    PRIMARY KEY(campaign_namespace, slot),
                    FOREIGN KEY(pilotId) REFERENCES pilots(id)
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS missions (
                    id TEXT PRIMARY KEY,
                    pilotId TEXT,
                    date TEXT,
                    time TEXT,
                    missionType TEXT,
                    aircraft TEXT,
                    duration TEXT,
                    altitude TEXT,
                    sector TEXT,
                    squadron TEXT,
                    weather TEXT,
                    enemyContacts INTEGER,
                    claimsCount INTEGER,
                    result TEXT,
                    damageReceived INTEGER,
                    woundsReceived INTEGER,
                    notes TEXT,
                    source_file TEXT,
                    aerodrome TEXT,
                    targetType TEXT,
                    targetName TEXT,
                    targetLatitude TEXT,
                    targetLongitude TEXT,
                    UNIQUE(pilotId, date, time, missionType, aircraft),
                    FOREIGN KEY(pilotId) REFERENCES pilots(id)
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS victories (
                    id TEXT PRIMARY KEY,
                    pilotId TEXT,
                    date TEXT,
                    time TEXT,
                    missionId TEXT,
                    enemyType TEXT,
                    victoryType TEXT,
                    location TEXT,
                    confirmed INTEGER,
                    witnesses TEXT,
                    notes TEXT,
                    sector TEXT,
                    aircraft TEXT,
                    source_file TEXT,
                    account TEXT,
                    enemyUnit TEXT,
                    enemyAirman TEXT,
                    FOREIGN KEY(pilotId) REFERENCES pilots(id)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS claim_confirmations (
                    pilotId TEXT NOT NULL,
                    missionDate TEXT NOT NULL,
                    missionTime TEXT NOT NULL,
                    aircraft TEXT NOT NULL,
                    enemyType TEXT NOT NULL,
                    account TEXT NOT NULL,
                    position INTEGER NOT NULL,
                    date TEXT NOT NULL,
                    time TEXT NOT NULL,
                    PRIMARY KEY(pilotId, missionDate, missionTime, aircraft, enemyType, account, position),
                    FOREIGN KEY(pilotId) REFERENCES pilots(id)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS service_records (
                    pilotId TEXT NOT NULL,
                    date TEXT NOT NULL,
                    time TEXT NOT NULL,
                    region TEXT NOT NULL,
                    aerodrome TEXT NOT NULL,
                    squadron TEXT NOT NULL,
                    squadronName TEXT NOT NULL,
                    aircraft TEXT NOT NULL,
                    event TEXT NOT NULL,
                    position INTEGER NOT NULL,
                    PRIMARY KEY(pilotId, position),
                    FOREIGN KEY(pilotId) REFERENCES pilots(id)
                )
            """)
            # When the pilot went on leave; `back` is unknown until the simulator's log tells it.
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS leaves (
                    pilotId TEXT NOT NULL,
                    firstDay TEXT NOT NULL,
                    back TEXT,
                    PRIMARY KEY(pilotId, firstDay),
                    FOREIGN KEY(pilotId) REFERENCES pilots(id)
                )
            """)
            # What the player writes about his pilot; an empty number or date is unlike an absent one.
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS pilot_papers (
                    pilotId TEXT NOT NULL PRIMARY KEY,
                    number TEXT,
                    date TEXT,
                    biography TEXT NOT NULL,
                    kingdom TEXT,
                    FOREIGN KEY(pilotId) REFERENCES pilots(id)
                )
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_victories_pilot
                ON victories(pilotId)
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS victory_source_records (
                    pilotId TEXT NOT NULL,
                    source_record_key TEXT NOT NULL,
                    victoryId TEXT NOT NULL,
                    PRIMARY KEY(pilotId, source_record_key),
                    FOREIGN KEY(pilotId) REFERENCES pilots(id),
                    FOREIGN KEY(victoryId) REFERENCES victories(id)
                )
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_victory_source_records_victory
                ON victory_source_records(victoryId)
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS decorations (
                    id TEXT PRIMARY KEY, pilotId TEXT, name TEXT, date TEXT,
                    citation TEXT, source_file TEXT,
                    UNIQUE(pilotId, name), FOREIGN KEY(pilotId) REFERENCES pilots(id)
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS squad_members (
                    id TEXT PRIMARY KEY, pilotId TEXT, rank TEXT, fName TEXT,
                    sName TEXT, skill INTEGER, morale INTEGER, status TEXT, missions INTEGER,
                    flminutes INTEGER, bio TEXT, birthDate TEXT, evidenceDate TEXT,
                    evidenceLocation TEXT, role TEXT, medals TEXT,
                    FOREIGN KEY(pilotId) REFERENCES pilots(id)
                )
            """)

            cursor.execute(_SQUAD_INDEX_SQL)

            # What each Dossier stated, by campaign date. Rows are only added.
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS dossier_records (
                    id TEXT PRIMARY KEY,
                    pilotId TEXT NOT NULL,
                    campaign_date TEXT NOT NULL,
                    content_digest TEXT NOT NULL,
                    missions INTEGER,
                    status TEXT,
                    rank TEXT,
                    medals TEXT,
                    UNIQUE(pilotId, campaign_date, content_digest),
                    FOREIGN KEY(pilotId) REFERENCES pilots(id)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS dossier_record_members (
                    recordId TEXT NOT NULL,
                    wingmanId TEXT NOT NULL,
                    rank TEXT,
                    status TEXT,
                    missions INTEGER,
                    PRIMARY KEY(recordId, wingmanId),
                    FOREIGN KEY(recordId) REFERENCES dossier_records(id),
                    FOREIGN KEY(wingmanId) REFERENCES squad_members(id)
                )
            """)

            # Who flew in the player's formation, by flight: mission.log names no career.
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS mission_companions (
                    date TEXT NOT NULL,
                    time TEXT NOT NULL,
                    aircraft TEXT NOT NULL COLLATE NOCASE,
                    squadron TEXT NOT NULL COLLATE NOCASE,
                    position INTEGER NOT NULL,
                    name TEXT,
                    companionAircraft TEXT,
                    PRIMARY KEY(date, time, aircraft, squadron, position)
                )
            """)
            # The other flights of the squadron, under the key of the player's flight.
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS mission_other_airmen (
                    date TEXT NOT NULL,
                    time TEXT NOT NULL,
                    aircraft TEXT NOT NULL COLLATE NOCASE,
                    squadron TEXT NOT NULL COLLATE NOCASE,
                    position INTEGER NOT NULL,
                    formation TEXT NOT NULL,
                    name TEXT,
                    companionAircraft TEXT,
                    PRIMARY KEY(date, time, aircraft, squadron, position)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS mission_plans (
                    date TEXT NOT NULL,
                    time TEXT NOT NULL,
                    aircraft TEXT NOT NULL COLLATE NOCASE,
                    squadron TEXT NOT NULL COLLATE NOCASE,
                    orders TEXT,
                    weather TEXT,
                    PRIMARY KEY(date, time, aircraft, squadron)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS mission_route_points (
                    date TEXT NOT NULL,
                    time TEXT NOT NULL,
                    aircraft TEXT NOT NULL COLLATE NOCASE,
                    squadron TEXT NOT NULL COLLATE NOCASE,
                    position INTEGER NOT NULL,
                    kind TEXT NOT NULL,
                    altitude INTEGER,
                    minutes INTEGER,
                    latitude REAL,
                    longitude REAL,
                    PRIMARY KEY(date, time, aircraft, squadron, position)
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS medals_catalog (
                    id TEXT PRIMARY KEY, country TEXT, name TEXT, filename TEXT,
                    UNIQUE(country, name)
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS squadrons (
                    id TEXT PRIMARY KEY, name TEXT, raw_data BLOB, source_file TEXT
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS pilot_rpg_stats (
                    pilotId TEXT PRIMARY KEY, fatigue INTEGER DEFAULT 0,
                    morale INTEGER DEFAULT 75, stress INTEGER DEFAULT 0,
                    last_updated TEXT,
                    FOREIGN KEY(pilotId) REFERENCES pilots(id)
                )
            """)

            # FIX: UNIQUE parcial para permitir múltiplos eventos de vida (missionId=NULL)
            # mas bloquear missões duplicadas no diário.
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS diary_entries (
                    id TEXT PRIMARY KEY,
                    pilotId TEXT NOT NULL,
                    missionId TEXT,
                    entry_date TEXT,
                    narrative TEXT,
                    FOREIGN KEY(pilotId) REFERENCES pilots(id),
                    FOREIGN KEY(missionId) REFERENCES missions(id)
                )
            """)
            cursor.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS idx_diary_unique_mission
                ON diary_entries(pilotId, missionId)
                WHERE missionId IS NOT NULL
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS wingmen_personalities (
                    wingmanId TEXT PRIMARY KEY, pilotId TEXT,
                    aerial_skill INTEGER DEFAULT 50, aggression INTEGER DEFAULT 50,
                    charisma INTEGER DEFAULT 50, intelligence INTEGER DEFAULT 50,
                    physicality INTEGER DEFAULT 50, professionalism INTEGER DEFAULT 50,
                    personality_trait TEXT,
                    FOREIGN KEY(wingmanId) REFERENCES squad_members(id)
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS wingmen_memory (
                    id TEXT PRIMARY KEY, wingmanId TEXT, event_type TEXT,
                    event_date TEXT, description TEXT, impact_morale INTEGER DEFAULT 0,
                    impact_stress INTEGER DEFAULT 0,
                    FOREIGN KEY(wingmanId) REFERENCES squad_members(id)
                )
            """)

            for name, table in RPG_TABLES.items():
                cursor.execute(table.create_sql(name))

            log.info(f"SQLite database ready: {self.db_path}")
        except Exception:
            log.exception("Could not initialize the database")
            raise
        # Nota: não fechamos conn aqui — thread-local permanece aberta

    def _existing_database_has_pending_migration(self) -> bool:
        if not self.db_path.exists():
            return False
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            for table, cols in ALLOWED_MIGRATIONS.items():
                cursor.execute(f"PRAGMA table_info({table})")
                info = cursor.fetchall()
                existing_columns = {row[1] for row in info}
                if existing_columns and any(col not in existing_columns for col in cols):
                    return True
            return self._has_numeric_column_type_migration(
                cursor
            ) or self._has_pilot_identity_schema_migration(
                cursor
            ) or self._has_campaign_namespace_schema_migration(
                cursor
            ) or self._has_legacy_namespace_reconciliation(
                cursor
            ) or self._has_wingman_identity_schema_migration(
                cursor
            ) or self._has_squadron_payload_migration(cursor)
        finally:
            conn.close()

    def _backup_existing_database(self) -> Path:
        """Cria backup SQLite consistente via Connection.backup sem sobrescrever."""
        backup_dir = self.db_path.parent / ".woff-migration-backups"
        backup_dir.mkdir(exist_ok=True)
        stem = self.db_path.name
        timestamp = time.strftime("%Y%m%d%H%M%S")
        counter = 0
        while True:
            suffix = f".{counter}" if counter else ""
            backup_path = backup_dir / f"{stem}.{timestamp}{suffix}.backup.sqlite"
            try:
                fd = os.open(backup_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.close(fd)
                break
            except FileExistsError:
                counter += 1

        source: sqlite3.Connection | None = None
        dest: sqlite3.Connection | None = None
        try:
            source = sqlite3.connect(self.db_path)
            dest = sqlite3.connect(backup_path)
            self._run_sqlite_backup(source, dest)
            if dest.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise sqlite3.DatabaseError("integrity_check failed for migration backup")
        except Exception:
            if dest is not None:
                dest.close()
            if source is not None:
                source.close()
            try:
                backup_path.unlink()
            except FileNotFoundError:
                pass
            raise
        else:
            dest.close()
            source.close()
        self._fsync_directory(backup_dir)
        log.info("Migration backup created: %s", backup_path)
        return backup_path

    def create_safety_backup(self) -> Path:
        """A copy of the whole database, kept apart from the ones that a later start replaces."""
        with self._lock:
            return self._backup_existing_database()

    def _run_sqlite_backup(self, source: sqlite3.Connection, dest: sqlite3.Connection) -> None:
        source.backup(dest)

    def create_export_backup(self) -> Path:
        """Atomically replace the optional pre-processing export snapshot.

        The new sidecar is published only after SQLite certifies it.  A failed
        attempt therefore leaves any previously verified snapshot untouched.
        """

        backup_path = self.db_path.with_name(f"{self.db_path.name}.backup.sqlite")
        backup_dir = backup_path.parent
        with self._lock:
            while True:
                temporary_path = self._unique_sidecar_path(
                    backup_path, "export-backup"
                )
                try:
                    fd = os.open(
                        temporary_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY
                    )
                except FileExistsError:
                    continue
                os.close(fd)
                break

            source: sqlite3.Connection | None = None
            destination: sqlite3.Connection | None = None
            rollback_path: Path | None = None
            published = False
            try:
                source_uri = f"{self.db_path.resolve().as_uri()}?mode=ro"
                source = sqlite3.connect(source_uri, uri=True)
                destination = sqlite3.connect(temporary_path)
                self._run_sqlite_backup(source, destination)
                if destination.execute("PRAGMA integrity_check").fetchone() != (
                    "ok",
                ):
                    raise sqlite3.DatabaseError(
                        "integrity_check failed for export backup"
                    )
                destination.close()
                destination = None
                source.close()
                source = None

                file_descriptor = os.open(temporary_path, os.O_RDWR)
                try:
                    os.fsync(file_descriptor)
                finally:
                    os.close(file_descriptor)

                if backup_path.exists():
                    rollback_path = self._copy_export_backup_for_rollback(
                        backup_path
                    )
                    self._fsync_directory(backup_dir)

                os.replace(temporary_path, backup_path)
                published = True
                self._fsync_directory(backup_dir)
            except Exception:
                if destination is not None:
                    destination.close()
                if source is not None:
                    source.close()
                recovery_error: Exception | None = None
                try:
                    if (
                        published
                        and rollback_path is not None
                        and rollback_path.exists()
                    ):
                        os.replace(rollback_path, backup_path)
                        self._fsync_directory(backup_dir)
                    elif published and backup_path.exists():
                        backup_path.unlink()
                        self._fsync_directory(backup_dir)
                except Exception as error:  # noqa: BLE001 - kept and reported with the backup failure
                    recovery_error = error
                if (
                    not published
                    and rollback_path is not None
                    and rollback_path.exists()
                ):
                    try:
                        rollback_path.unlink()
                        self._fsync_directory(backup_dir)
                    except OSError as error:
                        log.warning(
                            "Could not remove the unused rollback copy "
                            "%s: %s",
                            rollback_path,
                            error,
                        )
                try:
                    temporary_path.unlink()
                except FileNotFoundError:
                    pass
                if recovery_error is not None:
                    log.error(
                        "Could not restore the previous backup; snapshot kept "
                        "at %s: %s",
                        rollback_path,
                        recovery_error,
                    )
                raise
            else:
                if rollback_path is not None and rollback_path.exists():
                    try:
                        rollback_path.unlink()
                        self._fsync_directory(backup_dir)
                    except OSError as error:
                        log.warning(
                            "Backup published, but the previous copy could not be "
                            "removed with confirmed durability (%s): %s",
                            rollback_path,
                            error,
                        )

        log.info("Export backup created: %s", backup_path)
        return backup_path

    def _copy_export_backup_for_rollback(self, backup_path: Path) -> Path:
        """Create and sync a rollback copy without removing the canonical file."""

        while True:
            rollback_path = self._unique_sidecar_path(
                backup_path, "previous-export-backup"
            )
            try:
                with backup_path.open("rb") as source, rollback_path.open(
                    "xb"
                ) as destination:
                    shutil.copyfileobj(source, destination)
                    destination.flush()
                    os.fsync(destination.fileno())
            except FileExistsError:
                continue
            except Exception:
                try:
                    rollback_path.unlink()
                except FileNotFoundError:
                    pass
                raise
            return rollback_path

    def _restore_migration_backup(self) -> None:
        """Restaura backup via API SQLite sem mover arquivos de conexões abertas."""
        backup_path = getattr(self, "_migration_backup_path", None)
        if backup_path is None:
            return
        if not backup_path.exists():
            self._raise_migration_backup_unavailable(backup_path)

        self.close()
        source_uri = f"{backup_path.resolve().as_uri()}?mode=ro"
        try:
            source = sqlite3.connect(source_uri, uri=True)
        except sqlite3.Error as exc:
            self._raise_migration_backup_unavailable(backup_path, exc)
        dest = sqlite3.connect(self.db_path, timeout=0)
        try:
            mode = dest.execute("PRAGMA locking_mode=EXCLUSIVE").fetchone()
            if mode is None or str(mode[0]).lower() != "exclusive":
                raise sqlite3.OperationalError("could not enable exclusive locking for restore")
            dest.execute("BEGIN EXCLUSIVE")
            dest.rollback()
            self._run_sqlite_backup(source, dest)
            if dest.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise sqlite3.DatabaseError("integrity_check failed after restoring migration backup")
        finally:
            dest.close()
            source.close()
        self._fsync_directory(self.db_path.parent)
        log.error(
            "Migration failed. Automatic restore completed from: %s",
            backup_path,
        )

    @staticmethod
    def _raise_migration_backup_unavailable(
        backup_path: Path, cause: BaseException | None = None
    ) -> NoReturn:
        message = (
            "Migration failed and the recorded migration backup is unavailable at: "
            f"{backup_path}"
        )
        log.error(message)
        error = MigrationBackupUnavailableError(message)
        if cause is None:
            raise error
        raise error from cause

    def _unique_sidecar_path(self, path: Path, label: str) -> Path:
        counter = 0
        while True:
            suffix = f".{counter}" if counter else ""
            candidate = path.with_name(f".{path.name}.{label}{suffix}")
            if not candidate.exists():
                return candidate
            counter += 1

    @staticmethod
    def _fsync_directory(path: Path) -> None:
        if os.name == "nt":
            return
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def _migrate_schema(self):
        """
        Aplica migrações à Base de Dados se ela for de uma versão antiga.

        Riscos mitigados: o fluxo antigo desativava foreign_keys, reconstruía tabelas
        com ``CAST`` silencioso (``'abc'`` virava ``0``), descartava índices externos
        à definição da tabela e gravava ``schema_version`` no mesmo bloco que podia
        deixar uma reconstrução parcialmente aplicada. Agora a reconstrução ocorre
        dentro de transação explícita, com backup prévio, validação de inteiros,
        recriação de índices definidos pelo utilizador e verificação final por
        ``foreign_key_check`` e ``integrity_check``.

        Política para valores numéricos inválidos: NULL e string vazia são
        preservados como NULL; inteiros válidos, incluindo negativos e espaços
        em volta, são convertidos; qualquer outro valor aborta a migração com
        ValueError para não converter nem descartar dados silenciosamente.
        """
        with self._lock:
            conn = sqlite3.connect(self.db_path, check_same_thread=False)
            try:
                cursor = conn.cursor()
                conn.create_function("woff_safe_int", 1, self._parse_sqlite_integer)
                conn.create_function("woff_unhex", 1, bytes.fromhex)
                try:
                    cursor.execute("PRAGMA foreign_keys=OFF")
                    cursor.execute("BEGIN IMMEDIATE")
                except sqlite3.OperationalError as exc:
                    raise sqlite3.OperationalError(
                        "Cannot run schema migration because another process is writing to the database"
                    ) from exc

                self._assert_squad_index_ownership(cursor)

                def table_columns(table: str) -> set[str]:
                    cursor.execute(f"PRAGMA table_info({table})")
                    return {row[1] for row in cursor.fetchall()}

                def column_exists(table: str, col: str) -> bool:
                    return col in table_columns(table)

                has_meta = cursor.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='meta'"
                ).fetchone()
                binding_existed_before = cursor.execute(
                    "SELECT 1 FROM sqlite_master "
                    "WHERE type='table' AND name='pilot_slot_bindings'"
                ).fetchone() is not None
                stored_version = (
                    cursor.execute(
                        "SELECT value FROM meta WHERE key='schema_version'"
                    ).fetchone()
                    if has_meta
                    else None
                )
                if (
                    stored_version is not None
                    and _version_tuple(str(stored_version[0])) > _version_tuple(SCHEMA_VERSION)
                ):
                    raise UnsupportedSchemaVersion(
                        f"Database uses future schema {stored_version[0]}; "
                        f"this application supports up to {SCHEMA_VERSION}."
                    )

                user_objects = cursor.execute(
                    "SELECT 1 FROM sqlite_master "
                    "WHERE name NOT LIKE 'sqlite_%' LIMIT 1"
                ).fetchone()
                pending_migration = (
                    user_objects is not None
                    and (stored_version is None or str(stored_version[0]) != SCHEMA_VERSION)
                )
                for table, cols in ALLOWED_MIGRATIONS.items():
                    existing_columns = table_columns(table)
                    if existing_columns:
                        for col in cols:
                            pending_migration = pending_migration or col not in existing_columns
                pending_migration = pending_migration or self._has_numeric_column_type_migration(cursor)
                pending_migration = (
                    pending_migration
                    or self._has_pilot_identity_schema_migration(cursor)
                )
                pending_migration = (
                    pending_migration
                    or self._has_campaign_namespace_schema_migration(cursor)
                    or self._has_legacy_namespace_reconciliation(cursor)
                )
                pending_migration = (
                    pending_migration
                    or self._has_victory_identity_schema_migration(cursor)
                )
                pending_migration = (
                    pending_migration
                    or self._has_wingman_identity_schema_migration(cursor)
                    or self._has_squadron_payload_migration(cursor)
                )
                if pending_migration and self._migration_backup_path is None:
                    self._migration_backup_path = self._backup_existing_database()

                cursor.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")

                claims_mixed = "enemyUnit" not in table_columns("victories")
                for table, cols in ALLOWED_MIGRATIONS.items():
                    existing_columns = table_columns(table)
                    if not existing_columns:
                        continue
                    for col, typ in cols.items():
                        if col not in existing_columns:
                            cursor.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
                            log.info(f"  [Migration] Column '{col}' added to '{table}'.")
                            existing_columns.add(col)

                self._migrate_numeric_column_types(cursor)
                self._migrate_pilot_identity_schema(cursor)
                self._migrate_campaign_namespace_schema(cursor)
                self._migrate_victory_identity_schema(cursor)
                if claims_mixed and table_columns("victories"):
                    self._separate_claim_fields(cursor)
                self._migrate_wingman_identity_schema(cursor)
                self._migrate_squadron_payloads(cursor)

                # Initialization is part of this same transaction: a failure in
                # any CREATE rolls back migrations and leaves old metadata intact.
                self._local.conn = conn
                self._init_db()
                if not binding_existed_before:
                    self._seed_unambiguous_slot_bindings(cursor)
                self._reconcile_legacy_campaign_namespace(cursor)

                if table_columns("diary_entries"):
                    cursor.execute("""
                        CREATE UNIQUE INDEX IF NOT EXISTS idx_diary_unique_mission
                        ON diary_entries(pilotId, missionId)
                        WHERE missionId IS NOT NULL
                    """)

                if cursor.execute("PRAGMA foreign_key_check").fetchall():
                    raise sqlite3.IntegrityError("foreign_key_check failed after migration")
                if cursor.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                    raise sqlite3.DatabaseError("integrity_check failed after migration")

                self._validate_schema_contract(cursor)

                cursor.execute(
                    "INSERT OR REPLACE INTO meta (key, value) VALUES ('schema_version', ?)",
                    (self.schema_version,)
                )
                cursor.execute(
                    "INSERT OR REPLACE INTO meta (key, value) VALUES ('app_version', ?)",
                    (__version__,),
                )
                conn.commit()
            except Exception:
                log.exception("Schema migration failed")
                conn.rollback()
                raise
            finally:
                if getattr(self._local, "conn", None) is conn:
                    self._local.conn = None
                conn.close()

    def _validate_schema_contract(self, cursor: sqlite3.Cursor) -> None:
        """Certify the complete application schema, not only SQLite integrity."""
        errors: list[str] = []
        for table, required_columns in SCHEMA_TABLES.items():
            info = cursor.execute(
                f"PRAGMA table_info({self._quote_identifier(table)})"
            ).fetchall()
            if not info:
                errors.append(f"missing table {table}")
                continue
            actual = {str(row[1]): str(row[2]).upper() for row in info}
            for column, expected_type in required_columns.items():
                if column not in actual:
                    errors.append(f"missing column {table}.{column}")
                elif actual[column] != expected_type:
                    errors.append(
                        f"wrong type {table}.{column}: {actual[column] or '<none>'}, "
                        f"expected {expected_type}"
                    )

            rows_by_column = {str(row[1]): row for row in info}
            for column in SCHEMA_REQUIRED_NOT_NULL.get(table, ()):
                row = rows_by_column.get(column)
                if row is not None and not row[3]:
                    errors.append(f"missing NOT NULL {table}.{column}")
            for column in SCHEMA_REQUIRED_NULLABLE.get(table, ()):
                row = rows_by_column.get(column)
                if row is not None and row[3]:
                    errors.append(f"forbidden NOT NULL {table}.{column}")
            for column, required_default in SCHEMA_REQUIRED_DEFAULTS.get(
                table, {}
            ).items():
                row = rows_by_column.get(column)
                if row is not None:
                    actual_default = _normalize_schema_default(row[4])
                    if actual_default != required_default:
                        errors.append(
                            f"wrong default {table}.{column}: {row[4]!r}, "
                            f"expected {required_default!r}"
                        )

            primary_key = tuple(
                row[1] for row in sorted(info, key=lambda item: item[5]) if row[5]
            )
            expected_pk = SCHEMA_PRIMARY_KEYS[table]
            if primary_key != expected_pk:
                errors.append(
                    f"wrong primary key {table}: {primary_key}, expected {expected_pk}"
                )

            indexes = cursor.execute(
                f"PRAGMA index_list({self._quote_identifier(table)})"
            ).fetchall()
            all_unique_columns = {
                tuple(
                    row[2]
                    for row in cursor.execute(
                        f"PRAGMA index_info({self._quote_identifier(str(index[1]))})"
                    ).fetchall()
                )
                for index in indexes
                if index[2]
            }
            required_unique_columns = {
                tuple(
                    row[2]
                    for row in cursor.execute(
                        f"PRAGMA index_info({self._quote_identifier(str(index[1]))})"
                    ).fetchall()
                )
                for index in indexes
                # A table UNIQUE constraint is represented by a non-partial
                # index whose origin is ``u``. A user-created (origin ``c``)
                # partial index is not an equivalent schema constraint.
                if index[2] and index[3] == "u" and not index[4]
            }
            for unique in SCHEMA_UNIQUES.get(table, []):
                if unique not in required_unique_columns:
                    errors.append(f"missing UNIQUE {table}{unique}")
            if table == "pilots" and ("name",) in all_unique_columns:
                errors.append("forbidden UNIQUE pilots('name',)")
            if (
                table == "pilot_slot_bindings"
                and ("slot",) in all_unique_columns
            ):
                errors.append("forbidden global UNIQUE pilot_slot_bindings('slot',)")
            if (
                table == "victories"
                and ("pilotId", "date", "time", "enemyType")
                in all_unique_columns
            ):
                errors.append(
                    "forbidden occurrence-collapsing UNIQUE victories"
                    "('pilotId', 'date', 'time', 'enemyType')"
                )

            if table == "squad_members" and self._wingman_name_unique_indexes(cursor):
                errors.append(
                    "forbidden occurrence-collapsing UNIQUE squad_members"
                    "('pilotId', 'fName', 'sName')"
                )

            foreign_keys = {
                (str(row[3]), str(row[2]), str(row[4]))
                for row in cursor.execute(
                    f"PRAGMA foreign_key_list({self._quote_identifier(table)})"
                ).fetchall()
            }
            for foreign_key in SCHEMA_FOREIGN_KEYS.get(table, set()):
                if foreign_key not in foreign_keys:
                    errors.append(f"missing foreign key {table}{foreign_key}")

        pilots_indexes = cursor.execute("PRAGMA index_list(pilots)").fetchall()
        pilots_name_index = next(
            (row for row in pilots_indexes if row[1] == "idx_pilots_name"), None
        )
        if pilots_name_index is None or pilots_name_index[2] or pilots_name_index[4]:
            errors.append("missing canonical non-unique index idx_pilots_name")
        else:
            name_index_columns = tuple(
                str(row[2])
                for row in cursor.execute(
                    "PRAGMA index_info(idx_pilots_name)"
                ).fetchall()
            )
            if name_index_columns != ("name",):
                errors.append("wrong key semantics for index idx_pilots_name")

        victory_indexes = cursor.execute(
            "PRAGMA index_list(victories)"
        ).fetchall()
        victory_pilot_index = next(
            (row for row in victory_indexes if row[1] == "idx_victories_pilot"),
            None,
        )
        if (
            victory_pilot_index is None
            or victory_pilot_index[2]
            or victory_pilot_index[4]
        ):
            errors.append(
                "missing canonical non-unique index idx_victories_pilot"
            )
        else:
            victory_pilot_columns = tuple(
                str(row[2])
                for row in cursor.execute(
                    "PRAGMA index_info(idx_victories_pilot)"
                ).fetchall()
            )
            if victory_pilot_columns != ("pilotId",):
                errors.append(
                    "wrong key semantics for index idx_victories_pilot"
                )

        if not self._has_canonical_squad_index(cursor):
            errors.append("missing canonical non-unique index idx_squad_members_pilot")

        binding_info = {
            str(row[1]): row
            for row in cursor.execute(
                "PRAGMA table_info(pilot_slot_bindings)"
            ).fetchall()
        }
        for required_not_null in (
            "campaign_namespace",
            "slot",
            "pilotId",
            "last_updated",
        ):
            if required_not_null in binding_info and not binding_info[required_not_null][3]:
                errors.append(
                    f"missing NOT NULL pilot_slot_bindings.{required_not_null}"
                )
        victory_source_info = {
            str(row[1]): row
            for row in cursor.execute(
                "PRAGMA table_info(victory_source_records)"
            ).fetchall()
        }
        for required_not_null in (
            "pilotId",
            "source_record_key",
            "victoryId",
        ):
            if (
                required_not_null in victory_source_info
                and not victory_source_info[required_not_null][3]
            ):
                errors.append(
                    "missing NOT NULL victory_source_records."
                    f"{required_not_null}"
                )
        binding_sql_row = cursor.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' "
            "AND name='pilot_slot_bindings'"
        ).fetchone()
        binding_sql = (
            str(binding_sql_row[0])
            if binding_sql_row is not None and binding_sql_row[0]
            else ""
        )
        if re.search(
            r"CHECK\s*\(\s*[\"`\[]?slot[\"`\]]?\s*>\s*0\s*\)",
            binding_sql,
            flags=re.IGNORECASE,
        ) is None:
            errors.append("missing positive slot check pilot_slot_bindings.slot")
        if re.search(
            r"CHECK\s*\(\s*length\s*\(\s*[\"`\[]?campaign_namespace"
            r"[\"`\]]?\s*\)\s*>\s*0\s*\)",
            binding_sql,
            flags=re.IGNORECASE,
        ) is None:
            errors.append(
                "missing nonblank namespace check "
                "pilot_slot_bindings.campaign_namespace"
            )
        invalid_namespaces = [
            str(row[0])
            for row in cursor.execute(
                "SELECT DISTINCT campaign_namespace "
                "FROM pilot_slot_bindings"
            ).fetchall()
            if not is_campaign_namespace(row[0], allow_legacy=True)
        ]
        if invalid_namespaces:
            errors.append("unsupported pilot-slot campaign namespace value")

        diary_indexes = cursor.execute("PRAGMA index_list(diary_entries)").fetchall()
        diary_index = next(
            (row for row in diary_indexes if row[1] == "idx_diary_unique_mission"),
            None,
        )
        if diary_index is None or not diary_index[2] or not diary_index[4]:
            errors.append("missing required partial unique index idx_diary_unique_mission")
        elif self._index_key_semantics(cursor, "idx_diary_unique_mission") != (
            ("pilotId", 0, "BINARY"),
            ("missionId", 0, "BINARY"),
        ):
            errors.append("wrong key semantics for index idx_diary_unique_mission")
        else:
            index_sql_row = cursor.execute(
                "SELECT sql FROM sqlite_master WHERE type='index' "
                "AND name='idx_diary_unique_mission'"
            ).fetchone()
            index_sql = str(index_sql_row[0]) if index_sql_row and index_sql_row[0] else ""
            if not self._has_canonical_diary_index_predicate(index_sql):
                errors.append("wrong predicate for index idx_diary_unique_mission")

        alias_indexes = cursor.execute(
            "PRAGMA index_list(victory_source_records)"
        ).fetchall()
        alias_index = next(
            (
                row
                for row in alias_indexes
                if row[1] == "idx_victory_source_records_victory"
            ),
            None,
        )
        if alias_index is None or alias_index[2] or alias_index[4]:
            errors.append(
                "missing canonical non-unique index "
                "idx_victory_source_records_victory"
            )
        else:
            alias_index_columns = tuple(
                str(row[2])
                for row in cursor.execute(
                    "PRAGMA index_info(idx_victory_source_records_victory)"
                ).fetchall()
            )
            if alias_index_columns != ("victoryId",):
                errors.append(
                    "wrong key semantics for index "
                    "idx_victory_source_records_victory"
                )

        if errors:
            raise SchemaCompatibilityError(
                f"Database layout is incompatible with schema {SCHEMA_VERSION}: "
                + "; ".join(errors)
            )

    def _index_key_semantics(
        self, cursor: sqlite3.Cursor, index_name: str
    ) -> tuple[tuple[str, int, str], ...]:
        """Column, descending flag and collation, excluding auxiliary rows."""
        return tuple(
            (str(row[2]), int(row[3]), str(row[4]).upper())
            for row in cursor.execute(
                f"PRAGMA index_xinfo({self._quote_identifier(index_name)})"
            ).fetchall()
            if row[5] == 1
        )

    def _has_canonical_diary_index_predicate(self, sql: str) -> bool:
        """Match the complete canonical WHERE expression with quoted identifiers."""
        where_match = re.search(r"\bWHERE\b", sql, flags=re.IGNORECASE)
        if where_match is None:
            return False
        predicate = sql[where_match.end():].strip()
        try:
            identifier, end = self._read_identifier(predicate, 0)
        except ValueError:
            return False
        remainder = predicate[end:]
        return identifier.lower() == "missionid" and bool(
            re.fullmatch(r"\s+IS\s+NOT\s+NULL\s*", remainder, flags=re.IGNORECASE)
        )

    def _numeric_columns(self) -> dict[str, set[str]]:
        return {
            "pilots": {"missions", "flminutes", "claimsCount", "killsCount", "skill", "reputation"},
            "missions": {"enemyContacts", "claimsCount"},
            "squad_members": {"skill", "morale", "missions", "flminutes"},
        }

    def _has_numeric_column_type_migration(self, cursor: sqlite3.Cursor) -> bool:
        for table, columns in self._numeric_columns().items():
            cursor.execute(f"PRAGMA table_info({table})")
            info = cursor.fetchall()
            if any(row[1] in columns and row[2].upper() != "INTEGER" for row in info):
                return True
        return False

    def _migrate_numeric_column_types(self, cursor: sqlite3.Cursor) -> None:
        """Reconstrói tabelas antigas com colunas numéricas TEXT de forma segura."""
        for table, columns in self._numeric_columns().items():
            cursor.execute(f"PRAGMA table_info({table})")
            info = cursor.fetchall()
            if not info:
                continue
            text_numeric = [row[1] for row in info if row[1] in columns and row[2].upper() != "INTEGER"]
            if not text_numeric:
                continue

            self._validate_integer_values(cursor, table, text_numeric)
            dependent_sql = self._dependent_sql_for_table(cursor, table)
            new_table = self._unique_temp_table_name(cursor, table)
            self._create_rebuild_table_from_schema(cursor, table, new_table, text_numeric)
            self._validate_rebuild_schema(cursor, table, new_table, text_numeric)

            old_cols = [row[1] for row in info]
            cursor.execute(f"PRAGMA table_info({new_table})")
            new_cols = [row[1] for row in cursor.fetchall()]
            common_cols = [col for col in new_cols if col in old_cols]
            select_exprs = [
                self._integer_select_expression(col) if col in columns else self._quote_identifier(col)
                for col in common_cols
            ]
            column_list = ", ".join(self._quote_identifier(col) for col in common_cols)
            cursor.execute(
                f"INSERT INTO {self._quote_identifier(new_table)} ({column_list}) "
                f"SELECT {', '.join(select_exprs)} FROM {self._quote_identifier(table)}"
            )
            cursor.execute(f"DROP TABLE {self._quote_identifier(table)}")
            cursor.execute(
                f"ALTER TABLE {self._quote_identifier(new_table)} "
                f"RENAME TO {self._quote_identifier(table)}"
            )
            for sql in dependent_sql:
                cursor.execute(sql)
            log.info(
                f"  [Migration] Table '{table}' converted to INTEGER numeric columns: "
                f"{', '.join(text_numeric)}."
            )

    @staticmethod
    def _has_squadron_payload_migration(cursor: sqlite3.Cursor) -> bool:
        return any(
            row[1] == "raw_data" and row[2].upper() != "BLOB"
            for row in cursor.execute("PRAGMA table_info(squadrons)").fetchall()
        )

    def _migrate_squadron_payloads(self, cursor: sqlite3.Cursor) -> None:
        """Store hexadecimal squadron payloads as the bytes they describe.

        NULL stays NULL and empty text becomes an empty BLOB. A value that is
        not complete hexadecimal text is kept exactly as stored, never guessed.
        """
        if not self._has_squadron_payload_migration(cursor):
            return
        dependent_sql = self._dependent_sql_for_table(cursor, "squadrons")
        new_table = self._unique_temp_table_name(cursor, "squadrons")
        self._create_rebuild_table_from_schema(
            cursor, "squadrons", new_table, ["raw_data"], "BLOB"
        )
        self._validate_rebuild_schema(
            cursor, "squadrons", new_table, ["raw_data"], "BLOB"
        )
        # The byte count also rejects an embedded NUL, where length() and GLOB
        # stop, and non-ASCII text.
        is_hex = (
            "typeof(raw_data) = 'text' "
            "AND length(CAST(raw_data AS BLOB)) = length(raw_data) "
            "AND length(raw_data) % 2 = 0 "
            "AND raw_data NOT GLOB '*[^0-9A-Fa-f]*'"
        )
        columns = [
            str(row[1])
            for row in cursor.execute("PRAGMA table_info(squadrons)").fetchall()
        ]
        column_list = ", ".join(self._quote_identifier(col) for col in columns)
        values = ", ".join(
            f"CASE WHEN {is_hex} THEN woff_unhex(raw_data) ELSE raw_data END"
            if col == "raw_data"
            else self._quote_identifier(col)
            for col in columns
        )
        cursor.execute(
            f"INSERT INTO {self._quote_identifier(new_table)} ({column_list}) "
            f"SELECT {values} FROM squadrons"
        )
        kept = cursor.execute(
            f"SELECT COUNT(*) FROM {self._quote_identifier(new_table)} "
            "WHERE typeof(raw_data) NOT IN ('blob', 'null')"
        ).fetchone()[0]
        cursor.execute("DROP TABLE squadrons")
        cursor.execute(
            f"ALTER TABLE {self._quote_identifier(new_table)} RENAME TO squadrons"
        )
        for sql in dependent_sql:
            cursor.execute(sql)
        log.info("  [Migration] Squadron payloads converted to bytes.")
        if kept:
            log.warning(
                "  [Migration] %d squadron payload(s) are not hexadecimal text "
                "and were kept unchanged.",
                kept,
            )

    def _pilot_name_unique_indexes(
        self, cursor: sqlite3.Cursor, table: str = "pilots"
    ) -> list[tuple[str, str | None]]:
        """Return every unique index whose only key is the display name."""

        indexes: list[tuple[str, str | None]] = []
        for row in cursor.execute(
            f"PRAGMA index_list({self._quote_identifier(table)})"
        ).fetchall():
            if not row[2]:
                continue
            index_name = str(row[1])
            columns = tuple(
                str(item[2])
                for item in cursor.execute(
                    f"PRAGMA index_info({self._quote_identifier(index_name)})"
                ).fetchall()
            )
            if columns != ("name",):
                continue
            sql_row = cursor.execute(
                "SELECT sql FROM sqlite_master WHERE type='index' AND name=?",
                (index_name,),
            ).fetchone()
            indexes.append(
                (index_name, str(sql_row[0]) if sql_row and sql_row[0] else None)
            )
        return indexes

    def _has_pilot_identity_schema_migration(
        self, cursor: sqlite3.Cursor
    ) -> bool:
        pilots = cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='pilots'"
        ).fetchone()
        if pilots is None:
            return False
        if self._pilot_name_unique_indexes(cursor):
            return True
        binding = cursor.execute(
            "SELECT 1 FROM sqlite_master "
            "WHERE type='table' AND name='pilot_slot_bindings'"
        ).fetchone()
        if binding is None:
            return True
        index = cursor.execute(
            "SELECT 1 FROM sqlite_master "
            "WHERE type='index' AND name='idx_pilots_name'"
        ).fetchone()
        return index is None

    def _has_campaign_namespace_schema_migration(
        self, cursor: sqlite3.Cursor
    ) -> bool:
        binding = cursor.execute(
            "SELECT 1 FROM sqlite_master "
            "WHERE type='table' AND name='pilot_slot_bindings'"
        ).fetchone()
        if binding is None:
            return False
        info = cursor.execute(
            "PRAGMA table_info(pilot_slot_bindings)"
        ).fetchall()
        columns = {str(row[1]) for row in info}
        primary_key = tuple(
            str(row[1]) for row in sorted(info, key=lambda item: item[5]) if row[5]
        )
        return (
            "campaign_namespace" not in columns
            or primary_key != ("campaign_namespace", "slot")
        )

    def _victory_occurrence_unique_indexes(
        self, cursor: sqlite3.Cursor, table: str = "victories"
    ) -> list[tuple[str, str | None]]:
        """Return indexes that collapse distinct same-minute victories."""

        indexes: list[tuple[str, str | None]] = []
        for row in cursor.execute(
            f"PRAGMA index_list({self._quote_identifier(table)})"
        ).fetchall():
            if not row[2]:
                continue
            index_name = str(row[1])
            columns = tuple(
                str(item[2])
                for item in cursor.execute(
                    f"PRAGMA index_info({self._quote_identifier(index_name)})"
                ).fetchall()
            )
            if columns != ("pilotId", "date", "time", "enemyType"):
                continue
            sql_row = cursor.execute(
                "SELECT sql FROM sqlite_master WHERE type='index' AND name=?",
                (index_name,),
            ).fetchone()
            indexes.append(
                (index_name, str(sql_row[0]) if sql_row and sql_row[0] else None)
            )
        return indexes

    def _has_victory_identity_schema_migration(
        self, cursor: sqlite3.Cursor
    ) -> bool:
        victories = cursor.execute(
            "SELECT 1 FROM sqlite_master "
            "WHERE type='table' AND name='victories'"
        ).fetchone()
        if victories is None:
            return False
        if self._victory_occurrence_unique_indexes(cursor):
            return True
        aliases = cursor.execute(
            "SELECT 1 FROM sqlite_master "
            "WHERE type='table' AND name='victory_source_records'"
        ).fetchone()
        if aliases is None:
            return True
        alias_index = cursor.execute(
            "SELECT 1 FROM sqlite_master "
            "WHERE type='index' "
            "AND name='idx_victory_source_records_victory'"
        ).fetchone()
        if alias_index is None:
            return True
        pilot_index = cursor.execute(
            "SELECT 1 FROM sqlite_master "
            "WHERE type='index' AND name='idx_victories_pilot'"
        ).fetchone()
        return pilot_index is None

    @staticmethod
    def _create_victory_source_records_table(
        cursor: sqlite3.Cursor,
    ) -> None:
        cursor.execute(
            """
            CREATE TABLE victory_source_records (
                pilotId TEXT NOT NULL,
                source_record_key TEXT NOT NULL,
                victoryId TEXT NOT NULL,
                PRIMARY KEY(pilotId, source_record_key),
                FOREIGN KEY(pilotId) REFERENCES pilots(id),
                FOREIGN KEY(victoryId) REFERENCES victories(id)
            )
            """
        )

    def _migrate_victory_identity_schema(
        self, cursor: sqlite3.Cursor
    ) -> None:
        """Replace the lossy victory key with source-record aliases."""

        victories = cursor.execute(
            "SELECT 1 FROM sqlite_master "
            "WHERE type='table' AND name='victories'"
        ).fetchone()
        if victories is None:
            return

        forbidden_indexes = self._victory_occurrence_unique_indexes(cursor)
        aliases_exist = cursor.execute(
            "SELECT 1 FROM sqlite_master "
            "WHERE type='table' AND name='victory_source_records'"
        ).fetchone() is not None
        if forbidden_indexes:
            if aliases_exist:
                alias_count = int(
                    cursor.execute(
                        "SELECT COUNT(*) FROM victory_source_records"
                    ).fetchone()[0]
                )
                if alias_count:
                    raise SchemaCompatibilityError(
                        "Cannot replace the legacy victory key after source "
                        "aliases have been populated"
                    )
                cursor.execute("DROP TABLE victory_source_records")
                aliases_exist = False

            original_row = cursor.execute(
                "SELECT sql FROM sqlite_master "
                "WHERE type='table' AND name='victories' AND sql IS NOT NULL"
            ).fetchone()
            if original_row is None:
                raise SchemaCompatibilityError(
                    "Cannot migrate victory identity without victories DDL"
                )
            dependent_sql = self._dependent_sql_for_table(cursor, "victories")
            forbidden_sql = {
                sql for _name, sql in forbidden_indexes if sql is not None
            }
            compatible_sql = [
                sql for sql in dependent_sql if sql not in forbidden_sql
            ]
            new_table = self._unique_temp_table_name(cursor, "victories")
            rewritten = self._rewrite_victory_identity_table_sql(
                str(original_row[0]), new_table
            )
            cursor.execute(rewritten)
            if self._victory_occurrence_unique_indexes(cursor, new_table):
                raise SchemaCompatibilityError(
                    "Victory identity migration retained the lossy UNIQUE key"
                )

            old_columns = [
                str(row[1])
                for row in cursor.execute(
                    "PRAGMA table_info(victories)"
                ).fetchall()
            ]
            new_columns = [
                str(row[1])
                for row in cursor.execute(
                    f"PRAGMA table_info({self._quote_identifier(new_table)})"
                ).fetchall()
            ]
            if new_columns != old_columns:
                raise SchemaCompatibilityError(
                    "Victory identity migration changed the victories column contract"
                )
            columns = ", ".join(
                self._quote_identifier(column) for column in old_columns
            )
            cursor.execute(
                f"INSERT INTO {self._quote_identifier(new_table)} ({columns}) "
                f"SELECT {columns} FROM victories"
            )
            cursor.execute("DROP TABLE victories")
            cursor.execute(
                f"ALTER TABLE {self._quote_identifier(new_table)} "
                "RENAME TO victories"
            )
            for sql in compatible_sql:
                cursor.execute(sql)
            log.info(
                "  [Migration] Per-minute victory key removed; IDs kept."
            )

        if not aliases_exist:
            self._create_victory_source_records_table(cursor)
            log.info(
                "  [Migration] Source identities for victories enabled."
            )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_victories_pilot "
            "ON victories(pilotId)"
        )

    @staticmethod
    def _separate_claim_fields(cursor: sqlite3.Cursor) -> None:
        """Until schema 3.12, ``witnesses`` of a PilotClaims row named the enemy instead."""
        rows = cursor.execute("SELECT id, source_file, victoryType, witnesses FROM victories").fetchall()
        for victory_id, source, told, enemy in rows:
            if not is_pilot_claims(source):
                continue
            told, held = str(told or ""), str(enemy or "")
            whole = re.search(r"\bwitnessed by:|\bstatus\s*:\s*\w+\s*\Z", told, re.I) is not None
            account, witness = split_claim_text(told) if whole else ("", "")
            # The text was "<unit> - <nation and airman>"; anything else came from another place.
            # A semicolon in the player's words moved these fields; reading the file again corrects them.
            enemy_parts = re.split(r"(?:^|\s)-(?:\s|$)", held, maxsplit=1)
            if len(enemy_parts) == 1:
                unit, airman, witness = "", "", witness or held
            else:
                unit, airman = enemy_parts
            cursor.execute(
                "UPDATE victories SET account=?, witnesses=?, enemyUnit=?, enemyAirman=? WHERE id=?",
                (account, witness, unit.strip(), airman.strip(), victory_id))

    def _rewrite_victory_identity_table_sql(
        self, sql: str, new_table: str
    ) -> str:
        """Remove only the legacy composite victory UNIQUE constraint."""

        prefix_end = self._create_table_name_end(sql)
        open_paren = self._skip_space(sql, prefix_end)
        if open_paren >= len(sql) or sql[open_paren] != "(":
            raise ValueError(
                "Unsupported CREATE TABLE format for victories: missing column list"
            )
        close_paren = self._matching_paren(sql, open_paren)
        definitions = self._split_top_level_csv(
            sql[open_paren + 1 : close_paren]
        )
        rewritten: list[str] = []
        removed = False
        for definition in definitions:
            if self._unique_definition_columns(definition) == ("PILOTID", "DATE", "TIME", "ENEMYTYPE"):
                removed = True
                continue
            rewritten.append(definition)
        if not removed:
            rewritten = definitions
        suffix = sql[close_paren + 1 :]
        return (
            self._renamed_table_prefix(sql, new_table, open_paren)
            + ",".join(rewritten)
            + ")"
            + suffix
        )

    def _wingman_name_unique_indexes(
        self, cursor: sqlite3.Cursor, table: str = "squad_members"
    ) -> list[tuple[str, str | None]]:
        indexes: list[tuple[str, str | None]] = []
        for row in cursor.execute(
            f"PRAGMA index_list({self._quote_identifier(table)})"
        ).fetchall():
            if not row[2] or row[4]:
                continue
            index_name = str(row[1])
            columns = tuple(
                str(item[2])
                for item in cursor.execute(
                    f"PRAGMA index_info({self._quote_identifier(index_name)})"
                ).fetchall()
            )
            if len(columns) != 3 or set(columns) != {"pilotId", "fName", "sName"}:
                continue
            # Built-in collations all prohibit identical name tuples, even
            # when they additionally equate case or trailing-space variants.
            if any(
                collation not in _WINGMAN_NAME_KEY_COLLATIONS
                for _, _, collation in self._index_key_semantics(cursor, index_name)
            ):
                raise SchemaCompatibilityError(
                    "Unsupported collation on wingman name UNIQUE key"
                )
            sql_row = cursor.execute(
                "SELECT sql FROM sqlite_master WHERE type='index' AND name=?",
                (index_name,),
            ).fetchone()
            indexes.append(
                (index_name, str(sql_row[0]) if sql_row and sql_row[0] else None)
            )
        return indexes

    @staticmethod
    def _assert_squad_index_ownership(cursor: sqlite3.Cursor) -> None:
        objects = cursor.execute(
            "SELECT type, tbl_name FROM sqlite_master "
            "WHERE name = 'idx_squad_members_pilot' COLLATE NOCASE"
        ).fetchall()
        if any(kind != "index" or table.casefold() != "squad_members" for kind, table in objects):
            raise SchemaCompatibilityError("Reserved squad index name collision")

    def _has_canonical_squad_index(self, cursor: sqlite3.Cursor) -> bool:
        self._assert_squad_index_ownership(cursor)
        index = next(
            (
                row for row in cursor.execute("PRAGMA index_list(squad_members)")
                if row[1] == "idx_squad_members_pilot"
            ),
            None,
        )
        return bool(
            index is not None
            and not index[2]
            and not index[4]
            and self._index_key_semantics(cursor, "idx_squad_members_pilot")
            == (("pilotId", 0, "BINARY"),)
        )

    def _has_wingman_identity_schema_migration(self, cursor: sqlite3.Cursor) -> bool:
        exists = cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='squad_members'"
        ).fetchone()
        if exists is None:
            return False
        columns = {
            str(row[1])
            for row in cursor.execute("PRAGMA table_info(squad_members)").fetchall()
        }
        if not {"birthDate", "evidenceDate", "evidenceLocation"}.issubset(columns):
            return True
        if self._wingman_name_unique_indexes(cursor):
            return True
        if self._lacks_squad_pilot_foreign_key(cursor):
            return True
        return not self._has_canonical_squad_index(cursor)

    @staticmethod
    def _lacks_squad_pilot_foreign_key(
        cursor: sqlite3.Cursor, table: str = "squad_members"
    ) -> bool:
        """Detect the layout written before squad_members referenced pilots."""
        return _SQUAD_PILOT_FOREIGN_KEY not in {
            (str(row[3]), str(row[2]), str(row[4]))
            for row in cursor.execute(
                f"PRAGMA foreign_key_list({DatabaseManager._quote_identifier(table)})"
            ).fetchall()
        }

    def _migrate_wingman_identity_schema(self, cursor: sqlite3.Cursor) -> None:
        exists = cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='squad_members'"
        ).fetchone()
        if exists is None:
            return
        columns = {
            str(row[1])
            for row in cursor.execute("PRAGMA table_info(squad_members)").fetchall()
        }
        for column in ("birthDate", "evidenceDate", "evidenceLocation"):
            if column not in columns:
                cursor.execute(f"ALTER TABLE squad_members ADD COLUMN {column} TEXT")
                columns.add(column)

        forbidden_indexes = self._wingman_name_unique_indexes(cursor)
        add_foreign_key = self._lacks_squad_pilot_foreign_key(cursor)
        if add_foreign_key:
            orphans = int(
                cursor.execute(
                    "SELECT COUNT(*) FROM squad_members WHERE pilotId IS NOT NULL "
                    "AND pilotId NOT IN (SELECT id FROM pilots)"
                ).fetchone()[0]
            )
            if orphans:
                raise SchemaCompatibilityError(
                    f"Cannot link squad_members to pilots: {orphans} row(s) "
                    "reference a pilot that does not exist"
                )
        if forbidden_indexes or add_foreign_key:
            original_row = cursor.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='squad_members' AND sql IS NOT NULL"
            ).fetchone()
            if original_row is None:
                raise SchemaCompatibilityError(
                    "Cannot migrate wingman identity without squad_members DDL"
                )
            dependent_sql = self._dependent_sql_for_table(cursor, "squad_members")
            forbidden_sql = {sql for _name, sql in forbidden_indexes if sql is not None}
            compatible_sql = [sql for sql in dependent_sql if sql not in forbidden_sql]
            new_table = self._unique_temp_table_name(cursor, "squad_members")
            rewritten = self._rewrite_wingman_identity_table_sql(
                str(original_row[0]), new_table, add_foreign_key=add_foreign_key
            )
            cursor.execute(rewritten)
            if self._wingman_name_unique_indexes(cursor, new_table):
                raise SchemaCompatibilityError(
                    "Wingman identity migration retained the lossy name UNIQUE key"
                )
            if self._lacks_squad_pilot_foreign_key(cursor, new_table):
                raise SchemaCompatibilityError(
                    "Wingman identity migration did not link squad_members to pilots"
                )

            old_columns = [
                str(row[1])
                for row in cursor.execute("PRAGMA table_info(squad_members)").fetchall()
            ]
            new_columns = [
                str(row[1])
                for row in cursor.execute(
                    f"PRAGMA table_info({self._quote_identifier(new_table)})"
                ).fetchall()
            ]
            if new_columns != old_columns:
                raise SchemaCompatibilityError(
                    "Wingman identity migration changed the squad_members column contract"
                )
            column_list = ", ".join(
                self._quote_identifier(column) for column in old_columns
            )
            cursor.execute(
                f"INSERT INTO {self._quote_identifier(new_table)} ({column_list}) SELECT {column_list} FROM squad_members"
            )
            cursor.execute("DROP TABLE squad_members")
            cursor.execute(
                f"ALTER TABLE {self._quote_identifier(new_table)} RENAME TO squad_members"
            )
            for sql in compatible_sql:
                cursor.execute(sql)
            if forbidden_indexes:
                log.info(
                    "  [Migration] Unique wingman name rule removed; IDs kept."
                )
            if add_foreign_key:
                log.info(
                    "  [Migration] Link between wingmen and pilots added; "
                    "IDs kept."
                )

        if not self._has_canonical_squad_index(cursor):
            cursor.execute("DROP INDEX IF EXISTS idx_squad_members_pilot")
            cursor.execute(_SQUAD_INDEX_SQL)

    def _is_wingman_name_unique_definition(self, definition: str) -> bool:
        columns = self._unique_definition_columns(definition)
        return columns is not None and len(columns) == 3 and set(columns) == {"PILOTID", "FNAME", "SNAME"}

    def _unique_definition_columns(self, definition: str) -> tuple[str, ...] | None:
        definition = self._mask_sql_comments(definition)
        index = self._skip_space(definition, 0)
        constraint = re.match(r"CONSTRAINT\b", definition[index:], re.I)
        if constraint is not None:
            _, index = self._read_identifier(definition, index + constraint.end())
            index = self._skip_space(definition, index)
        unique = re.match(r"UNIQUE\s*\(", definition[index:], re.I)
        if unique is None:
            return None
        open_paren = index + unique.end() - 1
        close_paren = self._matching_paren(definition, open_paren)
        if not re.fullmatch(
            r"\s*(?:ON\s+CONFLICT\s+(?:ROLLBACK|ABORT|FAIL|IGNORE|REPLACE))?\s*",
            definition[close_paren + 1 :],
            re.I,
        ):
            return None
        terms = self._split_top_level_csv(definition[open_paren + 1 : close_paren])
        columns = []
        for term in terms:
            column, end = self._read_identifier(term, 0)
            end = self._skip_space(term, end)
            collate = re.match(r"COLLATE\b", term[end:], re.I)
            if collate is not None:
                collation, end = self._read_identifier(term, end + collate.end())
                if collation.upper() not in _WINGMAN_NAME_KEY_COLLATIONS:
                    return None
            if not re.fullmatch(r"(?:ASC|DESC)?", term[end:].strip(), re.I):
                # Preserve unsupported terms for fail-closed certification.
                return None
            columns.append(column.upper())
        return tuple(columns)

    def _rewrite_wingman_identity_table_sql(
        self, sql: str, new_table: str, *, add_foreign_key: bool = False
    ) -> str:
        prefix_end = self._create_table_name_end(sql)
        open_paren = self._skip_space(sql, prefix_end)
        if open_paren >= len(sql) or sql[open_paren] != "(":
            raise ValueError(
                "Unsupported CREATE TABLE format for squad_members: missing column list"
            )
        close_paren = self._matching_paren(sql, open_paren)
        definitions = self._split_top_level_csv(sql[open_paren + 1 : close_paren])
        rewritten = [
            definition
            for definition in definitions
            if not self._is_wingman_name_unique_definition(definition)
        ]
        if add_foreign_key:
            rewritten.append(" FOREIGN KEY(pilotId) REFERENCES pilots(id)")
        suffix = sql[close_paren + 1 :]
        return (
            self._renamed_table_prefix(sql, new_table, open_paren)
            + ",".join(rewritten)
            + ")"
            + suffix
        )

    def _has_legacy_namespace_reconciliation(
        self, cursor: sqlite3.Cursor
    ) -> bool:
        if not self._configured_campaign_namespaces:
            return False
        columns = {
            str(row[1])
            for row in cursor.execute(
                "PRAGMA table_info(pilot_slot_bindings)"
            ).fetchall()
        }
        if "campaign_namespace" not in columns:
            return False
        return cursor.execute(
            "SELECT 1 FROM pilot_slot_bindings "
            "WHERE campaign_namespace=? LIMIT 1",
            (LEGACY_CAMPAIGN_NAMESPACE,),
        ).fetchone() is not None

    @staticmethod
    def _create_namespaced_binding_table(
        cursor: sqlite3.Cursor, table_name: str
    ) -> None:
        quoted = DatabaseManager._quote_identifier(table_name)
        cursor.execute(
            f"""
            CREATE TABLE {quoted} (
                campaign_namespace TEXT NOT NULL
                    CHECK(length(campaign_namespace) > 0),
                slot INTEGER NOT NULL CHECK(slot > 0),
                pilotId TEXT NOT NULL,
                dossier_digest TEXT,
                last_updated TEXT NOT NULL,
                PRIMARY KEY(campaign_namespace, slot),
                FOREIGN KEY(pilotId) REFERENCES pilots(id)
            )
            """
        )

    def _legacy_campaign_namespace(self, *, has_bindings: bool) -> str:
        if has_bindings and len(self._configured_campaign_namespaces) > 1:
            raise SchemaCompatibilityError(
                "Legacy pilot-slot bindings cannot be assigned across multiple "
                "campaign namespaces"
            )
        if len(self._configured_campaign_namespaces) == 1:
            return self._configured_campaign_namespaces[0]
        return LEGACY_CAMPAIGN_NAMESPACE

    def _migrate_campaign_namespace_schema(
        self, cursor: sqlite3.Cursor
    ) -> None:
        """Replace the global slot key with ``(campaign_namespace, slot)``."""

        if not self._has_campaign_namespace_schema_migration(cursor):
            return
        info = cursor.execute(
            "PRAGMA table_info(pilot_slot_bindings)"
        ).fetchall()
        columns = {str(row[1]) for row in info}
        required = {"slot", "pilotId", "dossier_digest", "last_updated"}
        if not required.issubset(columns):
            raise SchemaCompatibilityError(
                "Cannot migrate an incomplete pilot-slot binding table"
            )
        count = int(
            cursor.execute(
                "SELECT COUNT(*) FROM pilot_slot_bindings"
            ).fetchone()[0]
        )
        has_namespace = "campaign_namespace" in columns
        if has_namespace:
            namespaces = {
                str(row[0])
                for row in cursor.execute(
                    "SELECT DISTINCT campaign_namespace "
                    "FROM pilot_slot_bindings"
                ).fetchall()
            }
            if any(
                not is_campaign_namespace(namespace, allow_legacy=True)
                for namespace in namespaces
            ):
                raise SchemaCompatibilityError(
                    "Pilot-slot bindings contain an unsupported campaign namespace"
                )
        target_namespace = self._legacy_campaign_namespace(
            has_bindings=bool(count) and not has_namespace
        )
        dependent_sql = self._dependent_sql_for_table(
            cursor, "pilot_slot_bindings"
        )
        new_table = self._unique_temp_table_name(
            cursor, "pilot_slot_bindings"
        )
        self._create_namespaced_binding_table(cursor, new_table)
        if has_namespace:
            cursor.execute(
                f"""
                INSERT INTO {self._quote_identifier(new_table)} (
                    campaign_namespace, slot, pilotId,
                    dossier_digest, last_updated
                )
                SELECT campaign_namespace, slot, pilotId,
                       dossier_digest, last_updated
                FROM pilot_slot_bindings
                """
            )
        else:
            cursor.execute(
                f"""
                INSERT INTO {self._quote_identifier(new_table)} (
                    campaign_namespace, slot, pilotId,
                    dossier_digest, last_updated
                )
                SELECT ?, slot, pilotId, dossier_digest, last_updated
                FROM pilot_slot_bindings
                """,
                (target_namespace,),
            )
        cursor.execute("DROP TABLE pilot_slot_bindings")
        cursor.execute(
            f"ALTER TABLE {self._quote_identifier(new_table)} "
            "RENAME TO pilot_slot_bindings"
        )
        for sql in dependent_sql:
            cursor.execute(sql)
        log.info(
            "  [Migration] Slot bindings separated by campaign namespace."
        )

    def _reconcile_legacy_campaign_namespace(
        self, cursor: sqlite3.Cursor
    ) -> None:
        """Assign a reserved legacy binding only when one root is configured."""

        if not self._has_legacy_namespace_reconciliation(cursor):
            return
        if len(self._configured_campaign_namespaces) != 1:
            raise SchemaCompatibilityError(
                "Legacy pilot-slot bindings are ambiguous across configured roots"
            )
        target = self._configured_campaign_namespaces[0]
        conflict = cursor.execute(
            """
            SELECT 1
            FROM pilot_slot_bindings AS legacy
            JOIN pilot_slot_bindings AS current
              ON current.slot = legacy.slot
             AND current.campaign_namespace = ?
            WHERE legacy.campaign_namespace = ?
            LIMIT 1
            """,
            (target, LEGACY_CAMPAIGN_NAMESPACE),
        ).fetchone()
        if conflict is not None:
            raise SchemaCompatibilityError(
                "Legacy pilot-slot bindings conflict with the configured namespace"
            )
        cursor.execute(
            "UPDATE pilot_slot_bindings SET campaign_namespace=? "
            "WHERE campaign_namespace=?",
            (target, LEGACY_CAMPAIGN_NAMESPACE),
        )
        log.info(
            "  [Migration] Legacy namespace linked to the only configured root."
        )

    def _migrate_pilot_identity_schema(self, cursor: sqlite3.Cursor) -> None:
        """Remove display-name uniqueness without changing IDs or relationships."""

        forbidden_indexes = self._pilot_name_unique_indexes(cursor)
        if not forbidden_indexes:
            return

        original_row = cursor.execute(
            "SELECT sql FROM sqlite_master "
            "WHERE type='table' AND name='pilots' AND sql IS NOT NULL"
        ).fetchone()
        if original_row is None:
            raise SchemaCompatibilityError(
                "Cannot migrate pilot identity without canonical pilots DDL"
            )

        dependent_sql = self._dependent_sql_for_table(cursor, "pilots")
        forbidden_sql = {
            sql for _name, sql in forbidden_indexes if sql is not None
        }
        compatible_sql = [sql for sql in dependent_sql if sql not in forbidden_sql]
        new_table = self._unique_temp_table_name(cursor, "pilots")
        rewritten = self._rewrite_pilot_identity_table_sql(
            str(original_row[0]), "pilots", new_table
        )
        cursor.execute(rewritten)
        if self._pilot_name_unique_indexes(cursor, new_table):
            raise SchemaCompatibilityError(
                "Pilot identity migration retained a forbidden UNIQUE(name)"
            )

        old_columns = [
            str(row[1])
            for row in cursor.execute("PRAGMA table_info(pilots)").fetchall()
        ]
        new_columns = [
            str(row[1])
            for row in cursor.execute(
                f"PRAGMA table_info({self._quote_identifier(new_table)})"
            ).fetchall()
        ]
        if new_columns != old_columns:
            raise SchemaCompatibilityError(
                "Pilot identity migration changed the pilots column contract"
            )
        columns = ", ".join(self._quote_identifier(column) for column in old_columns)
        cursor.execute(
            f"INSERT INTO {self._quote_identifier(new_table)} ({columns}) "
            f"SELECT {columns} FROM pilots"
        )
        cursor.execute("DROP TABLE pilots")
        cursor.execute(
            f"ALTER TABLE {self._quote_identifier(new_table)} RENAME TO pilots"
        )
        for sql in compatible_sql:
            cursor.execute(sql)
        log.info(
            "  [Migration] Unique name rule removed; career IDs kept."
        )

    def _remove_inline_unique(self, definition: str) -> str:
        code = self._mask_sql_comments(definition)
        depth = 0
        previous: list[tuple[str, int, int]] = []
        for kind, start, end in self._sql_tokens(definition):
            if kind in {"space", "comment"}:
                continue
            token = definition[start:end]
            if kind == "symbol":
                depth += (token == "(") - (token == ")")
            if depth == 0 and kind == "word" and token.upper() == "UNIQUE":
                begin = start
                if len(previous) >= 2 and previous[-2][0].upper() == "CONSTRAINT":
                    begin = previous[-2][1]
                conflict = re.match(
                    r"\s+ON\s+CONFLICT\s+(?:ROLLBACK|ABORT|FAIL|IGNORE|REPLACE)\b",
                    code[end:], re.I,
                )
                if conflict is not None:
                    end += conflict.end()
                return definition[:begin] + definition[end:]
            if depth == 0:
                previous.append((token, start, end))
        return definition

    def _rewrite_pilot_identity_table_sql(
        self, sql: str, table: str, new_table: str
    ) -> str:
        """Rewrite only the pilots display-name UNIQUE constraint."""

        prefix_end = self._create_table_name_end(sql)
        open_paren = self._skip_space(sql, prefix_end)
        if open_paren >= len(sql) or sql[open_paren] != "(":
            raise ValueError(
                f"Unsupported CREATE TABLE format for {table}: missing column list"
            )
        close_paren = self._matching_paren(sql, open_paren)
        definitions = self._split_top_level_csv(sql[open_paren + 1 : close_paren])
        rewritten: list[str] = []
        removed = False
        for definition in definitions:
            column_name = self._definition_column_name(definition)
            if column_name == "name":
                value = self._remove_inline_unique(definition)
                rewritten.append(value)
                removed = removed or value != definition
                continue
            if self._unique_definition_columns(definition) == ("NAME",):
                removed = True
                continue
            rewritten.append(definition)
        if not removed:
            # A unique index created outside the table still requires a rebuild
            # so dependent objects are recreated without that incompatible index.
            rewritten = definitions
        suffix = sql[close_paren + 1 :]
        return (
            self._renamed_table_prefix(sql, new_table, open_paren)
            + ",".join(rewritten)
            + ")"
            + suffix
        )

    def _seed_unambiguous_slot_bindings(self, cursor: sqlite3.Cursor) -> None:
        """Seed pre-binding databases only when one namespace is knowable."""

        groups: dict[int, set[str]] = {}
        pilot_columns = {
            str(row[1])
            for row in cursor.execute("PRAGMA table_info(pilots)").fetchall()
        }
        if not {"id", "source_file"}.issubset(pilot_columns):
            return
        rows = cursor.execute(
            "SELECT id, source_file FROM pilots "
            "WHERE source_file IS NOT NULL AND TRIM(source_file) != ''"
        ).fetchall()
        for pilot_id, source_file in rows:
            slot = pilot_slot(str(source_file))
            if slot is not None:
                groups.setdefault(slot, set()).add(str(pilot_id))
        unambiguous = {
            slot: next(iter(pilot_ids))
            for slot, pilot_ids in groups.items()
            if len(pilot_ids) == 1
        }
        campaign_namespace = self._legacy_campaign_namespace(
            has_bindings=bool(groups)
        )
        last_updated = datetime.now().isoformat()
        for slot, pilot_id in unambiguous.items():
            cursor.execute(
                """
                INSERT OR IGNORE INTO pilot_slot_bindings (
                    campaign_namespace, slot, pilotId,
                    dossier_digest, last_updated
                ) VALUES (?, ?, ?, NULL, ?)
                """,
                (campaign_namespace, slot, pilot_id, last_updated),
            )


    def _unique_temp_table_name(self, cursor: sqlite3.Cursor, table: str) -> str:
        counter = 0
        while True:
            name = f"__woff_migration_{table}_{os.getpid()}_{time.time_ns()}_{counter}"
            cursor.execute(
                "SELECT 1 FROM sqlite_master WHERE name = ? UNION ALL "
                "SELECT 1 FROM sqlite_temp_master WHERE name = ?",
                (name, name),
            )
            if cursor.fetchone() is None:
                return name
            counter += 1

    def _create_rebuild_table_from_schema(
        self,
        cursor: sqlite3.Cursor,
        table: str,
        new_table: str,
        columns: list[str],
        column_type: str = "INTEGER",
    ) -> None:
        cursor.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ? AND sql IS NOT NULL",
            (table,),
        )
        row = cursor.fetchone()
        if row is None:
            self._create_table(cursor, table, new_table)
            return
        sql = self._rewrite_create_table_sql(
            row[0], table, new_table, columns, column_type
        )
        cursor.execute(sql)

    def _rewrite_create_table_sql(
        self,
        sql: str,
        table: str,
        new_table: str,
        columns: list[str],
        column_type: str = "INTEGER",
    ) -> str:
        prefix_end = self._create_table_name_end(sql)
        open_paren = self._skip_space(sql, prefix_end)
        if open_paren >= len(sql) or sql[open_paren] != "(":
            raise ValueError(f"Unsupported CREATE TABLE format for {table}: missing column list")
        close_paren = self._matching_paren(sql, open_paren)
        definitions = self._split_top_level_csv(sql[open_paren + 1:close_paren])
        retyped = set(columns)
        rewritten_defs: list[str] = []
        migrated: set[str] = set()
        for definition in definitions:
            column_name = self._definition_column_name(definition)
            if column_name in retyped:
                rewritten_defs.append(
                    self._rewrite_column_type(definition, column_name, column_type)
                )
                migrated.add(column_name)
            else:
                rewritten_defs.append(definition)
        missing = retyped - migrated
        if missing:
            raise ValueError(f"Unsupported CREATE TABLE format for {table}: missing columns {sorted(missing)}")
        suffix = sql[close_paren + 1:]
        return self._renamed_table_prefix(sql, new_table, open_paren) + ",".join(rewritten_defs) + ")" + suffix

    @staticmethod
    def _sql_tokens(text: str, start: int = 0) -> Iterator[tuple[str, int, int]]:
        """Yield lossless SQLite token spans; brackets do not escape closing ]."""
        index = start
        while index < len(text):
            begin = index
            char = text[index]
            if char.isspace():
                while index < len(text) and text[index].isspace():
                    index += 1
                kind = "space"
            elif text.startswith("--", index):
                end = text.find("\n", index + 2)
                index = len(text) if end == -1 else end
                kind = "comment"
            elif text.startswith("/*", index):
                end = text.find("*/", index + 2)
                if end == -1:
                    raise ValueError("unterminated SQL comment")
                index = end + 2
                kind = "comment"
            elif char in {"'", '"', "`", "["}:
                closing = "]" if char == "[" else char
                index += 1
                while index < len(text):
                    if text[index] == closing:
                        index += 1
                        if char != "[" and index < len(text) and text[index] == closing:
                            index += 1
                            continue
                        break
                    index += 1
                else:
                    raise ValueError("unterminated quoted SQL token")
                kind = "quoted"
            else:
                word = re.match(r"[A-Za-z_][A-Za-z0-9_]*", text[index:])
                index += len(word.group(0)) if word else 1
                kind = "word" if word else "symbol"
            yield kind, begin, index

    @classmethod
    def _mask_sql_comments(cls, text: str) -> str:
        # Same offsets as the original, so edits preserve unrelated comments.
        return "".join(
            "".join("\n" if char == "\n" else " " for char in text[start:end])
            if kind == "comment" else text[start:end]
            for kind, start, end in cls._sql_tokens(text)
        )

    def _create_table_name_span(self, sql: str) -> tuple[int, int]:
        match = re.match(
            r"\s*CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?",
            self._mask_sql_comments(sql), flags=re.IGNORECASE,
        )
        if match is None:
            raise ValueError("Unsupported CREATE TABLE format")
        start = self._skip_space(sql, match.end())
        _, end = self._read_identifier(sql, start)
        return start, end

    def _create_table_name_end(self, sql: str) -> int:
        return self._create_table_name_span(sql)[1]

    def _renamed_table_prefix(self, sql: str, new_table: str, open_paren: int) -> str:
        start, end = self._create_table_name_span(sql)
        return sql[:start] + self._quote_identifier(new_table) + sql[end:open_paren + 1]

    def _matching_paren(self, sql: str, open_paren: int) -> int:
        depth = 0
        for kind, start, end in self._sql_tokens(sql, open_paren):
            if kind != "symbol":
                continue
            if sql[start:end] == "(":
                depth += 1
            elif sql[start:end] == ")":
                depth -= 1
                if depth == 0:
                    return start
        raise ValueError("Unsupported CREATE TABLE format: unbalanced parentheses")

    def _split_top_level_csv(self, text: str) -> list[str]:
        parts: list[str] = []
        start = depth = 0
        for kind, begin, end in self._sql_tokens(text):
            if kind != "symbol":
                continue
            char = text[begin:end]
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            elif char == "," and depth == 0:
                parts.append(text[start:begin])
                start = end
        parts.append(text[start:])
        return parts

    def _definition_column_name(self, definition: str) -> str | None:
        start = self._skip_space(definition, 0)
        if re.match(r"(?:CONSTRAINT|PRIMARY|FOREIGN|UNIQUE|CHECK|EXCLUDE)\b", definition[start:], re.I):
            return None
        try:
            name, _ = self._read_identifier(definition, start)
        except ValueError:
            return None
        return name

    def _rewrite_column_type(
        self, definition: str, column_name: str, new_type: str
    ) -> str:
        leading_len = len(definition) - len(definition.lstrip())
        _, after_name = self._read_identifier(definition, leading_len)
        type_start = self._skip_space(definition, after_name)
        type_end = self._read_type_end(definition, type_start)
        column_type = definition[type_start:type_end]
        if not self._is_supported_text_type(self._mask_sql_comments(column_type)):
            raise ValueError(
                f"Unsupported {'numeric ' if new_type == 'INTEGER' else ''}"
                f"column type for {column_name}: {column_type!r}"
            )
        comments = "".join(
            column_type[start:end] + "\n"
            for kind, start, end in self._sql_tokens(column_type) if kind == "comment"
        )
        return definition[:type_start] + comments + new_type + definition[type_end:]

    def _read_identifier(self, text: str, index: int) -> tuple[str, int]:
        index = self._skip_space(text, index)
        token = next(self._sql_tokens(text, index), None)
        if token is None:
            raise ValueError("missing identifier")
        kind, start, end = token
        if kind == "quoted":
            quote = text[start]
            value = text[start + 1:end - 1]
            return (value if quote == "[" else value.replace(quote * 2, quote)), end
        if kind == "word":
            return text[start:end], end
        raise ValueError("unsupported identifier")

    @classmethod
    def _skip_space(cls, text: str, index: int) -> int:
        for kind, start, _ in cls._sql_tokens(text, index):
            if kind not in {"space", "comment"}:
                return start
        return len(text)

    def _read_type_end(self, text: str, index: int) -> int:
        index = self._skip_space(text, index)
        if index >= len(text):
            raise ValueError("missing column type")
        depth = 0
        has_parameters = False
        for kind, start, end in self._sql_tokens(text, index):
            token = text[start:end]
            if depth == 0 and kind in {"space", "comment"}:
                # Trivia may separate CHAR/VARCHAR from (n). After the complete
                # type it belongs to the constraint tail, which must stay intact.
                following = self._skip_space(text, start)
                if not has_parameters and text[following:following + 1] == "(":
                    continue
                return start
            if depth == 0 and token in {",", ")"}:
                return start
            if kind == "symbol":
                has_parameters = has_parameters or token == "("
                depth += (token == "(") - (token == ")")
        return len(text)

    @staticmethod
    def _is_supported_text_type(column_type: str) -> bool:
        normalized = re.sub(r"\s+", "", column_type.upper())
        return normalized in {"TEXT", "CLOB"} or bool(
            re.fullmatch(r"(?:VAR)?CHAR\(\d+\)", normalized)
        )

    def _validate_rebuild_schema(
        self,
        cursor: sqlite3.Cursor,
        table: str,
        new_table: str,
        columns: list[str],
        column_type: str = "INTEGER",
    ) -> None:
        cursor.execute(f"PRAGMA table_info({new_table})")
        new_info = {row[1]: row for row in cursor.fetchall()}
        for column in columns:
            if new_info.get(column, (None, None, ""))[2].upper() != column_type:
                raise sqlite3.DatabaseError(
                    f"Rebuilt table {table}.{column} does not have {column_type} type"
                )

        cursor.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?",
            (table,),
        )
        original_sql = cursor.fetchone()[0]
        cursor.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?",
            (new_table,),
        )
        rebuilt_sql = cursor.fetchone()[0]
        expected_sql = self._rewrite_create_table_sql(
            original_sql, table, new_table, columns, column_type
        )
        if self._normalize_sql(expected_sql) != self._normalize_sql(rebuilt_sql):
            raise sqlite3.DatabaseError(f"Rebuilt table {table} did not preserve schema")
        for column in columns:
            original_tail = self._column_definition_tail(original_sql, column)
            rebuilt_tail = self._column_definition_tail(rebuilt_sql, column)
            if self._normalize_sql(original_tail) != self._normalize_sql(rebuilt_tail):
                raise sqlite3.DatabaseError(
                    f"Rebuilt table {table}.{column} did not preserve column constraints"
                )

    def _column_definition_tail(self, sql: str, column: str) -> str:
        prefix_end = self._create_table_name_end(sql)
        open_paren = self._skip_space(sql, prefix_end)
        close_paren = self._matching_paren(sql, open_paren)
        definitions = self._split_top_level_csv(sql[open_paren + 1:close_paren])
        for definition in definitions:
            if self._definition_column_name(definition) == column:
                leading_len = len(definition) - len(definition.lstrip())
                _, after_name = self._read_identifier(definition, leading_len)
                type_start = self._skip_space(definition, after_name)
                type_end = self._read_type_end(definition, type_start)
                return definition[type_end:]
        raise ValueError(f"missing column definition for {column}")

    @staticmethod
    def _normalize_sql(sql: str) -> str:
        return re.sub(r"\s+", " ", sql.strip()).upper()

    @staticmethod
    def _quote_identifier(identifier: str) -> str:
        return '"' + identifier.replace('"', '""') + '"'

    @classmethod
    def _integer_select_expression(cls, column: str) -> str:
        quoted = cls._quote_identifier(column)
        return (
            f"CASE WHEN {quoted} IS NULL OR TRIM({quoted}) = '' THEN NULL "
            f"ELSE woff_safe_int({quoted}) END AS {quoted}"
        )

    @staticmethod
    def _parse_sqlite_integer(value: object) -> int | None:
        if value is None:
            return None
        text = str(value).strip()
        if text == "":
            return None
        if not re.fullmatch(r"[+-]?[0-9]+", text):
            raise ValueError(f"invalid integer literal: {value!r}")
        integer = int(text, 10)
        if integer < -(2 ** 63) or integer > 2 ** 63 - 1:
            raise OverflowError(f"integer literal outside signed 64-bit range: {value!r}")
        return integer

    def _validate_integer_values(
        self, cursor: sqlite3.Cursor, table: str, columns: list[str]
    ) -> None:
        invalid: list[str] = []
        for column in columns:
            quoted = self._quote_identifier(column)
            cursor.execute(
                f"SELECT id, {quoted} FROM {self._quote_identifier(table)} "
                f"WHERE {quoted} IS NOT NULL AND TRIM({quoted}) != ''"
            )
            for row_id, value in cursor.fetchall():
                try:
                    self._parse_sqlite_integer(value)
                except (OverflowError, ValueError) as exc:
                    invalid.append(f"{table}.{column} id={row_id!r} value={value!r} ({exc})")
        if invalid:
            raise ValueError("Invalid integer values found during migration: " + "; ".join(invalid))

    def _dependent_sql_for_table(self, cursor: sqlite3.Cursor, table: str) -> list[str]:
        cursor.execute(
            "SELECT name, sql FROM sqlite_master "
            "WHERE sql IS NOT NULL AND type = 'view' "
            "ORDER BY name"
        )
        view_rows = cursor.fetchall()
        view_names = [row[0] for row in view_rows]

        cursor.execute(
            "SELECT type, name, tbl_name, sql FROM sqlite_master "
            "WHERE sql IS NOT NULL AND type IN ('index', 'trigger') "
            "ORDER BY CASE type WHEN 'index' THEN 0 ELSE 1 END, name"
        )
        object_rows = cursor.fetchall()
        table_objects = [row for row in object_rows if row[2] == table]
        view_triggers = [row for row in object_rows if row[2] in view_names]

        for name in view_names:
            cursor.execute(f"DROP VIEW IF EXISTS {self._quote_identifier(name)}")

        return (
            [row[1] for row in view_rows]
            + [row[3] for row in table_objects if row[0] == "index"]
            + [row[3] for row in table_objects if row[0] == "trigger"]
            + [row[3] for row in view_triggers]
        )

    def _create_table(self, cursor: sqlite3.Cursor, table: str, table_name: str | None = None) -> None:
        statements = {
            "pilots": """
                CREATE TABLE pilots (
                    id TEXT PRIMARY KEY, name TEXT, fName TEXT, sName TEXT,
                    nation TEXT, rank TEXT, squadron TEXT, aircraft TEXT,
                    aerodrome TEXT, sector TEXT, startDate TEXT, enlisted TEXT,
                    status TEXT, notes TEXT, photo TEXT, birthDate TEXT,
                    birthPlace TEXT, missions INTEGER, flminutes INTEGER,
                    claimsCount INTEGER, killsCount INTEGER, skill INTEGER,
                    reputation INTEGER, source_file TEXT, last_updated TEXT
                )
            """,
            "missions": """
                CREATE TABLE missions (
                    id TEXT PRIMARY KEY, pilotId TEXT, date TEXT, time TEXT,
                    missionType TEXT, aircraft TEXT, duration TEXT, altitude TEXT,
                    sector TEXT, squadron TEXT, weather TEXT, enemyContacts INTEGER,
                    claimsCount INTEGER, result TEXT, damageReceived INTEGER,
                    woundsReceived INTEGER, notes TEXT, source_file TEXT,
                    aerodrome TEXT, targetType TEXT, targetName TEXT,
                    targetLatitude TEXT, targetLongitude TEXT,
                    UNIQUE(pilotId, date, time, missionType, aircraft),
                    FOREIGN KEY(pilotId) REFERENCES pilots(id)
                )
            """,
            "squad_members": """
                CREATE TABLE squad_members (
                    id TEXT PRIMARY KEY, pilotId TEXT, rank TEXT, fName TEXT,
                    sName TEXT, skill INTEGER, morale INTEGER, status TEXT,
                    missions INTEGER, flminutes INTEGER, bio TEXT, birthDate TEXT, evidenceDate TEXT,
                    evidenceLocation TEXT, role TEXT, medals TEXT,
                    FOREIGN KEY(pilotId) REFERENCES pilots(id)
                )
            """,
        }
        target_name = self._quote_identifier(table_name or table)
        statement = statements[table].replace(f"CREATE TABLE {table}", f"CREATE TABLE {target_name}", 1)
        cursor.execute(statement)

    def get_pilot_state(self, pilot_name: str) -> tuple[str | None, str | None]:
        return self._pilots.get_pilot_state(pilot_name)

    def get_pilot_nation_service(self, pilot_id: str) -> NationService | None:
        return self._pilots.get_nation_service(pilot_id)

    def get_slot_epoch(self, campaign_namespace: str, slot: int) -> int:
        return self._pilots.get_slot_epoch(campaign_namespace, slot)

    def list_slot_bindings(self, campaign_namespace: str) -> list[PilotSlotBinding]:
        return self._pilots.list_slot_bindings(campaign_namespace)

    def get_slot_binding(
        self, campaign_namespace: str, slot: int
    ) -> PilotSlotBinding | None:
        return self._pilots.get_slot_binding(campaign_namespace, slot)

    def release_slot_binding(self, expected: PilotSlotBinding) -> bool:
        return self._pilots.release_slot_binding(expected)

    def get_pilot_state_by_id(
        self, pilot_id: str
    ) -> tuple[str | None, str | None]:
        return self._pilots.get_pilot_state_by_id(pilot_id)

    def resolve_bound_dossier_id(
        self, name: str, campaign_namespace: str, slot: int
    ) -> str | None:
        return self._pilots.resolve_bound_dossier_id(
            name, campaign_namespace, slot
        )

    def _decode_dossier_roster_members(
        self, pilot_id: str, payload: object, version: int
    ) -> tuple[DossierWingmanState, ...]:
        if not isinstance(payload, list):
            raise ValueError("invalid roster members")
        members = []
        seen: set[str] = set()
        owned = {
            row["id"] for row in self._wingmen.get_wingmen_with_identity_by_pilot(
                pilot_id, include_retired=True
            )
        }
        for item in payload:
            if not (
                isinstance(item, list)
                and len(item) == (4 if version == 2 else 3)
                and all(isinstance(value, str) for value in item)
            ):
                raise ValueError("invalid roster member")
            member_id = item[0] if version == 2 else None
            if version == 2:
                if not member_id or member_id in seen or member_id not in owned:
                    raise ValueError("invalid roster member identity")
                seen.add(member_id)
            # Legacy names remain readable, but never acquire an ID by name.
            members.append(DossierWingmanState(*item[-3:], wingman_id=member_id))
        return tuple(members)

    def load_dossier_state(
        self, name: str, campaign_namespace: str, slot: int
    ) -> DossierState | None:
        """Load pilot, binding, and roster state inside a caller-owned transaction."""
        with self._lock:
            connection = self._get_conn()
            if not connection.in_transaction:
                raise RuntimeError(
                    "Dossier state requires a caller-owned transaction"
                )
            pilot = connection.execute(
                """
                SELECT p.id, p.status, p.rank, p.squadron,
                       binding.dossier_digest
                FROM pilot_slot_bindings AS binding
                JOIN pilots AS p ON p.id = binding.pilotId
                WHERE binding.campaign_namespace = ?
                  AND binding.slot = ? AND p.name = ?
                """,
                (campaign_namespace, slot, name),
            ).fetchone()
            if pilot is None:
                return None
            pilot_id = str(pilot[0])
            roster = connection.execute(
                "SELECT value FROM meta WHERE key = ?",
                (f"{_DOSSIER_ROSTER_META_PREFIX}{pilot_id}",),
            ).fetchone()
            candidate = None
            retired_wingman_ids: frozenset[str] = frozenset()
            version = 0
            if roster is None:
                roster_squadron = ""
                pending = True
                wingmen = tuple(
                    DossierWingmanState(
                        str(row["fName"] or ""),
                        str(row["sName"] or ""),
                        str(row["status"] or ""),
                        wingman_id=str(row["id"]),
                    )
                    for row in self.get_wingmen_with_identity_by_pilot(pilot_id)
                )
            else:
                try:
                    decoded = json.loads(str(roster[0]))
                    if isinstance(decoded, list):
                        version = 1
                        roster_squadron = ""
                        pending = True
                        decoded_wingmen = decoded
                        decoded_candidate = None
                    elif (
                        isinstance(decoded, dict)
                        and type(decoded.get("version")) is int
                        and decoded["version"] in {1, 2}
                        and isinstance(decoded.get("squadron"), str)
                        and isinstance(decoded.get("baseline_pending"), bool)
                    ):
                        version = decoded["version"]
                        roster_squadron = decoded["squadron"]
                        pending = decoded["baseline_pending"]
                        decoded_wingmen = decoded.get("wingmen")
                        decoded_candidate = decoded.get("candidate")
                        retired_wingman_ids = self._decode_retired_wingman_ids(
                            pilot_id, decoded.get("retired_wingman_ids", [])
                        )
                    else:
                        raise ValueError("invalid roster payload")
                    wingmen = self._decode_dossier_roster_members(
                        pilot_id, decoded_wingmen, version
                    )
                    if decoded_candidate is not None:
                        if not (
                            isinstance(decoded_candidate, dict)
                            and isinstance(decoded_candidate.get("squadron"), str)
                        ):
                            raise ValueError("invalid roster candidate")
                        candidate = DossierRosterCandidate(
                            decoded_candidate["squadron"],
                            self._decode_dossier_roster_members(
                                pilot_id, decoded_candidate.get("wingmen"), version
                            ),
                        )
                    active_ids = {member.wingman_id for member in wingmen}
                    if candidate is not None:
                        active_ids.update(
                            member.wingman_id for member in candidate.wingmen
                        )
                    if active_ids & retired_wingman_ids:
                        raise ValueError("retired identity in active roster")
                except (TypeError, ValueError) as error:
                    raise sqlite3.DatabaseError(
                        "Invalid persisted Dossier roster state"
                    ) from error
            return DossierState(
                pilot_id=pilot_id,
                status=str(pilot[1]) if pilot[1] is not None else None,
                rank=str(pilot[2]) if pilot[2] is not None else None,
                squadron=str(pilot[3] or ""),
                dossier_digest=(
                    str(pilot[4]) if pilot[4] is not None else None
                ),
                roster_squadron=roster_squadron,
                roster_baseline_pending=pending,
                wingmen=wingmen,
                roster_candidate=candidate,
                retired_wingman_ids=retired_wingman_ids,
                roster_metadata_present=(roster is not None),
                roster_format_version=version,
            )

    def partial_dossier_digest_recorded(self, pilot_id: str, digest: str) -> bool:
        """Whether this exact Dossier digest passed partial-roster ingestion."""
        with self._lock:
            connection = self._get_conn()
            if not connection.in_transaction:
                raise RuntimeError("Partial Dossier provenance requires a transaction")
            row = connection.execute(
                "SELECT value FROM meta WHERE key = ?",
                (f"{_DOSSIER_PARTIAL_DIGEST_PREFIX}{pilot_id}",),
            ).fetchone()
            return bool(row is not None and row[0] == digest)

    def record_partial_dossier_digest(self, pilot_id: str, digest: str) -> None:
        """Atomically bind partial-roster coverage to the accepted source digest."""
        with self._lock:
            connection = self._get_conn()
            if not connection.in_transaction:
                raise RuntimeError("Partial Dossier provenance requires a transaction")
            connection.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                (f"{_DOSSIER_PARTIAL_DIGEST_PREFIX}{pilot_id}", digest),
            )

    def companion_death_recorded(self, wingman_id: str) -> bool:
        """Whether the diary already received the death of this exact member."""
        with self._lock:
            return self._get_conn().execute(
                "SELECT 1 FROM meta WHERE key = ?",
                (f"{_COMPANION_DEATH_PREFIX}{wingman_id}",),
            ).fetchone() is not None

    def record_companion_death(self, wingman_id: str, date: str) -> None:
        """Bind one diary death to its member inside the Dossier transaction."""
        with self._lock:
            connection = self._get_conn()
            if not connection.in_transaction:
                raise RuntimeError("Companion death requires a transaction")
            connection.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                (f"{_COMPANION_DEATH_PREFIX}{wingman_id}", date),
            )

    def identityless_wingman_ids(self, pilot_id: str) -> frozenset[str]:
        """Capture historical IDs before an explicit squadron transfer."""
        with self._lock:
            if not self._get_conn().in_transaction:
                raise RuntimeError("Transfer identity scope requires a transaction")
            return self._wingmen.identityless_wingman_ids(pilot_id)

    def _decode_retired_wingman_ids(
        self, pilot_id: str, payload: object
    ) -> frozenset[str]:
        if not isinstance(payload, list) or not all(
            isinstance(member_id, str) and member_id for member_id in payload
        ):
            raise ValueError("invalid retired wingman identities")
        ids = frozenset(payload)
        if len(ids) != len(payload) or (
            ids and not ids <= self.identityless_wingman_ids(pilot_id)
        ):
            raise ValueError("invalid retired wingman identity scope")
        return ids

    def _load_retired_wingman_ids(self, pilot_id: str) -> frozenset[str]:
        """Read only the persisted retirement scope; never infer it from names."""
        connection = self._get_conn()
        if not connection.in_transaction:
            raise RuntimeError("Retired identity scope requires a transaction")
        return self._wingmen.load_retired_wingman_ids(connection, pilot_id)

    def load_resolved_dossier_roster(
        self, pilot_id: str, wingmen: Sequence[WoFFWingman]
    ) -> tuple[DossierWingmanState, ...]:
        """Read only this generation's resolved IDs and effective merged fields."""
        with self._lock:
            if not self._get_conn().in_transaction:
                raise RuntimeError(
                    "Resolved roster requires a caller-owned transaction"
                )
            stored = {row["id"]: row for row in self.get_wingmen_with_identity_by_pilot(pilot_id)}
            members = []
            seen: set[str] = set()
            for wingman in wingmen:
                if (
                    not wingman.id
                    or wingman.id in seen
                    or wingman.id not in stored
                    or wingman.pilotId != pilot_id
                ):
                    raise sqlite3.DatabaseError(
                        "Invalid resolved Dossier roster identity"
                    )
                seen.add(wingman.id)
                row = stored[wingman.id]
                members.append(
                    DossierWingmanState(
                        str(row["fName"] or ""),
                        str(row["sName"] or ""),
                        str(row["status"] or ""),
                        wingman_id=wingman.id,
                    )
                )
            return tuple(members)

    def record_dossier(
        self, pilot_id: str, pilot: WoFFPilot, wingmen: Sequence[WoFFWingman],
        decorations: Sequence[WoFFDecoration] | None = None,
    ) -> bool:
        """Keep what this Dossier stated, once per campaign date and content.

        Without ``decorations``, the Dossier said nothing of the pilot's medals. Says whether the squadron story has something new to read.
        """
        with self.transaction():
            learned = self._wingmen.learn_roles(pilot_id, wingmen)
            self._wingmen.learn_medals(pilot_id, wingmen)
            return self._dossiers.record(
                pilot_id, pilot, wingmen, self._wingmen.active_wingmen(pilot_id), decorations
            ) or learned

    def record_flight(self, mission: WoFFMission, companions: Sequence[MissionCompanion],
                      plan: FlightPlan, others: Sequence[OtherAirman] = ()) -> bool:
        """Keep who flew with the player, the other flights of the squadron and what was planned, without creating a career or a mission."""
        with self.transaction():
            return self._companions.record(mission, companions, others) and self._plans.record(mission, plan)

    def record_confirmations(self, pilot_id: str, confirmations: Sequence[WoFFClaimConfirmation]) -> None:
        """Keep when each claim of the career was confirmed."""
        self._confirmations.record(pilot_id, confirmations)

    def enlistment(self, pilot_id: str) -> tuple[str, str] | None:
        """The stored date and time of the enlistment of a career."""
        return self._service.enlistment(pilot_id)

    def enlistment_day(self, pilot_id: str) -> str:
        """The day of the enlistment that the last Dossier of a career states."""
        return self._service.enlistment_day(pilot_id)

    def record_leave(self, pilot_id: str, pilot: WoFFPilot, day_after: Callable[[str], str | None]) -> None:
        """Keep the last leave that the Dossier states, if there was one, and its end when `day_after` knows it."""
        if pilot.leaveStarted:
            self._leaves.record(pilot_id, pilot.leaveStarted, day_after)

    def keep_papers(self, pilot_id: str, number: str | None, day: str | None, biography: str,
                    kingdom: str | None = None) -> None:
        """Keep what the player wrote about his pilot, in place of what he had written."""
        self._papers.keep(pilot_id, number, day, biography, kingdom)

    def record_service(self, pilot_id: str, records: Sequence[WoFFServiceRecord]) -> bool:
        """Keep every squadron, base and aircraft that the game lists for this career, and say if they are new."""
        return self._service.record(pilot_id, records)

    def _encode_dossier_roster_members(
        self, pilot_id: str, wingmen: Sequence[DossierWingmanState]
    ) -> list[list[str]]:
        payload = [
            [w.wingman_id or "", w.first_name, w.last_name, w.status] for w in wingmen
        ]
        self._decode_dossier_roster_members(pilot_id, payload, 2)
        return sorted(payload, key=lambda item: item[0])

    def save_dossier_roster_state(
        self,
        pilot_id: str,
        squadron: str,
        wingmen: Sequence[DossierWingmanState],
        *,
        baseline_pending: bool = False,
        retired_wingman_ids: frozenset[str] = frozenset(),
    ) -> None:
        """Record a trusted roster or pending transfer baseline without deletion."""
        if not wingmen and not baseline_pending:
            return
        with self._lock:
            connection = self._get_conn()
            if not connection.in_transaction:
                raise RuntimeError(
                    "Dossier roster state requires a caller-owned transaction"
                )
            roster = self._encode_dossier_roster_members(pilot_id, wingmen)
            connection.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                (
                    f"{_DOSSIER_ROSTER_META_PREFIX}{pilot_id}",
                    json.dumps(
                        {
                            "version": 2,
                            "retired_wingman_ids": sorted(
                                self._decode_retired_wingman_ids(
                                    pilot_id, list(retired_wingman_ids)
                                )
                            ),
                            "squadron": squadron,
                            "baseline_pending": baseline_pending,
                            "wingmen": roster,
                            "candidate": None,
                        },
                        ensure_ascii=True,
                        separators=(",", ":"),
                    ),
                ),
            )

    def save_dossier_roster_candidate(
        self,
        pilot_id: str,
        trusted_squadron: str,
        trusted_wingmen: Sequence[DossierWingmanState],
        candidate_squadron: str,
        candidate_wingmen: Sequence[DossierWingmanState],
        *,
        retired_wingman_ids: frozenset[str] = frozenset(),
    ) -> None:
        """Keep the trusted roster while recording possible absences."""
        if not trusted_squadron or not candidate_squadron or not candidate_wingmen:
            raise ValueError("Dossier roster candidate requires complete context")
        with self._lock:
            connection = self._get_conn()
            if not connection.in_transaction:
                raise RuntimeError(
                    "Dossier roster candidate requires a caller-owned transaction"
                )
            trusted = self._encode_dossier_roster_members(pilot_id, trusted_wingmen)
            candidate = self._encode_dossier_roster_members(pilot_id, candidate_wingmen)
            connection.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                (
                    f"{_DOSSIER_ROSTER_META_PREFIX}{pilot_id}",
                    json.dumps(
                        {
                            "version": 2,
                            "retired_wingman_ids": sorted(
                                self._decode_retired_wingman_ids(
                                    pilot_id, list(retired_wingman_ids)
                                )
                            ),
                            "squadron": trusted_squadron,
                            "baseline_pending": False,
                            "wingmen": trusted,
                            "candidate": {
                                "squadron": candidate_squadron,
                                "wingmen": candidate,
                            },
                        },
                        ensure_ascii=True,
                        separators=(",", ":"),
                    ),
                ),
            )

    def resolve_pilot_id(
        self,
        name: str,
        source_file: str | None = None,
        campaign_namespace: str | None = None,
    ) -> str | None:
        return self._pilots.resolve_pilot_id(
            name, source_file, campaign_namespace
        )

    @overload
    def merge_and_write(
        self,
        pilot: WoFFPilot | None,
        missions: list[WoFFMission],
        victories: list[WoFFVictory],
        decorations: list[WoFFDecoration],
        wingmen: list[WoFFWingman] | None = None,
        *,
        identity: PilotIdentityEvidence | None = None,
        retired_wingman_ids: frozenset[str] = frozenset(),
        return_outcome: Literal[False] = False,
    ) -> str | None: ...

    @overload
    def merge_and_write(
        self,
        pilot: WoFFPilot | None,
        missions: list[WoFFMission],
        victories: list[WoFFVictory],
        decorations: list[WoFFDecoration],
        wingmen: list[WoFFWingman] | None = None,
        *,
        identity: PilotIdentityEvidence | None = None,
        retired_wingman_ids: frozenset[str] = frozenset(),
        return_outcome: Literal[True],
    ) -> MergeWriteOutcome | None: ...

    def merge_and_write(
        self,
        pilot: WoFFPilot | None,
        missions: list[WoFFMission],
        victories: list[WoFFVictory],
        decorations: list[WoFFDecoration],
        wingmen: list[WoFFWingman] | None = None,
        *,
        identity: PilotIdentityEvidence | None = None,
        retired_wingman_ids: frozenset[str] = frozenset(),
        return_outcome: bool = False,
    ) -> str | MergeWriteOutcome | None:
        """Merge source records and optionally expose changed mission IDs."""
        try:
            with self.transaction():
                related = [*missions, *victories, *decorations, *(wingmen or [])]
                related_pilot_ids = [item.pilotId for item in related]
                pilot_id = self._pilots.upsert_pilot(
                    pilot,
                    missions,
                    victories,
                    identity,
                    related_pilot_ids,
                )
                if not pilot_id:
                    return None
                mission_counts, victory_counts, decoration_counts = (
                    self._missions.upsert_mission(
                        pilot_id, missions, victories, decorations
                    )
                )
                added_w = self._wingmen.upsert_wingmen_batch(
                    pilot_id, wingmen, retired_wingman_ids=retired_wingman_ids
                )
                if missions:
                    log.info(
                        "Mission merge outcomes: inserted=%d updated=%d unchanged=%d",
                        mission_counts.inserted,
                        mission_counts.updated,
                        mission_counts.unchanged,
                    )
                if victories:
                    log.info(
                        "Victory merge outcomes: inserted=%d updated=%d "
                        "unchanged=%d unresolved=%d",
                        victory_counts.inserted,
                        victory_counts.updated,
                        victory_counts.unchanged,
                        victory_counts.unresolved,
                    )
                if decorations:
                    log.info(
                        "Decoration merge outcomes: inserted=%d updated=%d "
                        "unchanged=%d unresolved=%d",
                        decoration_counts.inserted,
                        decoration_counts.updated,
                        decoration_counts.unchanged,
                        decoration_counts.unresolved,
                    )
                if (
                    victory_counts.inserted
                    or decoration_counts.inserted
                    or added_w
                ):
                    log.info(
                        f"  + {victory_counts.inserted} victories, "
                        f"{decoration_counts.inserted} decorations, "
                        f"{added_w} wingmen inserted."
                    )
                self._get_conn().execute(
                    "INSERT OR REPLACE INTO meta (key, value) VALUES ('last_updated', ?)",
                    (datetime.now().isoformat(),)
                )
                if return_outcome:
                    return MergeWriteOutcome(
                        pilot_id,
                        mission_counts.updated_mission_ids,
                        mission_counts.inserted_mission_ids,
                        mission_counts.linked_victory_ids,
                        mission_counts.corrected_from,
                    )
                return pilot_id
        except sqlite3.IntegrityError as e:
            log.error(f"Database integrity error: {e}")
            return None
        except (PilotIdentityError, WingmanIdentityResolutionError):
            # The application boundary emits one sanitized identity diagnostic.
            # Do not duplicate it here with a traceback.
            raise
        except sqlite3.Error:
            # The application boundary classifies and reports SQLite failures.
            raise
        except Exception:
            log.exception("Could not write to the database")
            raise

    def get_pilot_id_by_name(self, pilot_name: str) -> str | None:
        return self._pilots.get_pilot_id_by_name(pilot_name)

    def get_wingmen_by_pilot(self, pilot_id: str) -> list[dict]:
        return self._wingmen.get_wingmen_by_pilot(pilot_id)

    def get_wingmen_with_identity_by_pilot(self, pilot_id: str) -> list[dict]:
        return self._wingmen.get_wingmen_with_identity_by_pilot(pilot_id)

    def get_mission_and_history(
        self, pilot_identifier: str, mission_id: str
    ) -> tuple[dict | None, dict | None, list[dict]]:
        return self._pilots.get_mission_and_history(pilot_identifier, mission_id)

    def get_mission_id_by_natural_key(
        self, pilot_id: str, mission: WoFFMission
    ) -> str | None:
        """Return the persisted ID selected by the mission natural key."""
        return self._missions.get_id_by_natural_key(pilot_id, mission)

    def get_missions_by_ids(
        self, pilot_id: str, mission_ids: Collection[str]
    ) -> list[dict]:
        return self._missions.get_missions_by_ids(pilot_id, mission_ids)

    def get_mission_victories(self, pilot_id: str, mission_id: str) -> list[dict]:
        return self._missions.get_mission_victories(pilot_id, mission_id)

    def get_missions_of_victories(
        self, pilot_id: str, victory_ids: Collection[str]
    ) -> list[str]:
        return self._missions.get_missions_of_victories(pilot_id, victory_ids)

    def replace_mission_diary_text(
        self, pilot_id: str, mission_id: str, expected: str, narrative: str
    ) -> bool:
        return self._rpg.replace_mission_diary_text(
            pilot_id, mission_id, expected, narrative
        )

    def mission_has_diary(self, pilot_id: str, mission_id: str) -> bool:
        return self._rpg.mission_has_diary(pilot_id, mission_id)

    def get_pilot_game_date(self, pilot_id: str) -> str | None:
        return self._pilots.get_pilot_game_date(pilot_id)

    def update_pilot_rpg_stats(
        self, pilot_id: str, fatigue: int, morale: int, stress: int
    ) -> None:
        return self._rpg.update_pilot_rpg_stats(pilot_id, fatigue, morale, stress)

    def save_diary_entry(
        self,
        pilot_id: str,
        mission_id: str | None,
        entry_date: str,
        narrative: str,
        *,
        replace_existing: bool = False,
    ) -> bool:
        return self._rpg.save_diary_entry(
            pilot_id,
            mission_id,
            entry_date,
            narrative,
            replace_existing=replace_existing,
        )

    def get_wingman_personality(self, wingman_id: str) -> dict | None:
        return self._wingmen.get_wingman_personality(wingman_id)

    def save_wingman_personality(
        self, wingman_id: str, pilot_id: str, personality: dict
    ) -> bool:
        return self._wingmen.save_wingman_personality(wingman_id, pilot_id, personality)

    def save_wingman_memory(
        self, wingman_id: str, event_type: str, event_date: str,
        description: str, impact_morale: int = 0, impact_stress: int = 0
    ) -> bool:
        return self._wingmen.save_wingman_memory(
            wingman_id, event_type, event_date, description, impact_morale, impact_stress
        )
