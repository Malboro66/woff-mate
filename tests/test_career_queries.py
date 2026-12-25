"""Stored careers reach the screens unchanged, separated by career and without a write."""
from __future__ import annotations

import ast
import hashlib
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest
from career_database_support import HOMONYM, IMPORTED, OWNER, career_database, change

import woff_desktop
from woff.career_queries import CareerQueries
from woff.career_views import ClaimOutcomes, FlightGroup, MissionClaim, PlannedPoint
from woff.ui_contracts import (
    Completeness,
    FieldValue,
    Freshness,
    MissionId,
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


def _group(groups: tuple[FlightGroup, ...]) -> list[tuple[str, int, int | None]]:
    return [(group.name, group.missions, group.minutes.value) for group in groups]


def test_figures_count_the_recorded_flights_in_groups(database: Path) -> None:
    change(database, "UPDATE missions SET aircraft = 'Fictional Two-Seater', result = 'Shot Down' WHERE id = 'm-2'")
    change(database, "UPDATE missions SET missionType = NULL, duration = '' WHERE id = 'm-3'")
    figures = _queries(database).figures(FIRST)
    assert figures is not None and (figures.recorded, figures.flown.value) == (3, 3)
    assert _group(figures.aircraft) == [("Fictional Scout", 2, None), ("Fictional Two-Seater", 1, 50)]
    assert _group(figures.mission_types) == [("", 1, None), ("Dawn Patrol", 1, 40), ("Escort", 1, 50)]
    assert figures.results == (("Completed", 2), ("Shot Down", 1))


def test_claim_outcomes_need_records_that_cover_the_dossier(database: Path) -> None:
    def outcomes() -> ClaimOutcomes | None:
        figures = _queries(database).figures(FIRST)
        assert figures is not None
        return figures.claims

    assert outcomes() == ClaimOutcomes(confirmed=1, rejected=0, undecided=1)
    change(database, "UPDATE victories SET confirmed = 0 WHERE id = 'v-2'")
    assert outcomes() == ClaimOutcomes(confirmed=1, rejected=1, undecided=0)
    change(database, "UPDATE missions SET claimsCount = 3 WHERE id = 'm-3'")
    assert outcomes() is None
    change(database, "UPDATE missions SET claimsCount = 0 WHERE id = 'm-3'")
    change(database, "UPDATE pilots SET killsCount = 5 WHERE id = ?", OWNER)
    assert outcomes() is None


def test_mission_report_shows_the_record_of_one_flight(database: Path) -> None:
    change(database, """UPDATE missions SET targetName = 'Fictional Junction', targetType = 'railyards',
           aerodrome = 'Fictional Farm', sector = 'Flanders', damageReceived = 1,
           notes = ' Final Status: You landed. ;; The rail yard burned.; ' WHERE id = 'm-1'""")
    change(database, "UPDATE victories SET enemyType = 'Fictional Two-Seater' WHERE id = 'v-1'")
    report = _queries(database).mission_report(FIRST, MissionId("m-1"))
    assert report is not None
    assert (report.target.value, report.target_type, report.aerodrome.value, report.sector) == (
        "Fictional Junction", "railyards", "Fictional Farm", "Flanders")
    assert (report.minutes.value, report.aircraft.value, report.aircraft_damaged) == (40, "Fictional Scout", True)
    assert report.paragraphs == ("Final Status: You landed.", "The rail yard burned.")
    assert report.claims == (MissionClaim(FieldValue.known("Fictional Two-Seater"), True),)


def test_mission_report_of_an_earlier_schema_or_another_career(database: Path) -> None:
    for column in ("targetName", "targetType", "aerodrome"):
        change(database, f"ALTER TABLE missions DROP COLUMN {column}")
    queries = _queries(database)
    report = queries.mission_report(FIRST, MissionId("m-2"))
    assert report is not None and (report.target.value, report.target_type, report.paragraphs) == (None, "", ())
    assert [claim.confirmed for claim in report.claims] == [None]
    assert queries.mission_report(SECOND, MissionId("m-2")) is None
    assert queries.mission_report(FIRST, MissionId("missing")) is None


def test_mission_report_names_the_companions_of_that_flight_only(database: Path) -> None:
    def companions(mission: str) -> list[tuple[str | None, str | None]]:
        report = _queries(database).mission_report(FIRST, MissionId(mission))
        assert report is not None
        return [(airman.name.value, airman.aircraft.value) for airman in report.companions]

    row = "INSERT INTO mission_companions VALUES ('1917-04-01', ?, 'Fictional scout', 'Cedar', ?, ?, 'Fictional Two-Seater')"
    change(database, row, "06:30", 1, None)
    change(database, row, "06:30", 0, "Fictional Cedar")
    change(database, row, "06:31", 0, "Fictional Stranger")
    assert companions("m-1") == [("Fictional Cedar", "Fictional Two-Seater"), (None, "Fictional Two-Seater")]
    assert companions("m-2") == []
    # Another squadron at the same moment, in a career whose own log was not read yet.
    change(database, row.replace("'Cedar'", "'Birch'"), "06:30", 0, "Fictional Rival")
    assert companions("m-1") == []
    change(database, "DELETE FROM mission_companions WHERE squadron = 'Birch'")
    assert len(companions("m-1")) == 2
    # Another career with the same flight: nothing tells whose companions these are.
    change(database, "INSERT INTO missions (id, pilotId, date, time, aircraft) "
           "VALUES ('m-9', ?, '1917-04-01', '06:30', 'Fictional Scout')", SECOND.value)
    assert companions("m-1") == []
    change(database, "DROP TABLE mission_companions")
    assert companions("m-1") == []


def test_mission_report_knows_the_flight_by_the_names_of_each_game_file(database: Path) -> None:
    """PilotLog writes `Airco DH.2` and `RFC-11`; mission.log writes `DH2_Sqd` and `RFC-11-B`."""
    change(database, "UPDATE missions SET aircraft = 'Airco DH.2', squadron = 'RFC-11' WHERE id = 'm-1'")

    def told() -> tuple[str, int, list[str | None]]:
        report = _queries(database).mission_report(FIRST, MissionId("m-1"))
        assert report is not None
        return report.orders, len(report.route), [airman.aircraft.value for airman in report.companions]

    flight = "'1917-04-01', '06:30', 'DH2_Sqd', 'RFC-11-B'"
    change(database, f"INSERT INTO mission_plans VALUES ({flight}, 'Fictional orders.', 'Sleet')")
    change(database, f"INSERT INTO mission_route_points VALUES ({flight}, 0, 'Landing', 300, NULL, 50.5, 2.5)")
    for place, aircraft in enumerate(("DH2_SQ1", "DH2_m16_AC2", "Bris_Scout_A", "RAF_RE8")):
        change(database, f"INSERT INTO mission_companions VALUES ({flight}, {place}, 'Fictional', '{aircraft}')")
    assert told() == ("Fictional orders.", 1, ["Airco DH.2", "DH2 m16", "Bris Scout A", "RAF RE8"])
    # Another career at that moment, of the same aircraft but of another squadron, does not hide it.
    rival = "INSERT INTO missions (id, pilotId, date, time, aircraft, squadron) VALUES ('m-9', ?, '1917-04-01', '06:30', ?, ?)"
    change(database, rival, SECOND.value, "Airco DH.2", "RFC-24")
    assert told()[0] == "Fictional orders."
    # Two careers that the same row fits, one by its squadron and the other by its aircraft.
    change(database, "UPDATE missions SET aircraft = 'DH2_Sqd' WHERE id = 'm-9'")
    assert told() == ("", 0, [])
    change(database, "DELETE FROM missions WHERE id = 'm-9'")
    # A flight of another squadron at that moment is not this one, and does not hide it.
    change(database, "INSERT INTO mission_plans VALUES "
           "('1917-04-01', '06:30', 'AlbDI_Sqd', 'Jasta 2-A', 'Other orders.', NULL)")
    assert told()[0] == "Fictional orders."
    # The other flight of the same squadron could be.
    change(database, "INSERT INTO mission_plans VALUES "
           "('1917-04-01', '06:30', 'DH2_Sqd', 'RFC-11-A', 'Other orders.', NULL)")
    assert told() == ("", 0, [])
    change(database, "DELETE FROM mission_plans WHERE squadron = 'RFC-11-A'")
    # A flight read before the plans existed has only its companions.
    change(database, "INSERT INTO mission_companions VALUES "
           "('1917-04-01', '06:30', 'DH2_Sqd', 'RFC-11-A', 0, 'Fictional Older', NULL)")
    assert told() == ("", 0, [])
    change(database, "DELETE FROM mission_companions WHERE squadron = 'RFC-11-A'")
    assert told()[0] == "Fictional orders."
    for squadron in ("RFC-1", "", "RFC-11-B-C"):
        change(database, "UPDATE missions SET squadron = ? WHERE id = 'm-1'", squadron)
        assert told() == ("", 0, [])


def test_mission_report_tells_the_plan_of_that_flight_only(database: Path) -> None:
    def plan(mission: str) -> tuple[str, str, tuple[PlannedPoint, ...]]:
        report = _queries(database).mission_report(FIRST, MissionId(mission))
        assert report is not None
        return report.orders, report.weather, report.route

    flight = "'1917-04-01', '06:30', 'Fictional scout', 'Cedar'"
    change(database, f"INSERT INTO mission_plans VALUES ({flight}, 'Fictional orders.', NULL)")
    change(database, f"INSERT INTO mission_route_points VALUES ({flight}, 1, 'Landing', 300, NULL, 50.5, 2.5)")
    change(database, f"INSERT INTO mission_route_points VALUES ({flight}, 0, 'Loiter', 400, 21, NULL, NULL)")
    assert plan("m-1") == ("Fictional orders.", "", (
        PlannedPoint("Loiter", 400, 21), PlannedPoint("Landing", 300, None)))
    assert plan("m-2") == ("", "", ())
    change(database, "INSERT INTO mission_plans VALUES "
           "('1917-04-01', '06:30', 'Fictional Scout', 'Birch', 'Other orders.', 'Rain')")
    # The rival has no route and flew alone, but the flight may still be his.
    change(database, f"INSERT INTO mission_companions VALUES ({flight}, 0, 'Fictional Cedar', NULL)")
    assert plan("m-1") == ("", "", ())
    report = _queries(database).mission_report(FIRST, MissionId("m-1"))
    assert report is not None and report.companions == ()
    change(database, "DROP TABLE mission_plans")
    change(database, "DROP TABLE mission_route_points")
    assert plan("m-1") == ("", "", ())


def test_memorial_exists_only_for_a_pilot_who_died(database: Path) -> None:
    queries = _queries(database)
    assert queries.memorial(FIRST) is None
    empty = queries.memorial(SECOND)
    assert empty is not None and empty.last_flight == UNKNOWN and not empty.fell_in_flight
    change(database, "UPDATE pilots SET status = 'Deceased', birthDate = '1895-04-04' WHERE id = ?", OWNER)
    memorial = queries.memorial(FIRST)
    assert memorial is not None and not memorial.fell_in_flight  # The last flight ended well.
    change(database, "UPDATE missions SET result = 'Shot Down — Died in Line of Duty' WHERE id = 'm-2'")
    memorial = queries.memorial(FIRST)
    assert memorial is not None and not memorial.fell_in_flight  # A later flight of that day follows it.
    change(database, "UPDATE missions SET result = 'Shot Down — KIA' WHERE id = 'm-3'")
    memorial = queries.memorial(FIRST)
    assert memorial is not None and memorial.fell_in_flight
    first, last, born = memorial.first_flight.value, memorial.last_flight.value, memorial.born_on.value
    assert first is not None and last is not None and born is not None
    assert [f"{day:%Y-%m-%d}" for day in (first, last, born)] == ["1917-04-01", "1917-04-03", "1895-04-04"]
    assert (memorial.missions.value, memorial.flight_minutes.value, memorial.confirmed_victories.value) == (3, 104, 1)
    assert memorial.decorations == ("Fictional Cross",)


def test_memorial_names_no_first_or_last_flight_while_one_is_missing(database: Path) -> None:
    def flights() -> tuple[bool, bool]:
        memorial = _queries(database).memorial(FIRST)
        assert memorial is not None
        return memorial.first_flight.value is not None, memorial.last_flight.value is not None

    change(database, "UPDATE pilots SET status = 'Deceased', missions = 8 WHERE id = ?", OWNER)
    assert flights() == (False, False)
    change(database, "UPDATE missions SET result = 'Shot Down — KIA' WHERE id = 'm-3'")
    assert flights() == (False, True)  # The flight that reports the death is the last one.
    change(database, "UPDATE pilots SET missions = 3 WHERE id = ?", OWNER)
    assert flights() == (True, True)


def test_report_wording_keeps_unknown_none_and_all_apart(database: Path) -> None:
    pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
    from PySide6.QtWidgets import QApplication, QLabel

    from woff.p0_desktop.reports import statistics_report

    application = QApplication.instance() or QApplication(["test", "-platform", "offscreen"])
    assert application is not None
    figures = _queries(database).figures(FIRST)
    assert figures is not None

    def said(claims: ClaimOutcomes | None) -> list[str]:
        parts = statistics_report(replace(figures, claims=claims))
        return [label.text() for part in parts for label in (part, *part.findChildren(QLabel))
                if isinstance(label, QLabel)]

    assert "No claims recorded." in said(ClaimOutcomes(0, 0, 0))
    assert any("some claims are missing" in line for line in said(None))
    assert "99%" in said(ClaimOutcomes(299, 1, 0)) and "1%" in said(ClaimOutcomes(1, 299, 0))
    assert "100%" in said(ClaimOutcomes(3, 0, 1)) and "0%" in said(ClaimOutcomes(0, 2, 0))


def test_an_unreadable_report_is_not_called_missing(database: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    queries = _queries(database)
    presentation = woff_desktop.DatabasePresentation(queries)
    monkeypatch.setattr(queries, "figures", lambda owner: None)
    assert presentation.snapshot("RPT-01", FIRST)[1].envelope.state is ScreenState.READY


def test_epitaph_states_only_what_the_record_holds(database: Path) -> None:
    pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
    from woff.p0_desktop.reports import epitaph

    change(database, "UPDATE pilots SET status = 'Deceased', birthDate = '1895-04-04' WHERE id = ?", OWNER)
    memorial = _queries(database).memorial(FIRST)
    assert memorial is not None
    assert epitaph(memorial)[:2] == ["Gone west. The last flight was on 3 Apr 1917.", "First flight on 1 Apr 1917."]
    change(database, "UPDATE missions SET date = '' WHERE id = 'm-2'")  # It may be the first or the last.
    memorial = _queries(database).memorial(FIRST)
    assert memorial is not None and epitaph(memorial)[0] == "Gone west." and "First" not in epitaph(memorial)[1]
    change(database, "UPDATE missions SET date = '1917-04-03' WHERE id = 'm-2'")
    change(database, "UPDATE missions SET result = 'Died in Line of Duty' WHERE id = 'm-3'")
    memorial = _queries(database).memorial(FIRST)
    assert memorial is not None
    assert epitaph(memorial) == [  # One day before the twenty-second birthday.
        "Gone west on 3 Apr 1917, aged 21, flying the Fictional Scout.", "First flight on 1 Apr 1917.",
        "3 missions, 1 h 44 min of flight, 1 confirmed victory.", "Decorated with Fictional Cross."]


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
            presentation.figures(career.pilot_id)
            presentation.memorial(career.pilot_id)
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
