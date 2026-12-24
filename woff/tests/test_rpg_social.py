"""Cases ``SOC`` of Values, Regard and Memory. All data is invented."""
from __future__ import annotations

import json
import random
from datetime import date, timedelta

import pytest

from woff.rpg_companions import companions, familiarity
from woff.rpg_condition import project_condition
from woff.rpg_events import Event, derive, event_id, event_key
from woff.rpg_ground_crew import ADJUTANT, MECHANIC
from woff.rpg_social import (
    MEMORIES,
    Memory,
    SocialState,
    memory_band,
    project_social,
    regard_band,
)

from .rpg_career import (
    PILOT,
    Career,
    claim,
    companion,
    confirmation,
    day,
    dossier,
    drawn_by_key,
    mission,
)

SCORES = ("sociability", "warmth", "discipline", "boldness", "priority", "credit")


def later(number: int) -> str:
    """A campaign date any number of days after day 0."""
    return (date.fromisoformat(day(0)) + timedelta(days=number)).isoformat()


class Mess(Career):
    """A career in which everybody has 50 in every score that is not given."""

    def __init__(self, scores: dict[str, dict[str, int]] | None = None, **world) -> None:
        super().__init__(**world)
        self.scores = scores or {}

    def draw(self, key: str, count: int, highest: int) -> list[int]:
        if count != 2 * len(SCORES):
            return drawn_by_key(key, count, highest)
        people = {
            event_key(self.world.world_id, draft.event_type, draft.parts): draft.aggregate[1]
            for draft in derive(self.world, self.evidence)
        }
        wanted = self.scores.get(people[key], {})
        values = [wanted.get(name, 50) for name in SCORES]
        return [part for value in values for part in (value // 2, value - value // 2)]

    def encounter(self, number: int, owner: str, person: str, regard: int = 0, **effect) -> None:
        """An encounter of the date. Its payload is only what this step needs."""
        rest = regard
        while rest or effect:
            amount = max(-8, min(8, rest))
            rest -= amount
            self.resolve(number, [{"owner": owner, "person": person, "regard": amount, **effect}])
            effect = {}

    def resolve(self, number: int, effects: list[dict]) -> None:
        parts = (f"encounter-{len(self.ledger)}",)
        key = event_key(self.world.world_id, "encounter_resolved", parts)
        self.ledger.append(Event(
            event_id(key, 1), key, 1, False, self.world.world_id, "encounter", parts[0],
            "encounter_resolved", json.dumps({"effects": effects}), day(number), "",
            "test", "rule", (), (), parts,
        ))

    def on(self, number: int) -> SocialState:
        return project_social(self.ledger, later(number))


def in_mess(**scores: dict[str, int]) -> Mess:
    """P, A and B are in the Dossier of day 0, the activation date."""
    career = Mess(scores)
    career.dossiers(dossier(0, companion("A"), companion("B")))
    return career


def after_claim(confirmed: bool = True, **scores: dict[str, int]) -> Mess:
    career = in_mess(**scores)
    career.log(mission(1))
    career.claims(claim(1))
    career.claims(claim(1, confirmed))
    return career


def shot_down_on(career: Mess, number: int) -> Mess:
    career.log(mission(number, result="Shot Down"))
    return career


def killed_on(career: Mess, number: int, *names: str, **values) -> Mess:
    career.dossiers(dossier(number, *(companion(name, "Killed") for name in names), **values))
    return career


def remembered(state: SocialState, owner: str = "A") -> list[tuple[str, int]]:
    return [
        (memory.kind, memory.strength(state.date))
        for memory in state.memories if memory.owner == owner
    ]


def test_soc_05_06_regard_starts_at_rest():
    state = in_mess(B={"warmth": 70}, C={"warmth": 30}).on(0)
    assert state.regard("A", PILOT) == state.regard("A", "B") == 50
    assert state.regard("B", PILOT) == state.regard("B", "A") == 55
    career = in_mess(C={"warmth": 30})
    career.dossiers(dossier(5, companion("C")))
    assert career.on(5).regard("C", PILOT) == career.on(5).regard("C", MECHANIC) == 45
    assert career.on(5).regard("A", "C") == 50


def test_soc_13_15_16_a_confirmed_claim():
    career = after_claim()
    for passed, regard, strength in ((0, 52, 40), (10, 51, 20), (25, 50, 0)):
        state = career.on(1 + passed)
        assert (state.regard("A", PILOT), remembered(state)) == (
            regard, [("claim confirmed", strength)]
        )
    assert career.on(26).recall("A", [PILOT]) == []
    assert career.on(1).regard("A", "B") == 50


def test_soc_14_a_proud_man_is_not_moved_by_the_success_of_others():
    state = after_claim(A={"credit": 70}).on(1)
    assert (state.regard("A", PILOT), remembered(state)) == (50, [("claim confirmed", 40)])


def test_soc_17_to_19_the_pilot_survives_being_shot_down():
    career = in_mess()
    career.encounter(1, "A", PILOT, 10)
    shot_down_on(career, 2)
    for passed, regard, strength in ((0, 63, 70), (30, 60, 40), (90, 54, 20)):
        state = career.on(2 + passed)
        assert (state.regard("A", PILOT), remembered(state)) == (
            regard, [("pilot shot down", strength)]
        )


@pytest.mark.parametrize(
    "result", ["Shot Down, Killed (KIA)", "Shot down and died", "Crash Landed", "Force Landed"]
)
def test_only_a_survived_shoot_down_counts(result):
    career = in_mess()
    career.log(mission(2, result=result))
    state = career.on(3)
    assert (state.regard("A", PILOT), state.memories) == (50, [])


def test_a_death_that_the_dossier_states_on_the_date_is_no_survival():
    career = shot_down_on(in_mess(), 2)
    assert career.on(2).regard("A", PILOT) == 53
    career.dossiers(dossier(2, companion("A"), status="Killed"))
    state = career.on(2)
    assert (state.regard("A", PILOT), state.memories) == (50, [])


def test_soc_20_to_22_the_death_of_a_companion():
    career = in_mess()
    career.encounter(1, "A", "B", 15)
    killed_on(career, 2, "B")
    for passed, strength, regard in ((0, 100, 54), (365, 50, 50)):
        state = career.on(2 + passed)
        assert state.priority("A") == 45
        assert remembered(state) == [("companion killed", strength)]
        assert (state.regard("A", PILOT), state.regard("A", "B")) == (regard, 65)

    cold = in_mess()
    cold.encounter(1, "A", "B", -10)
    state = killed_on(cold, 2, "B").on(2)
    assert (state.priority("A"), remembered(state)) == (50, [("companion killed", 80)])
    assert state.regard("A", PILOT) == 54


def test_soc_23_values_stay_within_15_of_the_first_ones():
    career = Mess()
    career.dossiers(dossier(0, *(companion(name) for name in "ABCDE")))
    seen = []
    for number, name in enumerate("BCDE", start=1):
        career.encounter(2 * number - 1, "A", name, 25)
        killed_on(career, 2 * number, name)
        seen.append(career.on(2 * number).priority("A"))
    assert seen == [45, 40, 35, 35]


def test_values_never_leave_their_scale():
    career = Mess({"A": {"credit": 1, "priority": 99}})
    career.dossiers(dossier(0, companion(rank="Lieutenant")))
    career.dossiers(dossier(3, companion(status="Wounded", rank="Captain")))
    state = career.on(3)
    assert (state.credit("A"), state.priority("A")) == (0, 100)


def test_soc_24_promotion_of_the_pilot():
    career = Mess({"A": {"credit": 80}})
    career.dossiers(dossier(0, companion("A"), companion("B"), rank="Lieutenant"))
    career.dossiers(dossier(4, rank="Captain"))
    state = career.on(4)
    assert (state.regard("A", PILOT), state.regard("B", PILOT)) == (47, 52)
    assert state.memories == []


def test_own_promotion():
    career = Mess()
    career.dossiers(dossier(0, companion("A", rank="Lieutenant"), companion("B")))
    career.dossiers(dossier(4, companion("A", rank="Captain")))
    state = career.on(4)
    assert (state.priority("A"), state.credit("A")) == (53, 50)
    assert remembered(state) == [("own promotion", 50)]
    assert (state.regard("B", "A"), state.regard("A", "B")) == (52, 50)
    assert remembered(state, "B") == []


def test_soc_25_a_companion_is_wounded():
    career = in_mess()
    career.dossiers(dossier(3, companion("A", "Wounded")))
    state = career.on(3)
    assert (state.credit("A"), state.regard("B", "A"), state.regard("A", "B")) == (47, 53, 50)
    assert remembered(state) == [("own wound", 70)]
    assert remembered(state, "B") == [("companion wounded", 60)]


def test_the_pilot_is_wounded():
    career = in_mess()
    career.dossiers(dossier(3, status="Wounded"))
    state = career.on(3)
    assert (state.regard("A", PILOT), remembered(state)) == (53, [("pilot wounded", 60)])


def test_soc_26_a_wounded_man_does_not_hear_of_a_death():
    career = in_mess()
    career.encounter(1, "A", "B", 15)
    career.dossiers(dossier(2, companion("A", "Wounded")))
    killed_on(career, 3, "B")
    state = career.on(3)
    assert (state.priority("A"), state.regard("A", PILOT)) == (50, 50)
    assert remembered(state) == [("own wound", 69)]


def test_soc_27_events_never_make_two_people_close():
    career = in_mess()
    career.encounter(1, "A", PILOT, 24)
    assert shot_down_on(career, 2).on(2).regard("A", PILOT) == 75


def test_events_never_make_two_people_hostile():
    career = after_claim(confirmed=False)
    career.encounter(0, "A", PILOT, -14)
    assert career.on(0).regard("A", PILOT) == 36
    assert career.on(1).regard("A", PILOT) == 35


def test_events_leave_a_regard_that_encounters_took_further():
    career = in_mess()
    career.encounter(1, "A", PILOT, 40)
    assert shot_down_on(career, 2).on(2).regard("A", PILOT) == 90


def test_soc_28_a_correction_reverses_the_effect():
    career = after_claim()
    career.claims(claim(1, False))
    state = career.on(1)
    assert (state.regard("A", PILOT), state.memories) == (48, [])


def test_soc_29_what_happened_before_activation_does_not_count():
    career = Mess(activation=5)
    career.log(mission(1, result="Shot Down"), mission(2))
    career.claims(claim(2))
    career.dossiers(dossier(5, companion("A"), companion("B")))
    career.log(mission(1, result="Shot Down"), mission(2), confirmation(2, 8))
    state = career.on(9)
    assert (state.regard("A", PILOT), state.memories) == (50, [])


def test_soc_32_events_are_added_before_the_limit():
    career = Mess({"A": {"credit": 80}})
    career.dossiers(dossier(0, companion("A"), companion("B"), rank="Lieutenant"))
    career.encounter(1, "A", PILOT, 24)
    killed_on(career, 2, "B", rank="Captain")
    assert career.on(2).regard("A", PILOT) == 75


def test_soc_33_the_first_known_status_is_not_an_event():
    career = Mess()
    career.dossiers(dossier(0, companion("A"), companion("B", None)))
    career.dossiers(dossier(4, companion("B", "Deceased")))
    state = career.on(4)
    assert (state.regard("A", PILOT), state.memories, state.changes) == (50, [], [])


@pytest.mark.parametrize("second", [None, "In Hospital"])
def test_soc_34_36_one_wound(second):
    career = in_mess()
    for number, status in ((2, "Wounded"), (3, second), (4, "Wounded")):
        career.dossiers(dossier(number, companion("A", status)))
    state = career.on(4)
    assert (state.credit("A"), len(remembered(state))) == (47, 1)


def test_soc_38_a_date_that_changes_nothing_does_not_restart_the_count():
    career = in_mess()
    career.encounter(1, "A", PILOT, 24)
    career.log(mission(5), mission(5, "14:00"))
    career.claims(claim(5, True), type(claim(5))(day(5), "14:00", "Nieuport 11", "Albatros D.I", False))
    assert career.on(5).regard("A", PILOT) == 74
    assert len(career.on(5).memories) == len(career.on(5).companions)
    assert (career.on(10).regard("A", PILOT), career.on(11).regard("A", PILOT)) == (74, 73)


def test_soc_39_43_the_limit_and_the_return_to_rest():
    career = in_mess()
    career.encounter(1, "A", PILOT, 25)
    shot_down_on(career, 5)
    assert (career.on(5).regard("A", PILOT), career.on(11).regard("A", PILOT)) == (75, 74)

    other = in_mess()
    other.encounter(1, "A", PILOT, 25)
    shot_down_on(other, 11)
    assert (other.on(10).regard("A", PILOT), other.on(11).regard("A", PILOT)) == (75, 75)
    assert other.on(20).regard("A", PILOT) == 75
    assert other.on(21).regard("A", PILOT) == 74


def test_soc_41_two_dossiers_that_disagree():
    career = in_mess()
    career.dossiers(
        dossier(5, companion("A"), missions=3), dossier(5, companion("A", "Wounded"), missions=3)
    )
    state = career.on(5)
    assert (state.credit("A"), state.memories, state.changes) == (50, [], [])


def test_soc_44_the_return_to_rest_comes_before_the_events_of_the_date():
    career = in_mess()
    career.encounter(1, "A", "B", 10)
    state = killed_on(career, 11, "B").on(11)
    assert (state.priority("A"), remembered(state)) == (50, [("companion killed", 90)])
    assert state.regard("A", "B") == 59


def test_soc_45_wounded_on_the_date_of_the_death():
    career = in_mess()
    career.encounter(1, "A", "B", 15)
    career.dossiers(dossier(2, companion("A", "Wounded"), companion("B", "Killed")))
    state = career.on(2)
    assert (state.priority("A"), state.credit("A"), state.regard("A", PILOT)) == (50, 47, 50)
    assert remembered(state) == [("own wound", 70)]


def test_soc_46_encounters_come_after_the_limit():
    career = in_mess()
    career.encounter(1, "A", PILOT, 24)
    career.encounter(2, "A", PILOT, 8)
    assert shot_down_on(career, 2).on(2).regard("A", PILOT) == 83


def test_soc_63_the_ground_crew_hear_of_everything():
    state = killed_on(in_mess(), 2, "B").on(2)
    for person in (MECHANIC, ADJUTANT):
        assert remembered(state, person) == [("companion killed", 90)]
        assert state.regard(person, PILOT) == 54


def test_con_07_a_name_without_identity_owns_nothing():
    career = in_mess()
    before = career.on(4)
    career.dossiers(dossier(4, companion("", "Killed"), companion(" ", "Wounded")))
    state = career.on(4)
    assert (state.memories, state.changes) == ([], [])
    assert state.companions == before.companions


def test_con_08_the_position_in_the_roster_changes_nothing():
    results = []
    for names in ("AB", "BA"):
        career = after_claim()
        career.dossiers(dossier(4, *(companion(name) for name in names)))
        state = career.on(8)
        results.append((state.companions, state.memories, state.changes))
    assert results[0] == results[1]


def test_the_complete_career_of_the_catalogue():
    career = Mess()
    career.dossiers(dossier(0, companion("A", missions=10), companion("B", missions=10)))
    career.log(mission(1), mission(3, result="Shot Down"))
    career.claims(claim(1))
    career.log(mission(1), mission(3, result="Shot Down"), confirmation(1, 4))
    career.dossiers(dossier(10, companion("A", missions=12), companion("B", "Killed")))
    state = career.on(10)
    assert (state.regard("A", PILOT), state.priority("A"), state.credit("A")) == (59, 50, 50)
    assert familiarity(career.ledger, "A", PILOT) == 32
    assert sorted(remembered(state)) == [
        ("claim confirmed", 28), ("companion killed", 90), ("pilot shot down", 53),
    ]


def test_recall_gives_the_three_strongest_about_the_people_present():
    career = in_mess()
    career.dossiers(dossier(1, companion("A", "Wounded")), dossier(2, companion("A")))
    shot_down_on(career, 3)
    shot_down_on(career, 4)
    career.encounter(4, "A", PILOT, memory=30)
    killed_on(career, 5, "B")
    state = career.on(5)
    kinds = [(memory.kind, memory.date) for memory in state.recall("A", [PILOT])]
    assert kinds == [
        ("own wound", day(1)), ("pilot shot down", day(4)), ("pilot shot down", day(3)),
    ]
    assert [memory.kind for memory in state.recall("A", [PILOT, "B"])][0] == "companion killed"
    assert [memory.kind for memory in state.recall("A", [MECHANIC])] == ["own wound"]


def test_a_tie_of_strength_and_date_goes_to_the_higher_key():
    career = in_mess()
    career.log(*(mission(3, f"{hour:02d}:00", result="Shot Down") for hour in (6, 9, 12, 15)))
    state = career.on(3)
    keys = sorted(memory.event_key for memory in state.memories if memory.owner == "A")
    assert [memory.event_key for memory in state.recall("A", [PILOT])] == keys[:0:-1]


def test_the_memories_of_a_dead_man_are_kept_and_not_recalled():
    career = after_claim()
    killed_on(career, 3, "A")
    state = career.on(3)
    assert remembered(state) == [("claim confirmed", 36)]
    assert state.recall("A", [PILOT]) == []


def test_a_death_freezes_both_directions():
    career = in_mess()
    career.encounter(1, "A", PILOT, 16)
    career.encounter(1, "B", "A", 16)
    killed_on(career, 12, "A")
    shot_down_on(career, 14)
    state = career.on(200)
    assert (state.regard("A", PILOT), state.regard("B", "A")) == (65, 65)


@pytest.mark.parametrize("status", ["Killed", "Prisoner of War", "Retired"])
def test_the_end_of_the_career_freezes_everything(status):
    career = in_mess()
    career.encounter(1, "A", "B", 15)
    career.encounter(1, "A", MECHANIC, 15)
    career.dossiers(dossier(2, status=status))
    killed_on(career, 5, "B", status=status)
    state = career.on(100)
    assert state.regard("A", "B") == state.regard("A", MECHANIC) == 65
    assert (state.priority("A"), state.memories) == (50, [])


def test_the_events_of_the_last_date_count():
    career = killed_on(in_mess(), 2, "B", status="Prisoner of War")
    state = career.on(100)
    assert state.regard("A", PILOT) == 54
    assert remembered(career.on(2)) == [("companion killed", 90)]


def test_the_return_of_a_prisoner():
    career = in_mess()
    career.encounter(1, "A", PILOT, 10)
    career.dossiers(dossier(2, status="Prisoner of War"))
    killed_on(career, 20, "B", status="Wounded")
    state = career.on(20)
    # 60 since his capture, then +3 for his wound and +4 for the death of B.
    assert state.regard("A", PILOT) == 67
    assert sorted(remembered(state)) == [("companion killed", 90), ("pilot wounded", 70)]
    assert career.on(30).regard("A", PILOT) == 66


def test_a_shoot_down_survived_before_a_fatal_mission_of_the_date():
    career = in_mess()
    career.log(
        mission(2, "08:00", result="Shot Down"), mission(2, "14:00", result="Shot down and died")
    )
    state = career.on(2)
    assert (state.regard("A", PILOT), remembered(state)) == (53, [("pilot shot down", 60)])


def test_a_dead_man_is_not_changed_by_his_promotion():
    career = Mess()
    career.dossiers(dossier(0, companion("A", rank="Lieutenant"), companion("B")))
    career.dossiers(dossier(2, companion("A", "Killed")))
    career.dossiers(dossier(5, companion("A", "Killed", rank="Captain")))
    state = career.on(5)
    assert (state.priority("A"), remembered(state)) == (50, [])


def test_a_dead_man_takes_nothing_from_an_encounter():
    career = killed_on(in_mess(), 2, "A")
    career.encounter(4, "A", PILOT, 8, memory=30)
    state = career.on(4)
    assert (state.regard("A", PILOT), remembered(state)) == (50, [])


def test_the_regard_for_a_dead_man_does_not_change_with_the_next_death():
    career = Mess()
    career.dossiers(dossier(0, *(companion(name) for name in "ABC")))
    killed_on(career, 2, "B")
    killed_on(career, 4, "C")
    state = career.on(4)
    assert (state.regard("A", "B"), state.regard("A", PILOT)) == (50, 58)


def test_no_dossier_brings_back_a_pilot_who_died_in_a_mission():
    career = in_mess()
    career.log(mission(2, result="Shot down and died"))
    career.dossiers(dossier(5, status="Wounded"))
    killed_on(career, 8, "B")
    state = career.on(8)
    assert (state.regard("A", PILOT), state.memories) == (50, [])


def test_a_proud_man_dislikes_the_promotion_of_another():
    career = Mess({"B": {"credit": 70}})
    career.dossiers(dossier(0, companion("A", rank="Lieutenant"), companion("B")))
    career.dossiers(dossier(4, companion("A", rank="Captain")))
    assert career.on(4).regard("B", "A") == 47


@pytest.mark.parametrize(
    ("regard", "priority", "strength"), [(59, 50, 90), (60, 45, 100), (45, 50, 90), (44, 50, 80)]
)
def test_the_borders_of_friend_and_cold(regard, priority, strength):
    career = in_mess()
    career.encounter(1, "A", "B", regard - 50)
    state = killed_on(career, 2, "B").on(2)
    assert (state.priority("A"), remembered(state)) == (
        priority, [("companion killed", strength)]
    )


def test_a_memory_that_starts_below_its_limit_stays_there():
    memory = Memory("A", "own wound", "A", day(0), 30, "key")
    assert (memory.strength(day(0)), memory.strength(day(20))) == (30, 30)


def test_a_tie_of_strength_goes_to_the_later_event():
    career = shot_down_on(shot_down_on(in_mess(), 2), 9)
    state = career.on(100)
    assert [memory.date for memory in state.recall("A", [PILOT])] == [day(9), day(2)]
    assert {memory.strength(state.date) for memory in state.memories} == {20}


def test_encounters_stay_inside_the_scale():
    career = in_mess()
    career.encounter(1, "A", PILOT, 80)
    career.encounter(1, "A", "B", -80)
    state = career.on(1)
    assert (state.regard("A", PILOT), state.regard("A", "B")) == (100, 0)


def test_a_death_that_only_the_mission_states_ends_the_career():
    career = in_mess()
    career.encounter(1, "A", PILOT, 15)
    career.log(mission(2, result="Shot down and died"))
    killed_on(career, 5, "B")
    state = career.on(100)
    assert (state.regard("A", PILOT), state.memories) == (65, [])


def test_encounter_memories():
    career = in_mess()
    career.encounter(1, "A", PILOT, 10)
    career.encounter(2, "A", PILOT, memory=60)
    state = career.on(2)
    assert remembered(state) == [("encounter", 70)]
    assert remembered(career.on(37)) == [("encounter", 0)]


@pytest.mark.parametrize(
    "effects", [[{"memory": 61}], [{"memory": -1}], [{"regard": 9}], [{"regard": -9}],
                [{"regard": 8}, {"regard": 8}]]
)
def test_an_encounter_cannot_exceed_its_limits(effects):
    career = in_mess()
    career.resolve(1, [{"owner": "A", "person": PILOT, **effect} for effect in effects])
    with pytest.raises(ValueError, match="an encounter"):
        career.on(1)


def test_the_trace_adds_up_and_names_its_cause():
    career = in_mess(A={"credit": 40})
    career.encounter(1, "A", PILOT, 24)
    shot_down_on(career, 12)
    career.dossiers(dossier(14, companion("A", "Wounded")))
    killed_on(career, 20, "B")
    state = career.on(20)
    known = {event.event_id: event for event in career.ledger}
    for change in state.changes:
        assert change.ruleset_version == 1
        if change.rule in {"limit", "return to rest"}:
            assert not change.event_id
        else:
            assert known[change.event_id].effective_at == change.date
    own = [
        change for change in state.changes
        if (change.owner, change.person, change.state) == ("A", PILOT, "regard")
    ]
    assert [(change.rule, change.amount) for change in own if change.date == day(12)] == [
        ("return to rest", -1), ("pilot shot down", 3), ("limit", -1),
    ]
    total = sum(change.amount for change in own)
    assert state.regard("A", PILOT) == 50 + total
    assert [
        (change.state, change.amount, change.basis)
        for change in state.changes if change.owner == "A" and change.state == "credit"
    ] == [("credit", -3, "")]


def random_career(seed: int) -> list[tuple[str, tuple]]:
    chance = random.Random(seed)
    steps: list[tuple[str, tuple]] = []
    for number in range(1, 28):
        if chance.random() < 0.6:
            result = chance.choice(["Completed", "Completed", "Shot Down"])
            steps.append(("log", (mission(number, result=result),)))
            # Only a dated decision is independent of the order of the readings.
            if chance.random() < 0.5:
                steps.append(("claims", (claim(number),)))
                steps.append(("log", (
                    mission(number, result=result), confirmation(number, number + 1)
                )))
    for number in range(0, 28, 3):
        people = [
            companion(
                name,
                chance.choice(["In Service", "In Service", "Wounded", None]),
                rank=chance.choice(["Lieutenant", "Captain", ""]),
            )
            for name in "ABC" if chance.random() < 0.8
        ]
        pilot = {
            "status": chance.choice(["In Service", "In Service", "Wounded", "Prisoner of War"]),
            "rank": chance.choice(["Lieutenant", "Captain", None]),
        }
        if number == 21:
            people.append(companion("D", "Killed"))
        elif number < 21:
            people.append(companion("D"))
        steps.append(("dossiers", (dossier(number, *people, missions=number, **pilot),)))
    return steps


def summary(state: SocialState) -> object:
    everyone = [PILOT, *sorted(state.companions)]
    return (
        [(state.priority(one), state.credit(one)) for one in everyone[1:]],
        [state.regard(one, two) for one in everyone[1:] for two in everyone if one != two],
        sorted((m.owner, m.kind, m.person, m.date, m.initial, m.event_key) for m in state.memories),
    )


def played(steps: list[tuple[str, tuple]]) -> Mess:
    career = Mess({"A": {"credit": 80, "warmth": 80}, "B": {"warmth": 10}})
    for method, records in steps:
        getattr(career, method)(*records)
    return career


@pytest.mark.parametrize("seed", range(8))
def test_properties_of_any_career(seed):
    steps = random_career(seed)
    career = played(steps)
    expected = summary(career.on(60))
    people = companions(career.ledger)

    # Reading the same evidence again, or in another order, changes nothing.
    for method, records in steps:
        assert getattr(career, method)(*records) == []
    assert summary(played(steps[::-1]).on(60)) == expected
    random.Random(seed).shuffle(steps)
    assert summary(played(steps).on(60)) == expected
    # Nor does the order in which the ledger is stored.
    random.Random(seed).shuffle(career.ledger)
    assert summary(career.on(60)) == expected
    assert companions(career.ledger) == people

    by_key = {event.event_key: event for event in career.ledger}
    state = career.on(60)
    for memory in state.memories:
        event = by_key[memory.event_key]
        assert memory.date == event.effective_at
        assert memory.person in {event.aggregate_id, PILOT}
        assert memory.owner in people and memory.kind in MEMORIES
    for person, found in people.items():
        assert abs(state.priority(person) - found.priority) <= 15
        assert abs(state.credit(person) - found.credit) <= 15
        assert 35 <= state.regard(person, PILOT) <= 75


def test_the_states_of_the_pilot_do_not_change_these():
    calm, hard = after_claim(), after_claim()
    calm.log(mission(1), mission(3))
    hard.log(mission(1), mission(3, result="Crash Landed", damaged=True))
    conditions = [project_condition(career.ledger, day(3)) for career in (calm, hard)]
    assert conditions[0] != conditions[1]
    assert summary(calm.on(5)) == summary(hard.on(5))


def test_regard_has_a_direction():
    career = in_mess()
    career.encounter(1, "A", "B", 8)
    state = career.on(1)
    assert (state.regard("A", "B"), state.regard("B", "A")) == (58, 50)


def test_bands():
    assert [regard_band(value) for value in (0, 24, 25, 44, 45, 59, 60, 79, 80, 100)] == [
        "Hostile", "Hostile", "Cold", "Cold", "Neutral", "Neutral",
        "Friendly", "Friendly", "Close", "Close",
    ]
    assert [memory_band(value) for value in (0, 1, 29, 30, 59, 60, 100)] == [
        "Forgotten", "Faint", "Faint", "Clear", "Clear", "Vivid", "Vivid",
    ]


def test_an_empty_history_has_no_people():
    state = project_social([])
    assert (state.companions, state.memories, state.changes) == ({}, [], [])
