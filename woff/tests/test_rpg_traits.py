"""Cases ``SOC`` of the Traits of the pilot. All data is invented."""
from __future__ import annotations

import random
from dataclasses import replace

import pytest

from woff.rpg_events import ClaimRecord, ConfirmationRecord, MissionRecord
from woff.rpg_ground_crew import MECHANIC
from woff.rpg_social import SocialState
from woff.rpg_traits import held_traits, reconcile_traits

from .rpg_career import (
    PILOT,
    Mess,
    claim,
    companion,
    confirmation,
    day,
    dossier,
    in_mess,
    killed_on,
    mission,
)

ACE_DAYS = range(1, 6)


def decide(career: Mess, number: int, *confirmed: bool) -> Mess:
    """Claims flown and decided on the date, one for each decision given."""
    for hour, decision in enumerate(confirmed, start=8):
        time = f"{hour:02d}:00"
        career.log(mission(number, time))
        career.claims(ClaimRecord(day(number), time, "Nieuport 11", "Fokker E.III", decision))
    return career


def decided_at(mission_day: int, number: int, time: str = "08:00") -> ConfirmationRecord:
    return ConfirmationRecord(
        day(mission_day), time, "Nieuport 11", "Fokker E.III", day(number), "18:00"
    )


def ace_on(career: Mess, number: int) -> Mess:
    return decide(career, number, *[True] * 5)


def survivor_on(career: Mess, number: int) -> Mess:
    career.log(*(
        mission(number, f"{hour:02d}:00", result="Crash Landed") for hour in range(8, 13)
    ))
    return career


def veteran_on(career: Mess, number: int) -> Mess:
    career.log(*(
        mission(number, f"{8 + index // 10:02d}:{index % 10:02d}", raw_type="")
        for index in range(50)
    ))
    return career


def flown(career: Mess, first: int, *dangerous: bool) -> Mess:
    career.log(*(
        mission(number, raw_type="Balloon Busting" if risk else "Offensive Patrol")
        for number, risk in enumerate(dangerous, start=first)
    ))
    return career


def held(career: Mess, number: int | None = None) -> list[str]:
    return sorted(held_traits(career.ledger, "" if number is None else day(number)))


def resting(state: SocialState, owner: str = "A") -> int:
    """The value that the regard for the pilot reaches when nothing else happens."""
    state.date = "1926-01-01"
    return state.regard(owner, PILOT)


def test_soc_47_the_fifth_confirmed_claim():
    career = in_mess()
    for number in ACE_DAYS:
        assert held(career) == []
        decide(career, number, True)
    assert (held(career, 4), held(career, 5)) == ([], ["Ace"])
    [event] = career.current("trait_changed")
    decisions = [found.event_key for found in career.current("claim_decided")]
    assert event.facts == {"trait": "Ace", "change": "gained", "causes": decisions}
    assert (event.effective_at, event.event_origin, event.aggregate_id) == (day(5), "Rule", PILOT)


def at_rest_on_day_20(**scores: dict[str, int]) -> Mess:
    """The regard of A is 50 after the events of day 20, when P becomes an Ace."""
    career = ace_on(in_mess(**scores), 20)
    career.encounter(20, "A", PILOT, 50 - career.on(20).regard("A", PILOT))
    assert career.on(20).regard("A", PILOT) == 50
    return career


@pytest.mark.parametrize(
    ("credit", "expected"),
    [(50, {29: 50, 40: 52, 69: 54, 70: 55, 200: 55}), (80, {40: 48, 49: 48, 50: 47, 200: 47})],
)
def test_soc_48_49_regard_moves_slowly_toward_the_reputation(credit, expected):
    career = at_rest_on_day_20(A={"credit": credit})
    assert {number: career.on(number).regard("A", PILOT) for number in expected} == expected


def test_soc_50_60_who_comes_later_knows_the_reputation():
    career = ace_on(in_mess(D={"credit": 70}), 3)
    career.dossiers(dossier(
        8, companion("C"), companion("D"), companion("E", "Wounded")
    ))
    state = career.on(8)
    assert [state.regard(person, PILOT) for person in "CDE"] == [55, 47, 55]
    assert (state.regard("C", "A"), state.regard("A", "C")) == (50, 50)


def test_a_trait_of_the_date_of_his_creation_comes_after_it():
    career = in_mess()
    career.dossiers(dossier(3, companion("C", "Wounded")))
    ace_on(career, 3)
    assert career.on(3).regard("C", PILOT) == 50
    assert resting(career.on(3), "C") == 55


def test_soc_51_52_a_braggart():
    career = in_mess()
    for number, confirmed in enumerate([False, False, False, False, True], start=1):
        decide(career, number, confirmed)
    assert (held(career, 4), held(career, 5)) == ([], ["Braggart"])
    assert resting(career.on(5)) == 45
    decide(career, 6, True)
    assert held(career) == ["Braggart"]
    decide(career, 7, True)
    assert held(career) == []
    assert resting(career.on(7)) == 50
    changes = [event.facts for event in career.current("trait_changed")]
    decisions = [event.event_key for event in career.current("claim_decided")]
    assert [(facts["change"], facts["causes"]) for facts in changes] == [
        ("gained", decisions[:5]), ("lost", decisions[2:7]),
    ]


def test_soc_53_the_resting_value_has_a_limit():
    career = veteran_on(in_mess(A={"warmth": 70}, B={"warmth": 10}), 1)
    survivor_on(career, 2)
    ace_on(career, 3)
    for number in range(4, 14):
        career.resolve(number, [], choice="supportive")
    assert held(career) == ["Ace", "Good Comrade", "Survivor", "Veteran"]
    state = career.on(13)
    assert (resting(state), resting(state, "B")) == (65, 61)
    # No Trait changes what two companions think of each other.
    assert (state.regard("A", "B"), state.regard("B", "A")) == (55, 45)


@pytest.mark.parametrize(("priority", "expected"), [(30, 42), (31, 45), (100, 45)])
def test_an_aloof_pilot(priority, expected):
    career = in_mess(A={"priority": priority})
    for number in range(1, 11):
        career.resolve(number, [], choice="dismissive" if number > 3 else "neither")
    assert (held(career, 9), held(career, 10)) == ([], ["Aloof"])
    assert resting(career.on(10)) == expected
    for number in range(11, 14):
        career.resolve(number, [], choice="neither")
    # An encounter without a choice is not one of the last ten.
    career.resolve(14, [])
    assert held(career) == ["Aloof"]
    for number in range(15, 18):
        career.resolve(number, [], choice="neither")
    assert (held(career, 16), held(career, 17)) == (["Aloof"], [])


def test_a_good_comrade_is_worth_more_to_who_puts_comrades_first():
    career = in_mess(A={"priority": 30})
    choices = ["neither"] * 4 + ["supportive"] * 7 + ["neither"] * 6
    for number, choice in enumerate(choices, start=1):
        career.resolve(number, [], choice=choice)
    # Six of the last ten are not enough, and it lasts until only four are left.
    assert (held(career, 10), held(career, 11)) == ([], ["Good Comrade"])
    assert (resting(career.on(11)), resting(career.on(11), "B")) == (58, 55)
    assert (held(career, 16), held(career, 17)) == (["Good Comrade"], [])


def test_soc_54_a_hardened_pilot():
    career = in_mess(A={"boldness": 80}, B={"boldness": 20})
    flown(career, 1, *[False] * 5, *[True] * 5)
    assert (held(career, 9), held(career, 10)) == ([], ["Hardened"])
    state = career.on(10)
    assert (resting(state), resting(state, "B"), resting(state, MECHANIC)) == (
        55, 47, resting(career.on(0), MECHANIC)
    )
    flown(career, 11, *[False] * 8)
    assert (held(career, 17), held(career, 18)) == (["Hardened"], [])


def test_a_mission_of_unknown_type_is_not_looked_at():
    career = flown(in_mess(), 1, *[False] * 5, *[True] * 4)
    career.log(mission(10, raw_type=""))
    assert held(career) == []
    flown(career, 11, True)
    assert held(career) == ["Hardened"]
    career.log(*(mission(number, raw_type="") for number in range(12, 25)))
    assert held(career) == ["Hardened"]


def test_soc_55_he_hears_of_it_when_he_is_back():
    career = in_mess()
    career.dossiers(dossier(25, companion("A", "Wounded")))
    survivor_on(career, 30)
    career.dossiers(dossier(45, companion("A")))
    assert held(career, 30) == ["Survivor"]
    assert [resting(career.on(number)) for number in (30, 44, 45)] == [50, 50, 53]
    assert resting(career.on(30), "B") == 53


def test_soc_56_61_claims_from_before_activation():
    career = Mess(activation=10)
    for number in range(1, 5):
        decide(career, number, True)
    career.log(mission(9))
    career.claims(claim(9))
    career.dossiers(dossier(10, companion("A")))
    decide(career, 12, True)
    career.log(mission(9), confirmation(9, 14))
    assert held(career) == []
    decide(career, 15, True, True, True)
    assert held(career) == []
    decide(career, 16, True)
    assert held(career) == ["Ace"]


def test_soc_57_a_corrected_claim_takes_the_trait_away():
    career = in_mess()
    for number in ACE_DAYS:
        decide(career, number, True)
    assert held(career) == ["Ace"]
    career.claims(ClaimRecord(day(3), "08:00", "Nieuport 11", "Fokker E.III", False))
    assert (held(career), career.current("trait_changed")) == ([], [])
    assert resting(career.on(5)) == 50
    assert not any(change.state == "resting regard" for change in career.on(9).changes)
    career.claims(ClaimRecord(day(3), "08:00", "Nieuport 11", "Fokker E.III", True))
    [event] = career.current("trait_changed")
    assert (held(career), event.revision) == (["Ace"], 3)


def test_soc_58_fifty_missions_of_unknown_type():
    career = in_mess()
    career.log(*(mission(number, raw_type="") for number in range(1, 50)))
    assert held(career) == []
    career.log(mission(50, raw_type="something else"))
    assert held(career) == ["Veteran"]


def test_soc_59_a_value_that_changes_changes_the_reputation():
    career = in_mess(A={"credit": 71})
    ace_on(career, 3)
    career.dossiers(dossier(9, companion("A", "Wounded")))
    assert [resting(career.on(number)) for number in (3, 8, 9)] == [47, 47, 55]
    # What changed on day 9 was his Credit, and not the reputation of the pilot.
    [wound] = [
        event for event in career.current("status_changed")
        if event.aggregate_id == "A" and event.effective_at == day(9)
    ]
    assert [
        (change.date, change.rule, change.amount, change.event_id, change.basis)
        for change in career.on(9).changes
        if change.owner == "A" and change.state == "resting regard"
    ][1:] == [(day(9), "Ace", 8, wound.event_id, "")]


@pytest.mark.parametrize(("dossier_states_it", "expected"), [(False, ["Survivor"]), (True, [])])
def test_a_mission_that_may_have_killed_him_was_not_survived(dossier_states_it, expected):
    career = survivor_on(in_mess(), 3)
    if dossier_states_it:
        career.dossiers(dossier(3, companion("A"), status="Killed"))
    assert held(career) == expected


def test_only_the_death_of_the_pilot_casts_doubt_on_a_mission():
    career = survivor_on(in_mess(), 3)
    killed_on(career, 3, "B")
    assert held(career) == ["Survivor"]


def test_a_mission_that_explains_the_death_leaves_no_doubt_about_the_others():
    career = survivor_on(in_mess(), 3)
    career.log(mission(3, "14:00", result="Shot down and died"))
    career.dossiers(dossier(3, companion("A"), status="Killed"))
    assert held(career) == ["Survivor"]


def test_a_decision_without_a_date_does_not_count():
    career = in_mess()
    for number in range(1, 5):
        decide(career, number, True)
    career.claims(ClaimRecord(day(6), "08:00", "Nieuport 11", "Fokker E.III"))
    career.log(mission(6, "08:00"), replace(decided_at(6, 6), date="", time=""))
    assert len(career.current("claim_decided")) == 5
    assert held(career) == []


def test_the_causes_are_the_first_events_that_completed_it():
    career = decide(in_mess(), 2, *[True] * 7)
    [event] = career.current("trait_changed")
    decisions = [found.event_key for found in career.current("claim_decided")]
    assert event.facts["causes"] == decisions[:5]


def test_the_return_to_rest_before_the_trait_is_kept():
    career = in_mess()
    career.encounter(1, "A", PILOT, 10)
    survivor_on(career, 25)
    assert [career.on(number).regard("A", PILOT) for number in (24, 25, 34, 35)] == [58, 58, 58, 57]


def test_the_lower_limit_of_the_resting_value():
    career = in_mess(A={"warmth": 10, "priority": 10})
    decide(career, 1, *[False] * 5)
    for _ in range(10):
        career.resolve(2, [], choice="dismissive")
    assert held(career) == ["Aloof", "Braggart"]
    # 45 - 5 - 8 is below the limit.
    assert resting(career.on(2)) == 35


def test_a_fatal_crash_is_not_survived():
    career = in_mess()
    career.log(
        *(mission(number, result="Shot Down") for number in range(1, 5)),
        mission(5, result="Shot down and died"),
    )
    assert held(career) == []


def test_lasting_traits_are_never_lost():
    career = ace_on(in_mess(), 1)
    decide(career, 2, *[False] * 8)
    assert held(career) == ["Ace", "Braggart"]
    assert len(career.current("trait_changed")) == 2


def test_changes_that_cancel_do_not_restart_the_return_to_rest():
    career = in_mess()
    career.encounter(1, "A", PILOT, 10)
    # On day 6, Aloof takes 5 from the resting value and Ace gives 5.
    for _ in range(9):
        career.resolve(1, [], choice="dismissive")
    times = [f"{hour:02d}:00" for hour in range(8, 13)]
    missions = [mission(2, time) for time in times]
    career.log(*missions)
    career.claims(*(ClaimRecord(day(2), time, "Nieuport 11", "Fokker E.III") for time in times))
    before = career.on(2).regard("A", PILOT)
    career.log(*missions, *(decided_at(2, 6, time) for time in times))
    career.encounter(6, "A", PILOT, -10)
    career.resolve(6, [], choice="dismissive")
    assert held(career) == ["Ace", "Aloof"]
    assert (before, career.on(6).regard("A", PILOT)) == (60, 60)
    # The count of ten days still begins on day 1.
    assert (career.on(10).regard("A", PILOT), career.on(11).regard("A", PILOT)) == (60, 59)


def test_the_trace_names_the_trait_and_its_event():
    career = ace_on(in_mess(A={"warmth": 70}), 3)
    survivor_on(career, 4)
    veteran_on(career, 5)
    state = career.on(5)
    found = [
        change for change in state.changes
        if change.owner == "A" and change.state == "resting regard"
    ]
    assert [(change.date, change.rule, change.amount) for change in found] == [
        (day(3), "Ace", 5), (day(4), "Survivor", 3), (day(5), "Veteran", 3), (day(5), "limit", -1),
    ]
    events = {event.facts["trait"]: event.event_id for event in career.current("trait_changed")}
    assert [change.event_id for change in found] == [
        events["Ace"], events["Survivor"], events["Veteran"], "",
    ]
    assert 55 + sum(change.amount for change in found) == resting(state) == 65


def test_the_trace_names_the_loss_of_a_trait():
    career = decide(in_mess(), 1, *[False] * 5)
    decide(career, 2, *[True] * 3)
    lost = career.current("trait_changed")[-1]
    assert lost.facts["change"] == "lost"
    change = [
        found for found in career.on(2).changes
        if found.owner == "A" and found.state == "resting regard"
    ][-1]
    assert (change.rule, change.amount, change.event_id, change.basis) == (
        "Braggart", 5, lost.event_id, "probable"
    )


def test_reputation_waits_while_the_relationship_is_frozen():
    career = in_mess()
    career.dossiers(dossier(2, companion("A"), status="Prisoner of War"))
    for number in ACE_DAYS:
        decide(career, number, True)
    assert held(career) == ["Ace"]
    assert career.on(200).regard("A", PILOT) == career.on(2).regard("A", PILOT)
    career.dossiers(dossier(50, companion("A")))
    assert resting(career.on(50)) == 55


def test_the_death_of_a_companion_keeps_his_opinion():
    career = killed_on(in_mess(), 2, "A")
    ace_on(career, 5)
    assert career.on(200).regard("A", PILOT) == 50


def test_the_evidence_never_withdraws_a_trait_by_itself():
    career = ace_on(in_mess(), 1)
    ledger = list(career.ledger)
    career.dossiers(dossier(4, companion("A")))
    assert [event.event_type for event in career.ledger[len(ledger):]].count("trait_changed") == 0
    assert reconcile_traits(career.world, career.ledger) == []


def career_records(seed: int) -> list[tuple[str, tuple]]:
    chance = random.Random(seed)
    steps: list[tuple[str, tuple]] = []
    for number in range(1, 40):
        records: list[MissionRecord] = []
        for hour in range(8, 8 + chance.randint(0, 2)):
            records.append(mission(
                number, f"{hour:02d}:00",
                result=chance.choice(["Completed", "Completed", "Crash Landed"]),
                raw_type=chance.choice(["Offensive Patrol", "Balloon Busting", ""]),
            ))
        steps.append(("log", tuple(records)))
        if records and chance.random() < 0.4:
            steps.append(("claims", (ClaimRecord(
                day(number), "08:00", "Nieuport 11", "Fokker E.III"
            ),)))
            steps.append(("log", (records[0], decided_at(number, number + 2))))
    for number in range(0, 40, 4):
        steps.append(("dossiers", (dossier(
            number,
            companion("A", chance.choice(["In Service", "Wounded"])), companion("B"),
            missions=number,
        ),)))
    return steps


@pytest.mark.parametrize("seed", range(4))
def test_any_import_order_gives_the_same_traits(seed):
    def played(steps: list[tuple[str, tuple]]) -> tuple:
        career = Mess({"A": {"credit": 72, "boldness": 80}})
        for method, records in steps:
            getattr(career, method)(*records)
        for method, records in steps:
            assert getattr(career, method)(*records) == []
        state = career.on(60)
        return (
            [(event.event_key, event.payload) for event in career.current("trait_changed")],
            [state.regard(person, PILOT) for person in ("A", "B", MECHANIC)],
            # The number of revisions depends on the order, and so does the event_id.
            sorted(repr(replace(change, event_id="")) for change in state.changes),
        )

    steps = career_records(seed)
    expected = played(steps)
    assert expected[0]
    assert played(steps[::-1]) == expected
    random.Random(seed).shuffle(steps)
    assert played(steps) == expected
