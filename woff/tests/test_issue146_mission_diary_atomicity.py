"""Issue #146: a stored mission always commits together with its diary."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from ..campaign_engine import CampaignEngine
from ..config import WatchdogConfig
from ..database import DatabaseManager
from ..handler import FileProcessor, WoFFEventHandler
from ..ingestion.outcome import ProcessingOutcome, ProcessingReason, ProcessingStatus
from ..narrative_generator import narrative_generator
from .test_live_ingestion_completeness import _dossier, _log_record

GENERATE = "woff.campaign_engine.narrative_generator.generate"


class Campaign:
    def __init__(self, base: Path) -> None:
        self.root = base / "campaign"
        self.root.mkdir(exist_ok=True)
        self.database_path = base / "campaign.sqlite"
        self.log = self.root / "Pilot1Log.txt"
        self.dossier = self.root / "Pilot1Dossier.txt"
        if not self.dossier.exists():
            self.dossier.write_bytes(_dossier())
        self.open()

    def open(self) -> None:
        """Start as after a process restart, replaying the Dossier first."""
        config = WatchdogConfig(
            watch_paths=[str(self.root)],
            export_path=str(self.database_path),
            stability_timeout_sec=0.01,
            stability_check_interval_sec=0.001,
        )
        self.database = DatabaseManager(
            config.export_path, campaign_namespaces=config.campaign_namespaces
        )
        self.processor = FileProcessor(
            self.database,
            CampaignEngine(self.database),
            stability_timeout=config.stability_timeout_sec,
            stability_interval=config.stability_check_interval_sec,
            watch_roots=config.watch_paths,
        )
        outcome = self.processor.process(str(self.dossier), "initial")
        assert outcome.status is ProcessingStatus.SUCCESS

    def restart(self) -> None:
        self.database.close()
        self.open()

    def write_log(self, *days: int, note: str = "Synthetic mission.") -> None:
        self.log.write_text(
            f"{len(days)}\n" + "".join(_log_record(day, note) for day in days),
            encoding="cp1252",
        )

    def import_log(self, *days: int, note: str = "Synthetic mission.") -> ProcessingOutcome:
        self.write_log(*days, note=note)
        return self.processor.process(str(self.log), "modified")

    def rows(self, query: str) -> list[tuple]:
        # A separate connection observes committed state only.
        connection = sqlite3.connect(self.database_path)
        try:
            return connection.execute(query).fetchall()
        finally:
            connection.close()

    def diaries(self) -> list[tuple]:
        """Every stored mission day with its number of diary entries."""
        return self.rows(
            """
            SELECT CAST(substr(m.date, 9) AS INTEGER), COUNT(d.id)
            FROM missions m LEFT JOIN diary_entries d ON d.missionId = m.id
            GROUP BY m.id ORDER BY m.date
            """
        )

    def rpg_rows(self) -> int:
        return self.rows("SELECT COUNT(*) FROM pilot_rpg_stats")[0][0]


@pytest.fixture
def campaign(tmp_path: Path) -> Iterator[Campaign]:
    instance = Campaign(tmp_path)
    try:
        yield instance
    finally:
        instance.database.close()


def _raise(*_args: object) -> str:
    raise ValueError("injected permanent failure")


def _empty(*_args: object) -> str:
    return ""


def _fail_on_day(day: int) -> Callable[..., str]:
    original = narrative_generator.generate

    def generate(pilot_name: str, mission: dict) -> str:
        if mission["date"].endswith(f"-{day:02d}"):
            raise ValueError("injected permanent failure")
        return original(pilot_name, mission)

    return generate


def test_every_new_mission_gets_one_diary(campaign: Campaign) -> None:
    assert campaign.import_log(5, 6, 7).status is ProcessingStatus.SUCCESS
    assert campaign.diaries() == [(5, 1), (6, 1), (7, 1)]
    assert campaign.rpg_rows() == 1

    assert campaign.import_log(5, 6, 7, 8, 9).status is ProcessingStatus.SUCCESS
    assert campaign.diaries() == [(5, 1), (6, 1), (7, 1), (8, 1), (9, 1)]


def test_earlier_diary_uses_its_own_mission_and_date(
    campaign: Campaign, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(GENERATE, lambda name, mission: f"{name}|{mission['date']}")

    campaign.import_log(5, 6)

    assert campaign.rows(
        "SELECT entry_date, narrative FROM diary_entries "
        "WHERE missionId IS NOT NULL ORDER BY entry_date"
    ) == [
        ("1917-04-05", "Alice Able|1917-04-05"),
        ("1917-04-06", "Alice Able|1917-04-06"),
    ]


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        (_raise, ProcessingReason.UNEXPECTED_ERROR),
        (_empty, ProcessingReason.PERSISTENCE_REJECTED),
    ],
)
def test_permanent_failure_stores_nothing_and_next_import_recovers(
    campaign: Campaign,
    monkeypatch: pytest.MonkeyPatch,
    failure: Callable[..., str],
    reason: ProcessingReason,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with monkeypatch.context() as patch:
        patch.setattr(GENERATE, failure)
        outcome = campaign.import_log(5)
    assert outcome.status is ProcessingStatus.PERMANENT_REJECTION
    assert outcome.reason is reason
    assert any(record.levelname == "ERROR" for record in caplog.records)
    assert campaign.diaries() == []
    assert campaign.rpg_rows() == 0

    # A newer mission arrives before the failed one was ever retried.
    assert campaign.import_log(5, 6).status is ProcessingStatus.SUCCESS
    assert campaign.diaries() == [(5, 1), (6, 1)]


@pytest.mark.parametrize("failing_day", [5, 6, 7])
def test_failure_at_any_mission_keeps_previous_import_intact(
    campaign: Campaign, monkeypatch: pytest.MonkeyPatch, failing_day: int
) -> None:
    campaign.import_log(4)
    before = campaign.rows("SELECT * FROM diary_entries ORDER BY id")
    stats = campaign.rows("SELECT * FROM pilot_rpg_stats")

    with monkeypatch.context() as patch:
        patch.setattr(GENERATE, _fail_on_day(failing_day))
        outcome = campaign.import_log(4, 5, 6, 7)

    assert outcome.status is ProcessingStatus.PERMANENT_REJECTION
    assert campaign.diaries() == [(4, 1)]
    assert campaign.rows("SELECT * FROM diary_entries ORDER BY id") == before
    assert campaign.rows("SELECT * FROM pilot_rpg_stats") == stats


def test_unchanged_replay_succeeds_without_duplicates(campaign: Campaign) -> None:
    campaign.import_log(5, 6)
    diary = campaign.rows("SELECT * FROM diary_entries ORDER BY id")
    stats = campaign.rows("SELECT * FROM pilot_rpg_stats")

    campaign.restart()
    outcome = campaign.processor.process(str(campaign.log), "initial")

    assert outcome.status is ProcessingStatus.SUCCESS
    assert campaign.diaries() == [(5, 1), (6, 1)]
    assert campaign.rows("SELECT * FROM diary_entries ORDER BY id") == diary
    assert campaign.rows("SELECT * FROM pilot_rpg_stats") == stats


def test_old_missions_without_diary_are_not_backfilled(campaign: Campaign) -> None:
    campaign.import_log(5, 6)
    with campaign.database.transaction() as connection:
        connection.execute("DELETE FROM diary_entries WHERE entry_date = '1917-04-05'")

    assert campaign.import_log(5, 6, 7).status is ProcessingStatus.SUCCESS

    assert campaign.diaries() == [(5, 0), (6, 1), (7, 1)]


def test_corrected_latest_mission_replaces_its_diary(
    campaign: Campaign, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(GENERATE, lambda _name, mission: mission["notes"])
    campaign.import_log(5, 6, note="First version.")

    assert (
        campaign.import_log(5, 6, note="Corrected.").status
        is ProcessingStatus.SUCCESS
    )

    assert campaign.diaries() == [(5, 1), (6, 1)]
    assert campaign.rows(
        "SELECT narrative FROM diary_entries WHERE entry_date = '1917-04-06'"
    ) == [("Corrected.",)]


def test_transient_failure_rolls_back_and_replays_once(
    campaign: Campaign, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = campaign.database.save_diary_entry
    calls = 0

    def busy_on_second_write(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise sqlite3.OperationalError("database is locked")
        return original(*args, **kwargs)

    monkeypatch.setattr(campaign.database, "save_diary_entry", busy_on_second_write)

    outcome = campaign.import_log(5, 6)
    assert outcome.status is ProcessingStatus.TRANSIENT_FAILURE
    assert campaign.diaries() == []

    replayed = campaign.processor.replay(outcome, "modified")
    assert replayed.status is ProcessingStatus.SUCCESS
    assert campaign.diaries() == [(5, 1), (6, 1)]


@pytest.mark.parametrize(
    "boundary", ["merge_and_write", "save_diary_entry", "update_pilot_rpg_stats"]
)
def test_process_exit_after_each_write_leaves_no_partial_import(
    tmp_path: Path, boundary: str
) -> None:
    """Kill a real process right after each write, then restart and import."""
    child = f"""
import os, sys
from pathlib import Path
from woff.tests.test_issue146_mission_diary_atomicity import Campaign
campaign = Campaign(Path(sys.argv[1]))
original = campaign.database.{boundary}
def write_then_exit(*args, **kwargs):
    original(*args, **kwargs)
    os._exit(77)
campaign.database.{boundary} = write_then_exit
campaign.import_log(5, 6)
"""
    repository = str(Path(__file__).resolve().parents[2])
    result = subprocess.run(
        [sys.executable, "-c", child, str(tmp_path)],
        cwd=repository,
        env={**os.environ, "PYTHONPATH": repository},
        capture_output=True,
        timeout=60,
    )
    assert result.returncode == 77, result.stderr

    campaign = Campaign(tmp_path)
    try:
        assert campaign.diaries() == []
        assert campaign.rpg_rows() == 0
        outcome = campaign.processor.process(str(campaign.log), "initial")
        assert outcome.status is ProcessingStatus.SUCCESS
        assert campaign.diaries() == [(5, 1), (6, 1)]
        assert campaign.rpg_rows() == 1
    finally:
        campaign.database.close()


def test_final_source_check_still_covers_the_diary_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Issue #142 source guard runs after the last derived write."""
    campaign = Campaign(tmp_path)
    config = WatchdogConfig(
        watch_paths=[str(campaign.root)],
        export_path=str(campaign.database_path),
        stability_timeout_sec=0.05,
        stability_check_interval_sec=0.001,
        max_workers=1,
    )
    handler = WoFFEventHandler(
        config, campaign.database, CampaignEngine(campaign.database)
    )
    campaign.write_log(5, 6)
    original = narrative_generator.generate
    rewritten = False

    def rewrite_source_once(pilot_name: str, mission: dict) -> str:
        nonlocal rewritten
        if not rewritten:
            rewritten = True
            campaign.write_log(5, 6, 7)
        return original(pilot_name, mission)

    monkeypatch.setattr(GENERATE, rewrite_source_once)
    try:
        outcome = handler.processor.process(str(campaign.log), "modified")
        assert outcome.status is ProcessingStatus.SUCCESS
        assert campaign.diaries() == [(5, 1), (6, 1), (7, 1)]
    finally:
        handler.shutdown()
        campaign.database.close()
