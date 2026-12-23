"""Issue #237: mission.log starts with engine log lines before the mission."""

from __future__ import annotations

from unittest.mock import Mock, patch

import pytest

from ..handler import FileProcessor, ProcessingReason
from ..parsers.mission_log_parser import WoFFMissionLogParser

STAMP = "2026/01/01 10:00:00 "
# Synthetic lines in the shape of a real log: 16 lines, then the mission data.
ENGINE = "".join(f"{STAMP}SIM SYNTHETIC STEP {number}\n" for number in range(16))
PARAMS = '<Params Date="9/21/1916" Time="11:49" Weather="Clear"/>'
BODY = (
    f'{PARAMS}\n<AirFormation SquadName="Jasta 2" Country="Germany">\n'
    '<Unit Type="Albatros DI" IsPlayer="y"/>\n'
    '<Route><Waypoint Type="Base" Alt="0" Lat="" Lon=""/></Route>\n'
    "</AirFormation>\n"
)
MISSION = f"<Mission>\n{BODY}</Mission>\n"
DEBRIEF = f"{STAMP}MissionEnded\n"


def _parse(text: str) -> WoFFMissionLogParser:
    parser = WoFFMissionLogParser()
    assert parser.parse_bytes(text.encode("utf-8"), "mission.log")
    return parser


def _values(parser: WoFFMissionLogParser) -> tuple:
    assert parser.mission is not None and parser.pilot is not None
    mission = parser.mission
    return (
        mission.date, mission.time, mission.aircraft, mission.weather, mission.result,
        parser.pilot.squadron, parser.briefing, parser.debriefing,
        parser.squad_members, parser.flight_plan,
    )


@pytest.mark.parametrize("start", [
    STAMP, "", "  ", "2026/1/1 9:05:07.123\t",
])
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_engine_lines_do_not_change_the_mission(start: str, newline: str) -> None:
    expected = _values(_parse(MISSION + DEBRIEF))
    assert expected[:5] == (
        "1916-09-21", "11:49", "Albatros DI", "Clear", ""
    )
    text = (ENGINE + start + MISSION + DEBRIEF).replace("\n", newline)
    assert _values(_parse(text)) == expected


@pytest.mark.parametrize("text", [
    MISSION,
    "\n  " + MISSION,
    f"<?xml version='1.0'?>\n{MISSION}",
    STAMP + MISSION,
    ENGINE + STAMP + MISSION,
])
def test_byte_order_mark_does_not_change_the_mission(text: str) -> None:
    expected = _values(_parse(MISSION + DEBRIEF))
    assert _values(_parse(text + DEBRIEF)) == expected
    assert _values(_parse("\ufeff" + text + DEBRIEF)) == expected


@pytest.mark.parametrize("opening", [
    '<Mission Version="1" Mode="sim">',
    "<Mission\n  Version='1'>",
    "<?xml version='1.0'?>\n<Mission>",
    "<!-- synthetic -->\n<Mission>",
])
def test_root_attributes_and_declaration_after_engine_lines(opening: str) -> None:
    text = ENGINE + STAMP + MISSION.replace("<Mission>", opening) + DEBRIEF
    assert _values(_parse(text)) == _values(_parse(MISSION + DEBRIEF))


def test_minimal_sample_of_the_issue() -> None:
    parser = _parse(
        "2026/01/01 10:00:00 SIM MAIN\n"
        "2026/01/01 10:00:00 <Mission>\n"
        '<Params Date="9/21/1916" Time="11:49"/>\n</Mission>\n'
    )
    assert parser.mission is not None
    assert (parser.mission.date, parser.mission.time) == ("1916-09-21", "11:49")


def test_end_of_simulation_does_not_claim_a_completed_mission() -> None:
    # In a real log this line also closed a mission in which the pilot died.
    parser = _parse(ENGINE + STAMP + MISSION + DEBRIEF)
    assert parser.mission is not None
    assert parser.mission.result == ""
    assert parser.debriefing == "Simulation ended"


def test_forced_landing_is_still_a_known_result() -> None:
    parser = _parse(MISSION + f"{STAMP}Forced landing on friendly field\n" + DEBRIEF)
    assert parser.mission is not None
    assert parser.mission.result == "Force-Landed (Friendly Lines)"


def test_debrief_words_in_engine_lines_are_not_the_debrief() -> None:
    parser = _parse(
        f"{STAMP}MissionEnded\n{STAMP}forced landing on friendly field\n"
        + STAMP + MISSION
    )
    assert parser.debriefing == ""


def test_mission_quoted_inside_a_message_is_not_the_start() -> None:
    quoted = (
        f'{STAMP}loading <Mission><Params Date="1/1/1915" Time="1:00"/></Mission>\n'
    )
    assert _values(_parse(quoted + ENGINE + STAMP + MISSION + DEBRIEF)) == _values(
        _parse(MISSION + DEBRIEF)
    )


DOCTYPE = "<!DOCTYPE Mission [<!ENTITY x 'unsafe'>]>"
REJECTED = {
    "engine lines only": ENGINE,
    "empty": "",
    "quoted only": f"{STAMP}loading {MISSION}".replace("\n", " "),
    "not closed": ENGINE + STAMP + f"<Mission>{PARAMS}\n" + DEBRIEF,
    "malformed": ENGINE + STAMP + MISSION.replace("</AirFormation>", "") + DEBRIEF,
    "other root": ENGINE + STAMP + f"<Campaign>\n{MISSION}</Campaign>\n",
    "mission in a comment": ENGINE + STAMP + f"<!--\n{MISSION}-->\n",
    "malformed, then a complete one": (
        ENGINE + STAMP + f"<Mission>{PARAMS}<Open>\n" + STAMP + MISSION
    ),
    "misleading line start": f"{STAMP}<Mission> loading\n" + ENGINE + "</Mission>\n",
    "doctype line": ENGINE + STAMP + DOCTYPE + "\n" + MISSION,
    "doctype inside a message": f"{STAMP}note {DOCTYPE}\n" + ENGINE + STAMP + MISSION,
    "entity inside a message": (
        f"{STAMP}note <!ENTITY x 'unsafe'>\n" + ENGINE + STAMP + MISSION
    ),
    "doctype name inside a message": (
        f"{STAMP}note <!DOCTYPE Mission>\n" + ENGINE + STAMP + MISSION
    ),
    "doctype before the root": ENGINE + STAMP + DOCTYPE + MISSION,
}


@pytest.mark.parametrize("text", REJECTED.values(), ids=REJECTED.keys())
def test_missing_incomplete_or_unsafe_data_writes_nothing(text: str) -> None:
    parser = WoFFMissionLogParser()
    assert not parser.parse_bytes(text.encode("utf-8"), "mission.log")
    assert parser.mission is None and parser.pilot is None
    assert (parser.briefing, parser.debriefing) == ("", "")
    assert parser.squad_members == [] and parser.flight_plan == []

    database = Mock()
    processor = FileProcessor(database, Mock())
    with patch.object(
        processor, "_parser_input", return_value=(text.encode("utf-8"), "mission.log")
    ):
        reason = processor._process_text("mission.log", "mission.log")
    assert reason is ProcessingReason.PARSER_REJECTED
    database.merge_and_write.assert_not_called()


def test_missing_mission_data_has_a_clear_message(caplog: pytest.LogCaptureFixture) -> None:
    assert not WoFFMissionLogParser().parse_bytes(ENGINE.encode(), "mission.log")
    assert "no mission data found" in caplog.text
