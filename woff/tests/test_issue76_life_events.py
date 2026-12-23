"""Issue #76: life events and derived RPG bounds through the production path.

Every career, name and place is fictional.
"""
from __future__ import annotations

from itertools import product
from typing import Optional
from unittest.mock import Mock, patch

import pytest

from ..campaign_engine import CampaignEngine
from ..database import DatabaseManager
from ..handler import FileProcessor
from ..ingestion.outcome import ProcessingStatus
from ..rpg_system import RPGSystem
from .dossier_support import verified_dossier_lines
from .test_dossier_parser import _encode_dossier


def _dossier(
    *,
    rank: str = "Lieutenant",
    status: str = "Active",
    missions: str = "0",
    start: tuple[str, str, str] = ("6", "4", "1917"),
    enlisted: tuple[str, str, str] = ("6", "4", "1917"),
    first_name: str = "James",
) -> bytes:
    fields = {
        1: "Britain", 3: rank, 4: first_name, 5: "Hartley",
        6: start[0], 7: start[1], 8: start[2],
        12: enlisted[0], 13: enlisted[1], 14: enlisted[2], 16: "0", 17: "0",
        41: "60", 46: missions, 52: "0", 60: status, 83: "No. 56 Squadron",
        84: "SE.5a", 88: "Filescamp", 89: "Arras",
    }
    return _encode_dossier(verified_dossier_lines(fields), "Pilot1Dossier.txt")


@pytest.fixture
def runtime(tmp_path):
    database = DatabaseManager(str(tmp_path / "life.sqlite"))
    processor = FileProcessor(
        database, CampaignEngine(database),
        stability_timeout=0.5, stability_interval=0.001,
    )
    yield database, processor, tmp_path / "Pilot1Dossier.txt"
    database.close()


def _import(processor, path, data: bytes, event_type: str = "modified"):
    path.write_bytes(data)
    outcome = processor.process(str(path), event_type)
    assert outcome.status is ProcessingStatus.SUCCESS
    return outcome


def _diary(database):
    return database._get_conn().execute(
        "SELECT entry_date, missionId, narrative FROM diary_entries ORDER BY rowid"
    ).fetchall()


@pytest.mark.parametrize("event_type", ["initial", "created", "modified"])
def test_first_import_writes_one_dated_arrival_and_no_promotion(runtime, event_type):
    database, processor, path = runtime
    _import(processor, path, _dossier(), event_type)

    [(entry_date, mission_id, narrative)] = _diary(database)
    assert (entry_date, mission_id) == ("1917-04-06", None)
    assert "I joined the squadron as Lieutenant." in narrative
    assert "promoted" not in narrative

    _import(processor, path, _dossier(), event_type)
    assert len(_diary(database)) == 1


def test_arrival_rank_is_omitted_when_the_career_already_flew(runtime):
    """The current rank is not evidence of the rank held at arrival."""
    database, processor, path = runtime
    _import(processor, path, _dossier(rank="Captain", missions="12"))

    [(_date, _mission, narrative)] = _diary(database)
    assert "I joined the squadron." in narrative
    assert "Captain" not in narrative


UNKNOWN = ("Null", "Null", "Null")


def test_arrival_is_dated_with_the_enlistment_not_the_campaign_clock(runtime):
    """Indexes 6-8 follow the campaign, here past the last mission of the career."""
    database, processor, path = runtime
    _import(processor, path, _dossier(start=("23", "4", "1917"), missions="8"))

    [(entry_date, _mission, _narrative)] = _diary(database)
    assert entry_date == "1917-04-06"


def test_campaign_date_dates_the_arrival_only_before_the_first_mission(runtime):
    database, processor, path = runtime
    _import(processor, path, _dossier(enlisted=UNKNOWN))

    [(entry_date, _mission, _narrative)] = _diary(database)
    assert entry_date == "1917-04-06"


@pytest.mark.parametrize(("start", "missions"), [
    (UNKNOWN, "0"), (("23", "4", "1917"), "8"),
])
def test_unknown_arrival_date_omits_the_entry_but_keeps_the_career(
    runtime, start, missions
):
    database, processor, path = runtime
    _import(processor, path, _dossier(
        start=start, enlisted=UNKNOWN, missions=missions,
    ))

    assert _diary(database) == []
    assert database._get_conn().execute(
        "SELECT COUNT(*) FROM pilots"
    ).fetchone() == (1,)


def test_unchanged_promotion_and_status_changes_stay_distinct(runtime):
    database, processor, path = runtime
    _import(processor, path, _dossier())
    # Other fields change, but neither rank nor status does.
    _import(processor, path, _dossier(missions="1"))
    assert len(_diary(database)) == 1

    _import(processor, path, _dossier(rank="Captain", missions="1"))
    entries = _diary(database)
    assert len(entries) == 2
    assert "I was promoted to Captain!" in entries[1][2]

    _import(processor, path, _dossier(rank="Captain", status="Wounded", missions="1"))
    entries = _diary(database)
    assert len(entries) == 3
    assert "doctor" in entries[2][2]
    assert "promoted" not in entries[2][2]


@pytest.mark.parametrize("stored_rank", [None, ""])
def test_rank_learned_later_is_not_a_promotion(runtime, stored_rank: Optional[str]):
    database, processor, path = runtime
    _import(processor, path, _dossier())
    before = len(_diary(database))
    with database.transaction():
        database._get_conn().execute("UPDATE pilots SET rank=?", (stored_rank,))

    _import(processor, path, _dossier(missions="1"))

    assert len(_diary(database)) == before
    assert database._get_conn().execute(
        "SELECT rank FROM pilots"
    ).fetchone() == ("Lieutenant",)


def test_slot_reuse_gives_the_new_career_its_own_arrival(runtime):
    database, processor, path = runtime
    _import(processor, path, _dossier())
    _import(processor, path, _dossier(first_name="Arthur"))

    assert database._get_conn().execute(
        """
        SELECT pilots.name, COUNT(*) FROM diary_entries
        JOIN pilots ON pilots.id = diary_entries.pilotId
        GROUP BY pilots.id ORDER BY pilots.name
        """
    ).fetchall() == [("Arthur Hartley", 1), ("James Hartley", 1)]


def test_rejected_arrival_rolls_back_and_the_retry_writes_it_once(runtime):
    database, processor, path = runtime
    path.write_bytes(_dossier())
    with patch.object(database, "save_diary_entry", return_value=False):
        outcome = processor.process(str(path), "initial")
    assert outcome.status is not ProcessingStatus.SUCCESS
    assert database._get_conn().execute(
        "SELECT COUNT(*) FROM pilots"
    ).fetchone() == (0,)

    assert processor.process(str(path), "initial").status is ProcessingStatus.SUCCESS
    assert len(_diary(database)) == 1


def _rpg(roll: float, swing: int = 0) -> RPGSystem:
    rng = Mock()
    rng.random.return_value = roll
    rng.randint.return_value = swing
    return RPGSystem(rng=rng)


def test_negative_contacts_do_not_reduce_stress_of_other_missions():
    rpg = _rpg(1.0)
    assert rpg.calculate_stress([{"enemyContacts": -5}]) == 0
    assert rpg.calculate_stress(
        [{"enemyContacts": -5, "result": "Shot Down"}, {"enemyContacts": 3}]
    ) == 32


def test_derived_statistics_stay_within_their_bounds():
    contacts = (-(10**9), -1, 0, 1, 10**9, None, "", "invalid")
    flags = (False, True)
    results = ("Completed", "Shot Down", "")
    rolls = ((0.0, -10), (0.0, 10), (0.07, 0), (1.0, 0))
    for count, wounded, claims, result, (roll, swing) in product(
        contacts, flags, (0, 5), results, rolls
    ):
        missions = [{
            "date": "1917-04-06", "enemyContacts": count, "claimsCount": claims,
            "woundsReceived": wounded, "damageReceived": wounded, "result": result,
        }] * 10
        rpg = _rpg(roll, swing)
        assert 0 <= rpg.calculate_stress(missions) <= rpg.MAX_STRESS
        assert 0 <= rpg.calculate_fatigue(missions) <= rpg.MAX_FATIGUE
        for status in (None, "Active", "Wounded"):
            assert 0 <= rpg.calculate_morale(missions, status) <= rpg.MAX_MORALE
