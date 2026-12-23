#!/usr/bin/env python3
"""
Módulo de Configuração (config.py)
══════════════════════════════════════════════════════════════════
Responsável por definir, carregar e validar a configuração do
WoFF Watchdog.

Utiliza Dataclasses para garantir um esquema rígido e seguro,
evitando erros de KeyErrors caso o utilizador apague acidentalmente
campos do ficheiro config.json.

Inclui Auto-Deteção do caminho do jogo via Registo do Windows.
══════════════════════════════════════════════════════════════════
"""

from __future__ import annotations

import json
import logging
import math
import ntpath
import os
import stat
import uuid
from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Any, List, Tuple

from .campaign_namespace import (
    CampaignNamespaceConflict,
    canonical_windows_path,
    campaign_namespaces_for_roots,
)
from .version import CONFIG_VERSION

log = logging.getLogger("WoFFWatch")

SUPPORTED_WATCHED_EXTENSIONS = frozenset({".xml", ".txt", ".log"})
_REPARSE_TAG_MOUNT_POINT = 0xA0000003
_REPARSE_TAG_SYMLINK = 0xA000000C


class InvalidConfigurationError(ValueError):
    """Raised when an existing configuration cannot be used safely."""


class UnsupportedConfigVersion(InvalidConfigurationError):
    """Raised when a config was written by a newer, unsupported release."""


def _validate_reparse_components(path: str) -> None:
    """Reject aliases whose filesystem identity cannot be established safely."""
    try:
        candidate = Path(path)
    except ValueError as error:
        raise InvalidConfigurationError(
            "output path identity could not be established"
        ) from error
    current = candidate
    while True:
        try:
            metadata = os.lstat(current)
        except FileNotFoundError:
            if current == current.parent:
                break
            current = current.parent
            continue
        except ValueError as error:
            raise InvalidConfigurationError(
                "output path identity could not be established"
            ) from error
        except OSError as error:
            raise InvalidConfigurationError("output path identity could not be established") from error

        tag = getattr(metadata, "st_reparse_tag", None)
        is_link = stat.S_ISLNK(metadata.st_mode)
        if tag or is_link:
            if tag not in (None, _REPARSE_TAG_MOUNT_POINT, _REPARSE_TAG_SYMLINK) and not is_link:
                raise InvalidConfigurationError("output path uses an unsupported filesystem alias")
            try:
                current.resolve(strict=True)
            except (OSError, RuntimeError, ValueError) as error:
                raise InvalidConfigurationError("output path identity could not be established") from error

        if current == current.parent:
            break
        current = current.parent


def _filesystem_identity(path: str) -> str:
    """Return a canonical identity after resolving supported filesystem aliases."""
    _validate_reparse_components(path)
    try:
        resolved = Path(path).resolve(strict=False)
    except (OSError, RuntimeError, ValueError) as error:
        raise InvalidConfigurationError("output path identity could not be established") from error
    try:
        return canonical_windows_path(str(resolved))
    except ValueError as error:
        raise InvalidConfigurationError(
            "output path identity could not be established"
        ) from error


def _is_same_or_descendant(root: str, candidate: str) -> bool:
    try:
        return ntpath.commonpath((root, candidate)) == root
    except ValueError:
        return False


def _validate_output_isolation(watch_paths: List[str], field: str, output: str) -> None:
    try:
        output_identity = _filesystem_identity(output)
    except InvalidConfigurationError as error:
        raise InvalidConfigurationError(
            f"{field} filesystem identity could not be established"
        ) from error
    for watch_path in watch_paths:
        try:
            watch_identity = _filesystem_identity(watch_path)
        except InvalidConfigurationError as error:
            raise InvalidConfigurationError(
                f"{field} watched-root filesystem identity could not be established"
            ) from error
        if _is_same_or_descendant(watch_identity, output_identity):
            raise InvalidConfigurationError(f"{field} overlaps a watched root")


@dataclass
class WatchdogConfig:
    """Estrutura de configuração rigorosa do WoFF Watchdog."""
    watch_paths: List[str] = field(default_factory=list)
    export_path: str = "C:\\Users\\Public\\WoFFBase\\woff_data.db"
    watched_extensions: List[str] = field(default_factory=lambda: [".txt", ".xml", ".log"])
    stability_timeout_sec: float = 3.0
    stability_check_interval_sec: float = 0.15
    backup_export: bool = True
    discovery_log_path: str = "woff_discovery.log"
    log_level: str = "INFO"
    max_workers: int = 4
    max_pending_events: int = 1024
    config_version: str = CONFIG_VERSION

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        """Validate and normalize every public configuration field."""
        if not isinstance(self.watch_paths, list):
            raise InvalidConfigurationError("watch_paths must be a list")
        self._validate_strings(self.watch_paths, "watch_paths")
        try:
            campaign_namespaces_for_roots(self.watch_paths)
        except CampaignNamespaceConflict as error:
            raise InvalidConfigurationError(str(error)) from error
        for name in ("export_path", "discovery_log_path"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise InvalidConfigurationError(f"{name} must be a nonblank string")
            _validate_output_isolation(self.watch_paths, name, value)
        if not isinstance(self.watched_extensions, list) or not self.watched_extensions:
            raise InvalidConfigurationError("watched_extensions must be a nonempty list")
        self._validate_strings(self.watched_extensions, "watched_extensions")
        normalized_extensions = []
        for extension in self.watched_extensions:
            extension = extension.lower()
            if not extension.startswith(".") or len(extension) == 1 or not extension[1:].isalnum():
                raise InvalidConfigurationError("watched_extensions entries must be extensions such as '.xml'")
            if extension in normalized_extensions:
                raise InvalidConfigurationError("watched_extensions must not contain duplicates")
            if extension not in SUPPORTED_WATCHED_EXTENSIONS:
                raise InvalidConfigurationError(
                    f"watched_extensions entry {extension!r} is not supported"
                )
            normalized_extensions.append(extension)
        self.watched_extensions = normalized_extensions
        for name in ("stability_timeout_sec", "stability_check_interval_sec"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise InvalidConfigurationError(f"{name} must be a finite positive number")
        if self.stability_check_interval_sec >= self.stability_timeout_sec:
            raise InvalidConfigurationError("stability_check_interval_sec must be less than stability_timeout_sec")
        if not isinstance(self.backup_export, bool):
            raise InvalidConfigurationError("backup_export must be a Boolean")
        if isinstance(self.max_workers, bool) or not isinstance(self.max_workers, int) or self.max_workers <= 0:
            raise InvalidConfigurationError("max_workers must be a positive integer")
        if isinstance(self.max_pending_events, bool) or not isinstance(self.max_pending_events, int) or self.max_pending_events <= 0:
            raise InvalidConfigurationError("max_pending_events must be a positive integer")
        if not isinstance(self.log_level, str) or not self.log_level.strip():
            raise InvalidConfigurationError("log_level must be a nonblank string")
        self.log_level = self.log_level.upper()
        if self.log_level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise InvalidConfigurationError("log_level is not supported")
        if not isinstance(self.config_version, str) or self.config_version != CONFIG_VERSION:
            raise UnsupportedConfigVersion(f"Configuration version {self.config_version!r} is invalid or unsupported; this application requires {CONFIG_VERSION!r}.")

    @staticmethod
    def _validate_strings(values: List[str], name: str) -> None:
        if any(not isinstance(value, str) or not value.strip() for value in values):
            raise InvalidConfigurationError(f"{name} entries must be nonblank strings")

    @classmethod
    def from_dict(cls, d: Any) -> "WatchdogConfig":
        """Cria a configuração a partir de um dicionário, avisando sobre chaves inválidas."""
        if not isinstance(d, dict):
            raise InvalidConfigurationError("configuration root must be a JSON object")
        valid_keys = cls.__dataclass_fields__.keys()
        legacy_keys = {"export_schema_version", "app_version"}
        unknown_keys = [k for k in d.keys() if k not in valid_keys and k not in legacy_keys]

        if unknown_keys:
            log.warning(f"⚠ Unknown keys in config.json ignored: {unknown_keys}")
            log.warning("Check the configuration file for typing mistakes.")

        config_version = d.get("config_version", CONFIG_VERSION)
        if not isinstance(config_version, str) or config_version != CONFIG_VERSION:
            raise UnsupportedConfigVersion(
                f"Configuration version {config_version!r} is invalid or unsupported; "
                f"this application requires {CONFIG_VERSION!r}."
            )

        if "export_schema_version" in d:
            log.info("Legacy field 'export_schema_version' ignored.")

        valid = {k: v for k, v in d.items() if k in valid_keys}
        valid["config_version"] = config_version
        return cls(**valid)

    def to_dict(self) -> dict:
        """Converte a configuração para dicionário (para guardar em JSON)."""
        return asdict(self)

    @property
    def campaign_namespaces(self) -> Tuple[str, ...]:
        """Return sanitized stable identities for configured watch roots."""

        return campaign_namespaces_for_roots(self.watch_paths)


def _save_detected_config(path: Path, config: WatchdogConfig) -> bool:
    """Save a detected configuration whole or not at all; a failure is not fatal.

    The temporary name is chosen here because, on Windows, ``tempfile`` before
    Python 3.13 retries almost without end in a folder that refuses new files.
    """
    temporary = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    created = False
    try:
        with open(temporary, "x", encoding="utf-8") as f:
            created = True
            json.dump(config.to_dict(), f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporary, path)
        created = False
        return True
    except (OSError, ValueError) as error:
        log.warning(
            f"⚠ The detected configuration could not be saved at {path}: {error}\n"
            f"  Detected database path: {config.export_path}"
        )
        return False
    finally:
        if created:
            try:
                temporary.unlink(missing_ok=True)
            except OSError as cleanup_error:
                log.warning(f"Could not remove {temporary}: {cleanup_error}")


def load_config(path: str) -> WatchdogConfig:
    """
    Carrega a configuração de um ficheiro JSON.
    Se o ficheiro não existir, tenta auto-detectar o caminho do jogo no Registo
    do Windows e pode usar os valores padrão. Ficheiros existentes malformados
    ou inválidos falham sem serem substituídos.
    """
    p = Path(path)

    if p.exists():
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
            cfg = WatchdogConfig.from_dict(data)
            log.info(f"Configuration loaded: {path}")
            return cfg
        except (InvalidConfigurationError, UnsupportedConfigVersion):
            raise
        except (OSError, UnicodeError, json.JSONDecodeError) as e:
            raise InvalidConfigurationError(f"Could not read config: {e}") from e
    else:
        log.info("config.json not found. Trying auto-detection...")

    # Tenta Auto-Deteção via Registo do Windows
    try:
        from .win_registry import get_woff_install_path
        woff_path = get_woff_install_path()
        if woff_path is None:
            # Registry discovery already supplied the actionable diagnostic.
            # Do not issue a second manual-configuration warning.
            return WatchdogConfig()

        if woff_path:
            default_cfg = WatchdogConfig()
            base_path = Path(woff_path)

            # Configura os caminhos automaticamente
            pilots_path = base_path / "campaigns" / "CampaignData" / "Pilots"

            # Corrigido: Os Logs costumam estar uma pasta acima do caminho base do jogo
            logs_path = base_path.parent / "Logs"
            if not logs_path.exists():
                logs_path = base_path / "Logs"

            # Validação: Será que os caminhos realmente existem no disco?
            valid_pilots = pilots_path.exists()
            valid_logs = logs_path.exists()

            default_cfg.watch_paths = [str(pilots_path), str(logs_path)]
            default_cfg.export_path = str(Path.home() / "Documents" / "WoFFBase" / "woff_data.db")

            default_cfg.validate()

            # Guarda o config para o utilizador poder editar no futuro
            saved = _save_detected_config(p, default_cfg)

            # Feedback inteligente ao utilizador
            if valid_pilots and valid_logs:
                if saved:
                    log.info(f"✓ Auto-detection succeeded! config.json created at: {p}")
                else:
                    log.info("✓ Auto-detection succeeded! The detected paths are used in this run.")
            else:
                log.warning("⚠ Auto-detection found the game in the Registry, but the default folders do not exist:")
                if not valid_pilots:
                    log.warning(f"  -> Pilots not found at: {pilots_path}")
                if not valid_logs:
                    log.warning(f"  -> Logs not found at: {logs_path}")
                log.warning("Edit config.json manually with the correct paths.")

            return default_cfg
    except ImportError:
        log.warning("Registry module unavailable. Using default values.")
    except InvalidConfigurationError:
        raise
    except Exception as e:  # noqa: BLE001 - detection is optional; fall back to the defaults
        log.error(f"Auto-detection failed: {e}")

    # Fallback final se a auto-deteção falhar
    log.warning("Using default values. Edit config.json manually.")
    return WatchdogConfig()
