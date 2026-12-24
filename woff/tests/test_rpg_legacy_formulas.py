"""Current fatigue, morale and stress, before the social RPG replaces them.

These tests describe what the application does, not what it should do. The cases
are those that docs/architecture/rpg-legacy-inventory.md assigns to this file.
Every career and name is fictional.
"""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from unittest.mock import Mock

import pytest

from ..ingestion.outcome import ProcessingStatus
from ..rpg_system import RPGSystem, rpg_system
from .dossier_support import verified_dossier_lines
from .test_dossier_parser import _encode_dossier
from .test_issue43_mission_victories import ClaimCampaign, _claim
from .test_live_ingestion_completeness import _log_record

SHOT_DOWN = {"result": "Shot Down"}
QUIET = {"result": "Completed"}


@pytest.fixture
def rpg() -> RPGSystem:
    """The formulas without their random part."""
    return RPGSystem(rng=Mock(random=Mock(return_value=1.0)))


@pytest.mark.parametrize(("quiet_missions", "stress"), [(0, 20), (4, 20), (5, 0)])
def test_stress_reads_the_five_latest_missions(rpg, quiet_missions, stress) -> None:
    assert rpg.calculate_stress([*[QUIET] * quiet_missions, SHOT_DOWN]) == stress


@pytest.mark.parametrize(
    ("earlier", "fatigue"),
    [
        ("1917-04-10", 30),
        ("1917-04-07", 30),
        ("1917-04-06", 15),
    ],
)
def test_fatigue_reads_four_calendar_dates_with_the_latest_one(rpg, earlier, fatigue) -> None:
    assert rpg.calculate_fatigue([{"date": "1917-04-10"}, {"date": earlier}]) == fatigue


def test_the_four_dates_cross_the_end_of_a_month(rpg) -> None:
    dates = ("1917-03-02", "1917-02-27", "1917-02-26")
    assert rpg.calculate_fatigue([{"date": date} for date in dates]) == 30


@pytest.mark.parametrize(
    ("status", "morale"),
    [
        ("Wounded", 55),
        ("hospital", 55),
        ("Hospital", 55),
        ("LEAVE", 55),
        ("Invalided", 55),
        ("In Hospital", 75),
        ("On Leave", 75),
        ("Active", 75),
        ("", 75),
        (None, 75),
    ],
)
def test_only_the_exact_status_words_lower_morale(rpg, status, morale) -> None:
    assert rpg.calculate_morale([], status) == morale


def test_damage_with_a_wound_counts_in_fatigue_and_not_in_morale(rpg) -> None:
    mission = {"date": "1917-04-10", "woundsReceived": True, "damageReceived": True}
    assert rpg.calculate_fatigue([mission]) == 30
    assert rpg.calculate_morale([mission], "Active") == 65


class Career(ClaimCampaign):
    def values(self) -> tuple:
        [row] = self.rows("SELECT fatigue, morale, stress FROM pilot_rpg_stats")
        return row

    def import_status(self, status: str) -> None:
        self.dossier.write_bytes(_encode_dossier(verified_dossier_lines({
            3: "Captain", 4: "Alice", 5: "Able", 11: "60", 16: "1", 17: "1",
            41: "50", 46: "2", 52: "10", 60: status, 83: "No. 56 Squadron RFC",
            84: "SE.5a", 88: "Filescamp", 89: "Arras",
        }), "Pilot1Dossier.txt"))
        outcome = self.processor.process(str(self.dossier), "modified")
        assert outcome.status is ProcessingStatus.SUCCESS


@pytest.fixture
def draws(monkeypatch) -> Mock:
    """The random source of the application; each test chooses what it returns."""
    rng = Mock(random=Mock(return_value=1.0), randint=Mock(return_value=0))
    monkeypatch.setattr(rpg_system, "rng", rng)
    return rng


@pytest.fixture
def career(tmp_path: Path, draws: Mock) -> Iterator[Career]:
    instance = Career(tmp_path)
    try:
        instance.import_missions(6, 7)
        assert instance.values() == (30, 75, 0)
        draws.random.reset_mock()
        # From here on, a new draw changes all three values.
        draws.random.return_value = 0.07
        draws.randint.return_value = -9
        yield instance
    finally:
        instance.database.close()


def test_a_correction_of_the_latest_mission_draws_again(career, draws) -> None:
    report = "Final Status: You were shot down by direct enemy action."
    assert career.import_log(6, 7, note=report).status is ProcessingStatus.SUCCESS
    # Without draws these reports give 30, 75 and 40.
    assert career.values() == (45, 66, 55)
    assert draws.random.call_count == 3


def test_a_correction_of_an_earlier_mission_draws_nothing(career, draws) -> None:
    career.log.write_text(
        "2\n" + _log_record(6, "Final Status: You were shot down by direct enemy action.")
        + _log_record(7),
        encoding="cp1252",
    )
    outcome = career.processor.process(str(career.log), "modified")
    assert outcome.status is ProcessingStatus.SUCCESS
    assert career.rows("SELECT result FROM missions ORDER BY date") == [
        ("Shot Down",), ("Completed",)]
    assert career.values() == (30, 75, 0)
    draws.random.assert_not_called()


def test_a_new_mission_draws_again(career, draws) -> None:
    career.import_missions(6, 7, 8)
    # Without draws the third mission gives 45, 75 and 0.
    assert career.values() == (60, 66, 15)
    assert draws.random.call_count == 3


def test_the_same_log_draws_nothing(career, draws) -> None:
    career.import_missions(6, 7)
    assert career.values() == (30, 75, 0)
    draws.random.assert_not_called()


def test_a_claim_and_its_decision_change_no_value(career, draws) -> None:
    for decision in ("Pending", "Confirmed", "Rejected"):
        career.import_claims(_claim(7, status=decision))
        assert career.values() == (30, 75, 0)
    assert career.rows("SELECT COUNT(*) FROM victories WHERE missionId IS NOT NULL") == [(1,)]
    draws.random.assert_not_called()


def test_a_status_changes_morale_only_at_the_next_mission(career, draws) -> None:
    career.import_status("Wounded")
    assert career.rows("SELECT status FROM pilots") == [("Wounded",)]
    assert career.values() == (30, 75, 0)
    draws.random.assert_not_called()

    career.import_missions(6, 7, 8)
    # 75, less 20 for the status and 9 for the draw.
    assert career.values() == (60, 46, 15)
