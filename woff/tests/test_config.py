import math
import os
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

import pytest

from ..config import InvalidConfigurationError, WatchdogConfig, load_config


def valid_config(**overrides):
    values = asdict(WatchdogConfig())
    values.update(overrides)
    return values


@pytest.mark.parametrize(("field", "values"), [
    ("watch_paths", [None, "path", [""], [1]]),
    ("export_path", [None, 1, " "]),
    ("watched_extensions", [None, ".xml", [], ["xml"], ["."], [1], [".XML", ".xml"]]),
    ("stability_timeout_sec", [None, True, "3", 0, -1, math.inf, math.nan]),
    ("stability_check_interval_sec", [None, False, "1", 0, -1, math.inf, math.nan, 3.0]),
    ("backup_export", [None, 0, "true"]),
    ("discovery_log_path", [None, 1, " "]),
    ("log_level", [None, 1, "", "TRACE"]),
    ("max_workers", [None, True, 0, -1, 1.5, "4"]),
    ("max_pending_events", [None, True, 0, -1, 1.5, "1024"]),
    ("config_version", [None, 1, "future"]),
])
def test_invalid_fields_fail_both_construction_paths(field, values):
    for value in values:
        with pytest.raises(InvalidConfigurationError):
            WatchdogConfig(**valid_config(**{field: value}))
        with pytest.raises(InvalidConfigurationError):
            WatchdogConfig.from_dict(valid_config(**{field: value}))


def test_normalization_uses_both_construction_paths():
    direct = WatchdogConfig(log_level="warning", watched_extensions=[".XML", ".Txt"])
    loaded = WatchdogConfig.from_dict(valid_config(log_level="warning", watched_extensions=[".XML", ".Txt"]))
    assert direct.log_level == loaded.log_level == "WARNING"
    assert direct.watched_extensions == loaded.watched_extensions == [".xml", ".txt"]


def test_unsupported_watched_extensions_are_rejected_by_both_construction_paths():
    with pytest.raises(InvalidConfigurationError, match="not supported"):
        WatchdogConfig(watched_extensions=[".dat"])
    with pytest.raises(InvalidConfigurationError, match="not supported"):
        WatchdogConfig.from_dict(valid_config(watched_extensions=[".dat"]))


def test_missing_config_uses_fallback(tmp_path):
    path = tmp_path / "missing.json"
    with patch("woff.win_registry.get_woff_install_path", return_value=None):
        assert load_config(str(path)) == WatchdogConfig()
    assert not path.exists()


@pytest.mark.parametrize("content", [b"{broken", b"[]", b'{"max_workers": true}'])
def test_invalid_existing_config_is_preserved(tmp_path, content):
    path = tmp_path / "config.json"
    path.write_bytes(content)
    with patch("woff.win_registry.get_woff_install_path") as detection:
        with pytest.raises(InvalidConfigurationError):
            load_config(str(path))
    detection.assert_not_called()
    assert path.read_bytes() == content


def test_invalid_autodetected_configuration_is_raised_before_persistence(tmp_path):
    base = tmp_path / "game"
    pilots = base / "campaigns" / "CampaignData" / "Pilots"
    logs = base / "Logs"
    pilots.mkdir(parents=True)
    logs.mkdir()
    config_path = tmp_path / "generated.json"
    original_cwd = Path.cwd()

    try:
        os.chdir(pilots)
        with patch("woff.win_registry.get_woff_install_path", return_value=str(base)):
            with pytest.raises(InvalidConfigurationError, match="discovery_log_path overlaps a watched root"):
                load_config(str(config_path))
    finally:
        os.chdir(original_cwd)

    assert not config_path.exists()


def test_autodetection_falls_back_for_non_validation_failures(tmp_path):
    path = tmp_path / "missing.json"
    with patch("woff.win_registry.get_woff_install_path", side_effect=OSError("registry unavailable")):
        config = load_config(str(path))

    assert config == WatchdogConfig()
    assert not path.exists()


def test_valid_autodetected_configuration_is_persisted_after_validation(tmp_path):
    base = tmp_path / "game"
    pilots = base / "campaigns" / "CampaignData" / "Pilots"
    logs = base / "Logs"
    pilots.mkdir(parents=True)
    logs.mkdir()
    config_path = tmp_path / "generated.json"

    with patch("woff.win_registry.get_woff_install_path", return_value=str(base)):
        config = load_config(str(config_path))

    persisted = load_config(str(config_path))
    assert config.watch_paths == [str(pilots), str(logs)]
    assert persisted.to_dict() == config.to_dict()
    assert config_path.is_file()


@pytest.fixture
def detected_game(tmp_path):
    base = tmp_path / "game"
    pilots = base / "campaigns" / "CampaignData" / "Pilots"
    logs = base / "Logs"
    pilots.mkdir(parents=True)
    logs.mkdir()
    with patch("woff.win_registry.get_woff_install_path", return_value=str(base)):
        yield [str(pilots), str(logs)]


@pytest.mark.parametrize("failing", ["builtins.open", "json.dump", "os.replace"])
def test_detected_paths_are_used_when_the_configuration_cannot_be_saved(
    tmp_path, caplog, detected_game, failing
):
    target = tmp_path / "settings"
    target.mkdir()

    with (
        patch(failing, side_effect=PermissionError("denied")) as attempt,
        caplog.at_level("INFO", logger="WoFFWatch"),
    ):
        config = load_config(str(target / "config.json"))

    assert attempt.call_count == 1
    assert config.watch_paths == detected_game
    assert list(target.iterdir()) == []
    assert "could not be saved" in caplog.text
    assert "denied" in caplog.text
    assert config.export_path in caplog.text
    assert "config.json created" not in caplog.text
    assert "Auto-detection failed" not in caplog.text


def test_interrupted_save_leaves_no_file(tmp_path, detected_game):
    target = tmp_path / "settings"
    target.mkdir()

    with patch("json.dump", side_effect=KeyboardInterrupt):
        with pytest.raises(KeyboardInterrupt):
            load_config(str(target / "config.json"))

    assert list(target.iterdir()) == []


def test_configuration_is_never_saved_through_tempfile(tmp_path, detected_game):
    """On Windows before Python 3.13, tempfile hangs in a protected folder."""
    with patch("tempfile._mkstemp_inner", side_effect=AssertionError("tempfile used")):
        config = load_config(str(tmp_path / "config.json"))

    assert config.watch_paths == detected_game
    assert (tmp_path / "config.json").is_file()
