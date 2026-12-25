"""Confirmations and formation facts that PilotLog states, for the social RPG.

The wording is the one observed in a real log. Every record is synthetic.
"""
from __future__ import annotations

from dataclasses import replace

import pytest

from ..models import WoFFClaimConfirmation
from ..parsers.pilot_data_parser import WoFFPilotDataParser
from .test_pilot_death_evidence import LANDED, _log

TOOK_OFF = "A total of 3 machines took off successfully."
RETURNED = "1 machines landed safely!"
SHOT_DOWN_ENEMY = "We managed to shoot down some enemy aircraft!"
REPORT = (
    f"{LANDED}   Kommandant Report: Meine Herren, our mission for today was to patrol. "
    f"Schwarm Zwei progress was as follows: {TOOK_OFF} 2 craft reached the designated "
    f"Patrol Area! {RETURNED} {SHOT_DOWN_ENEMY} Excellent Work!"
)


def _parse(tmp_path, text: str) -> WoFFPilotDataParser:
    path = tmp_path / "Pilot1Log.txt"
    path.write_text(text, encoding="cp1252")
    parser = WoFFPilotDataParser()
    parser.parse(str(path))
    return parser


def _formation(tmp_path, report: str) -> tuple:
    [mission] = _parse(tmp_path, _log(report)).missions
    return mission.formationTookOff, mission.formationLanded, mission.formationShotDownEnemy


def test_the_report_states_the_outcome_of_the_formation(tmp_path) -> None:
    assert _formation(tmp_path, REPORT) == (3, 1, True)


def test_the_whole_report_counts_and_is_kept(tmp_path) -> None:
    report = REPORT.replace("to patrol.", "to patrol; " + "the front. " * 80)
    [mission] = _parse(tmp_path, _log(report)).missions
    assert len(mission.notes) > 500
    assert RETURNED in mission.notes[500:]
    assert (mission.formationTookOff, mission.formationLanded) == (3, 1)
    assert mission.formationShotDownEnemy
    assert (mission.result, mission.damageReceived) == ("Completed", False)


@pytest.mark.parametrize(
    ("report", "expected"),
    [
        (LANDED, (None, None, False)),
        (REPORT.replace(RETURNED, ""), (3, None, True)),
        (REPORT.replace(TOOK_OFF, ""), (None, 1, True)),
        (REPORT.replace(SHOT_DOWN_ENEMY, ""), (3, 1, False)),
        (REPORT.replace("3 machines", "Three machines"), (None, 1, True)),
        (REPORT.replace("successfully.", "successfully, but late."), (None, 1, True)),
        (REPORT.replace(SHOT_DOWN_ENEMY, "We shot down no enemy aircraft!"), (3, 1, False)),
        # Two groups in one report: nothing tells which one is the pilot's.
        (f"{REPORT} Schwarm Drei: {TOOK_OFF} {RETURNED}", (None, None, True)),
        (REPORT.replace("1 machines", "0 machines"), (3, 0, True)),
        (REPORT.replace("1 machines", "-1 machines"), (3, None, True)),
        (REPORT.replace("1 machines", "1.5 machines"), (3, None, True)),
    ],
)
def test_only_the_known_wording_states_a_fact(tmp_path, report, expected) -> None:
    assert _formation(tmp_path, report) == expected


def _confirmation(
    *,
    text: str = "He fell. Witnessed by: Nobody Status : Confirmed ",
    submitted: str = "20/;9/;1916;6h;02",
    confirmed: str = "23/;9/;1916;5h;40",
    aircraft: str = "Albatros DI",
    enemy: str = "SPAD VII",
) -> str:
    return (
        f"{confirmed};Confirmation Received of Claim submitted on: {submitted};Flanders;"
        f"Bertincourt;Patrol Friendly Front Lines;{aircraft};1;{enemy};{text};50;AlbDI;Jasta 2;"
        "SpadVII;spadvii_ac2,;;Esc 1-A;Synthetic Airman;Example (HA)\n"
    )


EXPECTED = WoFFClaimConfirmation(
    "1916-09-20", "06:02", "Albatros DI", "SPAD VII", "1916-09-23", "05:40", "He fell."
)


def test_a_confirmation_keeps_its_date_and_the_key_of_its_claim(tmp_path) -> None:
    parser = _parse(tmp_path, "1\n" + _confirmation())
    assert parser.confirmations == [EXPECTED]
    assert parser.missions == []
    assert parser.is_complete


def test_equal_confirmations_are_all_kept(tmp_path) -> None:
    parser = _parse(tmp_path, "2\n" + _confirmation() * 2)
    assert parser.confirmations == [EXPECTED, EXPECTED]


def test_the_key_is_the_one_of_the_mission_and_of_the_claim(tmp_path) -> None:
    mission = _log(REPORT).splitlines()[1]
    log = _parse(tmp_path, f"2\n{mission}\n" + _confirmation(submitted="21/;9/;1916;11h;49"))
    path = tmp_path / "Pilot1Claims.txt"
    path.write_text(
        "1\n21/;9/;1916;11h;49;Flanders;Bertincourt;Balloon Busting;Albatros DI;1;SPAD VII;"
        "He fell. Status : Confirmed ;50;AlbDI\n",
        encoding="cp1252",
    )
    claims = WoFFPilotDataParser()
    assert claims.parse(str(path))
    [flown], [claim], [confirmation] = log.missions, claims.victories, log.confirmations
    key = (confirmation.missionDate, confirmation.missionTime, confirmation.aircraft)
    assert key == (flown.date, flown.time, flown.aircraft)
    assert key == (claim.date, claim.time, claim.aircraft)
    assert confirmation.enemyType == claim.enemyType


@pytest.mark.parametrize(
    ("text", "account"),
    [
        ("He fell; I saw it; twice. Status : Confirmed ", "He fell; I saw it; twice."),
        ("I wrote Status : Rejected; but they came back. Status : Confirmed",
         "I wrote Status : Rejected; but they came back."),
    ],
)
def test_the_players_own_text_does_not_hide_the_decision(tmp_path, text, account) -> None:
    assert _parse(tmp_path, "1\n" + _confirmation(text=text)).confirmations == [
        replace(EXPECTED, account=account)]


@pytest.mark.parametrize(
    "changes",
    [
        {"text": "He fell. Status : Rejected"},
        {"text": "I hope for Status : Confirmed; he fell. Status : Rejected"},
        {"text": "I hope for Status : Confirmed; he fell. Status : Rejected."},
        {"text": "I hope for Status : Confirmed; he fell. Status : Not Confirmed"},
        {"text": "I hope for Status : Confirmed; he fell. Unconfirmed"},
        {"text": "He fell. Witnessed by: Nobody"},
        {"text": "He fell. Status : Confirmed later"},
        {"submitted": "31/;9/;1916;6h;02"},
        {"submitted": "20/;9/;1916;;"},
        {"confirmed": "31/;9/;1916;5h;40"},
        {"confirmed": "19/;9/;1916;5h;40"},
        {"confirmed": "20/;9/;1916;6h;01"},
        {"aircraft": ""},
        {"enemy": ""},
    ],
)
def test_a_doubtful_confirmation_gives_no_record_and_rejects_nothing(
    tmp_path, caplog, changes
) -> None:
    parser = _parse(tmp_path, "1\n" + _confirmation(**changes))
    assert parser.confirmations == []
    assert parser.missions == []
    assert parser.is_complete
    assert "category=unknown-confirmation" in caplog.text
    assert "he fell" not in caplog.text.casefold()
    assert str(tmp_path) not in caplog.text
