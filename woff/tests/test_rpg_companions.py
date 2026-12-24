"""Cases ``SOC`` of Personality, Familiarity and ground crew. All data is invented."""
from __future__ import annotations

import random
from dataclasses import replace

import pytest

from woff.maps import NATION_MAP
from woff.rpg_companions import (
    Personality,
    companions,
    familiarity,
    familiarity_band,
    level,
)
from woff.rpg_ground_crew import (
    ADJUTANT,
    GROUND_CREW,
    MECHANIC,
    crew_list,
    free_names,
)

from .rpg_career import (
    PILOT,
    Career,
    claim,
    companion,
    day,
    dossier,
    drawn_by_key,
    mission,
)


class Squadron(Career):
    """A career whose draws depend only on the key of the event."""

    def draw(self, key: str, count: int, highest: int) -> list[int]:
        return drawn_by_key(key, count, highest)

    def known(self, one: str = "A", other: str = PILOT, until: str = "") -> int:
        assert familiarity(self.ledger, one, other, until) == familiarity(
            self.ledger, other, one, until
        )
        return familiarity(self.ledger, one, other, until)


def at_activation(*later, missions: tuple = ()) -> Squadron:
    """P, A and B are in the Dossier of day 0, the activation date."""
    career = Squadron()
    career.dossiers(dossier(0, companion("A", missions=10), companion("B")))
    career.log(*missions)
    career.dossiers(*later)
    return career


def test_soc_01_a_dimension_is_the_sum_of_two_draws():
    career = Squadron()
    career.draw = lambda key, count, highest: (
        [12, 15, 0, 0, 50, 50, 25, 25, 20, 11, 40, 30] if count == 12 else [0]
    )
    career.dossiers(dossier(0, companion()))
    found = companions(career.ledger)["A"]
    assert found.personality == Personality(27, 0, 100, 50)
    assert (found.priority, found.credit) == (31, 70)
    assert [level(value) for value in (0, 27, 30, 31, 69, 70, 100)] == [
        "low", "low", "low", "middle", "middle", "high", "high",
    ]


@pytest.mark.parametrize(
    ("scores", "expected"),
    [
        ((75, 20, 80, 50), ("Distant", "Methodical")),
        ((50, 50, 50, 50), ()),
        ((80, 80, 80, 80), ("Outgoing", "Kind")),
        ((50, 50, 50, 30), ("Cautious",)),
        ((30, 69, 0, 100), ("Easygoing", "Bold")),
    ],
)
def test_soc_02_to_04_descriptors(scores, expected):
    assert Personality(*scores).descriptors() == expected


def test_soc_07_who_arrives_after_activation_starts_at_zero():
    career = at_activation(dossier(5, companion("C")))
    assert career.known("C") == career.known("C", "A") == career.known("C", MECHANIC) == 0
    assert career.known("A") == career.known("A", "B") == career.known("A", MECHANIC) == 20
    at_first = day(0)
    assert career.known(MECHANIC, ADJUTANT, at_first) == career.known(MECHANIC, until=at_first) == 20


def test_an_older_dossier_does_not_make_someone_known_at_activation():
    career = Squadron(activation=5)
    career.dossiers(dossier(1, companion("A"), companion("C")), dossier(4, companion("A")))
    assert (career.known("A"), career.known("C")) == (20, 0)
    assert companions(career.ledger)["C"].created_at == day(5)


def test_soc_08_days_together():
    assert at_activation(dossier(10, companion())).known() == 30


def test_soc_09_shared_missions():
    career = at_activation(
        dossier(10, companion(missions=14)), missions=(mission(2), mission(4), mission(6))
    )
    assert career.known() == 33
    assert career.known(until=day(9)) == 20


def test_soc_10_31_days_stop_at_60_and_missions_do_not():
    long = Squadron()
    long.dossiers(dossier(0, companion("A", missions=10)))
    long.log(*(mission(number) for number in range(1, 6)))
    end = dossier(0, companion("A", missions=15))
    end = type(end)("1916-10-21", end.missions, end.status, end.rank, end.companions)
    long.dossiers(end)
    assert long.known() == 65
    long.dossiers(dossier(25, companion("A", missions=15)))
    assert long.known() == 65


def test_soc_11_12_30_what_other_dossiers_change():
    assert at_activation(dossier(10)).known() == 20
    career = at_activation(dossier(10, companion()))
    career.dossiers(dossier(4))
    assert career.known() == 30
    career.dossiers(dossier(4, companion(status="Wounded"), missions=1))
    assert career.known() == 20


def test_soc_35_a_late_dossier_moves_the_creation():
    # This career draws other numbers each time that it is asked.
    career = Career()
    career.dossiers(dossier(0, companion("A")), dossier(5, companion("C")))
    before = companions(career.ledger)["C"]
    career.dossiers(dossier(3, companion("C")))
    after = companions(career.ledger)["C"]
    assert (before.created_at, after.created_at) == (day(5), day(3))
    assert before.personality == after.personality
    assert "C" not in companions(career.ledger, day(2))


def test_soc_37_a_dossier_without_a_mission_count_keeps_the_shared_ones():
    career = at_activation(
        dossier(10, companion(missions=14)), missions=(mission(2), mission(4), mission(6))
    )
    career.dossiers(dossier(5, companion()))
    assert career.known() == 33


def test_soc_40_a_dossier_from_before_activation_adds_nothing():
    career = Squadron(activation=5)
    career.dossiers(dossier(5, companion()), dossier(15, companion()))
    assert career.known() == 30
    career.dossiers(dossier(0, companion()))
    assert career.known() == 30


def test_soc_42_a_later_dossier_of_the_date_that_does_not_list_him():
    career = at_activation(dossier(10, companion(), missions=5))
    career.dossiers(dossier(10, missions=6))
    assert career.known() == 30


def test_soc_62_ground_crew_need_only_the_status_of_the_other():
    career = at_activation(dossier(10))
    assert career.known(MECHANIC) == career.known(ADJUTANT) == 30
    assert career.known(MECHANIC, ADJUTANT) == 30
    assert career.known(MECHANIC, "A") == 20


def test_soc_65_a_man_with_the_name_of_the_mechanic_is_another_person():
    career = at_activation()
    mechanic = companions(career.ledger)[MECHANIC]
    career.dossiers(dossier(4, companion(mechanic.name)))
    people = companions(career.ledger)
    assert people[MECHANIC] == mechanic
    assert not people[mechanic.name].fictional
    assert career.known(MECHANIC, mechanic.name) == 0


def test_ground_crew_are_created_once_with_name_and_title():
    career = Squadron(nation="RFC")
    career.dossiers(dossier(0, companion()))
    people = companions(career.ledger)
    crew = [people[person] for person in GROUND_CREW]
    assert [person.title for person in crew] == ["Air Mechanic", "Recording Officer"]
    assert len({person.name for person in crew}) == 2
    assert all(person.fictional and person.created_at == day(0) for person in crew)
    assert (people["A"].name, people["A"].title, people["A"].fictional) == ("", "", False)
    career.dossiers(dossier(7, companion(), rank="Captain"))
    assert [companions(career.ledger)[person] for person in GROUND_CREW] == crew


def test_name_and_title_stay_when_the_list_or_the_nation_changes():
    career = Squadron(nation="RFC")
    career.update()
    before = companions(career.ledger)
    taken = tuple(person.name for person in before.values())
    for nation in ("RFC", "RNAS", "Germany", ""):
        career.world = replace(career.world, nation=nation, taken_names=taken)
        assert career.update() == []


def test_a_name_in_use_is_not_chosen():
    names = crew_list("Germany").names
    taken = ("Ltn. " + names[0], " ".join(reversed(names[1].upper().split())), *names[2:8])
    assert free_names(names, taken) == names[8:]
    for seed in range(20):
        career = Squadron(f"world-{seed}", nation="Germany", taken_names=taken)
        career.update()
        assert {companions(career.ledger)[person].name for person in GROUND_CREW} == set(names[8:])
    for spelling in ("Gustav Mu\u0308ller", "GUSTAV MULLER"):
        assert free_names(names, (spelling,)) == names[:9]


@pytest.mark.parametrize("taken", [9, 10])
def test_the_two_crew_differ_even_without_free_names(taken):
    names = crew_list("Germany").names
    for seed in range(20):
        career = Squadron(f"world-{seed}", nation="Germany", taken_names=names[:taken])
        career.update()
        people = companions(career.ledger)
        assert people[MECHANIC].name != people[ADJUTANT].name


def test_familiarity_stops_at_100():
    career = Squadron()
    career.dossiers(dossier(0, companion(missions=0)), dossier(29, companion(missions=90)))
    career.log(*(
        mission(number, f"{hour:02d}:00") for number in range(1, 29) for hour in (6, 9, 12)
    ))
    assert career.known() == 100


def test_the_nation_changes_only_name_and_title():
    people = []
    for nation in ("RFC", "France", "Germany", "USA", "", "Atlantis"):
        career = Squadron(nation=nation)
        career.dossiers(dossier(0, companion()))
        people.append({
            person: (found.personality, found.priority, found.credit, found.created_at)
            for person, found in companions(career.ledger).items()
        })
    assert all(found == people[0] for found in people)


def test_every_nation_of_the_application_has_titles_and_names():
    for raw in [*NATION_MAP, ""]:
        crew = crew_list(raw)
        assert crew.mechanic and crew.adjutant
        assert len(crew.names) == len(set(crew.names)) == 10
        assert len({name.split()[-1] for name in crew.names}) == 10
    assert crew_list("RNAS").adjutant == "Squadron Adjutant"
    assert crew_list("Germany").mechanic == "Monteur"


def test_two_worlds_have_different_people():
    ledgers = []
    for world in ("world-1", "world-2"):
        career = Squadron(world)
        career.dossiers(dossier(0, companion()))
        ledgers.append(companions(career.ledger))
    assert ledgers[0]["A"].personality != ledgers[1]["A"].personality


def test_no_event_changes_a_personality():
    career = at_activation()
    before = companions(career.ledger)
    career.log(mission(2, result="Shot Down"))
    career.claims(claim(2, True))
    career.dossiers(dossier(6, companion(status="Wounded", rank="Captain"), companion("B", "Killed")))
    assert companions(career.ledger) == before


@pytest.mark.parametrize("seed", range(10))
def test_any_import_order_gives_the_same_people_and_familiarity(seed):
    chance = random.Random(seed)
    steps = [("log", (mission(number),)) for number in range(3, 27, 3)]
    steps += [
        ("dossiers", (dossier(
            number,
            *(
                companion(person, chance.choice(["In Service", "Wounded", None]), missions=number)
                for person in "ABC" if chance.random() < 0.7
            ),
            missions=number,
        ),))
        for number in range(0, 28, 3)
    ]

    def result(order: list) -> object:
        career = Squadron(activation=6)
        for method, records in order:
            getattr(career, method)(*records)
        people = companions(career.ledger)
        everyone = [PILOT, *sorted(people)]
        return people, [
            career.known(one, other)
            for index, one in enumerate(everyone) for other in everyone[index + 1:]
        ]

    expected = result(steps)
    chance.shuffle(steps)
    assert result(steps) == expected


def test_familiarity_needs_two_people_of_the_world():
    career = at_activation()
    for pair in (("A", "A"), ("A", "nobody")):
        with pytest.raises(ValueError, match="two different people"):
            familiarity(career.ledger, *pair)


def test_familiarity_bands():
    assert [familiarity_band(value) for value in (0, 19, 20, 59, 60, 100)] == [
        "Barely known", "Barely known", "Acquainted", "Acquainted", "Well known", "Well known",
    ]
