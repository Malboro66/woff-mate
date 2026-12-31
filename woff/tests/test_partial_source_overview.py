"""PilotSquads and PilotLog never undo what the Dossier states about the pilot (#50)."""
from __future__ import annotations

import sqlite3
import threading
import time

import pytest

from ..ingestion.outcome import ProcessingStatus
from .test_mission_companions import _file
from .test_pilot_vacancy import runtime  # noqa: F401
from .test_same_name_career import OLD, Slot

STATED = "SELECT rank, squadron, aircraft, aerodrome, sector, startDate FROM pilots"


@pytest.fixture
def slot(runtime) -> Slot:  # noqa: F811
    root, _config, database, handler = runtime
    return Slot(root, handler, database)


def test_reading_the_squads_file_again_keeps_what_the_dossier_states(slot: Slot) -> None:
    slot.read(slot.dossier(1))
    stated = slot.rows(STATED)
    slot.read(slot.squads(OLD))
    assert slot.rows(STATED) == stated


def test_one_promotion_makes_one_diary_entry(slot: Slot) -> None:
    squads = slot.squads(OLD)  # Its only record says "rank: 2nd Lieutenant", for the whole career.
    slot.read(slot.dossier(1, rank="2nd Lieutenant"), squads, slot.log(8))
    for missions, rank in ((2, "2nd Lieutenant"), (3, "Captain"), (4, "Captain"), (5, "Captain")):
        slot.read(squads, slot.dossier(missions, rank=rank), squads)
    promoted = slot.rows("SELECT narrative FROM diary_entries WHERE narrative LIKE '%promoted%'")
    assert len(promoted) == 1
    assert slot.rows("SELECT rank FROM pilots") == [("Captain",)]


@pytest.mark.parametrize("source", ["dossier", "log", "mission.log"])
def test_an_import_waits_while_another_program_writes(slot: Slot, source: str) -> None:
    slot.read(slot.dossier(1))
    if source == "mission.log":
        path = slot.root / "mission.log"
        path.write_bytes(_file())
    else:
        path = slot.dossier(2) if source == "dossier" else slot.log(8)
    other = sqlite3.connect(slot.database.db_path, check_same_thread=False)
    other.execute("BEGIN IMMEDIATE")
    release = threading.Timer(1.0, other.rollback)
    release.start()
    started = time.monotonic()
    try:
        assert slot.read(path) == [ProcessingStatus.SUCCESS]
    finally:
        release.join()
        other.close()
    assert time.monotonic() - started > 0.5


def test_a_promotion_on_the_day_of_the_enlistment_is_written_once(slot: Slot) -> None:
    squads = slot.squads(OLD, day=8)  # The day that the first Dossier has reached.
    slot.read(slot.dossier(1, enlisted=8, rank="2nd Lieutenant"), squads)
    for skill in ("60", "61", "62"):
        slot.read(slot.dossier(1, enlisted=8, rank="Captain", skill=skill), squads)
    promoted = slot.rows("SELECT narrative FROM diary_entries WHERE narrative LIKE '%promoted%'")
    assert (len(promoted), slot.rows("SELECT rank FROM pilots")) == (1, [("Captain",)])


def test_a_story_that_fails_loses_no_flight(slot: Slot, monkeypatch: pytest.MonkeyPatch) -> None:
    def fails(*_: object) -> None:
        with slot.database.transaction(immediate=True):
            raise RuntimeError("synthetic")

    engine = slot.handler.processor.campaign_engine
    monkeypatch.setattr(engine.rpg, "flight_recorded", fails)
    path = slot.root / "mission.log"
    path.write_bytes(_file())
    slot.read(path)
    assert slot.rows("SELECT COUNT(*) FROM mission_companions") != [(0,)]
