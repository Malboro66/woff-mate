"""The evaluation cases of docs/architecture/rpg-grief.md. Data is invented."""
from __future__ import annotations

import json
import random
from dataclasses import replace

import pytest

from woff import rpg_encounters
from woff.rpg_companions import companions, familiarity
from woff.rpg_condition import Condition, project_condition, recover
from woff.rpg_encounters import (
    CLOSED,
    FEW_WORDS,
    HIS_GLASS,
    HIS_NAME,
    HIS_THINGS,
    OPEN,
    offers,
)
from woff.rpg_events import Event, event_id, event_key, move_rules
from woff.rpg_grief import losses
from woff.rpg_ground_crew import ADJUTANT, MECHANIC

from .rpg_career import (
    PILOT,
    Mess,
    SomeMess,
    companion,
    day,
    dossier,
    killed_on,
    mission,
    random_career,
)
from .test_rpg_encounters import Talks

# The man is killed on this date, which the cases of the document call day 0.
DEATH = 2
FRIEND = {"familiarity": 40, "regard": 10}


def talk(career: Mess, number: int, one: str, other: str, *, regard: int = 0, familiarity: int = 0, **facts) -> None:
    """An invented talk that changes only what a case needs."""
    parts = (f"talk-{len(career.ledger)}",)
    amounts = [min(8, regard - done) for done in range(0, regard, 8)] or [0]
    effects = [{"owner": one, "person": other, "regard": amount} for amount in amounts]
    for index, effect in enumerate(effects):
        own = (*parts, index)
        key = event_key(career.world.world_id, "encounter_resolved", own)
        career.ledger.append(Event(
            event_id(key, 1), key, 1, False, career.world.world_id, "relationship",
            "|".join(sorted((one, other))), "encounter_resolved",
            json.dumps({"effects": [effect], "familiarity": 0 if index else familiarity, **facts}),
            day(number), "", "test", "rule", (), (), own,
        ))


def squadron(career: Mess | None = None, *, a: dict | None = None, **pilot) -> Mess:
    """A and B, whom the pilot knows since day 0. ``a`` is what A gained toward him on day 1."""
    career = Mess() if career is None else career
    career.dossiers(dossier(0, companion("A"), companion("B"), **pilot))
    if a:
        talk(career, 1, "A", PILOT, **a)
    return career


def eased(career: Mess, number: int, person: str = "A", speaker: str = ADJUTANT) -> None:
    talk(career, DEATH + number, speaker, PILOT, speaker=speaker, about=person, grief=5)


def morale(career: Mess, number: int) -> int:
    return project_condition(career.ledger, day(DEATH + number)).condition.morale


def remains(career: Mess, number: int, mourner: str = PILOT) -> int:
    today = day(DEATH + number)
    return max((grief.remaining(today) for grief in losses(career.ledger, today).griefs
                if grief.mourner == mourner), default=0)


def friend_killed(**pilot) -> Mess:
    return killed_on(squadron(a=FRIEND, **pilot), DEATH, "A", **pilot)


# ── The pilot ──


@pytest.mark.parametrize(("a", "expected"), [
    ({}, {0: 67, 8: 73, 10: 75}),
    ({"familiarity": 40}, {1: 66, 2: 66, 5: 69, 11: 75}),
    ({"regard": 10}, {1: 66, 2: 66, 5: 69, 11: 75}),
    (FRIEND, {0: 67, 1: 65, 6: 60, 10: 64, 21: 75}),
    ({"familiarity": 39, "regard": 9}, {0: 67, 8: 73, 10: 75}),
])
def test_cases_1_to_4_the_closer_the_man_the_longer_the_loss(a, expected):
    career = killed_on(squadron(a=a), DEATH, "A")
    assert {number: morale(career, number) for number in expected} == expected


def test_case_5_the_days_of_a_grief():
    career = friend_killed()
    assert [remains(career, number) for number in (-1, 0, 1, 19, 20, 30)] == [0, 20, 19, 1, 0, 0]


@pytest.mark.parametrize(("talks", "left", "expected"), [
    ((4,), {4: 11}, {4: 62, 5: 63, 17: 75}),
    ((4, 9), {9: 1, 10: 0}, {}),
    ((0,), {0: 15}, {1: 66}),
    ((18,), {18: 0, 19: 0}, {}),
])
def test_cases_6_7_and_29_an_answer_shortens_it(talks, left, expected):
    career = friend_killed()
    for number in talks:
        eased(career, number)
    assert {number: remains(career, number) for number in left} == left
    assert {number: morale(career, number) for number in expected} == expected


def test_an_answer_about_another_man_shortens_nothing():
    career = friend_killed()
    eased(career, 4, "B")
    assert remains(career, 4) == 16


def test_case_8_two_griefs_do_not_add_up():
    career = squadron(a=FRIEND)
    talk(career, 1, "B", PILOT, familiarity=40)
    killed_on(career, DEATH, "A")
    killed_on(career, DEATH + 12, "B")
    assert remains(career, 12) == 10
    assert (morale(career, 12), morale(career, 22)) == (58, 68)


def test_case_9_leave_does_not_make_it_worse():
    career = squadron(a=FRIEND)
    killed_on(career, DEATH, "A", status="On Leave")
    assert morale(career, 6) == 60
    resting = project_condition(career.ledger, day(DEATH + 6))
    assert resting.status == "leave" and resting.condition.fatigue == 0


def test_morale_that_reached_its_rest_follows_the_grief_again():
    """A day without a change is not the last one while the grief still falls."""
    low = Condition(0, 65, 0)
    assert recover(low, "in service", 4, [10, 9, 8, 7]) == Condition(0, 68, 0)


def test_case_10_a_wounded_pilot_waits_while_the_days_pass():
    career = friend_killed(status="Wounded")
    assert (morale(career, 8), remains(career, 8)) == (67, 12)


def test_case_30_a_prisoner_is_told_nothing():
    career = friend_killed(status="Prisoner of War")
    career.dossiers(dossier(DEATH + 3))
    assert [remains(career, number) for number in (0, 4)] == [0, 0]
    assert morale(career, 10) == 75


# Identities are random in the application, so one of them may come before or after that of the pilot.
@pytest.mark.parametrize("person", ["A", "z"])
def test_cases_33_and_34_the_pilot_and_his_friend_on_one_date(person):
    def career(before: str, after: str) -> Mess:
        made = Mess()
        made.dossiers(dossier(0, companion(person), companion("B")))
        talk(made, 1, person, PILOT, **FRIEND)
        if before:
            made.dossiers(dossier(1, companion(person), companion("B"), status=before))
        made.dossiers(dossier(DEATH, companion(person, "Killed"), companion("B"), status=after))
        made.dossiers(dossier(DEATH + 3, companion(person, "Killed"), companion("B")))
        return made

    taken = career("", "Prisoner of War")
    assert losses(taken.ledger).deaths == () and morale(taken, 0) == morale(taken, 4) == 75
    back = career("Prisoner of War", "In Service")
    assert len(losses(back.ledger).deaths) == 1 and (morale(back, 0), remains(back, 0)) == (67, 20)


@pytest.mark.parametrize("person", ["A", "z"])
def test_news_on_the_date_when_the_pilot_returns(person):
    career = Mess()
    career.dossiers(dossier(0, companion(person)))
    talk(career, 1, person, PILOT, **FRIEND)
    career.dossiers(dossier(DEATH, companion(person, "Missing"), status="Prisoner of War"),
                    dossier(DEATH + 1, companion(person)))
    assert morale(career, 1) == 80


def test_a_grief_from_before_his_capture_goes_on():
    career = friend_killed()
    career.dossiers(dossier(DEATH + 3, status="Prisoner of War"))
    assert remains(career, 5) == 15 and morale(career, 5) == morale(career, 3)


def test_a_pilot_who_died_in_a_mission_mourns_nobody():
    career = squadron(a=FRIEND)
    career.log(mission(1, result="Crashed - Died"))
    killed_on(career, DEATH, "A")
    assert remains(career, 0) == 0


def test_how_well_they_knew_each_other_is_read_before_the_date():
    career = squadron(a={"familiarity": 39})
    talk(career, DEATH, "A", PILOT, familiarity=5)
    killed_on(career, DEATH, "A")
    assert familiarity(career.ledger, "A", PILOT, day(DEATH)) >= 60 and remains(career, 0) == 0


def test_the_largest_grief_counts_before_the_latest():
    career = squadron(a=FRIEND)
    talk(career, 1, "B", PILOT, familiarity=40)
    killed_on(career, DEATH, "A")
    killed_on(career, DEATH + 2, "B")
    lost = losses(career.ledger)
    assert [grief.person for grief in lost.mourned(PILOT, day(DEATH + 3))] == ["A", "B"]


# ── The companions ──


def mess(known: int = 60, warmth: int = 50, **b) -> Mess:
    """B knows A this well, and A is killed."""
    career = Mess({"B": {"warmth": warmth}})
    career.dossiers(dossier(0, companion("A"), companion("B", **b)))
    talk(career, 1, "B", "A", familiarity=known - 20)
    assert familiarity(career.ledger, "A", "B", day(1)) == known
    return killed_on(career, DEATH, "A")


@pytest.mark.parametrize(("warmth", "days"), [(10, 5), (50, 10), (90, 20)])
def test_case_11_a_companion_mourns_by_his_warmth(warmth, days):
    career = mess(warmth=warmth)
    assert [remains(career, number, "B") for number in (0, days - 1, days)] == [days, 1, 0]


def test_cases_12_and_13_who_does_not_mourn():
    assert remains(mess(status="Wounded"), 0, "B") == 0
    assert remains(mess(59), 0, "B") == 0


def test_case_14_nobody_else_mourns_a_man_he_does_not_know():
    career = Talks()
    career.dossiers(dossier(0, companion("A"), companion("O", observer=True)))
    for number in (1, 2, 3):
        career.fly(number, "Cy Cole")
    career.fly(4, aircraft="Sopwith Strutter")
    killed_on(career, 5, "A")
    assert {"flight companion", "observer"} <= {person.kind for person in companions(career.ledger).values()}
    assert losses(career.ledger).griefs == ()


def test_an_answer_shortens_also_the_grief_of_the_man_who_speaks():
    career = mess()
    talk(career, 1, MECHANIC, "A", familiarity=60)
    eased(career, 2, speaker="B")
    assert (remains(career, 2, "B"), remains(career, 2, MECHANIC)) == (3, 8)


# ── What the Dossier states ──


@pytest.mark.parametrize("status", ["Missing", "Missing In Action", "MIA"])
def test_cases_16_to_18_a_missing_man(status):
    career = squadron(a=FRIEND)
    career.dossiers(dossier(DEATH, companion("A", status)))
    assert career.changes("A")[-1][2] == "missing"
    assert remains(career, 0) == 0 and morale(career, 1) == 75
    dead = squadron(a=FRIEND)
    dead.dossiers(dossier(DEATH, companion("A", status)), dossier(DEATH + 9, companion("A", "Killed")))
    assert [remains(dead, number) for number in (8, 9)] == [0, 20]
    career.dossiers(dossier(DEATH + 4, companion("A", "Prisoner of War")))
    assert morale(career, 4) == 80 and remains(career, 4) == 0


@pytest.mark.parametrize(("a", "after", "rises"), [
    ({"familiarity": 40}, "Wounded", True), ({"regard": 10}, "On Leave", True), (FRIEND, "In Service", True),
    ({}, "In Service", False), (FRIEND, "Retired", False),
])
def test_news_of_a_missing_man(a, after, rises):
    career = squadron(a=a)
    career.dossiers(dossier(DEATH, companion("A", "Missing")), dossier(DEATH + 1, companion("A", after)))
    assert morale(career, 1) == (80 if rises else 75)


def test_a_prisoner_has_no_news_of_a_missing_man():
    career = squadron(a=FRIEND, status="Prisoner of War")
    career.dossiers(*(dossier(DEATH + number, companion("A", status), status="Prisoner of War")
                      for number, status in enumerate(("Missing", "In Service"))))
    assert career.changes("A")[-1][2] == "in service" and morale(career, 1) == 75


@pytest.mark.parametrize("status", ["Prisoner of War", "In Hospital"])
def test_cases_19_and_20_no_grief_for_the_living(status):
    career = squadron(a=FRIEND)
    career.dossiers(dossier(DEATH, companion("A", status)))
    assert losses(career.ledger).griefs == () and morale(career, 1) == 75


def test_case_21_a_death_that_was_a_mistake():
    career = friend_killed()
    career.dossiers(dossier(DEATH, companion("A"), missions=1))
    assert [morale(career, number) for number in range(12)] == [75] * 12
    assert losses(career.ledger).griefs == ()


def test_case_22_a_man_who_is_alive_after_all():
    career = friend_killed()
    career.dossiers(dossier(DEATH + 7, companion("A")))
    assert [remains(career, number) for number in (6, 7, 8)] == [14, 0, 0]
    # The effect of the death stays, and morale goes back to 75 from there.
    assert [morale(career, number) for number in (6, 7, 8)] == [60, 61, 63]


def test_a_dead_man_reported_missing_is_still_mourned():
    career = friend_killed()
    career.dossiers(dossier(DEATH + 7, companion("A", "Missing")))
    assert remains(career, 7) == 13


def test_cases_27_28_and_31_what_changes_nothing():
    career = Mess()
    career.dossiers(dossier(0, companion("B")), dossier(DEATH, companion("A", "Killed")))
    assert losses(career.ledger).griefs == ()
    gone = squadron(a=FRIEND)
    gone.dossiers(dossier(DEATH, companion("B")))
    assert losses(gone.ledger).griefs == ()
    missing = squadron(a=FRIEND)
    missing.dossiers(dossier(DEATH, companion("A", "Missing")), dossier(DEATH + 1, companion("A", "MIA")))
    assert missing.changes("A")[-1][0] == day(DEATH)


# ── The move to these rules ──


def of_ruleset(career: SomeMess, number: int) -> SomeMess:
    career.ledger = [replace(event, ruleset_version=number) for event in career.ledger]
    return career


def of_ruleset_2(career: SomeMess) -> SomeMess:
    return of_ruleset(career, 2)


def moved(career: SomeMess, number: int) -> SomeMess:
    career.ledger += move_rules(career.world, career.ledger, 3, day(number), "move")
    return career


def test_cases_25_and_26_a_story_that_receives_the_rules_later():
    career = squadron(a=FRIEND)
    talk(career, 1, "B", PILOT, **FRIEND)
    of_ruleset_2(killed_on(career, DEATH, "A"))
    before = [morale(career, number) for number in range(6)]
    assert before[1] == 68 and losses(career.ledger).griefs == ()
    moved(career, DEATH + 5)
    assert [morale(career, number) for number in range(6)] == before
    assert losses(career.ledger).griefs == ()
    killed_on(career, DEATH + 8, "B")
    assert remains(career, 8) == 20
    # The same date as the move still belongs to the old rules.
    [mark] = career.current("rules_changed")
    assert (mark.effective_at, mark.facts, mark.key_parts) == (day(DEATH + 5), {"ruleset": 3}, (3,))


def test_a_death_on_the_date_of_the_move_belongs_to_the_old_rules():
    career = moved(of_ruleset_2(friend_killed()), DEATH)
    assert losses(career.ledger).deaths == () and morale(career, 1) == 68


@pytest.mark.parametrize("person", ["A", "z"])
@pytest.mark.parametrize("on", [DEATH, DEATH + 5])
def test_the_move_does_not_reorder_a_past_date(person, on):
    """Before these rules the order of the events of a date decided, and the past stays as it was."""
    def career() -> Mess:
        made = Mess()
        made.dossiers(dossier(0, companion(person), companion("B")),
                      dossier(DEATH, companion(person, "Killed"), companion("B"), status="Prisoner of War"))
        return of_ruleset_2(made)

    now = moved(career(), on)
    killed_on(now, DEATH + 8, "B")
    assert len(losses(now.ledger).deaths) == 1
    first = [[change.after for change in project_condition(one.ledger).changes if change.date == day(DEATH)]
             for one in (now, career())]
    assert first[0] == first[1] and bool(first[0]) is (person == "A")


def test_the_move_has_a_place_of_its_own_on_its_date():
    career = moved(hard_day(), 1)
    kinds = [event.event_type for event in sorted(career.ledger, key=lambda event: event.order)
             if event.effective_at == day(1)]
    assert kinds.index("mission_flown") < kinds.index("rules_changed") < kinds.index("encounter_considered")
    [mark], flown = career.current("rules_changed"), career.current("mission_flown")[0]
    assert replace(flown, event_type="trait_changed", effective_time="").order < mark.order


def test_later_rules_take_no_grief_from_a_story_that_began_with_these():
    career = friend_killed()
    career.ledger += move_rules(career.world, career.ledger, 4, day(DEATH + 5), "move")
    assert remains(career, 5) == 15


def hard_day() -> Talks:
    talks = Talks()
    talks.dossiers(dossier(0))
    talks.fly(1, result="Shot Down")
    return talks


# ── Properties ──


@pytest.mark.parametrize("seed", range(4))
def test_without_a_loss_the_numbers_are_those_of_the_old_rules(seed):
    career, old = Mess(), Mess()
    for action, records in random_career(seed):
        for one in (career, old):
            getattr(one, action)(*(item for item in records if action != "dossiers" or _no_deaths(item)))
    of_ruleset(career, 3)
    of_ruleset_2(old)
    assert project_condition(career.ledger).condition == project_condition(old.ledger).condition


def _no_deaths(record) -> bool:
    return all(person.status != "Killed" for person in record.companions)


def test_the_order_of_the_evidence_does_not_matter():
    steps = [dossier(0, companion("A"), companion("B")), dossier(DEATH, companion("A", "Killed"), companion("B")),
             dossier(DEATH + 3, companion("A", "Killed"), companion("B", "Missing")),
             dossier(DEATH + 6, companion("B", "Wounded"))]
    found = []
    for seed in range(5):
        career = Mess()
        random.Random(seed).shuffle(shuffled := list(steps))
        for record in shuffled:
            career.dossiers(record)
            career.dossiers(record)
        for person in "AB":
            talk(career, 1, person, PILOT, **FRIEND)
        found.append((losses(career.ledger).griefs, losses(career.ledger).news,
                      project_condition(career.ledger, day(20)).condition))
    assert found == [found[0]] * 5 and found[0][0] and found[0][1]


def test_advancing_in_parts_is_the_same():
    whole, parts = friend_killed(), friend_killed()
    parts.dossiers(dossier(DEATH + 3), dossier(DEATH + 5))
    assert [morale(whole, number) for number in range(25)] == [morale(parts, number) for number in range(25)]


# ── The four encounters ──


def talking(a: dict | None = None, scores: dict | None = None, *also: str) -> Talks:
    talks = Talks(scores)
    talks.dossiers(dossier(0, companion("A"), companion("B"), *map(companion, also)))
    if a:
        talk(talks, 1, "A", PILOT, **a)
    return talks


def bed_told(talks: Talks) -> Talks:
    """Encounter 1 came on day 3 about A. The next one may come on day 5."""
    talks.fly(3)
    talks.fly(4)
    assert talks.offered() == [(3, 1)]
    return talks


def told(talks: Talks) -> list[tuple[int, int]]:
    """What was offered, without the everyday talks that end a silence."""
    return [(number, encounter) for number, encounter in talks.offered() if encounter not in rpg_encounters.EVERYDAY]


def test_cases_23_and_24_the_subjects_have_room():
    talks = bed_told(killed_on(talking(FRIEND), DEATH, "A"))
    for number in range(5, 13):
        talks.fly(number)
    # Encounter 22 waits five days after encounter 21, which an acquaintance brings too.
    assert told(talks) == [(3, 1), (5, FEW_WORDS), (10, HIS_THINGS)]
    offer = next(offer for offer, _ in offers(talks.ledger, day(12)) if offer.encounter == HIS_THINGS)
    assert (offer.speaker, offer.about) == (ADJUTANT, "A")
    stranger = bed_told(killed_on(talking(), DEATH, "A"))
    for number in range(5, 13):
        stranger.fly(number)
    assert told(stranger) == [(3, 1), (5, FEW_WORDS)]
    stranger = bed_told(killed_on(talking(), DEATH, "A"))
    stranger.fly(5)
    stranger.answer(6, 1)
    [event] = stranger.current("encounter_resolved")
    assert event.facts["about"] == "A" and event.facts["grief"] == 5 and event.facts["pilot"] == [3, 0, 0]
    assert event.facts["effects"][0]["regard"] == 5
    assert losses(stranger.ledger).griefs == ()


def test_only_the_first_answer_shortens_the_grief():
    for number, left in ((1, 20 - 4 - 5), (2, 16), (3, 16)):
        talks = bed_told(killed_on(talking(FRIEND), DEATH, "A"))
        talks.fly(5)
        talks.answer(DEATH + 4, number)
        assert talks.current("encounter_resolved")[-1].facts.get("grief", 0) == (5 if number == 1 else 0)
        assert remains(talks, 4) == left


def test_encounter_21_is_about_the_latest_dead_and_the_adjutant_speaks_for_nobody():
    talks = talking()
    killed_on(talks, 2, "A")
    killed_on(talks, 3, "B")
    for number in (4, 5, 6):
        talks.fly(number)
    found = [(offer.encounter, offer.speaker, offer.about) for offer, _ in offers(talks.ledger, day(6))]
    assert found[0][0] == 1 and found[1:] == [(FEW_WORDS, ADJUTANT, "B")]


def test_encounter_21_speaks_once_of_each_man_and_only_while_he_is_dead():
    talks = killed_on(talking(), DEATH, "A")
    talks.dossiers(dossier(30, companion("A", "Missing")), dossier(40, companion("A", "Killed")))
    alive = killed_on(talking(), DEATH, "A")
    alive.dossiers(dossier(DEATH + 1, companion("A")))
    for number in (*range(4, 16), *range(41, 54)):
        talks.fly(number)
        alive.fly(number)
    assert len(losses(talks.ledger).deaths) == 2
    assert [number for _, number in talks.offered()].count(FEW_WORDS) == 1
    assert FEW_WORDS not in [number for _, number in alive.offered()]


def test_encounter_21_waits_at_most_fourteen_days():
    for number, comes in ((16, True), (17, False)):
        talks = bed_told(killed_on(talking(), DEATH, "A"))
        talks.fly(number)
        assert (FEW_WORDS in [encounter for _, encounter in talks.offered()]) is comes


def mourned_by_b() -> Talks:
    """B mourns A. The pilot barely knew him, and 1 and 21 were offered."""
    talks = talking(None, {"B": {"warmth": 90}})
    talk(talks, 1, "B", "A", familiarity=40)
    bed_told(killed_on(talks, DEATH, "A"))
    for number in range(5, 17):
        talks.fly(number)
    return talks


def test_encounters_23_and_24_come_from_a_man_in_mourning():
    talks = mourned_by_b()
    assert told(talks) == [(3, 1), (5, FEW_WORDS), (10, HIS_GLASS), (15, HIS_NAME)]
    assert {(offer.speaker, offer.about) for offer, _ in offers(talks.ledger, day(15))
            if offer.encounter in {HIS_GLASS, HIS_NAME}} == {("B", "A")}
    talks.answer(15, 1)
    assert [grief.remaining(day(15)) for grief in losses(talks.ledger, day(15)).griefs] == [20 - 13 - 5]


def test_case_15_a_man_in_mourning_begins_no_everyday_talk():
    def everyday(known: int) -> list[int]:
        talks = Talks({"B": {"warmth": 90}})
        talks.dossiers(dossier(0, companion("A"), companion("B")))
        for other in ("B", MECHANIC, ADJUTANT):
            talk(talks, 1, other, "A", familiarity=known)
        killed_on(talks, DEATH, "A")
        talks.chance = (9999, 0, 0)
        for number in range(3, 10):
            talks.fly(number)
        return [encounter for _, encounter in talks.offered() if encounter in rpg_encounters.EVERYDAY]

    assert everyday(0) and not everyday(60)


@pytest.mark.parametrize("status", ["In Service", "Prisoner of War"])
def test_case_32_the_offer_closes_when_he_is_alive(status):
    talks = bed_told(killed_on(talking(FRIEND), DEATH, "A"))
    for number in range(5, 11):
        talks.fly(number)
    assert talks.last(11)[0].encounter == HIS_THINGS and talks.last(11)[1] == OPEN
    talks.dossiers(dossier(12, companion("A", status)))
    assert talks.last(12)[1] == CLOSED and talks.last(11)[1] == OPEN
    # What closed it may be corrected, and the offer stays closed.
    talks.dossiers(dossier(12, companion("A", "Killed"), missions=1))
    assert talks.last(12)[1] == CLOSED


@pytest.mark.parametrize("together", [True, False])
def test_it_stays_closed_when_the_news_was_read_first_or_with_the_flight(together):
    talks = bed_told(killed_on(talking(FRIEND), DEATH, "A"))
    for number in range(5, 10):
        talks.fly(number)
    talks.evidence.add_dossier(dossier(12, companion("A")))
    if not together:
        talks.update()
    talks.fly(10)
    assert talks.last(12)[0].encounter == HIS_THINGS and talks.last(12)[1] == CLOSED
    talks.dossiers(dossier(12, companion("A", "Killed"), missions=1))
    assert talks.last(12)[1] == CLOSED


def test_case_16_the_offer_of_a_missing_man_closes():
    talks = killed_on(talking(), DEATH, "B")
    talks.fly(3)
    assert talks.last(3)[0].speaker == "A" and talks.last(3)[1] == OPEN
    talks.dossiers(dossier(4, companion("A", "Missing")))
    assert talks.last(4)[1] == CLOSED


def test_a_death_during_captivity_brings_no_farewell():
    talks = talking(FRIEND)
    talks.dossiers(dossier(2, companion("A"), status="Prisoner of War"),
                   dossier(3, companion("A", "Killed"), status="Prisoner of War"),
                   dossier(5, companion("A", "Killed")))
    for number in range(6, 12):
        talks.fly(number)
    assert FEW_WORDS not in [encounter for _, encounter in talks.offered()]


def test_his_name_waits_five_days_and_encounter_1_may_still_come():
    talks = talking(None, {"B": {"warmth": 90}})
    talk(talks, 1, "B", "A", familiarity=40)
    killed_on(talks, DEATH, "A")
    campaign = rpg_encounters._Campaign(talks.ledger)

    def able(encounter: int, number: int) -> bool:
        return bool(campaign.triggers(encounter, day(number), day(0), Condition(), {}))

    assert [able(HIS_NAME, number) for number in (6, 7)] == [False, True]
    [death] = losses(talks.ledger).deaths
    campaign.offers.append(rpg_encounters.Offer("x", day(3), FEW_WORDS, "B", "A", death.event_key))
    assert able(rpg_encounters.EMPTY_BED, 4)


def test_an_offer_about_a_death_that_was_a_mistake_closes():
    talks = bed_told(killed_on(talking(FRIEND), DEATH, "A"))
    talks.fly(5)
    talks.dossiers(dossier(DEATH, companion("A"), missions=1))
    assert talks.last(5)[1] == CLOSED


def test_a_death_from_before_the_move_brings_no_farewell():
    talks = of_ruleset_2(killed_on(talking(FRIEND), DEATH, "A"))
    moved(talks, 3)
    for number in range(4, 10):
        talks.fly(number)
    assert not {encounter for _, encounter in talks.offered()} & set(rpg_encounters.GRIEF)
