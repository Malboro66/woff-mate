"""The report file is published whole or not at all (#259)."""

import builtins
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from .. import gerar_relatorio
from ..command_contract import ExitCode

PREVIOUS = "previous complete report"


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """A current folder with a valid configuration and a previous report."""
    watched = tmp_path / "watched"
    watched.mkdir()
    current = tmp_path / "current"
    current.mkdir()
    (current / "config.json").write_text(
        json.dumps({
            "watch_paths": [str(watched)],
            "export_path": str(tmp_path / "unused.sqlite"),
        }),
        encoding="utf-8",
    )
    (current / gerar_relatorio.OUTPUT_FILE).write_text(PREVIOUS, encoding="utf-8")
    monkeypatch.chdir(current)
    return current


def _assert_only_the_previous_report(folder: Path) -> None:
    assert {entry.name for entry in folder.iterdir()} == {
        "config.json", gerar_relatorio.OUTPUT_FILE,
    }
    assert (folder / gerar_relatorio.OUTPUT_FILE).read_text(encoding="utf-8") == PREVIOUS


def test_refused_folder_stops_after_one_attempt(folder, caplog):
    """``tempfile`` would retry almost without end on Windows before Python 3.13."""
    attempts = []

    def refuse(file, *args, **kwargs):
        if str(file).endswith(".tmp"):
            attempts.append(file)
            raise PermissionError("denied")
        return real_open(file, *args, **kwargs)

    real_open = builtins.open
    with (
        patch("builtins.open", refuse),
        patch("tempfile._mkstemp_inner", side_effect=AssertionError("tempfile used")),
    ):
        assert gerar_relatorio.main([]) == ExitCode.RUNTIME_ERROR

    assert len(attempts) == 1
    assert "denied" in caplog.text
    _assert_only_the_previous_report(folder)


@pytest.mark.parametrize("failing", ["_write_report", "os.fsync", "os.replace"])
def test_failure_leaves_only_the_previous_report(folder, failing):
    with patch(f"woff.gerar_relatorio.{failing}", side_effect=OSError("disk full")):
        assert gerar_relatorio.main([]) == ExitCode.RUNTIME_ERROR
    _assert_only_the_previous_report(folder)


def test_interruption_leaves_only_the_previous_report(folder):
    with patch.object(gerar_relatorio, "_write_report", side_effect=KeyboardInterrupt):
        with pytest.raises(KeyboardInterrupt):
            gerar_relatorio.main([])
    _assert_only_the_previous_report(folder)


def test_interruption_while_the_file_is_created_leaves_nothing(folder):
    def interrupt(file, *args, **kwargs):
        opened = real_open(file, *args, **kwargs)
        if str(file).endswith(".tmp"):
            opened.close()
            raise KeyboardInterrupt
        return opened

    real_open = builtins.open
    with patch("builtins.open", interrupt), pytest.raises(KeyboardInterrupt):
        gerar_relatorio.main([])
    _assert_only_the_previous_report(folder)


def test_failed_cleanup_keeps_the_error_code(folder, caplog):
    with (
        patch.object(gerar_relatorio, "_write_report", side_effect=OSError("disk full")),
        patch.object(Path, "unlink", side_effect=PermissionError("in use")),
    ):
        assert gerar_relatorio.main([]) == ExitCode.RUNTIME_ERROR
    assert "disk full" in caplog.text
    assert "in use" in caplog.text


def test_read_only_folder_gives_no_cleanup_warning(folder, caplog):
    """A read-only file system also refuses the removal of a file never created."""
    def refuse(file, *args, **kwargs):
        if str(file).endswith(".tmp"):
            raise OSError("read-only")
        return real_open(file, *args, **kwargs)

    real_open = builtins.open
    with (
        patch("builtins.open", refuse),
        patch.object(Path, "unlink", side_effect=OSError("read-only")),
    ):
        assert gerar_relatorio.main([]) == ExitCode.RUNTIME_ERROR
    assert "Could not generate" in caplog.text
    assert "Could not remove" not in caplog.text


def test_complete_report_replaces_the_previous_one(folder):
    assert gerar_relatorio.main([]) == ExitCode.SUCCESS
    report = (folder / gerar_relatorio.OUTPUT_FILE).read_text(encoding="utf-8")
    assert report.endswith("END OF REPORT\n")
    assert not list(folder.glob("*.tmp")) + list(folder.glob(".*.tmp"))
