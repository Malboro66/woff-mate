"""The evaluation cases of docs/architecture/rpg-squadron-morale.md. Data is invented."""
from __future__ import annotations

import random

import pytest

from woff import rpg_encounters
from woff.rpg_condition import Condition, project_condition, recover
from woff.rpg_encounters import (
    CLOSED,
    GRAMOPHONE,
    OPEN,
    WHISTLE,
    WORDS_AT_DINNER,
    offers,
)
from woff.rpg_events import RULESET_VERSION, move_rules
from woff.rpg_ground_crew import ADJUTANT, MECHANIC
from woff.rpg_squadron import project_squadron, word

from .rpg_career import (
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

PEOPLE = "ABCDE"
# What happens is on this date, which the cases of the document call day 0.
ZERO = 2


def squadron(career: Mess | None = None, **pilot) -> Mess:
    career = Mess() if career is None else career
    career.dossiers(dossier(0, *map(companion, PEOPLE), **pilot))
    return career


def killed(names: str, career: Mess | None = None, **pilot) -> Mess:
    return killed_on(squadron(career, **pilot), ZERO, *names, **pilot)


def value(career: Mess, number: int) -> int | None:
    return project_squadron(career.ledger, day(ZERO + number)).value(day(ZERO + number))


def values(career: Mess, *numbers: int) -> list[int | None]:
    return [value(career, number) for number in numbers]


def morale(career: Mess, *numbers: int) -> list[int]:
    return [project_condition(career.ledger, day(ZERO + number)).condition.morale for number in numbers]


def states(*stated: tuple[int, str], **pilot) -> Mess:
    """What the Dossiers state about A, from day 0 of the cases on."""
    career = squadron(**pilot)
    for number, status in stated:
        career.dossiers(dossier(ZERO + number, companion("A", status), **pilot))
    return career


def spoke(career: Mess, number: int, amount: int, encounter: int = WORDS_AT_DINNER, about: str = "") -> None:
    talk(career, ZERO + number, ADJUTANT, "career-1", squadron=amount, encounter=encounter, about=about)


def won(career: Mess, number: int, on: int) -> None:
    """A victory in a mission of one date that is confirmed on another."""
    career.evidence.read_claims([claim(number)])
    career.log(mission(number), confirmation(number, on))


# ── The value ──


@pytest.mark.parametrize(("limit", "expected"), [
    (0, "Shaken"), (34, "Shaken"), (35, "Subdued"), (59, "Subdued"), (60, "Steady"), (79, "Steady"),
    (80, "In high spirits"), (100, "In high spirits"),
])
def test_the_words(limit, expected):
    assert word(limit) == expected


@pytest.mark.parametrize(("dead", "expected"), [
    ("A", {-1: 70, 0: 55, 4: 59, 5: 60, 15: 70, 40: 70}),
    ("AB", {0: 40, 5: 50, 14: 59, 15: 60}),
    ("ABC", {0: 25, 3: 33, 4: 35, 20: 59, 21: 60}),
    ("ABCDE", {0: 0, 1: 4}),
])
def test_cases_1_to_4_the_deaths(dead, expected):
    career = killed(dead)
    assert {number: value(career, number) for number in expected} == expected


@pytest.mark.parametrize(("stated", "expected"), [
    ([(0, "Missing")], {0: 62}),
    ([(0, "Missing"), (9, "Killed")], {9: 63}),
    ([(0, "Missing"), (9, "Prisoner of War")], {9: 75, 10: 74}),
    ([(0, "Missing"), (9, "Wounded")], {9: 75}),
    ([(0, "Missing"), (9, "In Service")], {9: 75}),
    ([(0, "Wounded"), (2, "Killed")], {0: 65, 2: 57}),
    ([(0, "Wounded"), (5, "Missing")], {5: 67}),
    ([(0, "Prisoner of War")], {0: 62}),
    ([(0, "Prisoner of War"), (9, "Missing")], {9: 70}),
    ([(0, "Killed"), (15, "In Service")], {15: 70}),
    ([(0, "On Leave"), (2, "Retired")], {0: 70, 2: 70}),
])
def test_cases_5_to_9_one_man_counts_once(stated, expected):
    career = states(*stated)
    assert {number: value(career, number) for number in expected} == expected


def test_case_10_the_pilot_is_wounded():
    career = squadron()
    career.dossiers(dossier(ZERO, status="Wounded"))
    assert value(career, 0) == 65


def test_cases_11_and_12_the_victories():
    career = squadron()
    won(career, 1, ZERO)
    assert values(career, -1, 0) == [70, 78]
    two = squadron()
    two.evidence.read_claims([claim(1), claim(1)])
    two.log(mission(1), confirmation(1, ZERO), confirmation(1, ZERO))
    assert values(two, 0, 6, 7) == [86, 80, 79]
    # Each confirmation also gives the pilot 3, by the older rules.
    began = morale(two, -1)[0]
    assert morale(two, 0)[0] >= began and morale(two, 7, 12) == [80, 75]


@pytest.mark.parametrize(("claimed", "expected"), [(False, 73), (True, 70)])
def test_cases_13_and_14_the_formation(claimed, expected):
    career = squadron()
    if claimed:
        career.evidence.read_claims([claim(ZERO)])
    career.log(mission(ZERO, shot_down_enemy=True))
    assert value(career, 0) == expected


def test_case_15_machines_that_did_not_return():
    career = squadron()
    career.log(mission(ZERO, took_off=6, landed=4, landed_home=True))
    assert value(career, 0) == 70


def test_case_16_a_first_known_status():
    career = squadron()
    career.dossiers(dossier(ZERO, companion("Z", "Killed")))
    assert value(career, 0) == 70


def test_case_17_the_changes_of_a_date_are_added():
    career = killed("A")
    won(career, 1, ZERO)
    assert value(career, 0) == 63
    # The sum is limited, not each change.
    full = killed("ABCDE")
    won(full, 1, ZERO)
    assert value(full, 0) == 3


def test_case_18_an_answer():
    career = killed("ABC")
    spoke(career, 2, 6)
    assert values(career, 2, 17, 18) == [37, 59, 60]


# ── The transfer ──


@pytest.mark.parametrize("again", [False, True])
def test_case_19_a_transfer(again):
    career = killed("AB")
    career.evidence.transfers = (day(ZERO + 3),)
    career.dossiers(dossier(ZERO + 3, *(companion(name, "Killed") for name in "CDE")) if again
                    else dossier(ZERO + 4))
    assert values(career, 2, 3, 4) == [44, 70, 70]
    [moved] = career.current("squadron_changed")
    assert (moved.effective_at, moved.effective_time, moved.source_evidence, moved.event_origin) == (
        day(ZERO + 3), "", (("PilotSquads", day(ZERO + 3)),), "WoFF")


def test_case_20_without_a_transfer():
    assert value(killed("AB"), 3) == 46


def test_a_transfer_that_is_corrected_leaves_nothing():
    career = killed("AB")
    career.evidence.transfers = (day(ZERO + 3),)
    career.update()
    career.evidence.transfers = ()
    career.update()
    assert career.current("squadron_changed") == [] and value(career, 3) == 46


def test_a_transfer_up_to_the_activation_is_no_event():
    career = Mess(activation=5)
    career.evidence.transfers = (day(3), day(5), day(6))
    career.dossiers(dossier(5), dossier(7))
    assert [event.effective_at for event in career.current("squadron_changed")] == [day(6)]


# ── When nothing counts ──


def test_case_21_the_pilot_is_a_prisoner():
    career = squadron()
    career.dossiers(
        dossier(ZERO, companion("E", "Killed")), dossier(ZERO + 1, status="Prisoner of War"),
        dossier(ZERO + 2, companion("A", "Killed"), status="Prisoner of War"), dossier(ZERO + 9),
    )
    # The days go on, and the death never counts.
    assert values(career, 0, 2, 9) == [55, 57, 64]


@pytest.mark.parametrize("person", ["A", "z"])
def test_his_last_status_of_a_date_decides(person):
    def career(before: str, after: str) -> Mess:
        made = Mess()
        made.dossiers(dossier(0, companion(person), status=before),
                      dossier(ZERO, companion(person, "Killed"), status=after))
        return made

    assert value(career("In Service", "Prisoner of War"), 0) == 70
    assert value(career("Prisoner of War", "In Service"), 0) == 55


def test_a_pilot_who_returns_wounded_from_prison_was_lost_before():
    career = squadron(status="Prisoner of War")
    career.dossiers(dossier(ZERO, status="Wounded"))
    assert value(career, 0) == 70


def test_after_the_death_of_the_pilot_nothing_counts():
    career = squadron()
    career.log(mission(ZERO, result="Shot Down - Died", shot_down_enemy=True))
    killed_on(career, ZERO + 1, "A")
    assert values(career, 0, 1) == [70, 70]


def test_case_22_the_pilot_is_on_leave():
    assert value(killed("A", status="On Leave"), 0) == 55


# ── The pilot ──


def test_cases_23_to_25_what_it_does_to_the_pilot():
    assert morale(killed("A"), 0, 3, 5, 10) == [67, 70, 70, 75]
    friend = squadron()
    talk(friend, 1, "A", "career-1", **FRIEND)
    killed_on(friend, ZERO, "A")
    assert morale(friend, 1, 6, 21) == [65, 60, 75]
    assert morale(killed("AB"), 0, 10, 15, 20) == [59, 70, 70, 75]


def test_on_leave_the_second_step_does_not_lower_it():
    start = Condition(0, 75, 0)
    assert recover(start, "leave", 1, [5]).morale == recover(start, "in service", 1, [5]).morale == 74
    assert recover(Condition(0, 60, 0), "leave", 1, [5]).morale == 62
    # Nothing weighs on him, so a rest brings him back from high spirits as before.
    assert recover(Condition(0, 85, 0), "leave", 1).morale == 83
    assert recover(Condition(0, 85, 0), "leave", 1, [-5]).morale == 83


def test_the_larger_of_the_two_weights_counts():
    friend = squadron()
    talk(friend, 1, "A", "career-1", **FRIEND)
    killed_on(friend, ZERO, "A")
    assert morale(friend, 18, 19) == [72, 73]
    # Little remains of the grief, and the squadron is shaken.
    spoke(friend, 18, -40)
    assert morale(friend, 18, 19) == [72, 71]


def test_case_27_high_spirits_do_not_lift_a_pilot_who_mourns():
    career = squadron()
    spoke(career, 0, 16)
    assert morale(career, 1, 2) == [76, 77]
    assert recover(Condition(0, 75, 0), "in service", 2, [1, -5]).morale == 75


def test_a_long_rest_with_high_spirits_ends_where_it_should():
    """A day that changes nothing does not end the days that follow."""
    assert recover(Condition(), "in service", 6, [0, 0, -5, -5, 0, 0]) == Condition(0, 75, 0)
    assert recover(Condition(), "in service", 4, [0, 0, -5, -5]).morale == 77


# ── The move to these rules ──


def of_ruleset_3(career: Mess) -> Mess:
    return of_ruleset(career, 3)


def moved(career: Mess, number: int) -> Mess:
    career.ledger += move_rules(career.world, career.ledger, 4, day(ZERO + number), "move")
    return career


def test_cases_31_35_and_36_a_story_that_receives_the_rules_later():
    career = of_ruleset_3(states((0, "Missing")))
    killed_on(career, ZERO, "B")
    of_ruleset_3(career)
    before = morale(career, *range(4))
    assert values(career, 0, 2) == [None, None]
    moved(career, 2)
    assert values(career, 1, 2, 3) == [None, 70, 70]
    assert morale(career, *range(4)) == before
    spoke(career, 2, 4)
    assert value(career, 2) == 74
    killed_on(career, ZERO + 9, "A")
    assert value(career, 9) == 63


def test_what_is_dated_on_the_move_belongs_to_the_old_rules():
    career = moved(of_ruleset_3(killed("A")), 0)
    career.evidence.transfers = (day(ZERO),)
    career.update()
    assert value(career, 0) == 70 and career.current("squadron_changed") == []


def test_an_older_story_has_no_squadron_changed():
    career = of_ruleset_3(squadron())
    career.evidence.transfers = (day(ZERO + 3),)
    career.update()
    assert career.current("squadron_changed") == []


def test_case_33_a_death_that_was_a_mistake():
    career = squadron()
    career.dossiers(dossier(ZERO, companion("A", "Killed"), missions=1))
    career.dossiers(dossier(ZERO, companion("A"), missions=2))
    assert values(career, 0, 5) == [70, 70]


def test_case_34_two_dossiers_of_one_date():
    career = squadron()
    career.dossiers(dossier(ZERO, companion("A", "Missing"), missions=1),
                    dossier(ZERO, companion("A", "Killed"), missions=2))
    assert value(career, 0) == 55


# ── Properties ──


@pytest.mark.parametrize("seed", range(4))
def test_the_order_of_the_evidence_does_not_matter(seed):
    steps, found = random_career(seed), []
    for shuffle in range(3):
        career = Mess()
        career.draw = lambda key, count, highest: [0] * count  # type: ignore[method-assign]
        career.evidence.transfers = (day(12),)
        # Claims come after their missions in every order.
        order = list(steps)
        random.Random(shuffle).shuffle(order)
        for action, records in order:
            getattr(career, action)(*records)
        assert career.update() == []
        found.append([project_squadron(career.ledger).value(day(number)) for number in range(40)])
    assert found == [found[0]] * 3 and len(set(found[0])) > 3


def test_a_quiet_story_has_the_numbers_of_the_old_rules():
    def career() -> Mess:
        made = squadron()
        for number in range(1, 9):
            made.log(mission(number, damaged=True))
        return made

    assert project_condition(career().ledger).condition == project_condition(of_ruleset_3(career()).ledger).condition


# ── The three encounters ──


def talking(**scores) -> Talks:
    talks = Talks(scores)
    talks.dossiers(dossier(0, *map(companion, PEOPLE)))
    return talks


def able(talks: Talks, encounter: int, number: int) -> list[tuple[str, str]]:
    """Who could speak on a date of the cases."""
    campaign = rpg_encounters._Campaign(talks.ledger)
    found = campaign.triggers(encounter, day(ZERO + number), day(0), Condition(), {})
    return [(one.speaker, one.about) for one in found]


def test_encounter_25_needs_a_shaken_squadron():
    talks = killed_on(talking(), ZERO, *"ABC")
    assert [able(talks, WORDS_AT_DINNER, number) for number in (-1, 0, 3, 4)] == [
        [], [(ADJUTANT, "")], [(ADJUTANT, "")], []]


def test_cases_28_and_29_encounter_26_needs_more_than_five_days():
    one, two = killed_on(talking(), ZERO, "A"), killed_on(talking(), ZERO, *"AB")
    assert able(one, WHISTLE, 5) == []
    assert [able(two, WHISTLE, number) for number in (5, 6, 14, 15)] == [
        [], [(MECHANIC, "")], [(MECHANIC, "")], []]
    # The days at Shaken count, and the word must be Subdued.
    three = killed_on(talking(), ZERO, *"ABC")
    assert able(three, WHISTLE, 5) == [] and able(three, WHISTLE, 6) == [(MECHANIC, "")]


def high(talks: Talks, number: int = 0) -> Talks:
    spoke(talks, number, 16)
    return talks


def test_encounter_27_needs_high_spirits_and_nobody_in_mourning():
    talks = high(talking())
    assert [speaker for speaker, _ in able(talks, GRAMOPHONE, 0)] == list(PEOPLE)
    assert able(talks, GRAMOPHONE, 7) == []
    talk(talks, 1, "A", "career-1", familiarity=40)
    killed_on(talks, ZERO + 1, "A")
    high(talks, 1)
    # Nobody celebrates on the date of a death, or with a pilot who mourns.
    assert able(talks, GRAMOPHONE, 1) == [] and able(talks, GRAMOPHONE, 2) == []


def test_a_man_in_mourning_does_not_celebrate():
    talks = talking()
    talk(talks, 1, "A", "B", familiarity=60)
    killed_on(talks, ZERO, "A")
    spoke(talks, 1, 40)
    assert [speaker for speaker, _ in able(talks, GRAMOPHONE, 1)] == ["C", "D", "E"]


def offered(talks: Talks, encounter: int, number: int):
    """The offer that the encounter brings, and its later states."""
    talks.fly(ZERO + number)
    offer, state = talks.last(ZERO + number)
    assert (offer.encounter, state) == (encounter, OPEN)
    return lambda on: dict(offers(talks.ledger, day(ZERO + on)))[offer]


def test_the_group_comes_before_the_rest():
    assert rpg_encounters.FIRST == (*range(1, 8), *range(21, 28), *range(8, 16))


def test_case_30_the_invitation_closes_when_a_companion_is_killed():
    talks = high(talking())
    state = offered(talks, GRAMOPHONE, 1)
    talks.dossiers(dossier(ZERO + 2, companion("A", "Killed"), missions=1))
    assert state(2) == CLOSED
    # It never opens again.
    talks.dossiers(dossier(ZERO + 2, companion("A"), missions=2))
    assert talks.changes("A") == [(day(0), "unknown", "in service")] and state(2) == CLOSED


def test_case_39_an_older_death_does_not_close_it():
    talks = high(talking(), 1)
    state = offered(talks, GRAMOPHONE, 1)
    speaker = talks.last(ZERO + 1)[0].speaker
    other = next(name for name in PEOPLE if name != speaker)
    killed_on(talks, ZERO, other)
    assert state(1) == OPEN


def test_a_death_on_the_date_of_the_invitation_closes_it():
    talks = high(talking())
    state = offered(talks, GRAMOPHONE, 1)
    killed_on(talks, ZERO + 1, "A")
    assert state(1) == CLOSED


def whistling():
    talks = killed_on(talking(), ZERO, *"AB")
    # Encounters 1 and 21 speak of the dead first.
    for number in (1, 3, 5, 7):
        talks.fly(ZERO + number)
    return talks, offered(talks, WHISTLE, 9)


def test_a_death_closes_only_the_invitation():
    talks, state = whistling()
    killed_on(talks, ZERO + 10, "C")
    assert state(10) == OPEN


def test_a_transfer_on_the_date_of_the_offer_closes_it():
    talks, state = whistling()
    talks.evidence.transfers = (day(ZERO + 9),)
    talks.update()
    assert state(9) == CLOSED


def test_an_offer_of_the_group_closes_with_a_transfer():
    talks, state = whistling()
    talks.evidence.transfers = (day(ZERO + 10),)
    talks.update()
    assert (state(9), state(10)) == (OPEN, CLOSED)
    # A correction does not open it again.
    talks.evidence.transfers = ()
    talks.update()
    assert talks.current("squadron_changed") == [] and state(10) == CLOSED


@pytest.mark.parametrize(("number", "amount"), [(1, 3), (2, 0), (3, -5)])
def test_an_answer_keeps_what_it_gives_the_squadron(number, amount):
    talks = high(talking())
    offered(talks, GRAMOPHONE, 1)
    before = value(talks, 1)
    talks.answer(ZERO + 1, number)
    assert talks.current("encounter_resolved")[-1].facts["squadron"] == amount
    assert before is not None and value(talks, 1) == before + amount


def farewell(number: int = 1) -> Talks:
    talks = killed_on(talking(), ZERO, "A")
    for flown in (1, 2, 3):
        talks.fly(ZERO + flown)
    assert talks.last(ZERO + 3)[0].encounter == rpg_encounters.FEW_WORDS
    talks.answer(ZERO + 3, number)
    return talks


def test_cases_32_and_38_the_farewell():
    talks = farewell()
    assert value(talks, 3) == 62 and value(farewell(2), 3) == 58
    # A transfer that is read later takes the answer away. The stored amount stays.
    talks.evidence.transfers = (day(ZERO + 1),)
    talks.update()
    assert value(talks, 3) == 70
    assert talks.current("encounter_resolved")[-1].facts["squadron"] == 4


@pytest.mark.parametrize(("transfer", "expected"), [(0, 70), (3, 70), (4, 62)])
def test_a_transfer_from_the_death_to_the_answer_takes_it_away(transfer, expected):
    talks = farewell()
    talks.evidence.transfers = (day(ZERO + transfer),)
    talks.update()
    # Everything is known here, also what came after the answer.
    assert project_squadron(talks.ledger).value(day(ZERO + 3)) == expected


def test_a_transfer_before_the_move_does_not_take_the_answer_away():
    talks = of_ruleset(killed_on(talking(), ZERO, "A"), 3)
    talks.evidence.transfers = (day(ZERO + 1),)
    talks.update()
    moved(talks, 2)
    for flown in (3, 4, 5):
        talks.fly(ZERO + flown)
    assert talks.last(ZERO + 5)[0].encounter == rpg_encounters.FEW_WORDS
    talks.answer(ZERO + 5, 1)
    assert value(talks, 5) == 74


def test_the_ruleset():
    assert RULESET_VERSION == 4
