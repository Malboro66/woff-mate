"""The evaluation cases of docs/architecture/rpg-encounters.md. Data is invented."""
from __future__ import annotations

import pytest

from woff.rpg_companions import companions, familiarity
from woff.rpg_condition import Condition, project_condition
from woff.rpg_encounters import (
    ANSWERED,
    BETWEEN_TWO,
    CLOSED,
    ENCOUNTERS,
    EVERYDAY,
    HIGHEST_DRAW,
    IN_A_FIGHT,
    MARKS,
    NEW_COMRADE,
    OPEN,
    SUSPENDED,
    Offer,
    closed_by,
    offers,
    resolve,
)
from woff.rpg_events import FlightRecord
from woff.rpg_formation import companions_in_flight
from woff.rpg_ground_crew import ADJUTANT, MECHANIC
from woff.rpg_traits import held_traits, reconcile_traits

from .rpg_career import (
    PILOT,
    Mess,
    claim,
    companion,
    confirmation,
    day,
    dossier,
    drawn_by_key,
    killed_on,
    mission,
)

NOTHING = (HIGHEST_DRAW, 0, 0)
DOWN = "Shot Down"


class Talks(Mess):
    """A career with encounters. Nothing everyday happens unless a test asks for it."""

    encounters = True

    def __init__(self, scores: dict[str, dict[str, int]] | None = None, **world) -> None:
        super().__init__(scores, **world)
        self.chance: tuple[int, int, int] = NOTHING
        self.readings = 0

    def recorded_at(self) -> str:
        self.readings += 1
        return f"import {self.readings}"

    def draw(self, key: str, count: int, highest: int) -> list[int]:
        if ":encounter:" in key:
            return list(self.chance)
        return [highest] * count if count == 2 else super().draw(key, count, highest)

    def fly(self, number: int, *names: str, squadron: str = "RFC-11-A", historical: tuple[str, ...] = (),
            **values) -> None:
        if names:
            self.evidence.flights[day(number), "10:00", "nieuport 11"] = FlightRecord(
                squadron, tuple((name, name in historical) for name in names))
        self.log(mission(number, **values))

    def offered(self, number: int = 99) -> list[tuple[int, int]]:
        """The day and the number of each offer."""
        return [(self.number(offer.date), offer.encounter) for offer, _ in offers(self.ledger, day(number))]

    @staticmethod
    def number(date: str) -> int:
        return next(number for number in range(400) if day(number) == date)

    def last(self, number: int) -> tuple[Offer, str]:
        return offers(self.ledger, day(number))[-1]

    def answer(self, number: int, choice: int) -> None:
        added = resolve(self.world, self.ledger, self.last(number)[0].key, choice, day(number), "import")
        self.ledger += added
        self.ledger += reconcile_traits(self.world, self.ledger, "import")

    def airmen(self) -> dict[str, str]:
        return {
            known.name: known.created_at for known in companions(self.ledger).values()
            if known.kind == "flight companion"
        }

    def condition(self, number: int) -> tuple[int, int, int]:
        found = project_condition(self.ledger, day(number)).condition
        return found.fatigue, found.morale, found.stress


def career(**scores: dict[str, int]) -> Talks:
    talks = Talks(scores)
    talks.dossiers(dossier(0))
    return talks


def with_dossier(**scores: dict[str, int]) -> Talks:
    talks = Talks(scores)
    talks.dossiers(dossier(0, companion("A")))
    return talks


def hard_landing(**scores: dict[str, int]) -> Talks:
    talks = career(**scores)
    talks.fly(1, result=DOWN)
    return talks


# ── Flight companions ──


@pytest.mark.parametrize(("third", "expected"), [(31, {"Cy Cole": day(31)}), (32, {})])
def test_enc_1_and_2_three_dates_inside_thirty_days(third, expected):
    talks = career()
    for number in (1, 5, third):
        talks.fly(number, "Cy Cole")
    assert talks.airmen() == expected


def test_enc_3_the_letter_of_the_flight_is_not_another_squadron():
    talks = career()
    for number, letter in ((1, "A"), (2, "B"), (3, "A")):
        talks.fly(number, "CY  Cole" if letter == "B" else "Cy Cole", squadron=f"RFC-11-{letter}")
    assert list(talks.airmen()) == ["Cy Cole"]


def test_enc_4_and_5_who_never_becomes_a_companion():
    talks = career()
    for number in range(1, 11):
        talks.fly(number, "Real Pilot", "Twin Name", "twin name", historical=("Real Pilot",))
    assert talks.airmen() == {}


def test_enc_6_a_fifth_man_waits_for_a_place():
    talks = career()
    four = ("Dan Dell", "Cy Cole", "Ben Bell", "Abe Ames")
    for number in (1, 2, 3):
        talks.fly(number, *four)
    for number in (4, 5, 6):
        talks.fly(number, "Eli East")
    assert set(talks.airmen()) == set(four)
    talks.fly(17, "Eli East")  # The four flew 14 days ago, so they are still present.
    assert "Eli East" not in talks.airmen()
    talks.fly(18, "Eli East")
    assert talks.airmen()["Eli East"] == day(18)


def test_a_dossier_opens_no_place_in_the_past():
    talks = career()
    four = ("Dan Dell", "Cy Cole", "Ben Bell", "Abe Ames")
    for number in range(1, 7):
        talks.fly(number, *four, *(("Eli East",) if number > 3 else ()))
    talks.fly(18, *four)
    talks.evidence.names["A"] = "Abe Ames"
    talks.dossiers(dossier(20, companion("A")))
    assert set(talks.airmen()) == set(four)


def test_flights_that_no_longer_count_make_no_companion():
    talks = career()
    for number in (1, 2, 3):
        talks.fly(number, "Cy Cole")
    talks.evidence.flights.clear()
    talks.update()
    assert talks.airmen() == {}
    for number in (4, 5, 6):
        talks.fly(number, "Cy Cole")
    assert talks.airmen() == {"Cy Cole": day(6)}


def test_two_men_with_the_name_of_one_who_flew():
    talks = career()
    talks.fly(1, "Cy Cole")
    talks.evidence.names.update(A="Cy Cole", B="CY COLE", C="Dan Dell")
    [flew] = companions_in_flight(talks.world, talks.evidence, {day(1)}).values()
    assert {"A", "B"} <= flew and "C" not in flew


def test_enc_7_and_29_presence_and_familiarity():
    talks = career()
    for number in (1, 2, 3, 4, 5):
        talks.fly(number, "Cy Cole")
    [person] = [person for person in companions(talks.ledger) if person.startswith("airman:")]
    assert familiarity(talks.ledger, person, PILOT) == 2
    # He hears of what happens for 14 days, and then nothing.
    talks.fly(19, result=DOWN)
    assert [m.kind for m in talks.on(19).memories if m.owner == person] == ["pilot shot down"]
    talks.fly(20, result=DOWN)
    assert len([m for m in talks.on(20).memories if m.owner == person]) == 1
    assert person not in talks.on(20).statuses
    assert talks.on(20).knows(person, PILOT) and not talks.on(20).knows(person, MECHANIC)


def test_a_name_of_the_dossier_is_never_two_people():
    talks = with_dossier()
    talks.evidence.names = {"A": "Cy Cole"}
    for number in (1, 2, 3):
        talks.fly(number, "Cy Cole")
    assert talks.airmen() == {}

    late = career()
    for number in (1, 2, 3, 4):
        late.fly(number, "Cy Cole")
    late.evidence.names = {"A": "Cy Cole"}
    late.dossiers(dossier(6, companion("A")))
    late.fly(7, "Cy Cole")
    [airman] = [known for known in companions(late.ledger).values() if known.kind == "flight companion"]
    assert (airman.created_at, airman.until) == (day(3), day(6))
    assert len(late.current("flown_together")) == 1


def test_who_is_created_does_not_move_with_late_evidence():
    talks = career()
    for number in (3, 4, 5):
        talks.fly(number, "Cy Cole")
    talks.fly(1, "Cy Cole")
    assert talks.airmen() == {"Cy Cole": day(5)}


def test_the_death_of_another_is_remembered_without_a_regard_for_him():
    talks = with_dossier()
    for number in (1, 2, 3):
        talks.fly(number, "Cy Cole")
    killed_on(talks, 5, "A")
    state = talks.on(5)
    [person] = [person for person in state.companions if person.startswith("airman:")]
    assert [(m.kind, m.initial) for m in state.memories if m.owner == person] == [("companion killed", 90)]
    assert state.priority(person) == 50


# ── Offers and answers ──


def test_enc_9_and_10_a_hard_landing():
    talks = hard_landing()
    assert talks.offered() == [(1, 4)]
    before = talks.condition(1)
    talks.answer(1, 1)
    assert talks.on(1).regard(MECHANIC, PILOT) == 59
    assert familiarity(talks.ledger, MECHANIC, PILOT) == 23
    assert talks.condition(1) == (before[0] + 5, before[1], before[2] - 5)
    assert talks.last(1)[1] == ANSWERED
    with pytest.raises(ValueError, match="not open"):
        talks.answer(1, 2)


def test_enc_11_the_exception_of_a_methodical_man():
    talks = hard_landing(**{MECHANIC: {"discipline": 90}})
    talks.answer(1, 2)
    assert talks.on(1).regard(MECHANIC, PILOT) == 52
    assert talks.current("encounter_resolved")[0].facts["own_way"]


def test_enc_12_the_condition_closes_one_answer():
    def marks(encounter: int, **values: int) -> list[str]:
        return [closed_by(encounter, number, Condition(**values)) for number in (1, 2, 3)]

    assert marks(4, fatigue=75) == ["E", "", ""] and marks(4, fatigue=74) == ["", "", ""]
    assert marks(1, stress=75) == ["O", "", ""] and marks(10, morale=24) == ["B", "", ""]


def test_enc_25_the_player_cannot_give_a_closed_answer():
    talks = career()
    for hour in range(6, 14):
        talks.log(mission(1, time=f"{hour:02}:00", result=DOWN))
    assert talks.condition(1)[0] >= 75 and talks.last(1)[0].encounter == 4
    before = list(talks.ledger)
    with pytest.raises(ValueError, match="closed"):
        talks.answer(1, 1)
    assert talks.ledger == before
    talks.answer(1, 3)


def test_enc_13_an_event_waits_for_the_next_encounter():
    talks = with_dossier()
    talks.fly(1, result=DOWN)
    talks.claims(claim(1))
    talks.log(mission(1, result=DOWN), mission(2), confirmation(1, 2))
    assert talks.offered() == [(1, 4)]
    talks.fly(4)
    assert talks.offered() == [(1, 4), (4, 6)]


@pytest.mark.parametrize(("second", "between", "returns"), [
    (30, 25, False), (41, 18, False), (41, 19, True)])
def test_enc_14_and_15_when_an_encounter_returns(second, between, returns):
    talks = hard_landing()
    for index in range(between):
        talks.log(mission(2 + index))
    talks.fly(second, result=DOWN)
    assert ((second, 4) in talks.offered()) is returns
    if returns:
        assert talks.last(second)[0].opening == 2


@pytest.mark.parametrize(("second", "comes"), [(5, False), (6, True), (21, True), (22, False)])
def test_enc_16_and_17_what_he_remembers(second, comes):
    talks = hard_landing()
    talks.answer(1, 3)
    talks.fly(4)
    talks.fly(second)
    assert ((second, 10) in talks.offered()) is comes
    if comes:
        assert talks.last(second)[0].speaker == MECHANIC
        # It comes back once only.
        talks.fly(second + 3)
        assert len(talks.offered()) == 2


def test_enc_18_an_offer_closes_after_fourteen_days():
    talks = hard_landing()
    assert [talks.last(number)[1] for number in (15, 16)] == [OPEN, CLOSED]
    regard = talks.on(16).regard(MECHANIC, PILOT)
    with pytest.raises(ValueError, match="not open"):
        talks.answer(16, 1)
    assert talks.on(16).regard(MECHANIC, PILOT) == regard


def test_enc_19_a_fourth_offer_closes_the_oldest():
    talks = career()
    talks.chance = (0, 3000, 0)
    talks.fly(1, result=DOWN)
    for number in (2, 4, 5, 7, 8, 10):
        talks.fly(number)
    states = [state for _, state in offers(talks.ledger, day(10))]
    assert states == [CLOSED, OPEN, OPEN, OPEN]


def test_enc_20_and_21_a_corrected_result():
    answered, waiting = hard_landing(), hard_landing()
    answered.answer(1, 1)
    for talks in (answered, waiting):
        talks.fly(1, result="Completed")
    assert answered.last(1)[1] == ANSWERED and answered.on(1).regard(MECHANIC, PILOT) == 56
    assert waiting.last(1)[1] == CLOSED


def test_a_closed_offer_never_opens_again():
    talks = hard_landing()
    talks.fly(1, result="Completed")
    talks.fly(1, result=DOWN)
    assert talks.last(1)[1] == CLOSED


@pytest.mark.parametrize(("companion_status", "pilot_status"), [
    ("Killed", "In Service"), ("In Service", "Prisoner of War"),
])
def test_an_offer_closed_by_a_status_never_opens_again(companion_status, pilot_status):
    talks = with_dossier()
    talks.chance = (0, 3000, 0)
    talks.fly(1)
    assert talks.last(1)[0].speaker == "A" and talks.last(1)[1] == OPEN
    talks.dossiers(dossier(4, companion("A", companion_status), status=pilot_status, missions=1))
    assert talks.last(4)[1] == CLOSED
    talks.dossiers(dossier(4, companion("A"), missions=2))
    assert talks.last(4)[1] == CLOSED


def test_a_status_before_the_offer_closes_it_for_good():
    talks = with_dossier()
    talks.chance = (0, 3000, 0)
    talks.fly(5)
    assert talks.last(5)[0].speaker == "A" and talks.last(5)[1] == OPEN
    talks.dossiers(dossier(3, companion("A", "Killed"), missions=1))
    assert talks.last(5)[1] == CLOSED
    talks.dossiers(dossier(3, companion("A"), missions=2))
    assert talks.last(5)[1] == CLOSED


@pytest.mark.parametrize(("companion_status", "pilot_status"), [
    ("On Leave", "In Service"), ("Killed", "In Service"), ("In Service", "Prisoner of War"),
])
def test_a_later_status_before_the_offer_does_not_hide_what_closed_it(companion_status, pilot_status):
    talks = with_dossier()
    talks.chance = (0, 3000, 0)
    talks.fly(5)
    talks.dossiers(dossier(3, companion("A", companion_status), status=pilot_status))
    assert talks.last(5)[1] == CLOSED
    talks.dossiers(dossier(4, companion("A")))
    assert talks.last(5)[1] == CLOSED


def test_a_dossier_with_his_name_closes_the_offer_of_a_flight_companion():
    talks = career()
    for number in (1, 2, 3, 4):
        talks.fly(number, "Cy Cole")
    assert talks.last(4)[1] == OPEN
    talks.evidence.names["A"] = "Cy Cole"
    talks.dossiers(dossier(6, companion("A")))
    assert talks.last(5)[1] == OPEN and talks.last(6)[1] == CLOSED


def test_a_man_answered_before_he_was_known_as_a_real_pilot_speaks_no_more():
    talks = career()
    for number in (1, 2, 3, 4):
        talks.fly(number, "Cy Cole")
    talks.answer(4, 1)
    talks.chance = (0, 3000, 0)
    for number in range(5, 13):
        talks.fly(number, "Cy Cole", historical=("Cy Cole",))
    assert [offer.date for offer, _ in offers(talks.ledger, day(12)) if offer.speaker.startswith("airman:")] == [day(3)]


def test_a_status_that_had_passed_before_the_offer_closes_nothing():
    talks = with_dossier()
    talks.chance = (0, 3000, 0)
    talks.dossiers(dossier(4, companion("A"), missions=2))
    talks.fly(5)
    talks.dossiers(dossier(4, companion("A"), missions=2), dossier(2, companion("A", "On Leave"), missions=1))
    assert talks.last(5)[1] == OPEN


def test_a_corrected_death_does_not_open_the_offer_again():
    talks = hard_landing()
    talks.log(mission(3, result="Pilot died"))
    assert talks.last(3)[1] == CLOSED
    talks.log(mission(3, result="Completed"))
    assert talks.last(3)[1] == CLOSED


@pytest.mark.usefixtures("only_draws")
def test_a_man_who_qualifies_again_speaks_in_a_new_offer():
    talks = career()
    for number in (1, 2, 3, 4):
        talks.fly(number, "Cy Cole")
    first, state = talks.last(4)
    assert (first.encounter, state) == (NEW_COMRADE, OPEN)
    del talks.evidence.flights[day(1), "10:00", "nieuport 11"], talks.evidence.flights[day(2), "10:00", "nieuport 11"]
    talks.update()
    assert talks.last(4)[1] == CLOSED
    for number in (7, 8, 9, 10):
        talks.fly(number, "Cy Cole")
    found = offers(talks.ledger, day(10))
    assert [state for offer, state in found if offer.key == first.key] == [CLOSED]
    assert found[-1][0].encounter == NEW_COMRADE and found[-1][1] == OPEN


def test_enc_32_one_flight_with_the_mark_is_enough():
    talks = career()
    for number in (1, 2, 3):
        talks.fly(number, "Cy Cole")
    talks.fly(4, "Cy Cole", historical=("Cy Cole",))
    assert talks.airmen() == {}


def test_enc_22_ten_answers_make_a_trait():
    talks = career()
    for index in range(10):
        # Everyday life, with all five encounters in turn.
        talks.chance = (0, 9999, 0)
        number = 1 + 45 * index
        for extra in range(20):
            talks.log(mission(number + 3 + extra))
        talks.fly(number + 40, result=DOWN)
        if talks.last(number + 40)[1] == OPEN:
            talks.answer(number + 40, 2 if index % 4 == 3 else 1)
    assert len(talks.current("encounter_resolved")) >= 10
    assert "Good Comrade" in held_traits(talks.ledger)


@pytest.mark.parametrize("status", ["On Leave", "Wounded", "Prisoner of War", "Killed"])
def test_enc_23_nothing_is_offered_to_an_absent_pilot(status):
    talks = career()
    talks.dossiers(dossier(1, status=status))
    talks.fly(2, result=DOWN)
    assert talks.offered() == [] and talks.current("encounter_considered") == []


def test_enc_26_between_two_men():
    talks = career()
    talks.chance = (0, 5000, 0)
    talks.fly(1)
    assert talks.last(1)[0].encounter == BETWEEN_TWO
    talks.answer(1, 1)
    state = talks.on(1)
    assert (state.regard(MECHANIC, PILOT), state.regard(ADJUTANT, PILOT)) == (56, 46)
    assert familiarity(talks.ledger, MECHANIC, PILOT) == 23
    assert familiarity(talks.ledger, ADJUTANT, PILOT) == 20
    # The one who was not supported speaks of it.
    talks.chance = NOTHING
    talks.fly(4)
    talks.fly(7)
    offer = talks.last(7)[0]
    assert (offer.encounter, offer.speaker, offer.opening) == (12, ADJUTANT, 1)


def test_the_mechanic_who_lost_heard_it_himself():
    talks = career(**{ADJUTANT: {"priority": 80}})
    talks.chance = (0, 5000, 0)
    talks.fly(1)
    talks.answer(1, 3)
    assert talks.on(1).regard(ADJUTANT, PILOT) == 53
    talks.chance = NOTHING
    talks.fly(4)
    talks.fly(7)
    offer = talks.last(7)[0]
    assert (offer.encounter, offer.speaker, offer.opening) == (12, MECHANIC, 2)


@pytest.mark.usefixtures("only_draws")
def test_enc_27_a_death_read_after_its_date():
    talks = with_dossier()
    talks.fly(3)
    killed_on(talks, 3, "A")
    assert talks.offered() == []
    talks.fly(5)
    offer = talks.last(5)[0]
    assert (offer.encounter, offer.about, offer.speaker) == (1, "A", ADJUTANT)


@pytest.mark.usefixtures("only_draws")
def test_enc_28_the_speaker_is_known_to_be_dead():
    talks = with_dossier()
    talks.claims(claim(1))
    talks.log(mission(1), mission(2), confirmation(1, 2))
    assert talks.last(2) == (talks.last(2)[0], OPEN) and talks.last(2)[0].speaker == "A"
    killed_on(talks, 4, "A")
    assert talks.last(4)[1] == CLOSED


def test_enc_30_a_wounded_pilot_answers_later():
    talks = hard_landing()
    talks.dossiers(dossier(2, status="Wounded"))
    assert talks.last(2)[1] == SUSPENDED
    with pytest.raises(ValueError, match="not open"):
        talks.answer(2, 1)
    talks.dossiers(dossier(5))
    assert talks.last(5)[1] == OPEN


def test_enc_35_and_36_no_long_silence():
    talks = career()  # The draws bring nothing.
    for number in range(1, 9):
        talks.fly(number)
    # The first date, and then every date after one that was considered in silence.
    assert [number for number, _ in talks.offered()] == [1, 4, 7]


def test_enc_36_the_draw_still_brings_somebody_sooner():
    talks = career()
    talks.chance = (0, 0, 0)
    for number in range(1, 7):
        talks.fly(number)
    assert [number for number, _ in talks.offered()] == [1, 3, 5]


def test_an_offer_does_not_survive_captivity():
    talks = hard_landing()
    talks.dossiers(dossier(2, status="Prisoner of War"), dossier(5))
    assert talks.last(5)[1] == CLOSED


def test_enc_31_who_waits_outside_was_not_in_the_air():
    talks = career()
    names = ("Cy Cole", "Dan Dell")
    for number in (1, 2, 3):
        talks.fly(number, *names)
    talks.fly(5, *names)
    talks.fly(6, "Cy Cole", took_off=3, landed=1, landed_home=True)
    offer = talks.last(6)[0]
    speaker = companions(talks.ledger)[offer.speaker]
    assert (offer.encounter, speaker.name) == (5, "Dan Dell")
    # Without the names of the formation, it is the mechanic.
    other = with_dossier()
    other.fly(1, took_off=3, landed=1, landed_home=True)
    assert (other.last(1)[0].encounter, other.last(1)[0].speaker) == (5, MECHANIC)


@pytest.mark.usefixtures("only_draws")
def test_a_new_comrade_speaks_once():
    talks = career()
    for number in (1, 2, 3):
        talks.fly(number, "Cy Cole", "Dan Dell")
    talks.fly(5, "Cy Cole", "Dan Dell")
    talks.fly(8, "Cy Cole", "Dan Dell")
    talks.fly(11, "Cy Cole", "Dan Dell")
    assert [number for _, number in talks.offered()] == [8, 8]
    assert len({offer.speaker for offer, _ in offers(talks.ledger, day(11))}) == 2


@pytest.mark.parametrize(("draw", "sociable"), [(0, False), (1999, False), (2000, True), (9999, True)])
def test_a_sociable_man_speaks_more_often(draw, sociable):
    talks = Talks({"A": {"sociability": 10}, "B": {"sociability": 90}})
    talks.dossiers(dossier(0, companion("A"), companion("B")))
    talks.chance = (0, 2500, draw)
    talks.fly(1)
    offer = talks.last(1)[0]
    assert (offer.encounter, offer.speaker) == (IN_A_FIGHT, "B" if sociable else "A")


def test_enc_24_the_same_offers_whatever_is_read_again():
    talks = hard_landing()
    talks.fly(4)
    before = list(talks.ledger)
    talks.fly(4)
    talks.fly(1, result=DOWN)
    assert talks.ledger == before
    talks.fly(2)  # Late evidence inserts nothing in the past.
    assert [event.effective_at for event in talks.current("encounter_considered")] == [day(1), day(4)]


def test_the_table_of_the_encounters():
    assert list(ENCOUNTERS) == list(range(1, 28)) and EVERYDAY == (16, 17, 18, 19, 20)
    for encounter in ENCOUNTERS.values():
        assert sum(bool(answer.mark) for answer in encounter.answers) <= 1
        assert {answer.mark for answer in encounter.answers} <= {"", *MARKS}
        for answer in encounter.answers:
            assert abs(answer.regard) <= 8
            assert max(map(abs, (answer.fatigue, answer.morale, answer.stress))) <= 10
        assert all(abs(regard) <= 8 for regard in encounter.exception.values())
    assert {number for number, one in ENCOUNTERS.items() if any(answer.squadron for answer in one.answers)} == {
        21, 25, 26, 27}


@pytest.mark.parametrize("seed", range(6))
def test_a_long_career_never_breaks_a_rule(seed):
    talks = Talks()
    talks.draw = lambda key, count, highest: drawn_by_key(f"{seed} {key}", count, highest)
    talks.dossiers(dossier(0, companion("A")))
    for index in range(1, 41):
        number = index * 2
        talks.fly(number, *(("Cy Cole", "Dan Dell") if index % 3 else ("Eli East",)),
                  result=DOWN if index % 9 == 0 else "Completed", took_off=3, landed=3 - (index % 7 == 0),
                  landed_home=True)
        if index % 2 and talks.offered() and talks.last(number)[1] == OPEN:
            talks.answer(number, 2)
    found = offers(talks.ledger, day(80))
    dates = [offer.date for offer, _ in found]
    assert len(found) >= 5 and dates == sorted(set(dates))
    assert sum(state == OPEN for _, state in found) <= 3
