"""Pilot death and shoot-down evidence observed in one real BH&H II career.

After a fatal mission the simulator wrote ``Deceased`` in the Dossier, and in
the PilotLog ``Died in line of duty`` (index 9) with a report that starts with
``Final Status: You were shot down``. Everything else here is synthetic.
"""
from __future__ import annotations

import random

import pytest

from ..narrative_generator import NarrativeGenerator
from ..parsers.dossier_parser import WoFFDossierParser
from ..parsers.pilot_data_parser import WoFFPilotDataParser
from ..rpg_system import RPGSystem
from .test_dossier_parser import _encode_dossier
from .test_issue96_observed_partial_roster import _member, _physical_lines

TWO_SEATER = "Final Status: Your Observer is relieved - you landed back at your home field."
LANDED = "Final Status: You landed at your home field."
SHOT = "Final Status: You were shot down by direct enemy action.  Aircraft Destroyed"
FORCED = (
    "Final Status: You were forced to land your machine , fortunately within "
    "friendly lines."
)
DAMAGED = "  Aircraft lightly damaged, 2 days to repair.  "
FORCED_RESULT = "Force-Landed (Friendly Lines)"
DIED = "Died in line of duty"
# Observed in a British career.
NEVER_GOING = "Final Status: You landed on the ground - but you never really got going!"

AT_HOME = "Final Status: Still at home field - you never really got going - better luck next time!"


def _dossier(status: str, day: int, missions: int) -> bytes:
    lines = _physical_lines(second_pilot=False)
    lines[1], lines[2], lines[3] = "Germany", "Jasta 2", "Feldwebel"
    lines[4], lines[5], lines[83] = "Fictional", "Aviator", "Jasta 2"
    lines[6], lines[7], lines[8] = str(day), "9", "1916"
    lines[34], lines[46] = status, str(missions)
    lines[63] = _member("Rittmeister", "Emil", "Example")
    lines[81] = "1"
    lines[113:129] = ["N/A"] * 16
    return _encode_dossier(lines, "Pilot1Dossier.txt")


def _log(report: str, marker: str = "", day: int = 21) -> str:
    fields = [
        f"{day}/", "9/", "1916", "11h", "49", "Flanders", "Bertincourt",
        "Balloon Busting", "Albatros DI", marker, "13", "100", "AlbDI", "Jasta 2",
        "obsballoons", "Synthetic target", "N50", "E2", "", report,
    ]
    return "1\n" + ";".join(fields) + ";\n"


def _result(tmp_path, report: str, marker: str = "") -> str:
    path = tmp_path / "Pilot1Log.txt"
    path.write_text(_log(report, marker), encoding="cp1252")
    parser = WoFFPilotDataParser()
    assert parser.parse(str(path))
    return parser.missions[0].result


def test_deceased_dossier_status_is_recognized() -> None:
    parser = WoFFDossierParser()
    assert parser.parse_bytes(
        _dossier("Deceased", 23, 8), "Pilot1Dossier.txt", require_verified_layout=True
    )
    assert parser.pilot is not None
    assert parser.pilot.status == "Deceased"


def test_death_replaces_the_stored_service_status(dossier_runtime) -> None:
    db, processor, path = dossier_runtime
    for status, day, missions in (("In Service", 21, 7), ("Deceased", 23, 8)):
        path.write_bytes(_dossier(status, day, missions))
        assert processor.process(str(path), "modified").acknowledged_generation
        assert db._get_conn().execute(
            "SELECT status, missions FROM pilots"
        ).fetchall() == [(status, missions)]


@pytest.mark.parametrize(
    ("report", "marker", "expected"),
    [
        (SHOT, DIED, "Shot Down — Died in Line of Duty"),
        (SHOT, "", "Shot Down"),
        (LANDED, DIED, "Died in Line of Duty"),
        (LANDED, "", "Completed"),
        (TWO_SEATER, "", "Completed"),
        # A French commander's report, as the British and the German ones.
        (AT_HOME + " Commandant Report: One machine crashed.", "", "Never Got Going"),
        # A fate in unknown words is not a safe landing.
        ("Final Status: You were captured by the enemy.", "", ""),
        ("Final Status: You were captured. C.O. Report: One machine crashed.", "", ""),
        ("Final Status: Your Observer was killed - you landed back at your home field.", "", ""),
        (LANDED, "Claims Submitted", "Completed"),
        # Another airman's fate or a pilot's own prose is not this evidence.
        (LANDED + " Kommandant Report: Two of our men were shot down.", "", "Completed"),
        ("My report says you were shot down.", "", "Completed"),
        (LANDED + " He Died in line of duty.", "", "Completed"),
        (LANDED, "Nearly died in line of duty", "Completed"),
        (LANDED + " Kommandant Report: Leutnant Example was killed.", "", "Completed"),
        (LANDED + " Kommandant Report: One machine crashed.", "", "Completed"),
        (FORCED, "", FORCED_RESULT),
        (FORCED + DAMAGED, "", FORCED_RESULT),
        (FORCED, "Claims Submitted", FORCED_RESULT),
        (FORCED, DIED, "Died in Line of Duty"),
        (FORCED + " Kommandant Report: Leutnant Example was killed.", "", FORCED_RESULT),
        (FORCED + " Kommandant Report: One machine crashed.", "", FORCED_RESULT),
        # Without the friendly side, the label does not claim one.
        ("Final Status: You were forced to land your machine.", "", "Force-Landed"),
        (LANDED + " Kommandant Report: One machine was forced to land.", "", "Completed"),
        (FORCED + " Kommandant Report: Your wingman crashed.", "", FORCED_RESULT),
        (FORCED + " C.O. Report: One machine crashed.", "", FORCED_RESULT),
        (NEVER_GOING, "", "Never Got Going"),
        (AT_HOME, "", "Never Got Going"),
        (AT_HOME + " C.O. Report: 1 machines landed safely!", "", "Never Got Going"),
        (NEVER_GOING + " C.O. Report: One machine crashed.", "", "Never Got Going"),
        (NEVER_GOING + " C.O. Report: One of our men was killed.", "", "Never Got Going"),
        (NEVER_GOING + " You crashed.", "", "Crash Landing — Survived"),
        (
            "Final Status: You were forced to land within friendly lines! "
            "Kommandant Report: Leutnant Example was killed.", "", FORCED_RESULT,
        ),
        (NEVER_GOING, DIED, "Died in Line of Duty"),
        (LANDED + " C.O. Report: " + NEVER_GOING, "", "Completed"),
        (FORCED + " Your machine crashed.", "", "Crash Landing — Survived"),
        (FORCED + " Your aircraft has crashed.", "", "Crash Landing — Survived"),
        (FORCED + " You crash-landed.", "", "Crash Landing — Survived"),
        (
            "Final Status: You landed on the ground within friendly lines. "
            "Leutnant Example was killed.", "", "",
        ),
        ("Final Status: You were killed in the crash.", "", "Shot Down — KIA"),
        # The simulator marks the player's own death at index 9, not here.
        (SHOT + " Kommandant Report: Leutnant Example was killed.", "", "Shot Down"),
        (SHOT + " The aircraft crashed.", "", "Shot Down"),
        # Existing documented classification is unchanged.
        ("The pilot was killed.", "", "Shot Down — KIA"),
        ("A crash occurred.", "", "Crash Landing — Survived"),
    ],
)
def test_mission_result_uses_only_attested_evidence(
    tmp_path, report: str, marker: str, expected: str
) -> None:
    assert _result(tmp_path, report, marker) == expected


@pytest.mark.parametrize(
    ("report", "damaged"),
    [
        (FORCED + DAMAGED, True),
        (LANDED + DAMAGED, True),
        (TWO_SEATER + DAMAGED, True),
        (TWO_SEATER, False),
        (NEVER_GOING + DAMAGED, True),
        (NEVER_GOING + "  Aircraft badly damaged, 4 days to repair.", True),
        (NEVER_GOING, False),
        (NEVER_GOING + "  Aircraft not damaged.", False),
        (NEVER_GOING + " C.O. Report: Gentlemen!" + DAMAGED, False),
        (FORCED, False),
        (LANDED, False),
        (SHOT, False),
        # The commander's report describes other airmen.
        (LANDED + " Kommandant Report:" + DAMAGED, False),
        (LANDED + " Kommandant Report: One aircraft damaged.", False),
        ("My report. Aircraft lightly damaged.", False),
        (LANDED + "  Aircraft not damaged.", False),
        (LANDED + "  Aircraft undamaged.", False),
    ],
)
def test_damage_comes_only_from_the_status_text(tmp_path, report: str, damaged: bool) -> None:
    path = tmp_path / "Pilot1Log.txt"
    path.write_text(_log(report), encoding="cp1252")
    parser = WoFFPilotDataParser()
    assert parser.parse(str(path))
    mission = parser.missions[0]
    assert mission.damageReceived is damaged
    assert mission.woundsReceived is False


def _narrate(result: str, **changes) -> str:
    mission = {
        "date": "1916-09-21", "missionType": "Balloon Busting",
        "aircraft": "Albatros DI", "result": result, **changes,
    }
    return NarrativeGenerator().generate("Fictional Aviator", mission)


@pytest.mark.parametrize(
    "result",
    ["Shot Down — Died in Line of Duty", "Died in Line of Duty", "Shot Down — KIA"],
)
def test_fatal_mission_is_not_told_by_the_dead_pilot(result: str) -> None:
    text = _narrate(result, woundsReceived=1, damageReceived=1)
    assert text.startswith("1916-09-21\n")
    assert "Fictional Aviator" in text and "died in the line of duty" in text.lower()
    # XML maps every "killed" to "Shot Down — KIA", which does not prove how.
    assert ("shot down" in text.lower()) is (result == "Shot Down — Died in Line of Duty")
    assert "did not return" not in text
    for claim in ("Today's mission", "I landed", "uneventful", "I will survive", "I returned"):
        assert claim not in text


@pytest.mark.parametrize("result", ["Shot Down", "Shot Down — Survived"])
@pytest.mark.parametrize("contacts", [0, 3])
def test_shot_down_mission_does_not_claim_a_safe_landing(result: str, contacts: int) -> None:
    text = _narrate(result, enemyContacts=contacts)
    assert "I was shot down" in text
    assert "I landed" not in text and "uneventful" not in text


@pytest.mark.parametrize(
    ("result", "stress"),
    [
        ("Shot Down", 20), ("Shot Down — Died in Line of Duty", 20),
        ("Crash Landing — Survived", 20), ("Completed", 0),
    ],
)
def test_being_shot_down_is_as_stressful_as_a_crash(result: str, stress: int) -> None:
    class NoEvents(random.Random):
        def random(self) -> float:
            return 0.99

    assert RPGSystem(rng=NoEvents()).calculate_stress([{"result": result}]) == stress


@pytest.mark.parametrize(
    ("result", "side"),
    [
        (FORCED_RESULT, "within our own lines"),
        ("Force-Landed (Enemy Lines)", "on the enemy side of the lines"),
        ("Force-Landed", ""),
        ("Forced down", ""),
        ("Forced-down", ""),
        ("Force  down", ""),
        ("Forced to land", ""),
        ("Forced landing", ""),
    ],
)
def test_forced_landing_is_told_without_invented_causes(result: str, side: str) -> None:
    text = _narrate(result)
    assert "I was forced to land" in text and side in text
    for invented in ("engine", "wreck", "uneventful", "I landed safely", "damaged"):
        assert invented not in text
    assert "My aircraft was damaged" in _narrate(result, damageReceived=1)


@pytest.mark.parametrize("damage", [0, 1])
def test_crash_is_not_told_as_a_safe_return(damage: int) -> None:
    text = _narrate("Crash Landing — Survived", damageReceived=damage)
    assert "My aircraft crashed, but I survived." in text
    for wrong in ("uneventful", "I landed safely", "I returned to base"):
        assert wrong not in text


@pytest.mark.parametrize("damage", [0, 1])
def test_a_flight_that_never_got_going_is_not_a_safe_landing(damage: int) -> None:
    text = _narrate("Never Got Going", damageReceived=damage)
    assert "My flight was over before it had really begun." in text
    assert ("My aircraft was damaged" in text) is bool(damage)
    for wrong in ("guns below", "I landed safely", "I returned to base", "crashed"):
        assert wrong not in text


@pytest.mark.parametrize("result", ["Reinforced patrol", "Forced to return early", "Enforced landing"])
def test_unrelated_word_is_not_a_forced_landing(result: str) -> None:
    assert "forced to land" not in _narrate(result)


def test_damaged_return_is_not_uneventful() -> None:
    text = _narrate("Completed", damageReceived=1)
    assert "I returned to base with a damaged aircraft" in text
    assert "uneventful" not in text and "bullets" not in text


@pytest.mark.parametrize(
    ("report", "result", "told"),
    [
        (FORCED, FORCED_RESULT, "I was forced to land"),
        (NEVER_GOING, "Never Got Going", "over before it had really begun"),
    ],
)
def test_reimport_corrects_a_mission_stored_as_completed(
    dossier_runtime, report: str, result: str, told: str
) -> None:
    db, processor, path = dossier_runtime
    path.write_bytes(_dossier("In Service", 21, 8))
    assert processor.process(str(path), "modified").acknowledged_generation
    log_path = path.with_name("Pilot1Log.txt")
    log_path.write_text(_log(LANDED), encoding="cp1252")
    assert processor.process(str(log_path), "modified").acknowledged_generation
    log_path.write_text(_log(report + DAMAGED), encoding="cp1252")
    assert processor.process(str(log_path), "modified").acknowledged_generation
    connection = db._get_conn()
    assert connection.execute(
        "SELECT result, damageReceived FROM missions"
    ).fetchall() == [(result, 1)]
    entries = connection.execute(
        "SELECT narrative FROM diary_entries WHERE missionId IS NOT NULL"
    ).fetchall()
    assert len(entries) == 1 and told in entries[0][0]


def test_completed_mission_keeps_its_safe_landing() -> None:
    text = _narrate("Completed")
    assert "uneventful" not in text and "I landed safely" in text


def test_fatal_log_reaches_the_diary(dossier_runtime) -> None:
    db, processor, path = dossier_runtime
    path.write_bytes(_dossier("Deceased", 23, 8))
    assert processor.process(str(path), "modified").acknowledged_generation
    log_path = path.with_name("Pilot1Log.txt")
    log_path.write_text(_log(SHOT, DIED), encoding="cp1252")
    assert processor.process(str(log_path), "modified").acknowledged_generation
    connection = db._get_conn()
    assert connection.execute("SELECT result FROM missions").fetchall() == [
        ("Shot Down — Died in Line of Duty",)
    ]
    ((narrative,),) = connection.execute(
        "SELECT narrative FROM diary_entries WHERE missionId IS NOT NULL"
    ).fetchall()
    assert "died in the line of duty" in narrative and "I landed" not in narrative
