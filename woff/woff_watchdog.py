#!/usr/bin/env python3
"""
WoFF BHaH II Watchdog v3.2
══════════════════════════════════════════════════════════════════
Monitoriza os ficheiros de campanha do Wings over Flanders Fields:
Between Heaven and Hell II e exporta dados de missões e pilotos
em SQLite compatível com a aplicação WoFFBase.

Melhorias v3.2 (Correção de Integração):
- RPG e Diário de Missão agora usam o pilot_id real (resolve "Pilot 1").
- Eventos de Vida e Wingmen usam a data do jogo (imersão histórica).
- Wingmen: aborta comparação se lista vazia (evita spam "missing").
- Dossier: normaliza nação e datas de nascimento.
- Sincronização inicial usa resolve_pilot_id com source_file para garantir
  resolução correta de placeholders "Pilot X" → UUID real.

Modos de uso:
  Normal:       python -m woff.woff_watchdog
  Debug:        python -m woff.woff_watchdog --parse-file "caminho/para/ficheiro.txt"
  Descoberta:   python -m woff.woff_watchdog --discover
  Ajuda:        python -m woff.woff_watchdog --help
══════════════════════════════════════════════════════════════════
"""

from __future__ import annotations

import argparse
import logging
import os
import sqlite3
import stat
import sys
import threading
import time
from collections.abc import Callable, Sequence
from contextlib import nullcontext
from fnmatch import fnmatch
from pathlib import Path
from typing import Any, TextIO

# ──────────────────────────────────────────────────────────────
# VERIFICAÇÃO DE DEPENDÊNCIAS E MÓDULOS
# ──────────────────────────────────────────────────────────────
try:
    from watchdog.observers import Observer
except ImportError:
    print(
        "\n[ERROR] Could not load the 'watchdog' library.\n"
        "To fix it, run in a terminal:\n"
        "  pip install watchdog\n",
        file=sys.stderr,
    )
    sys.exit(1)
except Exception as e:  # noqa: BLE001 - start-up boundary: explain and exit
    print(
        f"\n[ERROR] Unexpected error: {type(e).__name__} - {e}\n"
        "Check your Python installation and the 'watchdog' package.",
        file=sys.stderr,
    )
    sys.exit(1)

try:
    from .campaign_engine import CampaignEngine
    from .campaign_namespace import (
        campaign_namespace_for_root,
        campaign_namespace_label,
    )
    from .command_contract import ExitCode
    from .config import InvalidConfigurationError, WatchdogConfig, load_config
    from .database import DatabaseManager
    from .discovery import DiscoveryLogger
    from .handler import WoFFEventHandler
    from .identity import dossier_source_name, pilot_slot
    from .ingestion.snapshot import MAX_SOURCE_BYTES, digest_expected_bytes
    from .ingestion.vacancy import UnsettledInventoryError, scan_dossiers
    from .medal_cataloger import catalog_medals

    # Importar os Parsers para a ferramenta de debug e leitura inicial
    from .parsers.campaign_log import CAMPAIGN_LOG
    from .parsers.dossier_parser import WoFFDossierParser
    from .parsers.mission_log_parser import WoFFMissionLogParser
    from .parsers.pilot_data_parser import WoFFPilotDataParser
    from .parsers.xml_parser import WoFFXMLParser
    from .squadron_cataloger import catalog_squadrons
    from .version import __version__
except ImportError as e:
    print(
        f"\n[ERROR] Could not load internal modules: {type(e).__name__} - {e}\n"
        "Make sure every project file is in the right folder.\n"
        "If the problem persists, reinstall the dependencies:\n"
        "  pip install watchdog\n",
        file=sys.stderr,
    )
    sys.exit(1)
except Exception as e:  # noqa: BLE001 - start-up boundary: explain and exit
    print(
        f"\n[ERROR] Could not load the modules: {type(e).__name__} - {e}",
        file=sys.stderr,
    )
    sys.exit(1)

# ──────────────────────────────────────────────────────────────
# LOGGING
# ──────────────────────────────────────────────────────────────
LOG_FORMAT = "[%(asctime)s] %(levelname)-8s  %(message)s"
logging.basicConfig(level=logging.INFO, format=LOG_FORMAT, datefmt="%H:%M:%S")
log = logging.getLogger("WoFFWatch")


# ──────────────────────────────────────────────────────────────
# ORQUESTRADOR PRINCIPAL
# ──────────────────────────────────────────────────────────────

# Keep startup's positive inventory bounded by the same approved filename
# families as live event admission; this is not general filesystem ingestion.
_STARTUP_PILOT_PATTERNS = (
    "Pilot*Dossier.txt",
    "Pilot*Log.txt",
    "Pilot*Claims.txt",
    "Pilot*Squads.txt",
)


def _scan_startup_sources(root: str) -> dict[str, list[str]]:
    """Enumerate one complete, non-link-following recursive pilot inventory.

    A partially scanned root must not produce a seemingly complete startup
    inventory. The watcher starts before this enumeration; any concurrent file
    modifications are coalesced through the existing event scheduler.
    """
    sources: dict[str, list[str]] = {
        pattern: [] for pattern in _STARTUP_PILOT_PATTERNS
    }

    def visit(directory: str) -> None:
        before = os.stat(directory, follow_symlinks=False)
        if (
            not stat.S_ISDIR(before.st_mode)
            or getattr(before, "st_file_attributes", 0) & 0x400
        ):
            raise OSError("unsupported-startup-subtree")
        with os.scandir(directory) as entries:
            for entry in entries:
                # Filename admission must match the existing case-insensitive
                # live slot policy, even on a case-sensitive host filesystem.
                slot = pilot_slot(entry.name)
                matched = (
                    next(
                        (
                            pattern for pattern in _STARTUP_PILOT_PATTERNS
                            if slot is not None and entry.name.casefold()
                            == pattern.replace("*", str(slot)).casefold()
                        ),
                        None,
                    )
                )
                metadata = entry.stat(follow_symlinks=False)
                is_alias = entry.is_symlink() or bool(
                    getattr(metadata, "st_file_attributes", 0) & 0x400
                )
                if is_alias and entry.is_dir(follow_symlinks=True):
                    # Do not follow a directory alias (junction/symlink)
                    # outside the configured campaign namespace.
                    raise OSError("unverified-startup-subtree")
                if stat.S_ISDIR(metadata.st_mode):
                    visit(entry.path)
                elif is_alias and matched is not None:
                    raise OSError("unverified-startup-source")
                elif is_alias:
                    # An irrelevant file alias cannot affect the bounded
                    # pilot inventory; directory aliases remain unsafe.
                    continue
                elif stat.S_ISREG(metadata.st_mode) and matched is not None:
                    sources[matched].append(entry.path)
        after = os.stat(directory, follow_symlinks=False)
        if (
            before.st_dev,
            before.st_ino,
            before.st_mtime_ns,
            before.st_ctime_ns,
        ) != (
            after.st_dev,
            after.st_ino,
            after.st_mtime_ns,
            after.st_ctime_ns,
        ):
            raise UnsettledInventoryError("changed-startup-inventory")

    visit(root)
    for pattern, paths in sources.items():
        logical_slots: set[int] = set()
        for path in paths:
            slot = pilot_slot(path)
            if slot is None or slot in logical_slots:
                raise OSError("ambiguous-startup-pilot-slot")
            logical_slots.add(slot)
        paths.sort(key=lambda path: (os.path.normcase(path), path))

    # Dependent source identity resolves the Dossier next to that file, NOT a
    # Dossier elsewhere in the configured campaign namespace. Do not submit
    # an impossible cross-subdirectory dependency as a settled startup phase.
    dossiers_by_slot = {
        pilot_slot(path): path
        for path in sources["Pilot*Dossier.txt"]
    }
    for family in _STARTUP_PILOT_PATTERNS[1:]:
        for path in sources[family]:
            slot = pilot_slot(path)
            if slot is None:
                raise OSError("invalid-startup-dependent-slot")
            dossier = dossiers_by_slot.get(slot)
            if dossier is None:
                # Preserve existing dependency-pending behavior when no
                # Dossier is known for the slot anywhere in this root.
                continue
            expected = os.path.join(
                os.path.dirname(path), dossier_source_name(slot)
            )
            if os.path.normcase(os.path.abspath(dossier)) != os.path.normcase(
                os.path.abspath(expected)
            ):
                raise OSError("unresolvable-startup-dependent-identity")
    return sources


def _source_generation(path: str) -> tuple[object, ...]:
    """Read one regular file's path, metadata and content digest coherently."""
    before = os.stat(path, follow_symlinks=False)
    if not stat.S_ISREG(before.st_mode) or (
        getattr(before, "st_file_attributes", 0) & 0x400
    ):
        raise OSError("unverified-startup-generation")
    if before.st_size > MAX_SOURCE_BYTES:
        # Snapshot acquisition refuses this source, so only its metadata counts.
        digest = "oversized"
    else:
        digest = digest_expected_bytes(path, before.st_size)
    after = os.stat(path, follow_symlinks=False)
    identity_before = (
        before.st_dev, before.st_ino, before.st_size,
        before.st_mtime_ns, before.st_ctime_ns,
    )
    identity_after = (
        after.st_dev, after.st_ino, after.st_size,
        after.st_mtime_ns, after.st_ctime_ns,
    )
    if identity_before != identity_after:
        raise OSError("changed-startup-generation")
    return (os.path.normcase(os.path.abspath(path)), *identity_after, digest)


def _startup_source_generations(
    inventories: list[dict[str, list[str]]],
) -> tuple[tuple[object, ...], ...]:
    """Bind recursive inventory to file generations as well as paths."""
    evidence: list[tuple[object, ...]] = []
    for inventory in inventories:
        for paths in inventory.values():
            for path in paths:
                evidence.append(_source_generation(path))
    return tuple(sorted(evidence))


def _find_game_folder(watch_paths: list[str], *names: str) -> str | None:
    """Return the first named folder inside or beside a watched path.

    Every watched path is checked for one name before the next name is tried.
    """
    for name in names:
        for path in watch_paths:
            root = os.path.normpath(path)
            for parent in (root, os.path.dirname(root)):
                candidate = os.path.join(parent, name)
                if os.path.isdir(candidate):
                    return candidate
    return None


class WoFFWatchdog:
    """
    Classe principal que gere o ciclo de vida do watchdog.
    """

    def __init__(
        self, config: WatchdogConfig, discovery: bool = False, pilot_id: str = ""
    ):
        config.validate()
        self.config = config
        export_existed = Path(config.export_path).is_file()
        self.db_manager = DatabaseManager(
            config.export_path, campaign_namespaces=config.campaign_namespaces
        )
        try:
            if config.backup_export and export_existed:
                self.db_manager.create_export_backup()
        except Exception:
            self.db_manager.close()
            raise
        self.discovery = (
            DiscoveryLogger(config.discovery_log_path) if discovery else None
        )
        self.pilot_id = pilot_id
        self.observers: list[Any] = []
        self._watched_roots: list[str] = []
        self._handler: WoFFEventHandler | None = None
        self.real_pilots: Callable[[str], Sequence[str]] | None = None
        """The pilots of the war whom the game knows in the service of a squadron."""
        self._stop_event = threading.Event()

    def start(self) -> bool:
        """Inicia a monitorização das pastas configuradas e cataloga dados estáticos do jogo."""
        paths = self.config.watch_paths
        valid = [p for p in paths if os.path.isdir(p)]
        missing = [p for p in paths if not os.path.isdir(p)]

        for p in valid:
            log.info(
                "  ✓ Watching namespace: %s",
                campaign_namespace_label(campaign_namespace_for_root(p)),
            )
        for p in missing:
            log.warning(
                "  ✗ Namespace not found: %s",
                campaign_namespace_label(campaign_namespace_for_root(p)),
            )

        if not valid:
            log.error(
                "\nNo valid path found!\n"
                "Edit config.json with the correct paths.\n"
            )
            self.db_manager.close()
            return False

        # Establish live observation before cataloging or baseline reconciliation,
        # so changes during startup enter the same bounded/coalesced scheduler.
        try:
            self.campaign_engine = CampaignEngine(self.db_manager)
            self.campaign_engine.rpg.real_pilots = self.real_pilots
            self._handler = WoFFEventHandler(
                self.config, self.db_manager, self.campaign_engine, self.discovery
            )
            startup_begin = getattr(self._handler, "begin_startup_inventory", None)
            if callable(startup_begin):
                startup_begin()
            for path in valid:
                obs = Observer()
                obs.schedule(self._handler, path, recursive=True)
                self.observers.append(obs)
                obs.start()

            # WoFF keeps squadron files in 'Squadrons'; 'Scratchpad' is the
            # folder that earlier versions looked for.
            medals_path = _find_game_folder(valid, "Medals")
            squadrons_path = _find_game_folder(valid, "Squadrons", "Scratchpad")

            if medals_path:
                catalog_medals(medals_path, self.db_manager)
            if squadrons_path:
                catalog_squadrons(squadrons_path, self.db_manager)

        # ──────────────────────────────────────────────────────────────
        # SINCRONIZAÇÃO INICIAL DE TODOS OS PILOTOS
        # ──────────────────────────────────────────────────────────────
            startup_sources: list[dict[str, list[str]]] = []
            startup_evidence: tuple[tuple[object, ...], ...] = ()
            verified_epoch: int | None = None
            if ".txt" in self.config.watched_extensions:
                # Collect all roots before submitting any positives or
                # authoritative vacancy assertions. A subtree scan error
                # fails startup rather than silently accepting a partial set.
                epoch_reader = getattr(
                    self._handler, "startup_inventory_epoch", None
                )
                raw_epoch = epoch_reader() if callable(epoch_reader) else None
                verified_epoch = raw_epoch if isinstance(raw_epoch, int) else None
                startup_sources = [_scan_startup_sources(path) for path in valid]
                # A child can change after its own post-scan stat check while
                # its sibling is still being visited. An independent second
                # traversal guards against claiming a complete stale tree.
                repeat_sources = [_scan_startup_sources(path) for path in valid]
                epoch_changed = (
                    verified_epoch is not None
                    and callable(epoch_reader)
                    and epoch_reader() != verified_epoch
                )
                if startup_sources != repeat_sources or epoch_changed:
                    raise RuntimeError("startup recursive inventory changed")
                # This is the first read of each source. Callbacks caused by it
                # wait until the evidence they are compared with is recorded.
                capture = getattr(self._handler, "startup_evidence_capture", None)
                capture_scope: Any = (
                    capture() if callable(capture) else nullcontext(lambda _: None)
                )
                with capture_scope as record_evidence:
                    startup_evidence = _startup_source_generations(repeat_sources)
                    record_evidence(startup_evidence)
                self._reconcile_vacant_slots(valid)
                log.info("Synchronizing initial pilot data...")

            if startup_sources:
                self._submit_source_phases(startup_sources)
                self._wait_startup_observer_idle()
                # Recheck after all phase waits: changes in a previously
                # visited child cannot silently complete startup.
                epoch_reader = getattr(
                    self._handler, "startup_inventory_epoch", None
                )
                # Retain the epoch verified *before* all startup phases.
                # Do not rebase the comparison at the end of the work.
                epoch_changed = (
                    verified_epoch is not None
                    and callable(epoch_reader)
                    and epoch_reader() != verified_epoch
                )
                final_sources = [_scan_startup_sources(path) for path in valid]
                final_repeat = [_scan_startup_sources(path) for path in valid]
                if (
                    final_sources != startup_sources
                    or final_repeat != startup_sources
                    or _startup_source_generations(final_repeat) != startup_evidence
                    or epoch_changed
                ):
                    raise RuntimeError("startup recursive inventory changed")
                # Preserve the verified per-root slot/family sources across
                # finalization, so delayed observer callbacks cannot admit a
                # duplicate under a stale startup identity.
                record_sources = getattr(self._handler, "record_startup_sources", None)
                if callable(record_sources):
                    record_sources(startup_sources)
                self._wait_startup_observer_idle()
            finish = getattr(self._handler, "finish_startup_inventory", None)
            if callable(finish) and not finish(verified_epoch):
                raise RuntimeError("startup live admission incomplete")
            self._submit_last_flight(valid)
        except Exception:
            self._cleanup(suppress_errors=True)
            raise

        self._watched_roots = valid
        log.info(f"\nWatchdog active — {len(valid)} path(s) watched")
        log.info(f"Database: {self.config.export_path}")
        if self.discovery and self.discovery.enabled:
            log.info(f"Discovery log: {self.config.discovery_log_path}")
        log.info("Press Ctrl+C to stop.\n")
        return True

    @property
    def reconciliation_complete(self) -> bool:
        """False if cold startup or subsequent admission became incomplete."""
        handler = self._handler
        return bool(handler is not None and handler.reconciliation_complete)

    def _submit_last_flight(self, roots: list[str]) -> None:
        """Read the mission.log of the last flight and the campaign log, which the game soon writes again.

        It is not part of the pilot inventory, so nothing about it can fail startup.
        """
        if self._handler is None:
            return
        names = [name for name in ("mission.log", CAMPAIGN_LOG)
                 if os.path.splitext(name)[1] in self.config.watched_extensions]
        for root in roots:
            for path in (os.path.join(root, folder, name) for name in names for folder in ("", "Logs")):
                try:
                    queued = not os.path.isfile(path) or self._handler.submit_initial(path)
                except RuntimeError:  # The scheduler could not start its worker.
                    queued = False
                if not queued:
                    log.warning("The last %s could not be queued.", os.path.basename(path))

    def _submit_source_phases(self, sources: list[dict[str, list[str]]]) -> None:
        """Import a verified inventory, Dossiers before their dependents."""
        handler = self._handler
        if handler is None:
            raise RuntimeError("startup reconciliation requires an event handler")
        for file_pattern in _STARTUP_PILOT_PATTERNS:
            phase_files = [
                file_path
                for inventory in sources
                for file_path in inventory[file_pattern]
            ]
            for file_path in phase_files:
                if not handler.submit_initial(file_path):
                    raise RuntimeError(
                        "bounded startup admission failed for "
                        f"{os.path.basename(file_path)}"
                    )
            if phase_files and not handler.wait_initial(
                phase_files, handler.startup_phase_timeout(phase_files)
            ):
                raise RuntimeError(
                    f"bounded startup reconciliation failed for {file_pattern}"
                )

    def recover_reconciliation(self) -> bool:
        """Rebuild a revoked inventory once its sources are unambiguous again.

        Live pilot events are refused while the inventory is incomplete, so a
        fresh proof must also replay the current sources and vacancies. Until
        that proof exists the last accepted rows stay published.
        """
        handler = self._handler
        if handler is None or not handler.inventory_recovery_required:
            return self.reconciliation_complete
        epoch = handler.startup_inventory_epoch()
        try:
            sources = [_scan_startup_sources(path) for path in self._watched_roots]
            if sources != [
                _scan_startup_sources(path) for path in self._watched_roots
            ]:
                return False
        except OSError as error:
            log.debug("Pilot reconciliation still incomplete: %s", type(error).__name__)
            return False
        if not handler.begin_inventory_recovery(epoch, sources):
            return False
        paths = [
            path for inventory in sources
            for family_paths in inventory.values() for path in family_paths
        ]
        try:
            handler.scheduler.forget_exhausted_paths(paths)
            vacant_paths = self._reconcile_vacant_slots(self._watched_roots)
            self._submit_source_phases(sources)
            if handler.processor.has_unstored_work([*paths, *vacant_paths]):
                # A settled import is not necessarily a stored one.
                handler._invalidate_live_inventory("recovery-not-persisted")
        except RuntimeError:
            handler._invalidate_live_inventory("recovery-incomplete")
        except sqlite3.Error as error:
            # The run loop calls this directly, so an error raised here would
            # stop the monitoring. Stay incomplete and retry on the next tick.
            log.warning("Pilot recovery failed: %s", type(error).__name__)
            handler._invalidate_live_inventory("recovery-database-error")
        recovered = handler.finish_inventory_recovery()
        if recovered:
            log.warning("Pilot reconciliation recovered from a verified inventory.")
        return recovered

    def _wait_startup_observer_idle(self) -> None:
        """Bound the handoff by waiting for dispatched Observer events to settle.

        This does not claim an atomic filesystem snapshot or that the OS has
        already enqueued every change. Post-start workers independently verify
        the root inventory at their SQLite transaction boundary.
        """
        deadline = time.monotonic() + max(0.1, self.config.stability_timeout_sec)
        interval = min(0.05, max(0.005, self.config.stability_check_interval_sec))
        stable_observations = 0
        while True:
            pending = []
            for observer in self.observers:
                queue = getattr(observer, "event_queue", None)
                count = getattr(queue, "unfinished_tasks", None)
                if isinstance(count, int):
                    pending.append(count)
            if not pending or all(count == 0 for count in pending):
                stable_observations += 1
                if stable_observations >= 2:
                    return
            else:
                stable_observations = 0
            if time.monotonic() >= deadline:
                raise RuntimeError("startup observer callbacks remain unsettled")
            time.sleep(interval)

    def _reconcile_vacant_slots(self, roots: list[str]) -> list[str]:
        """Submit negative inventory through the same bounded Dossier path."""
        submitted: list[str] = []
        handler = self._handler
        if handler is None:
            raise RuntimeError("startup reconciliation requires an event handler")
        for root in roots:
            namespace = campaign_namespace_for_root(root)
            bindings = self.db_manager.list_slot_bindings(namespace)
            if not bindings:
                continue
            try:
                inventory = scan_dossiers(root)
            except OSError:
                log.warning(
                    "Startup vacancy deferred: namespace=%s category=incomplete-scan",
                    campaign_namespace_label(namespace),
                )
                continue
            missing_paths = [
                os.path.join(root, dossier_source_name(binding.slot))
                for binding in bindings if binding.slot not in inventory.slots
            ]
            for path in missing_paths:
                if not handler.submit_initial_vacancy(path):
                    raise RuntimeError("bounded startup vacancy admission failed")
            if missing_paths and not handler.wait_initial(
                # A Dossier arriving after confirmation can require both the
                # vacancy transaction and a separate positive-generation write.
                missing_paths, 2 * handler.startup_phase_timeout(missing_paths)
            ):
                raise RuntimeError("bounded startup vacancy reconciliation failed")
            submitted.extend(missing_paths)
        return submitted

    def run_forever(self, keep_going: Callable[[], bool] | None = None):
        """Mantém o programa a correr até ser interrompido (Ctrl+C) ou ``keep_going`` negar."""
        try:
            while not self._stop_event.is_set():
                self._stop_event.wait(1)
                if not self._stop_event.is_set():
                    self.recover_reconciliation()
                    if keep_going is not None and not keep_going():
                        break
        except KeyboardInterrupt:
            pass
        finally:
            self.stop()

    def request_stop(self) -> None:
        """Let ``run_forever`` end and clean up; safe from any thread."""
        self._stop_event.set()

    def stop(self):
        """Encerra todos os observers e threads de forma graciosa."""
        log.info("A parar watchdog...")
        self._cleanup(suppress_errors=False)
        log.info("Watchdog parado.")

    def _cleanup(self, *, suppress_errors: bool) -> None:
        """Release every owned resource, optionally preserving a startup error."""
        self._stop_event.set()
        cleanup_actions = (
            *(lambda obs=obs: obs.stop() for obs in self.observers),
            *(lambda obs=obs: obs.join(timeout=5) for obs in self.observers),
            *(() if self._handler is None else (self._handler.shutdown,)),
            self.db_manager.close,
        )
        first_error = None
        for action in cleanup_actions:
            try:
                action()
            except Exception as error:
                log.exception("Watchdog resource cleanup failed")
                if first_error is None:
                    first_error = error
        if first_error is not None and not suppress_errors:
            raise first_error


# ──────────────────────────────────────────────────────────────
# DEBUG MODE --parse-file
# ──────────────────────────────────────────────────────────────

def run_parse_file(file_path: str) -> int:
    """Parse one supported file and return a stable process-level status."""
    sep = "═" * 60
    log.info(f"\n{sep}")
    log.info(f"🎯 DEBUG MODE --parse-file: {file_path}")
    log.info(sep)

    if not os.path.isfile(file_path):
        log.error(f"File not found: {file_path}")
        return int(ExitCode.USAGE_ERROR)

    ext = os.path.splitext(file_path)[1].lower()
    fname = os.path.basename(file_path).lower()

    if ext == ".xml":
        parser = WoFFXMLParser()
        if not parser.parse(file_path):
            log.error("The parser found no valid data.")
            return int(ExitCode.RUNTIME_ERROR)
        log.info(f"Pilot: {parser.pilot.name if parser.pilot else 'N/A'}")
        log.info(
            f"Missions: {len(parser.missions)} | "
            f"Victories: {len(parser.victories)}"
        )
        return int(ExitCode.SUCCESS)

    if ext == ".txt" and fnmatch(fname, "pilot*dossier.txt"):
        log.info("\n--- 🗄️ DECODING BINARY DOSSIER ---")
        parser = WoFFDossierParser()
        if not parser.parse(file_path):
            log.error("The parser found no valid data.")
            return int(ExitCode.RUNTIME_ERROR)
        log.info(
            "Dossier diagnostic only: structure=%s; detailed members are not a complete roster.",
            "verified" if parser.has_verified_structure else "unverified legacy",
        )
        if parser.pilot:
            affiliation = parser.pilot.affiliation.presentation()
            log.info("\n--- 🧑‍✈️ PILOT DATA ---")
            log.info(f"Name: {parser.pilot.name}")
            log.info(
                f"Rank: {parser.pilot.rank} | "
                f"Nation: {affiliation.nation_label or 'Empty'} | "
                f"Service: {affiliation.service_label or 'Empty'}"
            )
            log.info(
                f"Squadron: {parser.pilot.squadron} | "
                f"Base: {parser.pilot.aerodrome}"
            )
            log.info(
                f"Status: {parser.pilot.status} | Skill: {parser.pilot.skill}"
            )
            log.info(f"Missions: {parser.pilot.missions}")
            log.info(
                f"Victories: {parser.pilot.killsCount} | "
                f"Reputation: {parser.pilot.reputation}"
            )
            log.info(
                f"Born: {parser.pilot.birthDate} "
                f"({parser.pilot.birthPlace})"
            )
            log.info(f"Photo ID: {parser.pilot.photo}")
            log.info(f"Biography: {parser.pilot.notes[:150]}...")
        if parser.decorations:
            log.info("\n--- 🎖️ MEDALS RECEIVED ---")
            for decoration in parser.decorations:
                log.info(f"  -> {decoration.name} ({decoration.date})")
        if parser.wingmen:
            log.info("\n--- 👥 SQUADRON MEMBERS (AI) ---")
            for wingman in parser.wingmen:
                log.info(
                    f"  -> {wingman.rank} {wingman.fName} {wingman.sName} "
                    f"(Skill: {wingman.skill}, Status: {wingman.status})"
                )
                if wingman.bio:
                    log.info(f"     Bio: {wingman.bio[:80]}...")
        return int(ExitCode.SUCCESS)

    if ext == ".log" and fname == "mission.log":
        parser = WoFFMissionLogParser()
        if not parser.parse(file_path):
            log.error("The parser found no valid data.")
            return int(ExitCode.RUNTIME_ERROR)
        log.info("\n--- 📜 MISSION BRIEFING ---")
        log.info(parser.briefing[:300] + "..." if len(parser.briefing) > 300 else parser.briefing)
        log.info("\n--- 🛩️ MISSION DATA ---")
        mission = parser.mission
        if mission:
            log.info(f"Date: {mission.date} | Weather: {mission.weather}")
            log.info(f"Player aircraft: {mission.aircraft}")
            if parser.pilot:
                affiliation = parser.pilot.affiliation.presentation()
                log.info(
                    f"Squadron: {parser.pilot.squadron} "
                    f"| Nation: {affiliation.nation_label or 'Empty'} "
                    f"| Service: {affiliation.service_label or 'Empty'}"
                )
        log.info("\n--- 👥 SQUADRON MEMBERS (Flight) ---")
        for member in parser.squad_members:
            log.info(member)
        log.info("\n--- 🗺️ FLIGHT PLAN ---")
        for waypoint in parser.flight_plan:
            log.info(
                f"  -> {waypoint['type']} | Alt: {waypoint['altitude']}m | "
                f"Lat: {waypoint['lat']} | Lon: {waypoint['lon']}"
            )
        log.info("\n--- 📝 DEBRIEFING ---")
        log.info(parser.debriefing or "No debriefing text found.")
        return int(ExitCode.SUCCESS)

    pilot_patterns = ("pilot*log.txt", "pilot*claims.txt", "pilot*squads.txt")
    if ext == ".txt" and any(fnmatch(fname, pattern) for pattern in pilot_patterns):
        parser = WoFFPilotDataParser()
        parsed = parser.parse(file_path)
        if not parser.is_complete or (
            not parsed and not parser.valid_empty
        ):
            log.error("The parser found no valid data.")
            return int(ExitCode.RUNTIME_ERROR)
        if parser.pilot:
            log.info("\n--- 🧑‍✈️ PILOT DATA ---")
            log.info(f"Name (ID): {parser.pilot.name}")
            log.info(f"Squadron: {parser.pilot.squadron}")
            log.info(f"Current aircraft: {parser.pilot.aircraft}")
            log.info(f"Base: {parser.pilot.aerodrome}")
            log.info(f"Rank: {parser.pilot.rank}")
        log.info(f"\nMissions extracted from the log: {len(parser.missions)}")
        for mission in parser.missions[:3]:
            log.info(
                f"  -> [{mission.date}] {mission.missionType} ({mission.aircraft})"
            )
        log.info(f"\nVictories extracted: {len(parser.victories)}")
        for victory in parser.victories[:3]:
            log.info(
                f"  -> [{victory.date}] {victory.enemyType} ({victory.victoryType})"
            )
        return int(ExitCode.SUCCESS)

    log.error(f"File not supported for parsing: {os.path.basename(file_path)}")
    return int(ExitCode.USAGE_ERROR)


# ──────────────────────────────────────────────────────────────
# PONTO DE ENTRADA
# ──────────────────────────────────────────────────────────────

BANNER = rf"""
╔════════════════════════════════════════════════════════════╗
║      ✈  WoFF BHaH II — Watchdog  v{__version__:<19}✈     ║
║   Wings over Flanders Fields · SQLite Companion Sync       ║
╚════════════════════════════════════════════════════════════╝
"""


def _print_banner(stream: TextIO | None = None) -> None:
    """Write the banner without failing on legacy Windows console encodings."""
    destination = stream if stream is not None else sys.stdout
    encoding = getattr(destination, "encoding", None) or "utf-8"
    try:
        printable_banner = BANNER.encode(encoding, errors="replace").decode(encoding)
    except LookupError:
        printable_banner = BANNER.encode("ascii", errors="replace").decode("ascii")
    print(printable_banner, file=destination)


def main(argv: list[str] | None = None) -> int:
    """Ponto de entrada da aplicação."""
    ap = argparse.ArgumentParser(
        description="WoFF BHaH II Watchdog — synchronizes the campaign with WoFFBase",
        formatter_class=argparse.RawTextHelpFormatter,
        epilog="""
Examples:
  python -m woff.woff_watchdog                            Normal monitoring
  python -m woff.woff_watchdog --parse-file "A:\\...\\Pilot1Dossier.txt"  Test one file
  python -m woff.woff_watchdog --discover                 Record every detected file
  python -m woff.woff_watchdog --verbose                  Detailed log (DEBUG)
""",
    )
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    ap.add_argument(
        "--config",
        default="config.json",
        help="Path to config.json (default: config.json)",
    )
    ap.add_argument(
        "--discover",
        action="store_true",
        help="Discovery mode: record every detected file",
    )
    ap.add_argument(
        "--parse-file",
        default="",
        help="Test the extraction of one file without starting the watchdog",
    )
    ap.add_argument(
        "--verbose",
        action="store_true",
        help="Detailed log (DEBUG)",
    )
    args = ap.parse_args(argv)

    _print_banner()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    try:
        cfg = load_config(args.config)
    except InvalidConfigurationError as error:
        log.error("Invalid configuration: %s", error)
        return int(ExitCode.USAGE_ERROR)
    logging.getLogger().setLevel(
        logging.DEBUG if args.verbose else getattr(logging, cfg.log_level)
    )

    # Modo Debug de ficheiro único
    if args.parse_file:
        try:
            return run_parse_file(args.parse_file)
        except Exception as error:  # noqa: BLE001 - command boundary: log and exit with an error
            log.error("Could not process file: %s", error)
            return int(ExitCode.RUNTIME_ERROR)

    if not any(os.path.isdir(path) for path in cfg.watch_paths):
        log.error(
            "\nNo valid path found!\n"
            "Edit config.json with the correct paths.\n"
        )
        return int(ExitCode.USAGE_ERROR)

    # Inicializa o orquestrador
    try:
        dog = WoFFWatchdog(cfg, discovery=args.discover, pilot_id="")
        if not dog.start():
            return int(ExitCode.RUNTIME_ERROR)
        dog.run_forever()
    except Exception as error:  # noqa: BLE001 - command boundary: log and exit with an error
        log.error("Could not start or run the watchdog: %s", error)
        return int(ExitCode.RUNTIME_ERROR)
    return int(ExitCode.SUCCESS)


if __name__ == "__main__":
    raise SystemExit(main())
