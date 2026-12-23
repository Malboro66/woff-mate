"""Issue #48: bounded size, rotation and coalescing for discovery logs."""

from __future__ import annotations

import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from woff.discovery import DiscoveryLogger

MAX_FILE = 4_000
BACKUPS = 2
EVENT = re.compile(r"^\[[^\]\n]+\] Evento?: ", re.MULTILINE)


@pytest.fixture(autouse=True)
def small_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(DiscoveryLogger, "MAX_FILE_BYTES", MAX_FILE, raising=False)
    monkeypatch.setattr(DiscoveryLogger, "BACKUP_COUNT", BACKUPS, raising=False)


@pytest.fixture
def log_path(tmp_path: Path) -> Path:
    outputs = tmp_path / "outputs"
    outputs.mkdir()
    return outputs / "woff_discovery.log"


def _source(tmp_path: Path, slot: int, content: str) -> Path:
    path = tmp_path / f"Pilot{slot}Log.txt"
    path.write_text(content, encoding="utf-8")
    return path


def _body(slot: int, lines: int = 8) -> str:
    return f"BEGIN-{slot}\n" + f"SYNTHETIC {slot}\n" * lines + f"END-{slot}\n"


def _segments(log_path: Path) -> list[Path]:
    return sorted(log_path.parent.iterdir())


def _total(log_path: Path) -> int:
    return sum(path.stat().st_size for path in _segments(log_path))


def _texts(log_path: Path) -> list[str]:
    return [path.read_text(encoding="utf-8") for path in _segments(log_path)]


def _assert_complete_records(log_path: Path) -> None:
    """Every segment starts with a header and holds only whole event records."""
    for text in _texts(log_path):
        assert "DISCOVERY SESSION" in text[:200]
        for record in EVENT.split(text)[1:]:
            assert "Size: " in record or "Tamanho: " in record  # older logs
            begins = re.findall(r"^BEGIN-(\d+)$", record, re.MULTILINE)
            assert len(begins) <= 1
            assert re.findall(r"^END-(\d+)$", record, re.MULTILINE) == begins
            for slot in begins:
                assert set(re.findall(r"^SYNTHETIC (\d+)$", record, re.MULTILINE)) == {slot}
                assert f"Pilot{slot}Log.txt" in record
                assert record.count("─" * 60 + "\n") == 1


def test_many_small_files_stay_within_budget_with_marker_and_warning(
    tmp_path: Path, log_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    logger = DiscoveryLogger(str(log_path))
    for slot in range(1, 101):
        logger.log_file(str(_source(tmp_path, slot, _body(slot))), "created")
        assert _total(log_path) <= MAX_FILE * (BACKUPS + 1)

    assert len(_segments(log_path)) == BACKUPS + 1
    _assert_complete_records(log_path)
    assert "END-100" in log_path.read_text(encoding="utf-8")
    assert "oldest records were removed" in log_path.read_text(encoding="utf-8")
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert any("limit" in message and "copy" in message for message in warnings)


def test_repeated_sessions_stay_within_budget(tmp_path: Path, log_path: Path) -> None:
    source = _source(tmp_path, 1, _body(1))
    for _ in range(100):
        DiscoveryLogger(str(log_path)).log_file(str(source), "modified")
    assert _total(log_path) <= MAX_FILE * (BACKUPS + 1)
    _assert_complete_records(log_path)


def test_restart_after_rotation_appends_and_keeps_segments(
    tmp_path: Path, log_path: Path
) -> None:
    logger = DiscoveryLogger(str(log_path))
    slot = 0
    while len(_segments(log_path)) == 1:
        slot += 1
        assert slot < 100, "rotation never happened"
        logger.log_file(str(_source(tmp_path, slot, _body(slot))), "created")
    rotated = Path(f"{log_path}.1").read_bytes()
    active = log_path.read_bytes()

    DiscoveryLogger(str(log_path)).log_file(
        str(_source(tmp_path, 999, _body(999))), "created"
    )

    assert Path(f"{log_path}.1").read_bytes() == rotated
    assert log_path.read_bytes().startswith(active)
    combined = "".join(_texts(log_path))
    assert all(f"END-{n}\n" in combined for n in (*range(1, slot + 1), 999))


def test_concurrent_writes_do_not_interleave_or_race_rotation(
    tmp_path: Path, log_path: Path, monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr(DiscoveryLogger, "BACKUP_COUNT", 100, raising=False)
    sources = [_source(tmp_path, slot, _body(slot)) for slot in range(1, 201)]
    logger = DiscoveryLogger(str(log_path))
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda path: logger.log_file(str(path), "modified"), sources))

    _assert_complete_records(log_path)
    assert all(path.stat().st_size <= MAX_FILE for path in _segments(log_path))
    combined = "".join(_texts(log_path))
    assert sorted(map(int, re.findall(r"^END-(\d+)$", combined, re.MULTILINE))) == list(
        range(1, 201)
    )
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


def test_unchanged_preview_is_coalesced_until_content_changes(
    tmp_path: Path, log_path: Path
) -> None:
    source = _source(tmp_path, 1, _body(1))
    twin = _source(tmp_path, 2, _body(1))
    logger = DiscoveryLogger(str(log_path))
    for _ in range(3):
        logger.log_file(str(source), "modified")
    text = log_path.read_text(encoding="utf-8")
    assert len(EVENT.findall(text)) == 3
    assert text.count("END-1\n") == 1
    assert text.count("Preview unchanged") == 2

    logger.log_file(str(twin), "modified")
    source.write_text("CHANGED\n", encoding="utf-8")
    logger.log_file(str(source), "modified")
    text = log_path.read_text(encoding="utf-8")
    assert text.count("END-1\n") == 2
    assert text.count("CHANGED\n") == 1


def test_coalesced_preview_is_always_present_in_the_same_segment(
    tmp_path: Path, log_path: Path
) -> None:
    source = _source(tmp_path, 1, _body(1))
    logger = DiscoveryLogger(str(log_path))
    for _ in range(100):
        logger.log_file(str(source), "modified")
    assert len(_segments(log_path)) == BACKUPS + 1
    assert all(text.count("END-1\n") == 1 for text in _texts(log_path))

    log_path.unlink()
    logger.log_file(str(source), "modified")
    assert log_path.read_text(encoding="utf-8").count("END-1\n") == 1


def test_record_larger_than_a_segment_keeps_metadata_and_marks_omission(
    tmp_path: Path, log_path: Path
) -> None:
    logger = DiscoveryLogger(str(log_path))
    logger.log_file(str(_source(tmp_path, 1, _body(1, 700))), "created")
    text = "".join(_texts(log_path))
    assert "Pilot1Log.txt" in text
    assert "BEGIN-1" not in text
    assert "Preview omitted" in text
    assert _total(log_path) <= MAX_FILE * (BACKUPS + 1)


def test_large_source_remains_preview_free(tmp_path: Path, log_path: Path) -> None:
    source = _source(tmp_path, 1, "RAW" + "x" * 1_000_000)
    DiscoveryLogger(str(log_path)).log_file(str(source), "created")
    text = log_path.read_text(encoding="utf-8")
    assert "too large — no preview" in text
    assert "RAW" not in text


def test_oversized_log_from_older_version_is_trimmed_to_whole_records(
    tmp_path: Path, log_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    source = _source(tmp_path, 1, _body(1))
    header = f"\n{'═' * 60}\nSESSÃO DE DESCOBERTA — 2026-01-01T00:00:00\n{'═' * 60}\n"
    record = (
        "\n[2026-01-01T00:00:00.000001] Evento: MODIFIED\n"
        f"Ficheiro: {source}\nTamanho: 10 bytes | Extensão: .txt\n"
        f"{'─' * 40} Conteúdo (10/10B) {'─' * 10}\n{_body(1)}\n{'─' * 60}\n"
    )
    log_path.write_text(header + record * 100 + "NEWEST\n", encoding="utf-8")

    DiscoveryLogger(str(log_path))

    assert _total(log_path) <= MAX_FILE * (BACKUPS + 1)
    _assert_complete_records(log_path)
    kept = Path(f"{log_path}.1").read_text(encoding="utf-8")
    assert "NEWEST" in kept
    assert "oldest records were removed" in kept
    assert any(r.levelno == logging.WARNING for r in caplog.records)


@pytest.mark.parametrize("suffix", ["", ".1"])
def test_unrelated_existing_file_is_never_rotated_or_modified(
    tmp_path: Path, log_path: Path, suffix: str, caplog: pytest.LogCaptureFixture
) -> None:
    foreign = Path(f"{log_path}{suffix}")
    foreign.write_bytes(b"USER-NOTES\n" * 1_000)
    logger = DiscoveryLogger(str(log_path))
    for slot in range(1, 60):
        logger.log_file(str(_source(tmp_path, slot, _body(slot))), "created")
    assert foreign.read_bytes() == b"USER-NOTES\n" * 1_000
    assert _segments(log_path) == [foreign]
    assert any(r.levelno == logging.ERROR for r in caplog.records)


def test_blocked_rotation_omits_events_then_recovers_with_marker(
    tmp_path: Path, log_path: Path, monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    logger = DiscoveryLogger(str(log_path))

    def locked(*_args: object) -> None:
        raise PermissionError("synthetic sharing violation")

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", locked)
        for slot in range(1, 60):
            logger.log_file(str(_source(tmp_path, slot, _body(slot))), "created")
        assert _segments(log_path) == [log_path]
        assert log_path.stat().st_size <= MAX_FILE
    assert len([r for r in caplog.records if r.levelno >= logging.WARNING]) == 1

    written = len(EVENT.findall(log_path.read_text(encoding="utf-8")))
    logger.log_file(str(_source(tmp_path, 60, _body(60))), "created")
    _assert_complete_records(log_path)
    text = log_path.read_text(encoding="utf-8")
    assert f"{59 - written} event(s) not recorded" in text
    assert "END-60" in text


def test_failed_write_leaves_no_partial_record(
    tmp_path: Path, log_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    logger = DiscoveryLogger(str(log_path))
    before = log_path.read_bytes()
    real_open = open

    class ShortWriter:
        def __init__(self, raw) -> None:
            self.raw = raw

        def __enter__(self):
            return self

        def __exit__(self, *_args: object) -> None:
            self.raw.close()

        def __getattr__(self, name: str):
            return getattr(self.raw, name)

        def write(self, data: bytes) -> int:
            return self.raw.write(data[: len(data) // 2])

    def short_open(path, mode="r", *args, **kwargs):
        handle = real_open(path, mode, *args, **kwargs)
        return ShortWriter(handle) if mode == "ab" else handle

    with monkeypatch.context() as patch:
        patch.setattr("woff.discovery.open", short_open, raising=False)
        logger.log_file(str(_source(tmp_path, 1, _body(1))), "created")
    assert log_path.read_bytes() == before

    logger.log_file(str(_source(tmp_path, 1, _body(1))), "created")
    text = log_path.read_text(encoding="utf-8")
    assert "1 event(s) not recorded" in text
    assert text.count("END-1\n") == 1


def test_active_limits_are_announced_at_start(
    log_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="WoFFWatch")
    DiscoveryLogger(str(log_path))
    text = log_path.read_text(encoding="utf-8")
    for announced in (caplog.text, text):
        assert "12000" in announced
        assert str(MAX_FILE) in announced
        assert str(MAX_FILE * (BACKUPS + 1)) in announced


def test_default_budget_is_ten_mebibytes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()
    assert DiscoveryLogger.MAX_FILE_BYTES * (DiscoveryLogger.BACKUP_COUNT + 1) == (
        10 * 1024 * 1024
    )


def _old_version_log(log_path: Path, source: Path) -> bytes:
    header = f"\n{'═' * 60}\nSESSÃO DE DESCOBERTA — 2026-01-01T00:00:00\n{'═' * 60}\n"
    record = (
        "\n[2026-01-01T00:00:00.000001] Evento: MODIFIED\n"
        f"Ficheiro: {source}\nTamanho: 10 bytes | Extensão: .txt\n"
        f"{'─' * 40} Conteúdo (10/10B) {'─' * 10}\n{_body(1)}\n{'─' * 60}\n"
    )
    log_path.write_text(header + record * 100, encoding="utf-8")
    return log_path.read_bytes()


def test_trimming_an_old_log_is_published_only_when_complete(
    tmp_path: Path, log_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = _old_version_log(log_path, _source(tmp_path, 1, _body(1)))
    temporary = Path(f"{log_path}.tmp")
    # Leftover of a process that died while writing the trimmed copy.
    temporary.write_text("\nSESSÃO DE DESCOBERTA — cut\nBEGIN-1\n", encoding="utf-8")
    real_replace = os.replace
    seen = []

    def checked_replace(source, target) -> None:
        if Path(source) == temporary:
            assert log_path.read_bytes() == original
            assert _segments(log_path) == [log_path, temporary]
            seen.append(target)
        real_replace(source, target)

    monkeypatch.setattr(os, "replace", checked_replace)
    DiscoveryLogger(str(log_path))

    assert seen == [log_path]
    assert _segments(log_path) == [log_path, Path(f"{log_path}.1")]
    _assert_complete_records(log_path)


def test_failed_trim_keeps_the_old_log_untouched(
    tmp_path: Path, log_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = _old_version_log(log_path, _source(tmp_path, 1, _body(1)))

    def full(_descriptor: int) -> None:
        raise OSError("synthetic disk full")

    monkeypatch.setattr(os, "fsync", full)
    DiscoveryLogger(str(log_path))
    assert _segments(log_path) == [log_path]
    assert log_path.read_bytes() == original


@pytest.mark.parametrize("suffix", ["", ".2"])
def test_unreadable_segment_disables_logging_instead_of_failing_startup(
    tmp_path: Path, log_path: Path, monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture, suffix: str,
) -> None:
    DiscoveryLogger(str(log_path))
    locked = Path(f"{log_path}{suffix}")
    locked.write_bytes(log_path.read_bytes())
    before = [path.read_bytes() for path in _segments(log_path)]
    real_open = open

    def locked_open(path, *args, **kwargs):
        if Path(path) == locked:
            raise PermissionError("synthetic sharing violation")
        return real_open(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr("woff.discovery.open", locked_open, raising=False)
        logger = DiscoveryLogger(str(log_path))
        logger.log_file(str(_source(tmp_path, 1, _body(1))), "created")
    assert logger.enabled is False
    assert [path.read_bytes() for path in _segments(log_path)] == before
    assert any(r.levelno == logging.ERROR for r in caplog.records)


def test_blocked_rotation_at_start_delays_the_session_header(
    tmp_path: Path, log_path: Path, monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    DiscoveryLogger(str(log_path))
    with open(log_path, "ab") as target:
        target.write(b"x" * (MAX_FILE - log_path.stat().st_size - 300))
    before = log_path.read_bytes()

    def locked(*_args: object) -> None:
        raise PermissionError("synthetic sharing violation")

    caplog.clear()
    caplog.set_level(logging.INFO, logger="WoFFWatch")
    source = _source(tmp_path, 1, "")
    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", locked)
        logger = DiscoveryLogger(str(log_path))
        logger.log_file(str(source), "created")
        assert log_path.read_bytes() == before
    assert len([r for r in caplog.records if r.levelno == logging.WARNING]) == 1
    assert "Modo descoberta ativo" not in caplog.text

    logger.log_file(str(source), "created")
    text = log_path.read_text(encoding="utf-8")
    assert "Limits: " in text
    assert "1 event(s) not recorded" in text
    assert text.index("Limits: ") < text.index("Event: ")


def test_blocked_rotation_warns_even_after_a_write_error(
    tmp_path: Path, log_path: Path, monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    logger = DiscoveryLogger(str(log_path))
    source = _source(tmp_path, 1, _body(1))

    def failed(*_args: object) -> None:
        raise OSError("synthetic failure")

    with monkeypatch.context() as patch:
        patch.setattr(logger, "_write", failed)
        logger.log_file(str(source), "created")
    with open(log_path, "ab") as target:
        target.write(b"x" * (MAX_FILE - log_path.stat().st_size))
    monkeypatch.setattr(os, "replace", failed)
    logger.log_file(str(source), "created")
    logger.log_file(str(source), "created")
    assert len([r for r in caplog.records if r.levelno == logging.WARNING]) == 1


def _header_start(title: str) -> bytes:
    text = f"\n{'═' * 60}\n{title}"
    return text.replace("\n", os.linesep).encode("utf-8")


@pytest.mark.parametrize("title", ["DISCOVERY SESSION", "SESSÃO DE DESCOBERTA"])
@pytest.mark.parametrize("cut", ["empty", "newline", "inside a character", "title"])
@pytest.mark.parametrize("suffix", ["", ".tmp"])
def test_interrupted_header_is_recovered_at_the_next_start(
    tmp_path: Path, log_path: Path, suffix: str, cut: str, title: str
) -> None:
    source = _source(tmp_path, 1, _body(1))
    if suffix:
        _old_version_log(log_path, source)
    start = _header_start(title)
    newline = len(os.linesep)
    length = {
        "empty": 0, "newline": newline, "inside a character": newline + 4,
        "title": len(start) - 1,
    }[cut]
    Path(f"{log_path}{suffix}").write_bytes(start[:length])

    logger = DiscoveryLogger(str(log_path))
    logger.log_file(str(source), "created")

    assert logger.enabled is True
    text = log_path.read_text(encoding="utf-8")
    assert "END-1\n" in text
    # The leftover is dropped, so a second interruption can be recovered too.
    assert text.startswith(_header_start("DISCOVERY SESSION").decode("utf-8").replace(os.linesep, "\n"))
    assert not Path(f"{log_path}.tmp").exists()
    # The recovered file is still recognised by later sessions.
    assert DiscoveryLogger(str(log_path)).enabled is True


@pytest.mark.parametrize(
    "content", ["═══ my notes ═══\n".encode("utf-8"), b"\nnotes\n", b"DISCOVERY"]
)
def test_unrelated_temporary_is_not_mistaken_for_an_interrupted_header(
    tmp_path: Path, log_path: Path, content: bytes
) -> None:
    original = _old_version_log(log_path, _source(tmp_path, 1, _body(1)))
    foreign = Path(f"{log_path}.tmp")
    foreign.write_bytes(content)

    assert DiscoveryLogger(str(log_path)).enabled is False
    assert foreign.read_bytes() == content
    assert log_path.read_bytes() == original


def _symlink(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError) as error:
        pytest.skip(f"symbolic links are not available: {error}")


@pytest.mark.parametrize("target_state", ["discovery log", "empty", "missing"])
@pytest.mark.parametrize("suffix", [".tmp", ".1", ".2"])
def test_linked_auxiliary_file_is_rejected(
    tmp_path: Path, log_path: Path, suffix: str, target_state: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    original = _old_version_log(log_path, _source(tmp_path, 1, _body(1)))
    outside = tmp_path / "outside.log"
    if target_state != "missing":
        outside.write_bytes(original if target_state == "discovery log" else b"")
    link = Path(f"{log_path}{suffix}")
    _symlink(link, outside)

    logger = DiscoveryLogger(str(log_path))
    logger.log_file(str(_source(tmp_path, 1, _body(1))), "created")

    if target_state == "missing":
        assert not outside.exists()
    else:
        assert outside.read_bytes() == (
            original if target_state == "discovery log" else b""
        )
    assert link.is_symlink()
    assert log_path.read_bytes() == original
    assert logger.enabled is False
    assert any(
        r.levelno == logging.ERROR and str(link) in r.getMessage()
        for r in caplog.records
    )


@pytest.mark.parametrize("kind", ["link", "unrelated file"])
def test_temporary_that_appears_after_startup_is_not_overwritten(
    tmp_path: Path, log_path: Path, kind: str
) -> None:
    source = _source(tmp_path, 1, _body(1))
    logger = DiscoveryLogger(str(log_path))
    original = _old_version_log(log_path, source)
    outside = tmp_path / "outside.log"
    outside.write_bytes(original)
    temporary = Path(f"{log_path}.tmp")
    if kind == "link":
        _symlink(temporary, outside)
    else:
        temporary.write_bytes(b"USER-NOTES\n")

    logger.log_file(str(source), "created")

    assert outside.read_bytes() == original
    assert log_path.read_bytes() == original
    if kind == "link":
        assert temporary.is_symlink()
    else:
        assert temporary.read_bytes() == b"USER-NOTES\n"


def test_main_log_may_be_a_link(tmp_path: Path, log_path: Path) -> None:
    real = tmp_path / "real" / "discovery.log"
    real.parent.mkdir()
    _symlink(log_path, real)
    logger = DiscoveryLogger(str(log_path))
    for slot in range(1, 30):
        logger.log_file(str(_source(tmp_path, slot, _body(slot))), "created")
    assert log_path.is_symlink()
    assert len(_segments(real)) == BACKUPS + 1
    _assert_complete_records(real)


posix_only = pytest.mark.skipif(os.name != "posix", reason="POSIX file modes")


def _mode(path: Path) -> int:
    return path.stat().st_mode & 0o777


@posix_only
@pytest.mark.parametrize("mode", [0o600, 0o660])
def test_rotation_keeps_the_mode_of_the_previous_segment(
    tmp_path: Path, log_path: Path, mode: int
) -> None:
    logger = DiscoveryLogger(str(log_path))
    log_path.chmod(mode)
    for slot in range(1, 60):
        logger.log_file(str(_source(tmp_path, slot, _body(slot))), "created")
    assert len(_segments(log_path)) == BACKUPS + 1
    assert {_mode(path) for path in _segments(log_path)} == {mode}


@posix_only
def test_mode_is_kept_when_the_process_stops_between_rotation_and_write(
    tmp_path: Path, log_path: Path
) -> None:
    DiscoveryLogger(str(log_path))
    log_path.chmod(0o600)
    log_path.rename(f"{log_path}.1")
    DiscoveryLogger(str(log_path))
    assert _mode(log_path) == 0o600


@posix_only
def test_trimmed_copy_is_never_more_open_than_the_old_log(
    tmp_path: Path, log_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _old_version_log(log_path, _source(tmp_path, 1, _body(1)))
    log_path.chmod(0o600)
    real_fsync = os.fsync
    seen = []

    def checked_fsync(descriptor: int) -> None:
        seen.append(os.fstat(descriptor).st_mode & 0o777)
        real_fsync(descriptor)

    monkeypatch.setattr(os, "fsync", checked_fsync)
    DiscoveryLogger(str(log_path))
    assert seen == [0o600]
    assert [_mode(path) for path in _segments(log_path)] == [0o600, 0o600]
