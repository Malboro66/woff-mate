"""The evaluation cases of docs/architecture/rpg-personal-goals.md. Data is invented."""
from __future__ import annotations

import random

import pytest

from woff.rpg_condition import Condition, project_condition, recover
from woff.rpg_encounters import CLOSED as OVER
from woff.rpg_encounters import HARD_THING, OPEN, WORTH_IT, YOU_DID_IT, offers
from woff.rpg_events import (
    RULESET_VERSION,
    Draft,
    Event,
    current_events,
    move_rules,
    no_draw,
    reconcile,
)
from woff.rpg_goals import (
    CLOSED,
    GIVEN_UP,
    GOALS,
    MET,
    MISSED,
    chosen,
    give_up_goal,
    possible_goals,
    reconcile_goals,
    set_goal,
)
from woff.rpg_squadron import project_squadron

from .rpg_career import (
    PILOT,
    Career,
    Mess,
    claim,
    companion,
    confirmation,
    day,
    dossier,
    killed_on,
    mission,
    random_career,
)
from .test_rpg_encounters import Talks
from .test_rpg_grief import FRIEND, of_ruleset, talk

ONE, THREE, MEDAL, PROMOTION = "one victory", "three victories", "a medal", "a promotion"
ALIVE_15, ALIVE_30 = "no companion lost, 15 days", "no companion lost, 30 days"
OWN, FORMATION = "his own machine home", "the whole formation home"
MEN = tuple(map(companion, "ABC"))


def choose(career: Career, name: str, number: int = 0) -> str:
    """The player sets a goal, and the key of his choice."""
    added = set_goal(career.world, career.ledger, career.evidence, name, day(number), "choice")
    career.ledger += added
    career.ledger += reconcile_goals(career.world, career.ledger, career.evidence, "choice")
    return added[0].event_key


def give_up(career: Career, key: str, number: int) -> None:
    career.ledger += give_up_goal(career.world, career.ledger, key, day(number), "choice")
    career.ledger += reconcile_goals(career.world, career.ledger, career.evidence, "choice")


def aiming(name: str, *men, career: Mess | None = None, **pilot) -> Mess:
    """A goal that is chosen on day 0."""
    career = Mess() if career is None else career
    career.dossiers(dossier(0, *men, **{"medals": (), "rank": "Lieutenant", **pilot}))
    choose(career, name)
    return career


def end(career: Career, index: int = -1) -> tuple[str, int] | None:
    """How a goal ended, and on which day."""
    one = chosen(current_events(career.ledger))[index]
    return (one.end, Talks.number(one.ended)) if one.end else None


def won(career: Career, flown: int, on: int) -> None:
    career.evidence.read_claims([claim(flown)])
    career.log(mission(flown), confirmation(flown, on))


def undecided(career: Career, flown: int) -> None:
    career.evidence.read_claims([claim(flown)])
    career.log(mission(flown))


def home(*numbers: int, **values) -> list:
    return [mission(number, landed_home=True, **values) for number in numbers]


def morale(career: Career, *numbers: int) -> dict[int, int]:
    return {number: project_condition(career.ledger, day(number)).condition.morale for number in numbers}


def given(career: Career, name: str, number: int, ended: str) -> None:
    """An invented end, for a case about what it does and not about how it came."""
    ledger = career.ledger
    ledger += reconcile(career.world, ledger, [Draft(
        "goal_set", (PILOT, day(0), 90 + len(ledger)), day(0), {"goal": name, "term": GOALS[name].term, "men": []},
        ("character", PILOT), "Player choice")], no_draw, "test", frozenset())
    key = ledger[-1].event_key
    ledger += reconcile(career.world, ledger, [Draft(
        "goal_ended", (key,), day(number), {"goal": name, "end": ended, "why": "", "by": []},
        ("character", PILOT), "Rule")], no_draw, "test", frozenset())


# ── Victories ──


@pytest.mark.parametrize(("flown", "on", "expected"), [
    (10, 12, (MET, 12)), (0, 3, None), (30, 41, (MET, 41)), (31, 31, (MISSED, 31)),
])
def test_cases_1_to_4_one_victory(flown, on, expected):
    career = aiming(ONE)
    won(career, flown, on)
    assert end(career) == expected


def test_cases_5_to_7_a_claim_without_a_decision():
    career = aiming(ONE)
    undecided(career, 20)
    career.log(mission(40), mission(60))
    assert end(career) is None
    career.log(mission(61))
    assert end(career) == (CLOSED, 61) and morale(career, 61) == {61: 75}
    rejected = aiming(ONE)
    undecided(rejected, 20)
    rejected.log(mission(40))
    rejected.claims(claim(20, False))
    assert end(rejected) == (MISSED, 40)


def test_case_8_too_few_claims():
    career = aiming(THREE)
    won(career, 10, 12)
    undecided(career, 20)
    career.log(mission(61))
    assert end(career) == (MISSED, 61)


def test_three_victories_are_met_by_the_third():
    career = aiming(THREE)
    for flown in (5, 6, 7):
        won(career, flown, flown + 10)
    assert end(career) == (MET, 17)
    assert len(career.current("goal_ended")[0].facts["by"]) == 3


@pytest.mark.parametrize("confirmed", [True, None])
@pytest.mark.parametrize("logged", [(), (mission(10), mission(10, damaged=True))])
def test_a_claim_whose_mission_is_unknown_or_in_doubt_waits(logged, confirmed):
    career = aiming(ONE)
    career.claims(claim(10, confirmed))
    career.log(*logged)
    career.log(mission(31), mission(60))
    assert end(career) is None
    career.log(mission(61))
    assert end(career) == (CLOSED, 61)


def test_a_rejected_claim_without_its_mission_does_not_wait():
    career = aiming(ONE)
    career.claims(claim(10, False))
    career.log(mission(31))
    assert end(career) == (MISSED, 31)


def test_case_9_days_wounded_make_the_term_longer():
    career = aiming(ONE)
    career.dossiers(dossier(5, status="Wounded"), dossier(15))
    career.log(mission(40))
    assert end(career) is None
    career.log(mission(41))
    assert end(career) == (MISSED, 41)


# ── Medal and promotion ──


@pytest.mark.parametrize(("stated", "expected"), [
    ([(92, ("Cross",))], (MET, 92)), ([(92, ())], (MISSED, 92)), ([(5, ("Old",))], None),
    ([(125, ("Cross",))], (CLOSED, 125)), ([(92, None), (95, ())], (MISSED, 95)), ([(90, ())], (MISSED, 90)),
    ([(40, ("Old", "Cross"))], (MET, 40)), ([(92, ()), (95, ("Cross",))], (MISSED, 92)),
])
def test_cases_10_to_12_47_and_48_a_medal(stated, expected):
    career = aiming(MEDAL, medals=("Old",))
    career.dossiers(*(dossier(number, medals=medals) for number, medals in stated))
    assert end(career) == expected


def test_the_medals_of_the_first_record_are_old():
    career = Mess()
    career.dossiers(dossier(0))
    assert MEDAL not in names(career, 0)
    career.dossiers(dossier(3, medals=("Cross",)))
    assert career.current("medal_received") == [] and MEDAL in names(career, 3)
    career.dossiers(dossier(4, medals=("CROSS", "Star")), dossier(5, medals=("Star",)))
    [event] = career.current("medal_received")
    assert (event.effective_at, event.facts, event.event_origin) == (day(4), {"name": "Star"}, "WoFF")


@pytest.mark.parametrize(("before", "after", "expected"), [
    ("Lieutenant", "Captain", (MET, 9)), ("Flight Lieutenant", "Captain", (CLOSED, 9)),
    ("Lieutenant", "2nd Lieutenant", None),
])
def test_cases_13_and_14_a_promotion(before, after, expected):
    career = aiming(PROMOTION, rank=before)
    career.dossiers(dossier(9, rank=after))
    assert end(career) == expected


def test_a_promotion_that_did_not_come():
    career = aiming(PROMOTION)
    career.dossiers(dossier(91), dossier(93, rank="Lieutenant"))
    assert end(career) == (MISSED, 93)


# ── Companions ──


def test_case_15_everybody_is_alive():
    career = aiming(ALIVE_15, *MEN)
    career.dossiers(dossier(16, *MEN))
    assert end(career) == (MET, 16)


def test_cases_16_and_51_a_man_who_is_not_in_the_dossier():
    career = aiming(ALIVE_15, *MEN)
    career.dossiers(dossier(16, *MEN[:2]), dossier(45, *MEN[:2]))
    assert end(career) is None
    career.dossiers(dossier(46, *MEN[:2]))
    assert end(career) == (CLOSED, 46)
    proved = aiming(ALIVE_15, *MEN)
    proved.dossiers(dossier(16, *MEN[:2]), dossier(20, companion("A", "Killed"), MEN[2]))
    assert end(proved) == (MET, 20)


@pytest.mark.parametrize("status", ["Killed", "Missing", "Prisoner of War"])
def test_case_17_a_loss(status):
    career = aiming(ALIVE_15, *MEN)
    without = Mess()
    without.dossiers(dossier(0, *MEN, medals=(), rank="Lieutenant"))
    for one in (career, without):
        one.dossiers(dossier(9, companion("A", status), *MEN[1:]))
    assert end(career) == (CLOSED, 9)
    assert morale(career, *range(20)) == morale(without, *range(20))
    career.dossiers(dossier(16, *MEN))
    assert end(career) == (CLOSED, 9)


def test_cases_18_and_19_what_is_no_loss():
    career = aiming(ALIVE_15, *MEN)
    career.dossiers(dossier(3, *MEN, companion("D")))
    career.dossiers(dossier(9, companion("A", "Wounded"), *MEN[1:], companion("D", "Killed")))
    assert end(career) is None
    career.dossiers(dossier(15, *MEN))
    assert end(career) == (MET, 15)


def test_a_man_who_retired_proves_nothing():
    career = aiming(ALIVE_15, *MEN)
    career.dossiers(dossier(16, companion("A", "Retired"), *MEN[1:]), dossier(46, *MEN[1:]))
    assert end(career) == (CLOSED, 46)


# ── Flying days in a row ──


def formation() -> Mess:
    """A story in which a report already stated both counts. The goal is chosen on day 1."""
    career = Mess()
    career.dossiers(dossier(0))
    career.log(mission(1, took_off=2, landed=2))
    choose(career, FORMATION, 1)
    return career


def test_cases_21_to_23_his_own_machine():
    career = aiming(OWN)
    career.log(*home(*range(1, 10)))
    for spoiled in ([mission(10, result="Forced Landing")],
                    [*home(10), mission(10, time="15:00", result="Crash Landing — Survived")]):
        other = aiming(OWN)
        other.log(*home(*range(1, 10)), *spoiled, *home(*range(11, 20)))
        assert end(other) is None
        other.log(*home(20))
        assert end(other) == (MET, 20)
    career.log(*home(10, result="Never Got Going"))
    assert end(career) is None
    career.log(*home(11))
    assert end(career) == (MET, 11)


def test_cases_24_to_26_the_term_is_over():
    quiet = aiming(OWN)
    quiet.log(*home(*range(1, 11), raw_type="Test Flight"), mission(46))
    assert end(quiet) == (MISSED, 46)
    short = aiming(OWN)
    short.log(*home(*range(1, 7)), mission(46))
    assert end(short) == (MISSED, 46)
    silent = aiming(OWN)
    silent.log(*home(*range(1, 7)), *(mission(number) for number in range(7, 11)), mission(46))
    assert end(silent) == (CLOSED, 46)
    # A bad day between them, and the silent ones could not have completed it.
    broken = aiming(OWN)
    broken.log(*home(*range(1, 7)), mission(7, result="Shot Down"), *map(mission, range(8, 12)), mission(46))
    assert end(broken) == (MISSED, 46)


def test_an_ambiguous_mission_is_silent():
    career = aiming(OWN)
    career.log(*home(*range(1, 10)))
    career.log(*home(10), *home(10, damaged=True))
    assert end(career) is None


@pytest.mark.parametrize(("counts", "expected"), [
    ({"took_off": 3, "landed": 3}, (MET, 11)), ({"took_off": 1, "landed": 1}, None),
    ({"took_off": 1, "landed": 0}, None), ({"took_off": 3}, None), ({"took_off": 3, "landed": 2}, None),
    ({"took_off": 3, "landed": 3, "result": "Never Got Going"}, None),
])
def test_cases_27_and_28_the_formation(counts, expected):
    career = formation()
    career.log(*(mission(number, took_off=3, landed=3) for number in range(2, 11)), mission(11, **counts))
    assert end(career) == expected
    career.log(mission(12, took_off=3, landed=3))
    # Only a bad day begins the row again.
    assert end(career) == (expected or (None if counts.get("landed") == 2 else (MET, 12)))


# ── What can be chosen ──


def names(career: Career, number: int) -> set[str]:
    return {one.name for one in possible_goals(career.world, career.ledger, career.evidence, day(number))}


def test_cases_20_and_29_what_the_card_offers():
    career = Mess()
    career.dossiers(dossier(0, *MEN[:2], medals=(), rank="Lieutenant"))
    assert names(career, 0) == set(GOALS) - {ALIVE_15, ALIVE_30, FORMATION}
    career.dossiers(dossier(1, *MEN, medals=(), rank="Lieutenant"))
    career.log(mission(1, took_off=2, landed=2))
    assert names(career, 1) == set(GOALS)
    choose(career, ALIVE_15, 1)
    assert names(career, 1) == set()
    assert career.current("goal_set")[0].facts == {"goal": ALIVE_15, "term": 15, "men": ["A", "B", "C"]}
    with pytest.raises(ValueError, match="not possible"):
        choose(career, ONE, 1)


@pytest.mark.parametrize("status", ["Wounded", "On Leave", "Prisoner of War", "Killed"])
def test_nothing_can_be_chosen_while_he_is_away(status):
    career = Mess()
    career.dossiers(dossier(0, *MEN), dossier(2, *MEN, status=status))
    assert names(career, 2) == set()


@pytest.mark.parametrize(("nation", "rank", "offered"), [
    ("RFC", "Major", False), ("American", "Major", True), ("", "Major", True), ("RFC", None, False),
    ("RFC", "Sergeant Major", False), ("German", "Hauptmann", False), ("French", "Lieutenant", True),
])
def test_a_promotion_is_offered_only_when_there_is_a_higher_rank(nation, rank, offered):
    career = Mess(nation=nation)
    career.dossiers(dossier(0, rank=rank))
    assert (PROMOTION in names(career, 0)) is offered


def test_case_45_the_same_goal_returns_after_thirty_days():
    career = aiming(ONE)
    won(career, 10, 12)
    assert ONE not in names(career, 13) and ONE not in names(career, 41) and ONE in names(career, 42)
    assert THREE in names(career, 13)


# ── What it does ──


@pytest.mark.parametrize(("name", "ended", "expected"), [
    (ONE, MET, {0: 80, 5: 75}),
    (THREE, MET, {0: 85, 1: 85, 10: 85, 11: 84, 20: 75}),
    (THREE, MISSED, {0: 67, 8: 75}), (ONE, MISSED, {0: 72, 3: 75}), (THREE, CLOSED, {0: 75, 1: 75}),
])
def test_cases_30_31_33_and_34_the_morale(name, ended, expected):
    career = Mess()
    career.dossiers(dossier(0))
    given(career, name, 0, ended)
    assert morale(career, *expected) == expected
    high = [number for number in range(40) if morale(career, number)[number] >= 85]
    assert high == (list(range(11)) if (name, ended) == (THREE, MET) else [])


def at_rest(career: Mess | None = None, *people, **pilot) -> Mess:
    career = Mess() if career is None else career
    career.dossiers(dossier(0, *people, **pilot))
    return career


def ends_on(career: Mess, number: int, name: str = THREE, ended: str = MET) -> Mess:
    given(career, name, number, ended)
    return career


def test_case_32_with_the_confirmed_victory():
    # The claim of day 2 is part of the older rules, so the morale before it is set by a long rest.
    career = at_rest()
    undecided(career, 1)
    career.log(mission(1), confirmation(1, 30))
    ends_on(career, 30)
    assert morale(career, 29, 30, 33, 40) == {29: 75, 30: 88, 33: 85, 40: 85}


def test_case_35_high_spirits_add_nothing():
    career = at_rest()
    talk(career, 0, PILOT, PILOT, squadron=16, encounter=25)
    assert project_squadron(career.ledger).value(day(0)) == 86
    ends_on(career, 0)
    assert morale(career, 0, 1, 7, 10) == {0: 85, 1: 85, 7: 85, 10: 85}


def test_case_36_the_loss_of_an_acquaintance():
    career = killed_on(at_rest(None, companion("A")), 2, "A")
    ends_on(career, 2)
    assert morale(career, 2, 5, 12, 22) == {2: 77, 5: 80, 12: 85, 22: 75}


def test_case_37_a_grief_cancels_the_lift():
    career = at_rest(None, companion("A"))
    talk(career, 1, "A", PILOT, **FRIEND)
    killed_on(career, 2, "A")
    without = morale(career, *range(2, 40))
    ends_on(career, 5)
    with_it = morale(career, *range(2, 40))
    assert with_it[5] == without[5] + 10 and with_it[5] == 73
    assert with_it[12] == 64
    assert {number: with_it[number] for number in range(24, 40)} == {number: without[number] for number in range(24, 40)}


def test_cases_38_and_39_giving_up():
    career = aiming(THREE)
    key = chosen(current_events(career.ledger))[0].key
    give_up(career, key, 1)
    assert end(career) == (GIVEN_UP, 1) and morale(career, 0, 1) == {0: 75, 1: 67}
    with pytest.raises(ValueError, match="not open"):
        give_up(career, key, 1)
    other = aiming(THREE)
    give_up(other, chosen(current_events(other.ledger))[0].key, 0)
    assert THREE in names(other, 0)
    choose(other, THREE)
    won(other, 3, 3)
    assert [end(other, 0), end(other, 1)] == [(GIVEN_UP, 0), None]
    assert [event.key_parts[2] for event in other.current("goal_set")] == [1, 2]
    assert morale(other, 0) == {0: 75}


def test_case_40_a_prisoner():
    career = aiming(ONE)
    won(career, 8, 9)
    assert end(career) == (MET, 9)
    career.dossiers(dossier(9, status="Prisoner of War"))
    assert end(career) == (CLOSED, 9)


def test_a_fatal_mission_closes_the_goal():
    career = aiming(ONE)
    career.log(mission(4, result="Shot Down — Died"))
    assert end(career) == (CLOSED, 4)


@pytest.mark.parametrize(("name", "expected"), [(ALIVE_30, (CLOSED, 9)), (THREE, None)])
def test_cases_41_and_42_a_transfer(name, expected):
    career = aiming(name, *MEN)
    career.evidence.transfers = (day(9),)
    career.dossiers(dossier(10, *MEN))
    assert end(career) == expected


def test_case_43_the_squadron():
    career = aiming(ALIVE_30, *MEN)
    career.dossiers(dossier(30, *MEN))
    assert end(career) == (MET, 30)
    found = project_squadron(career.ledger)
    assert (found.value(day(29)), found.value(day(30))) == (70, 74)
    within = aiming(ALIVE_15, *MEN)
    within.dossiers(dossier(15, *MEN))
    assert end(within) == (MET, 15) and project_squadron(within.ledger).changes == ()


def test_case_44_late_evidence_is_a_revision():
    career = aiming(ONE)
    career.log(mission(31))
    assert end(career) == (MISSED, 31)
    won(career, 30, 33)
    [event] = career.current("goal_ended")
    assert (event.revision, end(career)) == (2, (MET, 33))
    known = aiming(ONE)
    won(known, 30, 33)
    known.log(mission(31))
    assert end(known) == end(career)
    assert [event.facts for event in known.current("goal_ended")] == [event.facts]


def test_case_49_met_before_it_was_given_up():
    career = aiming(ONE)
    career.log(mission(20))
    give_up(career, chosen(current_events(career.ledger))[0].key, 20)
    won(career, 10, 12)
    assert end(career) == (MET, 12)
    assert not any("given up" in change.rule for change in project_condition(career.ledger).changes)


def test_case_50_the_tenth_day_on_the_date_of_a_transfer():
    career = formation()
    career.evidence.transfers = (day(11),)
    career.log(*(mission(number, took_off=3, landed=3) for number in range(2, 12)))
    assert end(career) == (CLOSED, 11)


def test_case_52_a_low_squadron_and_a_leave():
    assert recover(Condition(0, 88, 0), "leave", 1, [5], [10]).morale == 87
    assert recover(Condition(0, 88, 0), "leave", 1, [], [10]).morale == 86
    career = at_rest(None, status="On Leave")
    talk(career, 0, PILOT, PILOT, squadron=-15, encounter=25, pilot=[0, 3, 0])
    ends_on(career, 0)
    assert morale(career, 0, 1) == {0: 88, 1: 87}


def test_case_53_a_goal_on_the_date_of_the_move():
    career = of_ruleset(at_rest(), 4)
    career.ledger += move_rules(career.world, career.ledger, RULESET_VERSION, day(0), "move")
    choose(career, ONE)
    won(career, 3, 4)
    assert end(career) == (MET, 4) and RULESET_VERSION == 5


def test_case_54_a_loss_read_after_it_was_given_up():
    career = aiming(ALIVE_30, *MEN)
    career.log(mission(9))
    give_up(career, chosen(current_events(career.ledger))[0].key, 9)
    assert end(career) == (GIVEN_UP, 9)
    career.dossiers(dossier(9, companion("A", "Killed"), *MEN[1:]))
    assert end(career) == (CLOSED, 9)


def test_cases_55_and_56_a_newer_choice():
    career = aiming(ONE)
    career.log(mission(31))
    choose(career, THREE, 31)
    won(career, 30, 31)
    assert [end(career, 0), end(career, 1)] == [(MET, 31), None]
    other = aiming(ONE)
    other.log(mission(31), mission(35))
    choose(other, THREE, 35)
    undecided(other, 20)
    assert [end(other, 0), end(other, 1)] == [(CLOSED, 35), None]


# ── The encounters ──


def talking(*people, **pilot) -> Talks:
    talks = Talks()
    talks.dossiers(dossier(0, *people, **pilot))
    return talks


def goal_talks(talks: Talks) -> list[tuple[int, int]]:
    return [one for one in talks.offered() if one[1] in {YOU_DID_IT, HARD_THING, WORTH_IT}]


def test_the_three_encounters():
    talks = talking(companion("A"))
    choose(talks, ONE)
    early = talking()
    choose(early, ONE)
    early.fly(14)
    assert goal_talks(early) == []
    talks.fly(15)
    talks.fly(17)
    assert goal_talks(talks) == [(15, WORTH_IT)]
    assert talks.last(17)[0].speaker == "ground-crew:adjutant"
    talks.fly(31)
    assert goal_talks(talks) == [(15, WORTH_IT), (31, HARD_THING)]
    assert talks.last(31)[0].speaker == "ground-crew:mechanic" and end(talks) == (MISSED, 31)
    # It turns out that he met it. The mechanic's words no longer hold.
    won(talks, 30, 33)
    assert end(talks) == (MET, 33) and talks.last(33)[1] == OVER
    # The confirmed victory itself is spoken of first.
    for number in range(34, 39):
        talks.fly(number)
    assert talks.offered()[-2:] == [(35, 6), (37, YOU_DID_IT)]
    assert talks.last(38)[0].speaker == "A"


def test_case_46_the_offer_closes_with_its_goal():
    talks = talking()
    choose(talks, ONE)
    talks.fly(15)
    assert talks.last(16) == (talks.last(16)[0], OPEN) and talks.last(16)[0].encounter == WORTH_IT
    won(talks, 16, 17)
    states = [state for offer, state in offers(talks.ledger, day(17)) if offer.encounter == WORTH_IT]
    assert states == [OVER]


def test_nobody_speaks_of_a_goal_given_up_or_closed():
    talks = talking()
    choose(talks, ONE)
    talks.fly(3)
    give_up(talks, chosen(current_events(talks.ledger))[0].key, 3)
    for number in (5, 8, 16):
        talks.fly(number)
    assert goal_talks(talks) == []


# ── The properties ──


def test_the_squadron_story_without_a_goal_has_the_numbers_of_ruleset_4():
    for seed in range(6):
        career, old = Mess(), Mess()
        for action, records in random_career(seed):
            for one in (career, old):
                getattr(one, action)(*records)
        of_ruleset(old, 4)
        assert project_condition(career.ledger).condition == project_condition(old.ledger).condition
        assert project_squadron(career.ledger) == project_squadron(old.ledger)


def busy_career(seed: int) -> list[tuple[str, tuple]]:
    """Readings after day 1 that can decide every goal. Nobody is a prisoner, and nothing is without a date."""
    chance = random.Random(seed)
    steps: list[tuple[str, tuple]] = []
    for number in range(2, 125):
        if chance.random() < 0.6:
            down = chance.random() < 0.06
            flown = mission(number, result="Shot Down" if down else "Completed", landed_home=not down or None,
                            took_off=4, landed=chance.choice([4] * 15 + [3, None]))
            steps.append(("log", (flown,)))
            if chance.random() < 0.15:
                steps += [("claims", (claim(number),)), ("log", (flown, confirmation(number, number + 2)))]
    for number in range(4, 126, 4):
        men = [companion(name, "Killed" if name == "A" and seed % 5 == 4 and number > 40 else
                         chance.choice(["In Service", "In Service", "Wounded"])) for name in "ABC"
               if chance.random() < 0.7]
        steps.append(("dossiers", (dossier(
            number, *men, missions=number, rank="Captain" if number > 60 and seed % 2 else "Lieutenant",
            medals=("Cross",) if number > 70 and seed % 2 else ()),)))
    return steps


@pytest.mark.parametrize("name", GOALS)
def test_the_same_evidence_in_any_order(name):
    reached = set()
    for seed in range(4):
        chance = random.Random(seed)

        def ended(steps: list) -> list[tuple]:
            career = Mess()
            career.dossiers(dossier(1, *MEN, medals=(), rank="Lieutenant"))
            career.log(mission(1, took_off=2, landed=2))
            choose(career, name, 1)
            # Only the whole is compared, so it is calculated once for each tenth of the readings.
            for index, (action, records) in enumerate(steps):
                if action == "log":
                    career.evidence.read_log([one for one in records if hasattr(one, "raw_type")],
                                             [one for one in records if not hasattr(one, "raw_type")])
                elif action == "claims":
                    career.evidence.read_claims(records)
                else:
                    career.evidence.add_dossier(*records)
                if index % (len(steps) // 10) == 0:
                    career.update()
            career.update()
            return [(event.effective_at, event.facts) for event in career.current("goal_ended")]

        steps = busy_career(seed)
        first = ended(steps)
        reached |= {facts["why"] for _, facts in first}
        for _ in range(2):
            chance.shuffle(steps)
            assert ended(steps) == first
    assert reached and "prisoner, or the career ended" not in reached


def test_reading_again_adds_nothing():
    career = aiming(ONE)
    won(career, 10, 12)
    before: list[Event] = list(career.ledger)
    assert career.update() == [] and career.ledger == before
