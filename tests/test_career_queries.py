"""Stored careers reach the screens unchanged, separated by career and without a write."""
from __future__ import annotations

import ast
import hashlib
from datetime import datetime, timezone
from pathlib import Path

import pytest
from career_database_support import HOMONYM, IMPORTED, OWNER, career_database, change

import woff_desktop
from woff.career_queries import CareerQueries
from woff.ui_contracts import (
    Completeness,
    FieldValue,
    Freshness,
    PilotId,
    ScreenState,
    SnapshotReason,
    UnavailableReason,
    WarningCode,
)
from woff_query import connect_db

ROOT = Path(__file__).resolve().parents[1]
FIRST, SECOND = PilotId(OWNER), PilotId(HOMONYM)
UNKNOWN = FieldValue.unavailable(UnavailableReason.UNKNOWN)
SCREENS = ("operations", "dossier", "missions", "squadron", "diary")


@pytest.fixture
def database(tmp_path: Path) -> Path:
    return career_database(tmp_path)


def _queries(path: Path) -> CareerQueries:
    return CareerQueries(lambda: connect_db(str(path)))


def test_careers_keep_homonyms_apart_by_id_and_slot(database: Path) -> None:
    careers = _queries(database).careers()
    assert [(c.pilot_id, c.source_slot.value, c.service.value, c.squadron.value) for c in careers] == [
        (FIRST, 4, "RFC", "Cedar Squadron"), (SECOND, 7, "Germany", "Birch Squadron")]
    assert {c.display_name.value for c in careers} == {"Fictional Aster"}


def test_operations_and_dossier_show_the_stored_career(database: Path) -> None:
    queries = _queries(database)
    overview, dossier = queries.operations(FIRST), queries.dossier(FIRST)
    assert overview.envelope.state is dossier.envelope.state is ScreenState.READY
    assert overview.envelope.observed_at.value == datetime.fromisoformat(IMPORTED).astimezone(timezone.utc)
    assert overview.envelope.freshness is Freshness.UNKNOWN  # The game may have moved on.
    assert [m.mission_id.value for m in overview.recent_missions] == ["m-3", "m-2", "m-1"]
    assert overview.pilot == dossier.pilot and overview.statistics == dossier.statistics
    assert dossier.pilot is not None and dossier.statistics is not None
    assert (dossier.pilot.source_slot.value, dossier.pilot.status.value) == (4, "Active")
    numbers = dossier.statistics
    assert (numbers.missions.value, numbers.claims.value, numbers.confirmed_victories.value) == (3, 2, 1)
    assert (numbers.skill.value, numbers.reputation.value) == (4, -3)


def test_flight_time_adds_the_flights_and_never_uses_the_dossier_field(database: Path) -> None:
    def minutes() -> FieldValue[int]:
        statistics = _queries(database).dossier(FIRST).statistics
        assert statistics is not None
        return statistics.flight_minutes

    assert minutes().value == 104
    change(database, "UPDATE missions SET duration = '' WHERE id = 'm-1'")
    assert minutes() == UNKNOWN
    change(database, "UPDATE missions SET duration = '40' WHERE id = 'm-1'")
    change(database, "UPDATE pilots SET missions = 4 WHERE id = ?", OWNER)  # One flight was never imported.
    assert minutes() == UNKNOWN


def test_mission_claims_come_from_the_claim_records(database: Path) -> None:
    def counts() -> dict[str, tuple[object, object]]:
        return {m.mission_id.value: (m.claims.value, m.confirmed_victories.value)
                for m in _queries(database).missions(FIRST).missions}

    # An undecided claim leaves the confirmation unknown, never zero.
    assert counts() == {"m-1": (1, 1), "m-2": (1, None), "m-3": (0, 0)}
    change(database, "UPDATE victories SET missionId = NULL WHERE id = 'v-2'")
    assert counts() == {"m-1": (1, 1), "m-2": (None, None), "m-3": (None, None)}
    change(database, "UPDATE victories SET date = '03/04/1917' WHERE id = 'v-2'")
    assert counts() == {"m-1": (1, 1), "m-2": (None, None), "m-3": (None, None)}
    change(database, "UPDATE victories SET date = '' WHERE id = 'v-2'")
    assert set(counts().values()) == {(None, None)}  # It may belong to any flight.
    change(database, "DELETE FROM victories")
    assert set(counts().values()) == {(None, None)}  # The Dossier reports a victory with no claim record.
    change(database, "UPDATE pilots SET killsCount = 0 WHERE id = ?", OWNER)
    assert set(counts().values()) == {(0, 0)}


def test_zero_claims_need_records_that_cover_every_other_count(database: Path) -> None:
    def third() -> tuple[object, object]:
        mission = _queries(database).missions(FIRST).missions[0]
        return mission.claims.value, mission.confirmed_victories.value

    def total() -> object:
        statistics = _queries(database).dossier(FIRST).statistics
        assert statistics is not None
        return statistics.claims.value

    assert (third(), total()) == ((0, 0), 2)
    change(database, "UPDATE missions SET claimsCount = 2 WHERE id = 'm-3'")
    assert third() == (None, None)
    change(database, "UPDATE missions SET claimsCount = 0 WHERE id = 'm-3'")
    change(database, "UPDATE pilots SET killsCount = 5 WHERE id = ?", OWNER)
    assert (third(), total()) == ((None, None), None)


def test_an_older_flight_without_a_time_does_not_hide_the_latest_one(database: Path) -> None:
    change(database, "UPDATE missions SET time = '' WHERE id = 'm-1'")
    assert _queries(database).operations(FIRST).recent_missions[0].mission_id.value == "m-3"
    change(database, "UPDATE missions SET time = '' WHERE id = 'm-3'")
    assert _queries(database).operations(FIRST).recent_missions == ()  # Escort may not be the latest.
    assert _queries(database).notes(FIRST).undated_missions == 2


def test_a_broken_roster_does_not_hide_the_decorations(database: Path) -> None:
    change(database, "UPDATE meta SET value = 'broken' WHERE key LIKE 'dossier_roster:%'")
    notes = _queries(database).notes(FIRST)
    assert notes.members is None and notes.decorations is not None and len(notes.decorations) == 1


def test_a_database_without_slot_bindings_still_opens(database: Path) -> None:
    change(database, "DROP TABLE pilot_slot_bindings")
    queries = _queries(database)
    pilot = queries.operations(FIRST).pilot
    assert pilot is not None and pilot.source_slot.value is None
    assert queries.squadron(FIRST).envelope.state is ScreenState.READY


def test_an_undated_mission_is_reported_instead_of_dated(database: Path) -> None:
    change(database, "UPDATE missions SET time = '' WHERE id = 'm-2'")
    log = _queries(database).missions(FIRST)
    assert [m.mission_id.value for m in log.missions] == ["m-3", "m-1"]
    assert log.envelope.completeness is Completeness.PARTIAL
    assert [w.code for w in log.envelope.warnings] == [WarningCode.PARTIAL_RECORD]
    change(database, "UPDATE missions SET time = ''")
    log = _queries(database).missions(FIRST)
    assert (log.missions, log.envelope.reason) == ((), SnapshotReason.SOURCE_UNSUPPORTED)


def test_diary_is_newest_first_and_keeps_life_events_without_a_mission(database: Path) -> None:
    entries = _queries(database).diary(FIRST).entries
    assert [e.diary_entry_id.value for e in entries] == ["e-3", "e-1", "e-0"]
    change(database, "UPDATE missions SET time = 'bad' WHERE id = 'm-3'")
    moment = _queries(database).diary(FIRST).entries[0].occurred_at.value
    assert moment is not None and f"{moment:%Y-%m-%d}" == "1917-04-03"
    assert entries[-1].mission_id.reason is UnavailableReason.NOT_SUPPLIED


def test_squadron_leaves_retired_members_out_and_says_the_roster_is_partial(database: Path) -> None:
    queries = _queries(database)
    roster = queries.squadron(FIRST)
    assert [m.display_name.value for m in roster.members] == ["Captain Fictional Birch"]
    assert [w.code for w in roster.envelope.warnings] == [WarningCode.PARTIAL_RECORD]
    notes = queries.notes(FIRST)
    assert notes.members is not None and notes.decorations is not None
    assert [(m.is_own_pilot, m.name, m.rank, m.status, m.missions.value, m.confirmed_victories.value)
            for m in notes.members] == [(True, "Fictional Aster", "", "Active", 3, 1),
                                        (False, "Fictional Birch", "Captain", "In Service", None, None)]
    assert [award.name for award in notes.decorations] == ["Fictional Cross"]
    change(database, "UPDATE pilot_slot_bindings SET dossier_digest = 'newer' WHERE pilotId = ?", OWNER)
    assert queries.squadron(FIRST).envelope.warnings == ()


def test_a_career_never_shows_the_records_of_its_homonym(database: Path) -> None:
    queries = _queries(database)
    assert queries.operations(SECOND).recent_missions == ()
    for name in ("missions", "squadron", "diary"):
        assert getattr(queries, name)(SECOND).envelope.state is ScreenState.EMPTY
    notes = queries.notes(SECOND)
    assert notes.decorations == () and notes.members is not None
    assert [(m.is_own_pilot, m.status) for m in notes.members] == [(True, "Deceased")]


@pytest.mark.parametrize("name", SCREENS)
def test_every_failure_is_a_state_without_data(database: Path, tmp_path: Path, name: str) -> None:
    ask = getattr(_queries(database), name)
    assert ask(None).envelope.reason is SnapshotReason.CAREER_NOT_SELECTED
    assert ask(PilotId("nobody")).envelope.reason is SnapshotReason.SOURCE_MISSING
    gone = getattr(_queries(tmp_path / "absent.db"), name)(FIRST)
    assert gone.envelope.reason is SnapshotReason.SOURCE_UNAVAILABLE
    other = tmp_path / "other.db"
    other.write_bytes(b"not a database, only text " * 40)
    broken = getattr(_queries(other), name)(FIRST).envelope
    assert broken.state is ScreenState.ERROR and "database" not in broken.failure.message


def test_a_new_request_shows_what_was_imported_since(database: Path) -> None:
    queries = _queries(database)
    assert len(queries.missions(FIRST).missions) == 3
    change(database, """INSERT INTO missions (id, pilotId, date, time, missionType, aircraft, duration, result)
                        VALUES ('m-4', ?, '1917-04-05', '07:00', 'Patrol', 'Fictional Scout', '9', 'Completed')""",
           OWNER)
    assert queries.missions(FIRST).missions[0].mission_id.value == "m-4"


def test_reading_every_screen_leaves_the_database_file_unchanged(database: Path) -> None:
    before = hashlib.sha256(database.read_bytes()).hexdigest()
    presentation = woff_desktop.DatabasePresentation(_queries(database))
    for screen in ("OPR-01", "DOS-01", "MIS-01", "SQD-01", "JRN-01", "RPT-01", "SYS-01"):
        for career in presentation.careers:
            presentation.snapshot(screen, career.pilot_id)
            presentation.notes(career.pilot_id)
    assert hashlib.sha256(database.read_bytes()).hexdigest() == before
    with pytest.raises(Exception, match="readonly"):
        connect_db(str(database)).execute("DELETE FROM pilots")


def test_queries_never_import_the_toolkit_the_parsers_or_the_watchdog() -> None:
    for name in ("woff/career_queries.py", "woff/career_views.py", "woff/repositories/career_reader.py"):
        for node in ast.walk(ast.parse((ROOT / name).read_text(encoding="utf-8"))):
            modules = ([alias.name for alias in node.names] if isinstance(node, ast.Import)
                       else [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
            assert not any(part in module for module in modules for part in (
                "PySide6", "parsers", "ingestion", "watchdog", "p0_desktop", "database"))


def test_command_explains_what_is_missing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert woff_desktop.main(["--db", str(tmp_path / "absent.db")]) == 2
    assert "Database not found" in capsys.readouterr().err
    empty = career_database(tmp_path)
    for table in ("meta", "squad_members", "diary_entries", "decorations", "victories", "missions",
                  "pilot_slot_bindings", "pilots"):
        change(empty, f"DELETE FROM {table}")
    assert woff_desktop.main(["--db", str(empty)]) == 2
    assert "Run woff-watchdog first" in capsys.readouterr().err
