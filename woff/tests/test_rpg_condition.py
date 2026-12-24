"""Cases ``PSY``, ``EVT`` 22 and 23, and ``CON`` 9 and 15. All data is invented."""
from __future__ import annotations

import random
from dataclasses import replace

import pytest

from woff import rpg_condition
from woff.maps import MISSION_TYPE_MAP
from woff.rpg_condition import (
    Condition,
    band,
    project_condition,
    recover,
)

from .rpg_career import (
    PILOT,
    Career,
    claim,
    companion,
    confirmation,
    day,
    dossier,
    mission,
)

STATUSES = ("in service", "leave", "wounded", "unknown", "killed", "prisoner", "retired")
SHOT_DOWN = "Shot Down"
CRASH = "Crash Landing — Survived"
FORCED = "Force-Landed"


class Pilot(Career):
    """A pilot in service from day 0 whose missions have chosen draws."""

    def __init__(
        self, injury: int = 99, aftermath: int = 99, status: str | None = "In Service"
    ) -> None:
        super().__init__()
        self.mission_draws = [injury, aftermath]
        self.dossiers(dossier(0, status=status))

    def draw(self, key: str, count: int, highest: int) -> list[int]:
        return list(self.mission_draws) if count == 2 else [25] * count

    def state(self, until: int | None = None) -> tuple[int, int, int]:
        found = project_condition(self.ledger, "" if until is None else day(until)).condition
        return found.fatigue, found.morale, found.stress

    def rules(self) -> list[tuple[str, str]]:
        return [(change.rule, change.basis) for change in project_condition(self.ledger).changes]


def flown(*missions, **draws) -> Pilot:
    pilot = Pilot(**draws)
    pilot.log(*(missions or [mission(1)]))
    return pilot


def test_psy_01_to_03_one_mission_and_rest():
    pilot = flown()
    assert pilot.state() == (12, 75, 2)
    assert pilot.state(2) == (8, 75, 1)
    assert pilot.state(4) == (3, 75, 0)


def test_psy_04_to_06_a_week_of_missions_then_rest_or_leave():
    pilot = flown(*(mission(number) for number in range(1, 8)))
    assert pilot.state() == (36, 75, 6)
    assert pilot.state(10) == (11, 75, 2)
    pilot.dossiers(dossier(7, status="On Leave"))
    assert pilot.state(10) == (2, 75, 0)


def test_psy_07_08_shot_down_and_a_week_of_rest():
    pilot = flown(mission(1, result=SHOT_DOWN))
    assert pilot.state() == (17, 65, 27)
    assert pilot.state(8) == (0, 72, 4)


def test_psy_09_10_the_danger_comes_back_only_to_a_tense_pilot():
    assert flown(mission(1, result=SHOT_DOWN), aftermath=25).state() == (17, 65, 37)
    assert flown(aftermath=25).state() == (12, 75, 2)


def test_psy_11_a_corrected_result_equals_the_right_one_from_the_start():
    pilot = flown(mission(1, result=SHOT_DOWN))
    pilot.log(mission(1, result=CRASH))
    assert pilot.state() == flown(mission(1, result=CRASH)).state() == (17, 70, 17)


def test_psy_12_to_14_and_26_claims_and_their_decisions():
    pilot = flown()
    pilot.claims(claim(1))
    assert pilot.state() == (12, 80, 6)
    pilot.claims(claim(1, True))
    assert pilot.state() == (12, 83, 6)
    pilot = flown()
    pilot.claims(claim(1, False))
    assert pilot.state() == (12, 75, 6)


def test_psy_26_evt_23_two_claims_are_one_contact():
    pilot = flown()
    pilot.claims(claim(1), claim(1))
    assert pilot.state() == (12, 85, 6)
    assert pilot.rules().count(("enemy contact", "certain")) == 1
    [event] = pilot.current("mission_flown")
    assert event.facts["contact"] == "certain"


def test_a_decision_takes_effect_on_its_own_date():
    pilot = flown()
    pilot.claims(claim(1, True))
    pilot.log(mission(1), confirmation(1, 5))
    assert pilot.state(4) == (3, 77, 2)
    assert pilot.state(5) == (2, 79, 1)


def test_psy_15_to_17_wounded_and_back_in_service():
    pilot = Pilot()
    pilot.dossiers(dossier(3, status="Lightly Wounded"))
    assert pilot.state() == (0, 55, 20)
    assert pilot.state(10) == (0, 55, 3)
    pilot.dossiers(dossier(10))
    assert pilot.state(17) == (0, 67, 0)


def test_psy_18_an_identified_companion_is_killed():
    pilot = Pilot()
    pilot.dossiers(dossier(0, companion()), dossier(3, companion(status="Killed")))
    assert pilot.state() == (0, 67, 10)
    # The companion receives only what names him.
    assert project_condition(pilot.ledger, character="A").condition == Condition()


def test_a_first_known_value_and_an_absent_companion_have_no_effect():
    pilot = Pilot(status="Wounded")
    pilot.dossiers(dossier(0, companion("B"), status="Wounded"))
    pilot.dossiers(dossier(2, companion("A", "Killed"), status="Wounded"))
    assert pilot.state() == (0, 75, 0)


def test_a_wounded_companion_has_his_own_condition():
    pilot = Pilot()
    pilot.dossiers(dossier(0, companion()), dossier(3, companion(status="Wounded")))
    assert project_condition(pilot.ledger, character="A").condition == Condition(0, 55, 20)
    assert pilot.state() == (0, 75, 0)


def test_psy_19_20_late_evidence_takes_its_place():
    pilot = flown(mission(1), mission(3))
    assert pilot.state() == (17, 75, 2)
    pilot.log(mission(2, result=SHOT_DOWN))
    assert pilot.state() == (29, 66, 24)


def test_psy_21_values_stay_inside_the_scale():
    state = rpg_condition._Projection(Condition(95, 3, 90))
    [event] = flown(mission(1, result=SHOT_DOWN)).current("mission_flown")
    rpg_condition._apply_mission(state, event, [], wounded=False, killed=False)
    assert state.condition == Condition(100, 0, 100)


@pytest.mark.parametrize(
    ("case", "values", "draws", "expected"),
    [
        (22, {"raw_type": "Test Flight"}, {}, (12, 75, 0)),
        (23, {"raw_type": "Test Flight", "result": FORCED, "damaged": True}, {}, (15, 70, 13)),
        (24, {"raw_type": "Test Flight", "result": FORCED, "damaged": True},
         {"injury": 5}, (25, 67, 13)),
        (25, {"raw_type": "Balloon", "result": SHOT_DOWN}, {}, (17, 65, 30)),
        (27, {"took_off": 3, "landed": 1, "landed_home": True, "shot_down_enemy": True},
         {}, (12, 71, 12)),
        (28, {"took_off": 3}, {}, (12, 75, 2)),
        (29, {"result": SHOT_DOWN}, {"injury": 39}, (27, 62, 27)),
        (30, {"raw_type": "Line Patrol"}, {}, (12, 75, 0)),
    ],
)
def test_psy_22_to_30_one_mission(case, values, draws, expected):
    assert flown(mission(1, **values), **draws).state() == expected


@pytest.mark.parametrize(
    ("values", "injury", "hurt"),
    [
        ({"result": SHOT_DOWN}, 40, False), ({"result": CRASH}, 29, True),
        ({"result": CRASH}, 30, False), ({"result": FORCED}, 9, True),
        ({"result": FORCED}, 10, False), ({}, 0, False),
        ({"result": "Never Got Going"}, 0, False),
    ],
)
def test_limits_of_the_minor_injury(values, injury, hurt):
    rules = flown(mission(1, **values), injury=injury).rules()
    assert (("minor injury", "simulated") in rules) is hurt


@pytest.mark.parametrize(
    ("draw", "expected"),
    [
        (0, (2, 75, 2)), (4, (2, 75, 2)), (5, (27, 75, 2)), (9, (27, 75, 2)),
        (10, (12, 83, 2)), (17, (12, 83, 2)), (18, (12, 67, 2)), (24, (12, 67, 2)),
        (34, (12, 75, 2)), (35, (12, 75, 2)),
    ],
)
def test_limits_of_the_aftermath(draw, expected):
    assert flown(aftermath=draw).state() == expected


@pytest.mark.parametrize(
    ("took_off", "landed", "home", "result", "expected"),
    [
        (3, 1, True, "Completed", 2), (3, 1, False, SHOT_DOWN, 1), (3, 2, False, CRASH, 0),
        (3, 1, False, "Completed", 1), (3, 3, True, "Completed", 0), (9, 1, True, "Completed", 8),
        (None, 1, True, "Completed", None), (3, None, True, "Completed", None),
    ],
)
def test_the_pilots_own_machine_is_not_a_missing_one(took_off, landed, home, result, expected):
    pilot = flown(mission(1, took_off=took_off, landed=landed, landed_home=home, result=result))
    [event] = pilot.current("mission_flown")
    assert event.facts["not_returned"] == expected
    if expected == 8:
        assert pilot.state() == (12, 69, 11)


def test_evt_22_leave_at_activation_recovers_twice_a_day():
    pilot = Career(activation=2)
    pilot.dossiers(dossier(0, status="On Leave"))
    found = project_condition(pilot.ledger)
    assert (found.status, found.changes) == ("leave", ())
    pilot.draw = lambda key, count, highest: [99] * count if count == 2 else [0] * count
    pilot.log(mission(3))
    found = project_condition(pilot.ledger, day(4))
    # Two steps in one day: 12 to 8 to 5, and 2 to 1 to 0.
    assert found.condition == Condition(5, 75, 0)


def test_con_09_a_recorded_wound_replaces_the_simulated_injury():
    pilot = flown(mission(1, result=SHOT_DOWN), injury=39)
    [before] = pilot.current("mission_flown")
    assert pilot.state() == (27, 62, 27)
    pilot.dossiers(dossier(1, status="Wounded"))
    assert pilot.state() == (17, 45, 47)
    assert pilot.current("mission_flown") == [before]


def test_con_15_direct_evidence_replaces_a_deduction():
    seen = {"took_off": 3, "landed": 1, "landed_home": True, "shot_down_enemy": True}
    pilot = flown(mission(1, **seen))
    assert ("enemy contact", "probable") in pilot.rules()
    assert ("machine not returned", "probable") in pilot.rules()
    pilot.claims(claim(1))
    assert pilot.state() == (12, 76, 12)
    assert ("enemy contact", "certain") in pilot.rules()
    assert ("enemy contact", "probable") not in pilot.rules()
    [event] = pilot.current("mission_flown")
    assert (event.revision, event.facts["result"]) == (2, "Completed")
    assert pilot.changes(PILOT) == [(day(0), "unknown", "in service")]


@pytest.mark.parametrize("status", ["Killed", "Prisoner", "Retired"])
def test_nothing_changes_after_the_end_of_a_career(status):
    pilot = flown(mission(1, result=SHOT_DOWN))
    pilot.claims(claim(1))
    pilot.dossiers(dossier(1, status=status))
    ended = pilot.state()
    pilot.log(mission(5), confirmation(1, 6))
    assert pilot.state(20) == ended


def test_a_mission_that_the_pilot_does_not_survive_ends_the_changes():
    pilot = flown(
        mission(1, result="Shot Down — Died in Line of Duty"), mission(2), injury=0, aftermath=0
    )
    assert pilot.state(9) == (17, 65, 27)
    assert project_condition(pilot.ledger).status == "killed"


@pytest.mark.parametrize("later", ["In Service", "Wounded", "Killed"])
def test_no_dossier_revives_a_pilot_who_died_in_a_mission(later):
    pilot = Pilot(status="On Leave")
    pilot.log(mission(3, result="Shot Down — KIA"), mission(5))
    pilot.dossiers(dossier(3, status=later), dossier(6, status="In Service"))
    assert pilot.state(8) == (17, 65, 27)
    assert project_condition(pilot.ledger).status == "killed"
    pilot.log(mission(3))
    assert project_condition(pilot.ledger).status == "in service"


@pytest.mark.parametrize("ended", ["Prisoner", "Retired", "Killed"])
@pytest.mark.parametrize("later", [5, 7])
def test_a_death_is_final_even_if_the_career_had_already_ended(ended, later):
    pilot = Pilot()
    pilot.dossiers(dossier(3, status=ended))
    pilot.log(mission(5, result="Shot Down — KIA"), mission(8))
    pilot.dossiers(dossier(later))
    assert pilot.state(9) == (0, 75, 0)
    assert project_condition(pilot.ledger).status == "killed"


def test_nothing_is_simulated_on_the_date_of_a_stated_death():
    pilot = flown(mission(1, result=SHOT_DOWN), injury=0, aftermath=0)
    pilot.dossiers(dossier(1, status="Killed"))
    assert pilot.state() == (17, 65, 27)


def test_a_companion_lost_after_the_end_of_the_career_changes_nothing():
    pilot = Pilot()
    pilot.dossiers(dossier(0, companion()), dossier(2, status="Prisoner"))
    pilot.dossiers(dossier(4, companion(status="Killed"), status="Prisoner"))
    assert pilot.state() == (0, 75, 0)


def test_a_reading_that_states_less_keeps_the_deductions():
    pilot = flown(mission(
        1, took_off=3, landed=1, landed_home=True, shot_down_enemy=True, damaged=True
    ))
    assert pilot.state() == (12, 68, 17)
    assert pilot.log(mission(1, result="")) == []


def test_what_a_result_already_includes_is_not_added_again():
    pilot = flown(mission(1, result=SHOT_DOWN, damaged=True, shot_down_enemy=True))
    assert pilot.state() == (17, 65, 27)
    assert flown(mission(1, result=CRASH, damaged=True)).state() == (17, 70, 17)


def test_the_danger_comes_back_from_a_stress_of_25():
    assert flown(
        mission(1, raw_type="Test Flight", result=SHOT_DOWN), aftermath=34
    ).state() == (17, 65, 35)


def test_the_trace_names_the_evidence_and_the_certainty():
    pilot = flown(mission(1), status=None)
    pilot.claims(claim(1, False))
    found = project_condition(pilot.ledger, day(2))
    [flight] = pilot.current("mission_flown")
    [submitted] = pilot.current("claim_submitted")
    trace = {change.rule: change for change in found.changes}
    assert trace["claim submitted"].event_id == submitted.event_id
    assert trace["enemy contact"].event_id == flight.event_id
    assert [source[0] for source in flight.source_evidence] == ["PilotLog", "PilotClaims"]
    assert trace["usual task"].basis == "certain"
    assert trace["claim rejected"].basis == "probable"
    assert trace["recovery"].basis == "unknown"


def test_a_mission_without_a_date_changes_nothing_until_it_is_known():
    pilot = flown(replace(mission(1), date=""))
    assert pilot.state() == (0, 75, 0)
    pilot.log(mission(1))
    assert pilot.state() == flown().state()


@pytest.mark.parametrize(
    ("status", "recovers"), [("Survived War", False), ("Invalided Out", False), ("Missing", True)]
)
def test_other_words_for_a_status(status, recovers):
    pilot = flown()
    pilot.dossiers(dossier(1, status=status))
    assert (pilot.state(5) != (12, 75, 2)) is recovers


@pytest.mark.parametrize("status", STATUSES)
def test_days_together_equal_days_one_by_one(status):
    chance = random.Random(5)
    for _ in range(300):
        start = Condition(*(chance.randint(0, 100) for _ in range(3)))
        assert recover(recover(start, status, 3), status, 4) == recover(start, status, 7)
        steps = start
        for _ in range(40):
            steps = recover(steps, status, 1)
        assert steps == recover(start, status, 40)


def test_the_trace_explains_every_value():
    pilot = flown(mission(1, raw_type="", result=FORCED, damaged=True), mission(4), aftermath=18)
    found = project_condition(pilot.ledger, day(9))
    condition = Condition()
    for change in found.changes:
        assert change.before == condition
        assert bool(change.event_id) is (change.rule != "recovery")
        assert change.ruleset_version == 1
        condition = change.after
    assert condition == found.condition
    assert [change.rule for change in found.changes][:5] == [
        "mission flown", "unknown task", "forced landing", "aircraft damaged", "bad news",
    ]


@pytest.mark.parametrize("seed", range(15))
def test_any_import_order_gives_the_same_condition(seed):
    chance = random.Random(seed)
    steps = [
        ("log", (mission(
            number, result=chance.choice(["Completed", SHOT_DOWN, CRASH, FORCED]),
            damaged=chance.random() < 0.3, took_off=chance.choice([None, 4]), landed=2,
        ),))
        for number in range(1, 25, 2)
    ]
    steps += [("claims", (claim(number),)) for number in (3, 9)]
    steps += [("log", (confirmation(3, 8),))]
    steps += [
        ("dossiers", (dossier(
            number, companion("A", chance.choice(["In Service", "Wounded", None])),
            status=chance.choice(["In Service", "On Leave", "Wounded", None]), missions=number,
        ),))
        for number in range(0, 28, 4)
    ]

    def result(order: list) -> object:
        career = Career()
        career.draw = lambda key, count, highest: [
            int(key[-6 - index:][:6], 16) % (highest + 1) for index in range(count)
        ]
        for method, records in order:
            getattr(career, method)(*records)
        found = project_condition(career.ledger, day(28))
        for value in (found.condition.fatigue, found.condition.morale, found.condition.stress):
            assert 0 <= value <= 100
        size = len(career.ledger)
        for method, records in order:
            getattr(career, method)(*records)
        assert len(career.ledger) == size
        return found.condition, [(c.date, c.rule, c.before, c.after) for c in found.changes]

    expected = result(steps)
    chance.shuffle(steps)
    assert result(steps) == expected


def test_missions_before_activation_change_nothing():
    pilot = Career(activation=5)
    pilot.log(mission(4, result=SHOT_DOWN), mission(5), confirmation(4, 8))
    pilot.claims(claim(4, True))
    assert project_condition(pilot.ledger, day(20)).condition == Condition()


def test_bands():
    assert [band("fatigue", value) for value in (0, 24, 25, 49, 50, 74, 75, 100)] == [
        "Rested", "Rested", "Tired", "Tired", "Worn", "Worn", "Exhausted", "Exhausted",
    ]
    assert [band("morale", value) for value in (24, 25, 49, 50, 84, 85)] == [
        "Broken", "Low", "Low", "Steady", "Steady", "High",
    ]
    assert [band("stress", value) for value in (24, 25, 50, 75)] == [
        "Calm", "Uneasy", "Strained", "Overwrought",
    ]


def test_every_dangerous_task_is_a_name_that_the_events_use():
    assert set(MISSION_TYPE_MAP.values()) >= rpg_condition.DANGEROUS_TASKS
