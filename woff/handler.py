#!/usr/bin/env python3
"""
Módulo de Eventos e Processamento (handler.py)
══════════════════════════════════════════════════════════════════
Implementa o padrão Pipeline para desacoplar a escuta de ficheiros
do processamento de domínio (Parse, DB, RPG).
══════════════════════════════════════════════════════════════════
"""

from __future__ import annotations

import logging
import ntpath
import os
import sqlite3
import stat
import threading
import time
import weakref
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import AbstractContextManager, contextmanager, nullcontext
from dataclasses import replace
from functools import partial
from typing import Any

from watchdog.events import FileSystemEventHandler

from .campaign_engine import CampaignEngine
from .campaign_namespace import (
    CampaignNamespaceError,
    CampaignNamespaceResolver,
    campaign_namespace_label,
    canonical_windows_path,
)
from .config import SUPPORTED_WATCHED_EXTENSIONS
from .database import (
    SQLITE_BUSY_TIMEOUT_SECONDS,
    DatabaseManager,
    MergeWriteOutcome,
)
from .discovery import is_preview_allowed
from .identity import (
    PilotIdentityError,
    PilotIdentityEvidence,
    PilotIdentityKind,
    PilotIdentityRejected,
    PilotIdentityUnavailable,
    PilotSlotBinding,
    WingmanIdentityResolutionError,
    dossier_source_name,
    is_dossier_source,
    pilot_slot,
)
from .ingestion.outcome import (
    PersistenceRetryPolicy,
    ProcessingOutcome,
    ProcessingReason,
    ProcessingStatus,
    VerifiedProcessingInput,
    classify_transient_sqlite_error,
    is_storage_failure,
)
from .ingestion.scheduler import EventScheduler
from .ingestion.snapshot import (
    FileGeneration,
    SnapshotFailure,
    StableFileSnapshot,
    StableSnapshotReader,
    digest_expected_bytes,
)
from .ingestion.vacancy import (
    DossierVacancyGuard,
    UnsettledInventoryError,
    VacancyState,
)
from .normalization import canonical_mission_order_key
from .parsers.campaign_log import day_after, runs_beside
from .parsers.dossier_parser import DossierValidationStatus, WoFFDossierParser
from .parsers.mission_log_parser import WoFFMissionLogParser
from .parsers.mission_weather import weather_of_flight
from .parsers.pilot_data_parser import WoFFPilotDataParser
from .parsers.xml_parser import WoFFXMLParser
from .repositories.service_records import enlistment_of

log = logging.getLogger("WoFFWatch")


class _MissionDerivedWriteRejected(Exception):
    pass


def _safe_filename(path: str) -> str:
    """Return only the final component for native or Windows-style paths."""
    return ntpath.basename(path.replace("/", "\\"))


def _requires_dependent_identity(source_name: str) -> bool:
    filename = _safe_filename(source_name).lower()
    return (
        pilot_slot(source_name) is not None
        and "dossier" not in filename
        and filename != "mission.log"
    )


def _mission_order_key(mission):
    return canonical_mission_order_key(
        mission.date,
        mission.time,
        (
            mission.missionType,
            mission.aircraft,
            mission.sector,
            mission.source_file,
            mission.id,
        ),
    )


def get_latest_mission(parser):
    """Return the newest valid mission under the canonical temporal contract.

    Parser mission lists preserve source order, which may be chronological from
    oldest to newest. Known times outrank missing times on the same date, and
    semantic fields provide a stable final tie-breaker.
    """
    candidates = []
    for mission in parser.missions:
        order_key = _mission_order_key(mission)
        if order_key is not None:
            candidates.append((order_key, mission))
    if not candidates:
        return None
    return max(candidates, key=lambda item: item[0])[1]


def get_latest_mission_id(parser):
    """Return the deterministic latest valid mission ID, if one exists."""
    latest = get_latest_mission(parser)
    return latest.id if latest is not None else None


class FileStabilityGuard(StableSnapshotReader):
    """Compatibility name for the generation-verifying snapshot reader."""


class _PilotSourceUnsettled(PilotIdentityRejected):
    """The verified bytes became stale before COMMIT; read the source again."""


class _DossierImportRejected(Exception):
    """Roll back a domain-rejected Dossier import with its typed reason."""


# Total attempts for one admitted source that changes while being imported.
_SOURCE_SETTLE_ATTEMPTS = 3
_SOURCE_SETTLE_DELAY_SECONDS = 0.05


class FileProcessor:
    """
    Pipeline de processamento de ficheiros.
    Desacopla a lógica de negócio do event handler do watchdog.
    """

    def __init__(
        self,
        db_manager: DatabaseManager,
        campaign_engine: CampaignEngine,
        discovery=None,
        stability_timeout: float = 3.0,
        stability_interval: float = 0.15,
        watch_roots: Sequence[str] | None = None,
    ):
        self.db_manager = db_manager
        self.campaign_engine = campaign_engine
        self.discovery = discovery
        self.guard = FileStabilityGuard(timeout=stability_timeout, interval=stability_interval)
        self.vacancy_guard = DossierVacancyGuard(stability_timeout, stability_interval)
        self.vacancy_retry_policy = PersistenceRetryPolicy()
        self._retry_sleep = time.sleep
        self._campaign_namespaces = CampaignNamespaceResolver(watch_roots)
        self._slot_locks: weakref.WeakValueDictionary[tuple[str, int], Any] = (
            weakref.WeakValueDictionary()
        )
        self._slot_locks_guard = threading.Lock()
        # The scheduler reserves one admission slot for each unpersisted proof.
        # Keep it namespace-keyed as well, so sibling sources and path moves
        # cannot bypass a confirmed boundary while SQLite is unavailable.
        self._confirmed_vacancies: dict[tuple[str, int], PilotSlotBinding] = {}
        # One token per path whose latest attempt hit an unavailable database.
        self._storage_failures: dict[str, object] = {}
        # Optional handler-owned filesystem safety fence for production observers.
        # Direct FileProcessor users retain the previous standalone contract.
        self._source_commit_guard: Callable[..., None] | None = None
        self._source_commit_fence: Callable[..., AbstractContextManager[None]] | None = None
        self._source_unsettled: Callable[[], None] | None = None

    def _until_settled(
        self, path: str, attempt: Callable[[], ProcessingOutcome]
    ) -> ProcessingOutcome:
        """Discard stale attempts and reread, within a fixed attempt budget.

        Every discarded attempt has already rolled back. An exhausted budget
        is reported as an incomplete inventory, never as accepted data.
        """
        key = canonical_windows_path(path)
        earlier_failure = self._storage_failures.get(key)
        for remaining in range(_SOURCE_SETTLE_ATTEMPTS - 1, -1, -1):
            try:
                outcome = attempt()
                if (
                    self._storage_failures.get(key) is earlier_failure
                    and outcome.reason is not ProcessingReason.RETRY_TERMINATED
                ):
                    self._storage_failures.pop(key, None)
                return outcome
            except sqlite3.Error as error:
                self._note_storage_failure(path, error)
                raise
            except _PilotSourceUnsettled as error:
                if not remaining:
                    if self._source_unsettled is not None:
                        self._source_unsettled()
                    return self._identity_rejection(path, error)
                log.debug("Pilot source changed during import; rereading.")
                self._retry_sleep(_SOURCE_SETTLE_DELAY_SECONDS)
        raise AssertionError("unreachable")

    def _note_storage_failure(self, path: str, error: BaseException) -> None:
        """Remember that the latest attempt for ``path`` could not be stored."""
        if is_storage_failure(error):
            self._storage_failures[canonical_windows_path(path)] = object()

    def has_unstored_work(self, paths: Iterable[str]) -> bool:
        """Report sources or confirmed vacancies the database did not accept."""
        if any(canonical_windows_path(path) in self._storage_failures for path in paths):
            return True
        return any(
            self.db_manager.get_slot_binding(*key) == binding
            for key, binding in list(self._confirmed_vacancies.items())
        )

    def _transaction_commit_fence(
        self, snapshot: StableFileSnapshot | None, verify_generation: bool
    ) -> Callable[[], AbstractContextManager[None]] | None:
        """Bind one source's proof to its actual outer SQLite COMMIT."""
        fence = self._source_commit_fence
        if fence is None or snapshot is None:
            return None

        def apply() -> AbstractContextManager[None]:
            return fence(snapshot.path, snapshot, verify_generation=verify_generation)

        return apply

    def _slot_lock(self, path: str):
        if pilot_slot(path) is None:
            return nullcontext()
        try:
            key = self._dependent_binding_key(path, _safe_filename(path))
        except PilotIdentityError:
            return nullcontext()
        with self._slot_locks_guard:
            lock = self._slot_locks.get(key)
            if lock is None:
                lock = threading.RLock()
                self._slot_locks[key] = lock
            return lock

    def vacancy_pending(self, binding: PilotSlotBinding) -> bool:
        """Nonblocking scheduler check for a retained, unpersisted boundary."""
        return self._confirmed_vacancies.get(
            (binding.campaign_namespace, binding.slot)
        ) == binding

    def process(
        self,
        path: str,
        event_type: str,
        previous_generation: FileGeneration | None | ProcessingOutcome = None,
    ) -> ProcessingOutcome:
        # Serialize one logical slot, not every root or all workers. This also
        # covers Dossier aliases in different subdirectories of the same root.
        with self._slot_lock(path):
            return self._until_settled(
                path, lambda: self._process(path, event_type, previous_generation)
            )

    def _process(
        self,
        path: str,
        event_type: str,
        previous_generation: FileGeneration | None | ProcessingOutcome = None,
    ) -> ProcessingOutcome:
        """Process one path and return an explicit acknowledgement contract."""
        try:
            confirmed_vacancy = (
                previous_generation.confirmed_vacancy
                if isinstance(previous_generation, ProcessingOutcome) else None
            )
            if pilot_slot(path) is not None:
                key = self._dependent_binding_key(path, _safe_filename(path))
                confirmed_vacancy = self._confirmed_vacancies.get(key, confirmed_vacancy)
            if confirmed_vacancy is not None or (is_dossier_source(path) and (
                event_type in {"deleted", "moved-away", "initial-vacancy"}
            )):
                vacancy = self._reconcile_vacancy(path, confirmed_vacancy)
                if vacancy is not None:
                    if (vacancy.confirmed_vacancy is not None
                            and _requires_dependent_identity(path)):
                        # Fresh dependent bytes observed after the boundary
                        # belong to the next epoch, but cannot write before the
                        # vacancy and the next Dossier both commit.
                        snapshot = self.guard.acquire(path)
                        next_epoch = self.db_manager.get_slot_epoch(
                            *self._dependent_binding_key(path, snapshot.name)
                        ) + 1
                        return self._dependency_pending(
                            VerifiedProcessingInput(snapshot, slot_epoch=next_epoch)
                        )
                    return vacancy
            previous_outcome = (
                previous_generation
                if isinstance(previous_generation, ProcessingOutcome)
                else None
            )
            if isinstance(previous_generation, ProcessingOutcome):
                previous_generation = (
                    previous_generation.generation
                    if (
                        previous_generation.status
                        is ProcessingStatus.TRANSIENT_FAILURE
                        or previous_generation.reason
                        is ProcessingReason.RETRY_TERMINATED
                    )
                    else previous_generation.acknowledged_generation
                )
            ext = os.path.splitext(path)[1].lower()
            if ext in {".txt", ".log"} and not is_preview_allowed(path):
                log.debug("Unsupported WoFF filename ignored: %s", _safe_filename(path))
                return ProcessingOutcome.permanent(
                    ProcessingReason.UNSUPPORTED_SOURCE
                )
            snapshot = self.guard.acquire(path)
            if snapshot.generation == previous_generation:
                if (
                    previous_outcome is not None
                    and (
                        previous_outcome.status
                        is ProcessingStatus.TRANSIENT_FAILURE
                        or previous_outcome.reason
                        is ProcessingReason.RETRY_TERMINATED
                    )
                ):
                    log.debug(
                        "Terminal retry generation already considered: %s",
                        _safe_filename(path),
                    )
                    return ProcessingOutcome.permanent(
                        ProcessingReason.RETRY_TERMINATED
                    )
                log.debug("Snapshot generation already processed: %s", _safe_filename(path))
                return ProcessingOutcome.unchanged(
                    snapshot.generation,
                    self._resolved_dependency(snapshot),
                )

            slot_epoch = None
            if pilot_slot(path) is not None:
                slot_epoch = self.db_manager.get_slot_epoch(
                    *self._dependent_binding_key(path, snapshot.name)
                )
            try:
                retry_input = self._verified_processing_input(path, snapshot, slot_epoch)
            except SnapshotFailure:
                if not _requires_dependent_identity(snapshot.name):
                    raise
                retry_input = VerifiedProcessingInput(snapshot, slot_epoch=slot_epoch)
                return self._dependency_pending(retry_input)
            return self._process_verified(
                retry_input, event_type, record_discovery=True
            )

        except SnapshotFailure as failure:
            log.warning(
                "Snapshot rejected: source=%s state=%s attempts=%d",
                _safe_filename(path), failure.kind.value, failure.attempts,
            )
            return ProcessingOutcome.permanent(
                ProcessingReason.SNAPSHOT_REJECTED
            )
        except _PilotSourceUnsettled:
            raise
        except PilotIdentityError as error:
            return self._identity_rejection(path, error)
        except Exception as error:
            self._note_storage_failure(path, error)
            log.exception("Processing pipeline error for %s", _safe_filename(path))
            return ProcessingOutcome.permanent(
                ProcessingReason.UNEXPECTED_ERROR
            )

    def _reconcile_vacancy(
        self, path: str, confirmed: PilotSlotBinding | None = None
    ) -> ProcessingOutcome | None:
        namespace, slot = self._dependent_binding_key(path, _safe_filename(path))
        root = self._campaign_namespaces.root_for(path)
        if confirmed is not None and (confirmed.campaign_namespace, confirmed.slot) != (
            namespace, slot
        ):
            raise PilotIdentityRejected("vacancy-binding-key-mismatch", slot)
        expected = confirmed or self.db_manager.get_slot_binding(namespace, slot)
        if expected is None:
            return (
                None if os.path.exists(path)
                else ProcessingOutcome.reconciled(ProcessingReason.SLOT_UNCHANGED)
            )
        if confirmed is None:
            observation = self.vacancy_guard.confirm(root, slot)
            if observation.state is VacancyState.PRESENT:
                return None if os.path.exists(path) else ProcessingOutcome.reconciled(
                    ProcessingReason.SLOT_UNCHANGED
                )
            if observation.state is VacancyState.DEFERRED:
                return self._vacancy_deferred(namespace, slot)

        # Once the full window proves absence, later arrival is a new career
        # boundary even if persistence was busy. Never cancel this proof merely
        # because a Dossier reappears while the transaction is retried.
        self._confirmed_vacancies[(namespace, slot)] = expected

        policy = self.vacancy_retry_policy
        for attempt in range(1, policy.max_attempts + 1):
            try:
                with self.db_manager.transaction(immediate=True):
                    if self.db_manager.get_slot_binding(namespace, slot) != expected:
                        self._confirmed_vacancies.pop((namespace, slot), None)
                        return None if os.path.exists(path) else ProcessingOutcome.reconciled(
                            ProcessingReason.SLOT_UNCHANGED
                        )
                    released = self.db_manager.release_slot_binding(expected)
                self._confirmed_vacancies.pop((namespace, slot), None)
                if released:
                    log.info(
                        "Dossier vacancy confirmed: namespace=%s slot=%d",
                        campaign_namespace_label(namespace), slot,
                    )
                    return None if os.path.exists(path) else ProcessingOutcome.reconciled(
                        ProcessingReason.SLOT_VACANT
                    )
                return ProcessingOutcome.reconciled(ProcessingReason.SLOT_UNCHANGED)
            except Exception as error:  # noqa: BLE001 - classified below; the vacancy is deferred
                reason = classify_transient_sqlite_error(error)
                log.warning(
                    "Vacancy persistence deferred: namespace=%s slot=%d "
                    "category=%s attempts=%d",
                    campaign_namespace_label(namespace), slot,
                    (reason or ProcessingReason.SQLITE_PERMANENT).value, attempt,
                )
                if reason is None or attempt == policy.max_attempts:
                    return self._vacancy_deferred(namespace, slot, expected)
                self._retry_sleep(policy.delay_after_failure(attempt))
        return self._vacancy_deferred(namespace, slot, expected)

    @staticmethod
    def _vacancy_deferred(
        namespace: str, slot: int, confirmed: PilotSlotBinding | None = None
    ) -> ProcessingOutcome:
        log.warning(
            "Dossier vacancy deferred: namespace=%s slot=%d "
            "category=%s",
            campaign_namespace_label(namespace), slot,
            "persistence-pending" if confirmed is not None else "unconfirmed-absence",
        )
        return ProcessingOutcome.reconciled(ProcessingReason.VACANCY_DEFERRED, confirmed)

    def replay(
        self, outcome: ProcessingOutcome, event_type: str
    ) -> ProcessingOutcome:
        """Replay the exact retained bytes and identity after SQLite recovery."""
        if (
            outcome.status is not ProcessingStatus.TRANSIENT_FAILURE
            or outcome.retry_input is None
        ):
            raise ValueError("only a transient processing outcome can be replayed")
        retained = outcome.retry_input
        with self._slot_lock(retained.snapshot.path):
            return self._until_settled(
                retained.snapshot.path,
                lambda: self._process_verified(
                    retained, event_type, record_discovery=False
                ),
            )

    def replay_dependency(
        self, outcome: ProcessingOutcome, event_type: str
    ) -> ProcessingOutcome:
        if outcome.retry_input is None:
            raise ValueError("only a pending dependency can be replayed")
        path = outcome.retry_input.snapshot.path
        with self._slot_lock(path):
            return self._until_settled(
                path, lambda: self._replay_dependency(outcome, event_type)
            )

    def _replay_dependency(
        self, outcome: ProcessingOutcome, event_type: str
    ) -> ProcessingOutcome:
        """Replay retained source bytes after its Dossier dependency changes."""
        if (
            outcome.status is not ProcessingStatus.DEPENDENCY_PENDING
            or outcome.retry_input is None
        ):
            raise ValueError("only a pending dependency can be replayed")
        retained = outcome.retry_input
        snapshot = retained.snapshot
        try:
            identity = self._dependent_identity(
                snapshot.path, snapshot.name, retained.slot_epoch
            )
        except SnapshotFailure:
            return self._dependency_pending(retained)
        except PilotIdentityError as error:
            return self._identity_rejection(snapshot.path, error)
        return self._process_verified(
            VerifiedProcessingInput(snapshot, identity, retained.slot_epoch),
            event_type,
            record_discovery=False,
        )

    def _verified_processing_input(
        self, path: str, snapshot: StableFileSnapshot, slot_epoch: int | None = None
    ) -> VerifiedProcessingInput:
        source_name = snapshot.name
        dependent_identity = None
        if _requires_dependent_identity(source_name):
            dependent_identity = self._dependent_identity(path, source_name, slot_epoch)
        return VerifiedProcessingInput(snapshot, dependent_identity, slot_epoch)

    def _process_verified(
        self,
        retry_input: VerifiedProcessingInput,
        event_type: str,
        *,
        record_discovery: bool,
    ) -> ProcessingOutcome:
        snapshot = retry_input.snapshot
        path = snapshot.path
        try:
            if pilot_slot(path) is not None:
                key = self._dependent_binding_key(path, snapshot.name)
                if key in self._confirmed_vacancies:
                    return self._identity_rejection(
                        path, PilotIdentityRejected("vacancy-persistence-pending", key[1])
                    )
            if record_discovery and self.discovery and os.path.exists(path):
                self.discovery.log_file(path, event_type)

            ext = os.path.splitext(path)[1].lower()
            filename = _safe_filename(path).lower()
            if ext == ".xml":
                rejection = self._process_xml(path, snapshot)
            elif ext in SUPPORTED_WATCHED_EXTENSIONS:
                # The pilot-family commit fence lives inside the actual
                # SQLite write transactions, which include every
                # mission-derived diary and RPG write.
                if self._source_commit_guard is not None:
                    rejection = self._process_text(
                        path, filename, snapshot,
                        dependent_identity=retry_input.dependent_identity,
                        slot_epoch=retry_input.slot_epoch,
                        verify_generation=record_discovery,
                    )
                else:
                    rejection = self._process_text(
                        path, filename, snapshot,
                        dependent_identity=retry_input.dependent_identity,
                        slot_epoch=retry_input.slot_epoch,
                    )
            else:
                return ProcessingOutcome.permanent(
                    ProcessingReason.UNSUPPORTED_SOURCE
                )
            if rejection is None:
                return ProcessingOutcome.success(
                    snapshot.generation,
                    self._resolved_dependency(snapshot),
                )
            return ProcessingOutcome.permanent(rejection)
        except PilotIdentityUnavailable:
            return self._dependency_pending(retry_input)
        except _PilotSourceUnsettled:
            raise
        except PilotIdentityError as error:
            return self._identity_rejection(path, error)
        except WingmanIdentityResolutionError as error:
            log.warning(
                "Wingman identity rejected: category=%s reason=%s",
                error.kind.value,
                error.reason,
            )
            return ProcessingOutcome.permanent(ProcessingReason.IDENTITY_REJECTED)
        except sqlite3.Error as error:
            self._note_storage_failure(path, error)
            reason = classify_transient_sqlite_error(error)
            if reason is not None:
                log.warning(
                    "Transient persistence failure retained: source=%s category=%s",
                    _safe_filename(path),
                    reason.value,
                )
                return ProcessingOutcome.transient(retry_input, reason)
            log.error(
                "Persistence rejected: source=%s category=%s",
                _safe_filename(path),
                ProcessingReason.SQLITE_PERMANENT.value,
            )
            return ProcessingOutcome.permanent(
                ProcessingReason.SQLITE_PERMANENT
            )
        except Exception as error:
            self._note_storage_failure(path, error)
            log.exception(
                "Processing pipeline error for %s", _safe_filename(path)
            )
            return ProcessingOutcome.permanent(
                ProcessingReason.UNEXPECTED_ERROR
            )

    def _dependency_pending(
        self, retry_input: VerifiedProcessingInput
    ) -> ProcessingOutcome:
        identity = retry_input.dependent_identity
        dependency_key = (
            identity.binding_key
            if identity is not None
            else self._dependent_binding_key(
                retry_input.snapshot.path,
                retry_input.snapshot.name,
            )
        )
        log.info(
            "Pilot identity dependency retained: source=%s slot=%d",
            _safe_filename(retry_input.snapshot.path),
            dependency_key[1],
        )
        return ProcessingOutcome.dependency_pending(
            retry_input, dependency_key
        )

    @staticmethod
    def _identity_rejection(
        path: str, error: PilotIdentityError
    ) -> ProcessingOutcome:
        log.warning(
            "Pilot identity rejected: source=%s category=%s slot=%s",
            _safe_filename(path),
            error.reason,
            error.slot or "none",
        )
        return ProcessingOutcome.permanent(ProcessingReason.IDENTITY_REJECTED)

    @staticmethod
    def _parser_input(path: str, snapshot: StableFileSnapshot | None) -> tuple[bytes, str]:
        if snapshot is not None:
            return snapshot.data, snapshot.name
        with open(path, "rb") as source:
            return source.read(), os.path.basename(path)

    def _dossier_identity(
        self,
        snapshot: StableFileSnapshot | None,
        slot_epoch: int | None = None,
    ) -> PilotIdentityEvidence:
        if snapshot is None:
            raise PilotIdentityRejected("missing-stable-snapshot")
        slot = pilot_slot(snapshot.name)
        if slot is None:
            raise PilotIdentityRejected("invalid-slot-source")
        try:
            campaign_namespace = self._campaign_namespaces.namespace_for(
                snapshot.path
            )
        except CampaignNamespaceError as error:
            raise PilotIdentityRejected(str(error), slot) from error
        return PilotIdentityEvidence(
            PilotIdentityKind.DOSSIER,
            slot,
            snapshot.generation.digest,
            campaign_namespace,
            slot_epoch,
        )

    def _resolved_dependency(
        self, snapshot: StableFileSnapshot
    ) -> tuple[str, int] | None:
        slot = pilot_slot(snapshot.name)
        if (
            slot is None
            or snapshot.name.lower() != dossier_source_name(slot).lower()
        ):
            return None
        return self._dossier_identity(snapshot).binding_key

    def _merge_and_process_latest_mission(
        self,
        parser: Any,
        identity: PilotIdentityEvidence,
        *,
        source_snapshot: StableFileSnapshot | None = None,
        verify_generation: bool = True,
    ) -> str | None:
        """Commit one source's missions together with their derived state.

        Every newly stored mission gets its diary entry, and the latest one
        also refreshes the RPG state, inside the mission transaction. Any
        failure rolls back the whole source, so a mission can never remain
        without its diary; the unacknowledged source file is the retry input.
        """
        latest_mission = get_latest_mission(parser)
        try:
            with self.db_manager.transaction(
                immediate=True,
                commit_fence=self._transaction_commit_fence(
                    source_snapshot, verify_generation
                )
            ):
                guard = self._source_commit_guard
                if guard is not None and source_snapshot is not None:
                    guard(
                        source_snapshot.path, source_snapshot,
                        verify_generation=verify_generation,
                    )
                merge_result = self.db_manager.merge_and_write(
                    pilot=parser.pilot,
                    missions=parser.missions,
                    victories=parser.victories,
                    decorations=getattr(parser, "decorations", []),
                    identity=identity,
                    return_outcome=True,
                )
                if not merge_result:
                    raise _MissionDerivedWriteRejected
                if isinstance(merge_result, MergeWriteOutcome):
                    pilot_id = merge_result.pilot_id
                    updated_mission_ids = merge_result.updated_mission_ids
                    inserted_mission_ids = merge_result.inserted_mission_ids
                    linked_victory_ids = merge_result.linked_victory_ids
                    corrected_from = merge_result.corrected_from
                else:
                    pilot_id = merge_result
                    updated_mission_ids = frozenset()
                    inserted_mission_ids = frozenset()
                    linked_victory_ids = frozenset()
                    corrected_from = {}

                if latest_mission is not None:
                    mission_id = self.db_manager.get_mission_id_by_natural_key(
                        pilot_id, latest_mission
                    )
                    if not mission_id:
                        raise _MissionDerivedWriteRejected
                    self._write_mission_derived_state(
                        pilot_id,
                        mission_id,
                        inserted_mission_ids,
                        refreshed=mission_id in updated_mission_ids,
                        before=corrected_from.get(mission_id),
                        linked_victory_ids=linked_victory_ids,
                    )
                if linked_victory_ids:
                    self.campaign_engine.refresh_claim_diaries(
                        pilot_id, linked_victory_ids
                    )
                if isinstance(parser, WoFFPilotDataParser):
                    self.db_manager.record_confirmations(pilot_id, parser.confirmations)
                    posted = self.db_manager.record_service(pilot_id, parser.service_records)
                    self.campaign_engine.rpg.read_pilot_file(pilot_id, parser, posted=posted)
                if guard is not None and source_snapshot is not None:
                    guard(
                        source_snapshot.path, source_snapshot,
                        verify_generation=verify_generation,
                    )
        except _MissionDerivedWriteRejected:
            log.error(
                "Mission import rolled back: category=%s",
                ProcessingReason.PERSISTENCE_REJECTED.value,
            )
            return None
        return pilot_id

    def _write_mission_derived_state(
        self,
        pilot_id: str,
        latest_mission_id: str,
        inserted_mission_ids: frozenset[str],
        *,
        refreshed: bool,
        before: Mapping[str, Any] | None = None,
        linked_victory_ids: frozenset[str] = frozenset(),
    ) -> None:
        """Derive diary and RPG state inside the caller's mission transaction."""
        earlier = inserted_mission_ids - {latest_mission_id}
        if earlier and self.campaign_engine.record_mission_diaries(
            pilot_id, earlier
        ) is not True:
            raise _MissionDerivedWriteRejected
        if refreshed:
            derived_result = self.campaign_engine.process_mission_end(
                pilot_id, latest_mission_id, replace_existing_diary=True,
                before=before, linked_victory_ids=linked_victory_ids,
            )
        elif self.db_manager.mission_has_diary(pilot_id, latest_mission_id):
            # An unchanged replay is already complete, not a rejected write.
            return
        else:
            derived_result = self.campaign_engine.process_mission_end(
                pilot_id, latest_mission_id
            )
        if derived_result is not True:
            raise _MissionDerivedWriteRejected

    def _dependent_identity(
        self, path: str, source_name: str, slot_epoch: int | None = None
    ) -> PilotIdentityEvidence:
        campaign_namespace, slot = self._dependent_binding_key(
            path, source_name
        )
        dossier_path = os.path.join(
            os.path.dirname(path), dossier_source_name(slot)
        )
        dossier = self.guard.acquire(dossier_path)
        return PilotIdentityEvidence(
            PilotIdentityKind.SLOT_DEPENDENT,
            slot,
            dossier.generation.digest,
            campaign_namespace,
            slot_epoch,
        )

    def _dependent_binding_key(
        self, path: str, source_name: str
    ) -> tuple[str, int]:
        slot = pilot_slot(source_name)
        if slot is None:
            raise PilotIdentityRejected("invalid-slot-source")
        try:
            campaign_namespace = self._campaign_namespaces.namespace_for(path)
        except CampaignNamespaceError as error:
            raise PilotIdentityRejected(str(error), slot) from error
        return campaign_namespace, slot

    def dependency_key_for_path(
        self, path: str
    ) -> tuple[str, int] | None:
        """Return a logical slot key without reading mutable source bytes."""
        source_name = _safe_filename(path)
        if pilot_slot(source_name) is None:
            return None
        try:
            return self._dependent_binding_key(path, source_name)
        except PilotIdentityError:
            return None

    def vacancy_paths_for_directory(self, path: str) -> list[str]:
        """Return bounded synthetic Dossier paths for one affected namespace."""
        try:
            namespace = self._campaign_namespaces.namespace_for(path)
            root = self._campaign_namespaces.root_for(path)
        except CampaignNamespaceError:
            return []
        return [
            os.path.join(root, dossier_source_name(binding.slot))
            for binding in self.db_manager.list_slot_bindings(namespace)
        ]

    def _process_xml(
        self, path: str, snapshot: StableFileSnapshot | None = None
    ) -> ProcessingReason | None:
        parser = WoFFXMLParser()
        data, name = self._parser_input(path, snapshot)
        if parser.parse_bytes(data, name):
            real_pilot_id = self._merge_and_process_latest_mission(
                parser,
                PilotIdentityEvidence(PilotIdentityKind.UNRESOLVED),
            )
            return (
                None
                if real_pilot_id
                else ProcessingReason.PERSISTENCE_REJECTED
            )
        return ProcessingReason.PARSER_REJECTED

    def _other_enlistment(
        self, path: str, slot_key: tuple[str, int], parser: WoFFPilotDataParser | None = None
    ) -> tuple[PilotSlotBinding, str, str] | None:
        """The career of the slot, its enlistment day and the one in PilotSquads, when these differ.

        The first record of PilotSquads keeps the date and time of the enlistment for the
        whole career. The game writes the file before the Dossier, so a new Dossier finds
        its own. No file, or one that can't be read whole, proves nothing.
        """
        binding = self.db_manager.get_slot_binding(*slot_key)
        stored = self.db_manager.enlistment(binding.pilot_id) if binding is not None else None
        if binding is None or stored is None:
            return None
        found = (self._enlistment_on_disk(path, slot_key[1]) if parser is None
                 else enlistment_of(parser.service_records))
        return (binding, stored[0], found[0]) if found is not None and found != stored else None

    def _enlistment_on_disk(self, path: str, slot: int) -> tuple[str, str] | None:
        """The enlistment in the PilotSquads beside this file."""
        source = os.path.join(os.path.dirname(path), f"Pilot{slot}Squads.txt")
        snapshot = None
        for remaining in range(_SOURCE_SETTLE_ATTEMPTS - 1, -1, -1):
            try:
                if not os.path.getsize(source):
                    return None
                snapshot = self.guard.acquire(source)
                break
            except FileNotFoundError:
                return None
            except (OSError, SnapshotFailure):
                # The game may hold the file for a moment. If it stays so, the import goes on without it.
                if remaining:
                    self._retry_sleep(_SOURCE_SETTLE_DELAY_SECONDS)
        if snapshot is None:
            return None
        parser = WoFFPilotDataParser()
        if not parser.parse_bytes(snapshot.data, snapshot.name) or not getattr(parser, "is_complete", True):
            return None
        return enlistment_of(getattr(parser, "service_records", ()))

    def _process_text(
        self,
        path: str,
        fname: str,
        snapshot: StableFileSnapshot | None = None,
        *,
        dependent_identity: PilotIdentityEvidence | None = None,
        slot_epoch: int | None = None,
        verify_generation: bool = True,
    ) -> ProcessingReason | None:
        data, name = self._parser_input(path, snapshot)
        if "dossier" in fname:
            parser = WoFFDossierParser()
            if parser.parse_bytes(data, name, require_verified_layout=True) and parser.pilot:
                identity = self._dossier_identity(snapshot, slot_epoch)
                other = self._other_enlistment(path, identity.binding_key)
                # The Dossier states only the day. Of another day, the file is not of this pilot.
                if (other is not None and other[2] == parser.pilot.enlisted
                        and other[0].dossier_digest != identity.dossier_digest):
                    log.info("New career: another enlistment under the same slot=%d", identity.slot or 0)
                    identity = replace(identity, replaced_pilot_id=other[0].pilot_id)
                # A Dossier already applied seldom writes, so it does not wait for another writer.
                bound = self.db_manager.get_slot_binding(*identity.binding_key)
                known = bound is not None and bound.dossier_digest == identity.dossier_digest
                runs = runs_beside(path) if parser.pilot.leaveStarted else ()
                guard = self._source_commit_guard
                # The outer transaction is composable with CampaignEngine's
                # own Dossier transaction, so postflight failure rolls back
                # the identity, roster and derived diary together.
                try:
                    with self.db_manager.transaction(
                        immediate=not known,
                        commit_fence=self._transaction_commit_fence(
                            snapshot, verify_generation
                        )
                    ):
                        if guard is not None and snapshot is not None:
                            guard(path, snapshot, verify_generation=verify_generation)
                        real_pilot_id = self.campaign_engine.process_dossier_import(
                            pilot=parser.pilot,
                            decorations=parser.decorations,
                            wingmen=parser.wingmen,
                            identity=identity,
                            roster_complete=getattr(parser, "roster_complete", True),
                        )
                        if not real_pilot_id:
                            # The engine already marked this transaction for
                            # rollback. Unwind it before reporting the reason.
                            raise _DossierImportRejected
                        self.db_manager.record_leave(
                            real_pilot_id, parser.pilot,
                            partial(day_after, runs, parser.pilot.unit, today=parser.pilot.startDate))
                        if guard is not None and snapshot is not None:
                            guard(path, snapshot, verify_generation=verify_generation)
                except _DossierImportRejected:
                    return ProcessingReason.PERSISTENCE_REJECTED
                return None
            return (
                ProcessingReason.UNSUPPORTED_LAYOUT
                if getattr(parser, "validation_status", None)
                is DossierValidationStatus.UNSUPPORTED_LAYOUT
                else ProcessingReason.PARSER_REJECTED
            )

        if fname == "mission.log":
            parser = WoFFMissionLogParser()
            if parser.parse_bytes(data, name):
                # The file names no career, so it never creates a pilot or a mission.
                weather = "" if snapshot is None else weather_of_flight(
                    snapshot.path, snapshot.generation.modified_ns, parser.weather_file, *parser.base())
                if parser.mission is None:
                    return ProcessingReason.PERSISTENCE_REJECTED
                with self.db_manager.transaction(immediate=True):
                    recorded = self.db_manager.record_flight(
                        parser.mission, parser.companions, parser.plan(weather), parser.other_flights
                    )
                # Each story has its own transaction, so one that fails keeps the flight and the others.
                if recorded:
                    self.campaign_engine.rpg.flight_recorded(parser.mission.date, parser.mission.time)
                return None if recorded else ProcessingReason.PERSISTENCE_REJECTED
            return ProcessingReason.PARSER_REJECTED

        # Ficheiros de piloto (Log, Claims, Squads)
        parser = WoFFPilotDataParser()
        parsed = parser.parse_bytes(data, name)
        if getattr(parser, "is_complete", True) is False:
            log.warning(
                "Incomplete source rejected: source=%s category=%s "
                "declared=%s observed=%d rejected=%d",
                _safe_filename(name),
                ProcessingReason.INCOMPLETE_SOURCE.value,
                (
                    parser.declared_records
                    if parser.declared_records is not None
                    else "unknown"
                ),
                parser.observed_records,
                parser.rejected_records,
            )
            return ProcessingReason.INCOMPLETE_SOURCE
        if getattr(parser, "valid_empty", False) is True:
            # A verified zero-count source is present and valid. Acknowledge
            # its bytes without inferring occupancy or clearing prior history.
            return None
        if parsed and parser.pilot:
            slot_key = self._dependent_binding_key(path, name)
            own = parser if getattr(parser, "service_records", None) else None
            if (own is not None and not verify_generation
                    and self._enlistment_on_disk(path, slot_key[1]) not in (None, enlistment_of(own.service_records))):
                # While this PilotSquads waited, the slot passed to yet another pilot, whose file has its own event.
                raise PilotIdentityRejected("superseded-enlistment", slot_key[1])
            other = self._other_enlistment(path, slot_key, own)
            if other is not None and (
                    other[1] == other[2]
                    or self.db_manager.enlistment_day(other[0].pilot_id) not in ("", other[2])):
                # The file is of the next pilot, whose Dossier is still to come. Only a career that
                # an earlier version joined has the day of this file and another one stored.
                raise PilotIdentityUnavailable("another-enlistment", slot_key[1])
            persisted_pilot_id = self._merge_and_process_latest_mission(
                parser,
                (
                    dependent_identity
                    if dependent_identity is not None
                    else self._dependent_identity(path, name, slot_epoch)
                ),
                source_snapshot=snapshot,
                verify_generation=verify_generation,
            )
            return (
                None
                if persisted_pilot_id
                else ProcessingReason.PERSISTENCE_REJECTED
            )
        return ProcessingReason.PARSER_REJECTED


class WoFFEventHandler(FileSystemEventHandler):
    """
    Listener puro do Watchdog.
    Filtra ficheiros e delega para o FileProcessor.
    """

    IGNORED = {"desktop.ini", "thumbs.db", ".tmp", "~", ".bak", ".lnk"}

    def __init__(
        self,
        config,
        db_manager: DatabaseManager,
        campaign_engine: CampaignEngine,
        discovery=None,
    ):
        config.validate()
        self.config = config
        self.watched_extensions = set(config.watched_extensions)
        self.discovery = discovery
        self.processor = FileProcessor(
            db_manager,
            campaign_engine,
            discovery,
            config.stability_timeout_sec,
            config.stability_check_interval_sec,
            watch_roots=config.watch_paths,
        )
        self.scheduler = EventScheduler(
            self._execute_pipeline,
            max_workers=config.max_workers,
            max_pending_events=config.max_pending_events,
            retry_process=self._execute_retry_pipeline,
            persistence_retry_process=self._execute_persistence_retry_pipeline,
            dependency_retry_process=self._execute_dependency_retry_pipeline,
            dependency_key_for_event=self._dependency_key_for_event,
            vacancy_pending=self.processor.vacancy_pending,
            worker_task_cleanup=db_manager.close,
            sqlite_capability="sqlite-capable",
        )
        self._startup_admission_timeout = config.stability_timeout_sec
        # Startup cannot report an authoritative positive inventory after a
        # live event was rejected by the bounded scheduler.
        self._startup_inventory_lock = threading.RLock()
        self._startup_inventory_active = False
        self._startup_inventory_rejected = False
        self._startup_inventory_epoch = 0
        self._startup_inventory_verified = False
        self._startup_source_bindings: dict[tuple[str, int, str], str] = {}
        self._startup_generations: dict[object, tuple[object, ...]] = {}
        self._startup_echoes: dict[str, None] = {}
        self.processor._source_commit_guard = self._verify_pilot_commit
        self.processor._source_commit_fence = self._pilot_commit_fence
        self.processor._source_unsettled = lambda: self._invalidate_live_inventory(
            "unsettled-pilot-source"
        )
        self._inventory_recovering = False

    def _invalidate_live_inventory(self, reason: str) -> None:
        """Surface incomplete live reconciliation instead of silently losing it."""
        with self._startup_inventory_lock:
            self._startup_inventory_epoch += 1
            self._startup_inventory_rejected = True
            self._startup_inventory_verified = False
        log.error("Pilot reconciliation incomplete: category=%s", reason)

    def _verify_pilot_commit(
        self, path: str, snapshot: StableFileSnapshot, *, verify_generation: bool = True
    ) -> None:
        """Verify unique, contained and unchanged source at the SQLite boundary.

        Filesystem writes are not locked by SQLite. Two independent full scans
        plus byte/generation checks before AND after the nested import bound the
        observable races and roll back the entire import on a changed proof.

        A source or directory that merely changed is ordinary simulator output:
        it discards this attempt for a bounded reread. Only an ambiguous or
        unverifiable inventory revokes completeness.
        """
        slot = pilot_slot(path)
        if slot is None:
            return
        with self._startup_inventory_lock:
            epoch = self._startup_inventory_epoch
            if self._startup_inventory_rejected:
                raise PilotIdentityRejected("startup-inventory-rejected", slot)
            if (
                verify_generation
                and self._startup_inventory_active
                and not self._matches_startup_evidence(path, snapshot.generation)
            ):
                # Ignoring access-only events is safe only while startup cannot
                # publish anything except the generation it recorded.
                self._startup_inventory_epoch += 1
                self._startup_inventory_rejected = True
                raise PilotIdentityRejected("startup-generation-changed", slot)
        try:
            # Delayed callbacks can reach this worker after initial scanning.
            # Do not trust a previously cached successful source path.
            from .woff_watchdog import _scan_startup_sources

            root = self.processor._campaign_namespaces.root_for(path)
            inventory = _scan_startup_sources(root)
            if inventory != _scan_startup_sources(root):
                raise UnsettledInventoryError("changed-pilot-inventory")
            canonical = os.path.normcase(os.path.abspath(path))
            matches = [
                candidate
                for family_paths in inventory.values()
                for candidate in family_paths
                if pilot_slot(candidate) == slot
                and os.path.normcase(os.path.abspath(candidate)) == canonical
            ]
            if len(matches) != 1:
                if not os.path.lexists(path):
                    raise UnsettledInventoryError("absent-pilot-source")
                raise OSError("unverified-pilot-source")
            generation = snapshot.generation
            try:
                metadata = os.stat(path, follow_symlinks=False)
                digest = None
                if verify_generation:
                    digest = digest_expected_bytes(path, generation.size)
            except OSError as error:
                # Windows writers may briefly deny sharing during a rewrite.
                raise UnsettledInventoryError("unreadable-pilot-source") from error
            if verify_generation and (
                metadata.st_dev != generation.device
                or metadata.st_ino != generation.inode
                or metadata.st_size != generation.size
                or metadata.st_mtime_ns != generation.modified_ns
                or metadata.st_ctime_ns != generation.changed_ns
            ):
                raise UnsettledInventoryError("changed-pilot-generation")
            if verify_generation and digest != generation.digest:
                raise UnsettledInventoryError("changed-pilot-content")
        except (UnsettledInventoryError, FileNotFoundError) as error:
            raise _PilotSourceUnsettled("changed-pilot-source", slot) from error
        except (OSError, CampaignNamespaceError) as error:
            self._invalidate_live_inventory("ambiguous-or-changed-pilot-source")
            raise PilotIdentityRejected("ambiguous-or-changed-pilot-source", slot) from error
        with self._startup_inventory_lock:
            if self._startup_inventory_rejected or self._startup_inventory_epoch != epoch:
                raise PilotIdentityRejected("startup-inventory-changed", slot)

    @contextmanager
    def _pilot_commit_fence(
        self, path: str, snapshot: StableFileSnapshot, *, verify_generation: bool
    ) -> Iterator[None]:
        """Serialize last inventory proof and actual COMMIT with invalidation.

        Lock order is DatabaseManager._lock, then startup RLock, matching the
        existing in-transaction source guard. This is not a filesystem-atomic
        snapshot: later OS deliveries still revoke reconciliation completeness.
        """
        with self._startup_inventory_lock:
            self._verify_pilot_commit(path, snapshot, verify_generation=verify_generation)
            yield

    def begin_startup_inventory(self) -> None:
        with self._startup_inventory_lock:
            self._startup_inventory_active = True
            self._startup_inventory_rejected = False
            self._startup_inventory_epoch = 0
            self._startup_inventory_verified = False
            self._startup_source_bindings.clear()
            self._startup_generations.clear()
            self._startup_echoes.clear()

    @contextmanager
    def startup_evidence_capture(
        self,
    ) -> Iterator[Callable[[Sequence[tuple[object, ...]]], None]]:
        """Hold callbacks while startup reads its sources for the first time."""
        def record(evidence: Sequence[tuple[object, ...]]) -> None:
            self._startup_generations = {entry[0]: entry for entry in evidence}

        with self._startup_inventory_lock:
            yield record

    def _matches_startup_evidence(self, path: str, generation: FileGeneration) -> bool:
        """Compare a snapshot with the source recorded for this startup, if any."""
        recorded = self._startup_generations.get(
            os.path.normcase(os.path.abspath(path))
        )
        return recorded is None or recorded[1:] == (
            generation.device, generation.inode, generation.size,
            generation.modified_ns, generation.changed_ns, generation.digest,
        )

    def _is_startup_access_echo(self, path: str, event_type: str) -> bool:
        """Recognize a callback for a source that is still exactly as recorded.

        Windows reports a refreshed last-access time as ``modified``, so reading
        a source during startup produces a callback although nothing changed.
        Metadata alone is not proof: the content digest must match as well.
        """
        if event_type != "modified":
            return False
        recorded = self._startup_generations.get(
            os.path.normcase(os.path.abspath(path))
        )
        if recorded is None:
            return False
        from .woff_watchdog import _source_generation

        try:
            return _source_generation(path) == recorded
        except OSError:
            return False

    def record_startup_sources(
        self, inventories: Sequence[dict[str, list[str]]]
    ) -> None:
        """Retain only verified root/family/slot paths for late live admission."""
        with self._startup_inventory_lock:
            if not self._startup_inventory_active:
                raise RuntimeError("startup inventory is no longer active")
            self._startup_source_bindings = self._source_bindings(inventories)

    def _source_bindings(
        self, inventories: Sequence[dict[str, list[str]]]
    ) -> dict[tuple[str, int, str], str]:
        bindings: dict[tuple[str, int, str], str] = {}
        for inventory in inventories:
            for pattern, paths in inventory.items():
                family = pattern.replace("Pilot*", "").casefold()
                for path in paths:
                    slot = pilot_slot(path)
                    if slot is None:
                        raise RuntimeError("invalid startup source slot")
                    namespace = self.processor._campaign_namespaces.namespace_for(path)
                    key = (namespace, slot, family)
                    canonical = os.path.normcase(os.path.abspath(path))
                    if key in bindings:
                        raise RuntimeError("duplicate startup binding")
                    bindings[key] = canonical
        return bindings

    @property
    def inventory_recovery_required(self) -> bool:
        """True while live pilot admission is closed after a verified startup."""
        with self._startup_inventory_lock:
            return (
                self._startup_inventory_rejected
                and not self._startup_inventory_active
                and ".txt" in self.watched_extensions
            )

    def begin_inventory_recovery(
        self, expected_epoch: int, inventories: Sequence[dict[str, list[str]]]
    ) -> bool:
        """Reopen admission from a fresh proof unless it was already revoked."""
        with self._startup_inventory_lock:
            if self._startup_inventory_epoch != expected_epoch:
                return False
            self._startup_source_bindings = self._source_bindings(inventories)
            self._startup_inventory_rejected = False
            self._startup_inventory_verified = True
            self._inventory_recovering = True
            return True

    def finish_inventory_recovery(self) -> bool:
        with self._startup_inventory_lock:
            self._inventory_recovering = False
            return self.reconciliation_complete

    def startup_inventory_epoch(self) -> int:
        with self._startup_inventory_lock:
            return self._startup_inventory_epoch

    @property
    def reconciliation_complete(self) -> bool:
        """Expose a revocable runtime completeness status after startup."""
        with self._startup_inventory_lock:
            if (
                self._startup_inventory_rejected
                or self._startup_inventory_active
                or self._inventory_recovering
            ):
                return False
            return (
                ".txt" not in self.watched_extensions
                or self._startup_inventory_verified
            )

    def finish_startup_inventory(self, expected_epoch: int | None = None) -> bool:
        """Atomically close startup tracking, requiring its verified epoch."""
        with self._startup_inventory_lock:
            self._startup_inventory_active = False
            complete = (
                not self._startup_inventory_rejected
                and (
                    expected_epoch is None
                    or self._startup_inventory_epoch == expected_epoch
                )
            )
            self._startup_inventory_verified = complete and ".txt" in self.watched_extensions
            echoes = list(self._startup_echoes)
            self._startup_echoes.clear()
            if complete:
                for path in echoes:
                    self._handle(path, "modified")
            return complete

    def _live_pilot_source_unique(self, path: str) -> bool:
        """Admit one unique source; revoke completeness only for real doubt.

        A name that is absent when its callback arrives, or a tree that is
        still changing, proves nothing about ambiguity.
        """
        for _attempt in range(_SOURCE_SETTLE_ATTEMPTS):
            try:
                return self._check_live_pilot_source(path)
            except (UnsettledInventoryError, FileNotFoundError):
                if not os.path.lexists(path):
                    return False
            except (OSError, CampaignNamespaceError):
                self._invalidate_live_inventory("ambiguous-or-incomplete-inventory")
                return False
        self._invalidate_live_inventory("unsettled-live-inventory")
        return False

    def _check_live_pilot_source(self, path: str) -> bool:
        """Fail closed for delayed observer delivery of an ambiguous pilot slot.

        A previously verified path is not a durable uniqueness proof. Every
        positive must pass a fresh non-link-following root scan, including
        familiar sources after an alternate duplicate was rejected.
        """
        slot = pilot_slot(path)
        if slot is None:
            return True
        name = _safe_filename(path).casefold()
        family = name[len(f"pilot{slot}") :]
        resolver = self.processor._campaign_namespaces
        root = resolver.root_for(path)
        key = (resolver.namespace_for(path), slot, family)
        canonical = os.path.normcase(os.path.abspath(path))
        source_info = os.stat(path, follow_symlinks=False)
        if (
            not stat.S_ISREG(source_info.st_mode)
            or getattr(source_info, "st_file_attributes", 0) & 0x400
        ):
            raise OSError("invalid-live-pilot-source")
        known = self._startup_source_bindings.get(key)
        # A known-path cache is not an inventory validity token: another
        # source may have appeared since its previous successful import.
        if known is not None and known != canonical and os.path.exists(known):
            raise OSError("ambiguous-live-pilot-slot")
        matches: list[str] = []

        def visit(directory: str) -> None:
            current = os.stat(directory, follow_symlinks=False)
            if not stat.S_ISDIR(current.st_mode) or (
                getattr(current, "st_file_attributes", 0) & 0x400
            ):
                raise OSError("unverified-live-subtree")
            with os.scandir(directory) as entries:
                for entry in entries:
                    metadata = entry.stat(follow_symlinks=False)
                    is_alias = entry.is_symlink() or bool(
                        getattr(metadata, "st_file_attributes", 0) & 0x400
                    )
                    if is_alias and entry.is_dir(follow_symlinks=True):
                        raise OSError("ambiguous-live-pilot-subtree")
                    if stat.S_ISDIR(metadata.st_mode):
                        visit(entry.path)
                        continue
                    if (
                        pilot_slot(entry.name) == slot
                        and entry.name.casefold().endswith(family)
                    ):
                        if is_alias or not stat.S_ISREG(metadata.st_mode):
                            raise OSError("ambiguous-live-pilot-source")
                        matches.append(entry.path)
                        if len(matches) > 1:
                            raise OSError("ambiguous-live-pilot-slot")

        visit(root)
        first = tuple(matches)
        matches.clear()
        visit(root)
        if tuple(matches) != first:
            raise UnsettledInventoryError("changed-live-pilot-inventory")
        if len(matches) != 1 or (
            os.path.normcase(os.path.abspath(matches[0])) != canonical
        ):
            raise OSError("unverified-live-pilot-source")
        self._startup_source_bindings[key] = canonical
        return True

    def on_modified(self, event):
        if not event.is_directory:
            self._handle(str(event.src_path), "modified")

    def on_created(self, event):
        if not event.is_directory:
            self._handle(str(event.src_path), "created")

    def on_deleted(self, event):
        if event.is_directory:
            self._reconcile_directory(str(event.src_path), "deleted")
        elif is_dossier_source(str(event.src_path)):
            self._handle(str(event.src_path), "deleted")

    def on_moved(self, event):
        if event.is_directory:
            self._reconcile_directory(str(event.src_path), "moved-away")
        else:
            if is_dossier_source(str(event.src_path)):
                self._handle(str(event.src_path), "moved-away")
            self._handle(str(event.dest_path), "moved")

    def _reconcile_directory(self, path: str, event_type: str) -> None:
        """Recheck occupied slots after a subtree may have left a watch root."""
        # A directory departure can invalidate the cold-start inventory.
        # Never submit a vacancy worker before that inventory is validated:
        # failure is reported to startup, which must retry on a fresh scan.
        with self._startup_inventory_lock:
            if self._startup_inventory_active and ".txt" in self.watched_extensions:
                self._startup_inventory_epoch += 1
                self._startup_inventory_rejected = True
                return
        try:
            dossier_paths = self.processor.vacancy_paths_for_directory(path)
        except sqlite3.Error as error:
            # An exception here would end the Observer thread, and later file
            # changes would be missed while the inventory still looked complete.
            log.error(
                "Directory vacancy reconciliation incomplete: category=%s",
                type(error).__name__,
            )
            if ".txt" in self.watched_extensions:
                self._invalidate_live_inventory("directory-vacancy-database-error")
            return
        for dossier_path in dossier_paths:
            if not self.scheduler.submit(
                dossier_path,
                event_type,
                admission_timeout=self.startup_phase_timeout([dossier_path]),
            ):
                log.error(
                    "Directory vacancy reconciliation incomplete: "
                    "category=admission-timeout"
                )
                if ".txt" in self.watched_extensions:
                    self._invalidate_live_inventory("directory-vacancy-admission")
                return
        if dossier_paths and not self.scheduler.wait_for_paths(
            dossier_paths, 2 * self.startup_phase_timeout(dossier_paths)
        ):
            log.error(
                "Directory vacancy reconciliation incomplete: "
                "category=processing-timeout"
            )
            if ".txt" in self.watched_extensions:
                self._invalidate_live_inventory("directory-vacancy-processing")

    def _handle(self, path: str, event_type: str):
        # Register at callback entry, before filename filtering or discovery.
        # Finalization cannot overtake an already-running callback. Callbacks
        # still queued by the OS are covered by post-start source validation.
        with self._startup_inventory_lock:
            bn = os.path.basename(path).lower()
            ext = os.path.splitext(path)[1].lower()
            if ext not in self.watched_extensions or any(p in bn for p in self.IGNORED):
                return False
            if ext in {".txt", ".log"} and not is_preview_allowed(path):
                if self.discovery:
                    self.discovery.log_file(path, event_type)
                return False
            if self._startup_inventory_active and ext == ".txt":
                if self._is_startup_access_echo(path, event_type):
                    # Unchanged now, but a worker may have read other bytes in
                    # between. Reread it as a live event once startup is done.
                    self._startup_echoes[path] = None
                    return False
                self._startup_inventory_epoch += 1
                self._startup_inventory_rejected = True
                return False
            if self._startup_inventory_rejected and ext == ".txt":
                return False
            if (
                self._startup_inventory_verified
                and ext == ".txt"
                and event_type not in {"deleted", "moved-away"}
                and not self._live_pilot_source_unique(path)
            ):
                return False
            accepted = self.scheduler.submit(path, event_type)
            if not accepted and ext == ".txt":
                # Delayed OS events must never disappear behind a successful
                # startup flag when the bounded scheduler is saturated.
                self._startup_inventory_epoch += 1
                self._startup_inventory_rejected = True
                self._startup_inventory_verified = False
                log.error(
                    "Pilot reconciliation incomplete: category=live-admission-rejected"
                )
            return accepted

    def submit_initial(self, path: str) -> bool:
        """Route startup reconciliation through the bounded live scheduler."""
        return self.scheduler.submit(
            path, "initial", admission_timeout=self._startup_admission_timeout
        )

    def submit_initial_vacancy(self, path: str) -> bool:
        """Keep a proven negative inventory distinct from a positive snapshot."""
        return self.scheduler.submit(
            path,
            "initial-vacancy",
            admission_timeout=self.startup_phase_timeout([path]),
        )

    def wait_initial(self, paths: list[str], timeout: float) -> bool:
        """Wait until startup paths finish or retain a bounded dependency."""
        return self.scheduler.wait_for_settled_paths(paths, timeout)

    def startup_phase_timeout(self, paths: int | Sequence[str]) -> float:
        """Bound startup waits across snapshots and every persistence attempt."""
        if isinstance(paths, int):
            path_count = paths
            snapshot_count = paths
        else:
            phase_paths = list(paths)
            path_count = len(phase_paths)
            snapshot_count = path_count + sum(
                1
                for path in phase_paths
                if _requires_dependent_identity(path)
            )
        policy = self.scheduler.persistence_retry_policy
        retry_backoff = sum(
            policy.delay_after_failure(failure)
            for failure in range(1, policy.max_attempts)
        )
        persistence_per_path = (
            (policy.max_attempts * SQLITE_BUSY_TIMEOUT_SECONDS)
            + retry_backoff
        )
        return (
            self.config.stability_timeout_sec
            + (snapshot_count * self.config.stability_timeout_sec)
            + (path_count * persistence_per_path)
        )

    def _execute_pipeline(self, path: str, event_type: str):
        """Método executado na thread pool."""
        log.info("Detected [%s]: %s", event_type, _safe_filename(path))
        return self.processor.process(path, event_type)

    def _execute_retry_pipeline(
        self, path: str, event_type: str, previous_outcome: Any
    ) -> ProcessingOutcome:
        """Process a coalesced event while suppressing an identical generation."""
        log.info("Detected [%s]: %s", event_type, _safe_filename(path))
        return self.processor.process(path, event_type, previous_outcome)

    def _execute_persistence_retry_pipeline(
        self, path: str, event_type: str, previous_outcome: ProcessingOutcome
    ) -> ProcessingOutcome:
        """Replay retained verified input without reopening mutable source bytes."""
        log.info("Retrying persistence [%s]: %s", event_type, _safe_filename(path))
        return self.processor.replay(previous_outcome, event_type)

    def _execute_dependency_retry_pipeline(
        self, path: str, event_type: str, previous_outcome: ProcessingOutcome
    ) -> ProcessingOutcome:
        """Replay retained bytes after the matching Dossier is persisted."""
        log.info("Releasing dependency [%s]: %s", event_type, _safe_filename(path))
        return self.processor.replay_dependency(previous_outcome, event_type)

    def _dependency_key_for_event(
        self, path: str, _event_type: str
    ) -> tuple[str, int] | None:
        """Resolve a dependent source binding before its worker starts."""
        return self.processor.dependency_key_for_path(path)

    def metrics(self):
        return self.scheduler.metrics()

    def shutdown(self):
        log.info("Waiting for the processing threads to finish...")
        self.scheduler.shutdown()
