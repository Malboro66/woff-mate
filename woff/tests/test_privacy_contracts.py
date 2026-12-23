from __future__ import annotations

import ast
import logging
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from woff import win_registry
from woff.config import WatchdogConfig
from woff.campaign_engine import CampaignEngine
from woff.database import DatabaseManager
from woff.discovery import DiscoveryLogger
from woff.handler import FileProcessor, WoFFEventHandler
from woff.identity import PilotIdentityUnavailable
from woff.ingestion.outcome import ProcessingStatus
from woff.ingestion.snapshot import (
    FileGeneration,
    StableFileSnapshot,
)
from woff.models import WoFFPilot


REPO_ROOT = Path(__file__).resolve().parents[2]
PRODUCTION_ROOT = REPO_ROOT / "woff"
FORBIDDEN_NETWORK_IMPORT_ROOTS = frozenset(
    {
        "aiohttp",
        "ftplib",
        "http",
        "httpx",
        "opentelemetry",
        "requests",
        "sentry_sdk",
        "smtplib",
        "socket",
        "telnetlib",
        "urllib",
        "websockets",
    }
)
FORBIDDEN_PERSISTED_CREDENTIAL_NAMES = frozenset(
    {
        "activation",
        "activation_key",
        "activationkey",
        "licence_key",
        "license_key",
        "product_key",
        "productkey",
        "serial",
        "serial_key",
    }
)
FORBIDDEN_REGISTRY_ENUMERATION_CALLS = frozenset({"EnumKey", "EnumValue"})


def _production_python_files() -> list[Path]:
    candidates = set(REPO_ROOT.glob("*.py"))
    candidates.update(PRODUCTION_ROOT.rglob("*.py"))
    candidates.update((REPO_ROOT / "scripts").rglob("*.py"))
    return sorted(path for path in candidates if "tests" not in path.parts)


def _parse(path: Path) -> ast.AST:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _import_roots(path: Path) -> set[str]:
    tree = _parse(path)
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".", 1)[0])
    return roots


def _qt_network_imports(tree: ast.AST) -> list[str]:
    """Qt ships its own network client, which the standard names do not cover."""
    found: list[str] = []
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names = [f"{node.module}.{alias.name}" for alias in node.names]
        found.extend(
            name for name in names
            if name.startswith("PySide6.")
            and name.split(".")[1].startswith(("QtNetwork", "QtWeb"))
        )
    return found


@pytest.mark.parametrize(
    "source",
    [
        "from PySide6 import QtNetwork",
        "import PySide6.QtNetwork",
        "from PySide6.QtNetwork import QNetworkAccessManager",
        "from PySide6.QtWebEngineWidgets import QWebEngineView",
    ],
)
def test_qt_network_import_is_detected(source: str) -> None:
    assert _qt_network_imports(ast.parse(source))
    assert not _qt_network_imports(ast.parse("from PySide6 import QtCore, QtWidgets"))


def test_registry_value_allowlist_is_explicit_and_minimal() -> None:
    allowed = getattr(win_registry, "ALLOWED_WOFF_REGISTRY_VALUES", None)
    assert allowed == frozenset({"CFS3Path"})


def test_registry_discovery_queries_only_the_install_path_value(monkeypatch, tmp_path: Path) -> None:
    (tmp_path / "campaigns" / "CampaignData" / "Pilots").mkdir(parents=True)
    (tmp_path / "Logs").mkdir()
    queried_values: list[str] = []

    class FakeWinReg:
        HKEY_CURRENT_USER = 1

        @staticmethod
        def OpenKey(key: int, sub_key: str):
            return (key, sub_key)

        @staticmethod
        def QueryValueEx(key, value_name: str):
            queried_values.append(value_name)
            return (str(tmp_path), 1)

        @staticmethod
        def CloseKey(key) -> None:
            return None

    monkeypatch.setitem(sys.modules, "winreg", FakeWinReg)

    assert win_registry.get_woff_install_path() == str(tmp_path)
    assert queried_values == ["CFS3Path"]


def test_production_registry_code_never_enumerates_values() -> None:
    violations: list[str] = []
    for path in _production_python_files():
        for node in ast.walk(_parse(path)):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in FORBIDDEN_REGISTRY_ENUMERATION_CALLS
            ):
                violations.append(
                    f"{path.relative_to(REPO_ROOT)}:{node.lineno}:{node.func.attr}"
                )

    assert violations == []


def test_every_registry_value_query_uses_cfs3path_contract() -> None:
    violations: list[str] = []
    for path in _production_python_files():
        for node in ast.walk(_parse(path)):
            if not (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "QueryValueEx"
            ):
                continue

            if len(node.args) < 2:
                violations.append(f"{path.relative_to(REPO_ROOT)}:{node.lineno}:missing-value")
                continue

            value_arg = node.args[1]
            approved = (
                isinstance(value_arg, ast.Name)
                and value_arg.id == "WOFF_REG_VALUE"
            ) or (
                isinstance(value_arg, ast.Constant)
                and value_arg.value == "CFS3Path"
            )
            if not approved:
                violations.append(
                    f"{path.relative_to(REPO_ROOT)}:{node.lineno}:unapproved-value"
                )

    assert violations == []


def test_core_runtime_has_no_network_client_imports() -> None:
    violations: list[str] = []
    for path in _production_python_files():
        forbidden = _import_roots(path) & FORBIDDEN_NETWORK_IMPORT_ROOTS
        forbidden = forbidden | set(_qt_network_imports(_parse(path)))
        if forbidden:
            relative = path.relative_to(REPO_ROOT)
            violations.append(f"{relative}: {sorted(forbidden)}")

    assert violations == []


def test_persisted_surfaces_do_not_define_activation_credentials() -> None:
    config_fields = {name.lower() for name in WatchdogConfig.__dataclass_fields__}
    assert config_fields.isdisjoint(FORBIDDEN_PERSISTED_CREDENTIAL_NAMES)

    database_source = (PRODUCTION_ROOT / "database.py").read_text(encoding="utf-8").lower()
    violations = sorted(
        token for token in FORBIDDEN_PERSISTED_CREDENTIAL_NAMES if token in database_source
    )
    assert violations == []


def test_discovery_never_previews_activation_like_file(tmp_path: Path) -> None:
    log_path = tmp_path / "woff_discovery.log"
    sensitive = tmp_path / "activation_key.txt"
    sensitive.write_text("SYNTHETIC-SECRET-MUST-NOT-BE-LOGGED", encoding="utf-8")

    logger = DiscoveryLogger(str(log_path))
    logger.log_file(str(sensitive), "created")

    log_text = log_path.read_text(encoding="utf-8")
    assert "SYNTHETIC-SECRET-MUST-NOT-BE-LOGGED" not in log_text
    assert "preview blocked by the privacy policy" in log_text.lower()


def test_discovery_previews_known_woff_pilot_log(tmp_path: Path) -> None:
    log_path = tmp_path / "woff_discovery.log"
    pilot_log = tmp_path / "Pilot1Log.txt"
    pilot_log.write_text("SANITIZED-WOFF-CAMPAIGN-DATA", encoding="utf-8")

    logger = DiscoveryLogger(str(log_path))
    logger.log_file(str(pilot_log), "modified")

    log_text = log_path.read_text(encoding="utf-8")
    assert "SANITIZED-WOFF-CAMPAIGN-DATA" in log_text


def test_unknown_supported_file_is_metadata_only_before_ingestion(
    tmp_path: Path, monkeypatch
) -> None:
    log_path = tmp_path / "woff_discovery.log"
    output_dir = tmp_path.parent / f"{tmp_path.name}-outputs"
    output_dir.mkdir()
    unknown = tmp_path / "notes.txt"
    unknown.write_text("PRIVATE-CONTENT-MUST-NOT-BE-READ", encoding="utf-8")
    database = DatabaseManager(str(output_dir / "privacy.db"))
    discovery = DiscoveryLogger(str(log_path))
    handler = WoFFEventHandler(
        WatchdogConfig(watch_paths=[str(tmp_path)], export_path=str(output_dir / "privacy.db")),
        database, CampaignEngine(database), discovery,
    )
    handler.processor.guard = MagicMock()
    handler.processor.db_manager.merge_and_write = MagicMock()
    parsers = [MagicMock(), MagicMock(), MagicMock(), MagicMock()]
    for target, parser in zip(
        (
            "woff.handler.WoFFXMLParser", "woff.handler.WoFFDossierParser",
            "woff.handler.WoFFMissionLogParser", "woff.handler.WoFFPilotDataParser",
        ),
        parsers,
    ):
        monkeypatch.setattr(target, parser)
    try:
        assert handler._handle(str(unknown), "created") is False
        handler.processor.guard.acquire.assert_not_called()
        handler.processor.db_manager.merge_and_write.assert_not_called()
        for parser in parsers:
            parser.assert_not_called()
    finally:
        handler.shutdown()
        database.close()

    logged = log_path.read_text(encoding="utf-8")
    assert "notes.txt" in logged
    assert "Size:" in logged
    assert "PRIVATE-CONTENT-MUST-NOT-BE-READ" not in logged
    assert "preview blocked by the privacy policy" in logged.lower()


def test_identity_dependency_diagnostic_omits_personal_data_and_digest(
    caplog, monkeypatch
) -> None:
    private_name = "PRIVATE PILOT NAME"
    private_directory = "PRIVATE-CAMPAIGN-DIRECTORY"
    digest = "a" * 64
    path = rf"C:\Users\{private_directory}\Pilot1Log.txt"
    snapshot = StableFileSnapshot(
        b"SANITIZED-WOFF-DATA",
        path,
        "Pilot1Log.txt",
        FileGeneration(1, 1, 19, 1, 1, digest),
        2,
    )

    class Parser:
        def __init__(self) -> None:
            self.pilot = WoFFPilot(
                name=private_name, source_file="Pilot1Log.txt"
            )
            self.missions = []
            self.victories = []

        def parse_bytes(self, data: bytes, name: str, *, require_verified_layout=False) -> bool:
            return True

    monkeypatch.setattr("woff.handler.WoFFPilotDataParser", Parser)
    database = MagicMock()
    database.get_slot_epoch.return_value = 0
    database.merge_and_write.side_effect = PilotIdentityUnavailable(
        "stale-dossier-binding", 1
    )
    processor = FileProcessor(database, MagicMock())
    processor.guard = MagicMock()
    processor.guard.acquire.return_value = snapshot
    caplog.set_level(logging.INFO, logger="WoFFWatch")

    assert (
        processor.process(path, "modified").status
        is ProcessingStatus.DEPENDENCY_PENDING
    )

    diagnostics = [
        record.getMessage()
        for record in caplog.records
        if "Pilot identity dependency retained" in record.getMessage()
    ]
    assert diagnostics == [
        "Pilot identity dependency retained: source=Pilot1Log.txt slot=1"
    ]
    diagnostic = diagnostics[0]
    assert private_name not in diagnostic
    assert private_directory not in diagnostic
    assert digest not in diagnostic
