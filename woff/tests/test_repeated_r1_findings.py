"""Defects that the repeated R1 review found: dates, words and ranks that the game never gave."""
from __future__ import annotations

from pathlib import Path

import pytest

from ..ingestion.outcome import ProcessingStatus
from .test_dossier_parser import _encode_dossier
from .test_pilot_vacancy import _dossier_fixture, runtime  # noqa: F401
from .test_same_name_career import Slot

_COMPANION = 63  # The line of the first companion that the Dossier details.
_STATUS = 60


@pytest.fixture
def slot(runtime) -> Slot:  # noqa: F811
    root, _config, database, handler = runtime
    return Slot(root, handler, database)


def _dossier(slot: Slot, day: int, companion: str = "In Service", own: str = "") -> Path:
    path = slot.dossier(day - 7)
    lines = _dossier_fixture("current_full_sanitized.txt")
    lines[12:15] = ["6", "4", "1917"]
    lines[6:9] = [str(day), "4", "1917"]
    lines[_STATUS] = own or lines[_STATUS]
    fields = lines[_COMPANION].split(";")
    fields[5] = companion
    lines[_COMPANION] = ";".join(fields)
    path.write_bytes(_encode_dossier(lines, path.name))
    return path


def _deaths(slot: Slot) -> list[tuple]:
    return slot.rows("SELECT value FROM meta WHERE key LIKE 'companion_death:%'")


@pytest.mark.parametrize("log_first", [False, True])
def test_a_companion_dies_on_the_day_of_the_dossier_that_reports_it(slot: Slot, log_first: bool) -> None:
    slot.read(_dossier(slot, 8), slot.log(8))
    dossier, log = _dossier(slot, 10, "Killed In Action"), slot.log(10)
    slot.read(*((log, dossier) if log_first else (dossier, log)))
    assert _deaths(slot) == [("1917-04-10",)]
    assert slot.rows("SELECT entry_date FROM diary_entries WHERE narrative LIKE '%has died%'") == [("1917-04-10",)]


def test_nothing_is_written_after_the_death_of_the_pilot(slot: Slot) -> None:
    slot.read(_dossier(slot, 8), slot.log(8))
    # The clock of the simulator goes on for some days after a death.
    slot.read(_dossier(slot, 11, "Killed In Action", own="Deceased"))
    assert slot.rows("SELECT MAX(entry_date) FROM diary_entries") == [("1917-04-08",)]


@pytest.mark.parametrize("edited", [False, True])
def test_a_corrected_flight_never_replaces_the_words_of_the_player(slot: Slot, edited: bool) -> None:
    slot.read(slot.dossier(1), slot.log(8))
    connection = slot.database._get_conn()
    if edited:
        with slot.database.transaction():
            connection.execute("UPDATE diary_entries SET narrative = 'My own words.' WHERE missionId IS NOT NULL")
    path = slot.log(8)
    path.write_text(path.read_text().replace("Synthetic mission.", "Final Status: You were shot down by the enemy."))
    assert slot.read(path) == [ProcessingStatus.SUCCESS]
    assert slot.rows("SELECT result FROM missions") == [("Shot Down",)]
    [(text,)] = slot.rows("SELECT narrative FROM diary_entries WHERE missionId IS NOT NULL")
    assert (text == "My own words.") if edited else ("I was shot down" in text)


def test_a_lower_rank_is_not_a_promotion(slot: Slot) -> None:
    for missions, rank in enumerate(("Captain", "Lieutenant", "Captain"), 1):
        slot.read(slot.dossier(missions, rank=rank))
    assert slot.rows("SELECT entry_date FROM diary_entries WHERE narrative LIKE '%promoted%'") == [("1917-04-10",)]


def test_an_unknown_fate_is_not_told_as_a_landing(slot: Slot) -> None:
    path = slot.log(8)
    path.write_text(path.read_text().replace("Synthetic mission.", "Final Status: You were captured."))
    slot.read(slot.dossier(1), path)
    assert slot.rows("SELECT result FROM missions") == [("",)]
    assert slot.rows("SELECT 1 FROM diary_entries WHERE narrative LIKE '%landed safely%'") == []
