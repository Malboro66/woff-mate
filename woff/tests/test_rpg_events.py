"""Cases ``EVT`` of docs/architecture/rpg-events.md. All data is invented."""
from __future__ import annotations

import random
from dataclasses import replace

import pytest

from woff import rpg_events
from woff.parsers import dossier_parser
from woff.rpg_events import (
    ClaimRecord,
    CompanionRecord,
    ConfirmationRecord,
    DossierRecord,
    Event,
    Evidence,
    MissionRecord,
    World,
    current_events,
    derive,
    event_key,
    latest_revisions,
    reconcile,
)
from woff.rpg_ranks import RANK_ORDER, is_promotion

PILOT = "career-1"


def day(number: int) -> str:
    return f"1916-09-{number + 1:02d}"


def mission(number: int, time: str = "10:00", **values) -> MissionRecord:
    values = {"raw_type": "Offensive Patrol", "result": "Completed", **values}
    return MissionRecord(day(number), time, "Nieuport 11", **values)


def claim(number: int, confirmed: bool | None = None, enemy: str = "Fokker E.III") -> ClaimRecord:
    return ClaimRecord(day(number), "10:00", "Nieuport 11", enemy, confirmed)


def confirmation(mission_day: int, number: int) -> ConfirmationRecord:
    return ConfirmationRecord(
        day(mission_day), "10:00", "Nieuport 11", "Fokker E.III", day(number), "18:00"
    )


def dossier(number: int, *companions: CompanionRecord, **values) -> DossierRecord:
    values = {"status": "In Service", **values}
    return DossierRecord(day(number), companions=companions, **values)


def companion(
    person: str = "A", status: str | None = "In Service", **values
) -> CompanionRecord:
    return CompanionRecord(person, status, **values)


class Career:
    """One career whose ledger is updated by hand after each reading."""

    def __init__(self, world_id: str = "world-1", activation: int = 0, seed: int = 1) -> None:
        self.world = World(world_id, PILOT, day(activation))
        self.evidence = Evidence()
        self.ledger: list[Event] = []
        self.random = random.Random(seed)

    def draw(self, key: str, count: int, highest: int) -> list[int]:
        return [self.random.randint(0, highest) for _ in range(count)]

    def update(self) -> list[Event]:
        added = reconcile(
            self.world, self.ledger, derive(self.world, self.evidence), self.draw, "import"
        )
        self.ledger += added
        return added

    def log(self, *records: MissionRecord | ConfirmationRecord) -> list[Event]:
        self.evidence.read_log(
            [item for item in records if isinstance(item, MissionRecord)],
            [item for item in records if isinstance(item, ConfirmationRecord)],
        )
        return self.update()

    def claims(self, *records: ClaimRecord) -> list[Event]:
        self.evidence.read_claims(records)
        return self.update()

    def dossiers(self, *records: DossierRecord) -> list[Event]:
        for record in records:
            self.evidence.add_dossier(record)
        return self.update()

    def current(self, event_type: str) -> list[Event]:
        return [event for event in current_events(self.ledger) if event.event_type == event_type]

    def decisions(self) -> list[tuple]:
        return [
            (event.key_parts[-1], event.facts["decision"], event.effective_at)
            for event in self.current("claim_decided")
        ]

    def changes(self, person: str, event_type: str = "status_changed") -> list[tuple]:
        return [
            (event.effective_at, event.facts["before"], event.facts["after"])
            for event in self.current(event_type)
            if event.key_parts[0] == person.casefold()
        ]

    def together(self, *people: str) -> list[tuple]:
        pair = tuple(sorted(person.casefold() for person in people))
        return [
            (*event.key_parts[2:], event.facts["days"])
            for event in self.current("days_together")
            if event.key_parts[:2] == pair
        ]

    def shared(self) -> list[tuple]:
        return [
            (*event.key_parts, event.facts["missions"])
            for event in self.current("shared_missions")
        ]


def test_evt_02_a_type_that_gains_a_name_revises_the_mission(monkeypatch):
    career = Career()
    career.log(mission(3, raw_type="Kite Patrol"))
    [first] = career.current("mission_flown")
    assert first.facts["task"] == "unknown"

    monkeypatch.setitem(rpg_events.MISSION_TYPE_MAP, "kite patrol", "Kite Patrol")
    [second] = career.update()
    assert second.event_key == first.event_key
    assert (second.revision, second.facts["task"]) == (2, "Kite Patrol")
    assert second.facts["draws"] == first.facts["draws"]


def test_evt_03_a_corrected_result_keeps_the_stored_draws():
    career = Career()
    career.log(mission(3))
    [first] = career.current("mission_flown")
    [second] = career.log(mission(3, result="Forced Landing"))
    assert (second.revision, second.facts["result"]) == (2, "Forced Landing")
    assert second.facts["draws"] == first.facts["draws"]
    assert second.causal_parent_ids == (first.event_id,)
    assert career.current("mission_flown") == [second]
    assert first in career.ledger


def test_evt_05_06_equal_claims_have_their_own_decisions():
    career = Career()
    career.log(mission(3))
    career.claims(claim(3, True), claim(3, False), claim(3, enemy="Aviatik C.I"))
    assert len(career.current("claim_submitted")) == 3
    assert career.decisions() == [(1, "confirmed", day(3)), (2, "rejected", day(3))]


def test_evt_07_08_a_rejection_keeps_the_date_when_it_was_first_read():
    career = Career()
    career.log(mission(3), mission(12))
    career.claims(claim(3, False))
    assert career.decisions() == [(1, "rejected", day(12))]
    assert career.current("claim_decided")[0].event_origin == "Deduction"

    career.log(mission(3), mission(12), mission(20))
    assert career.claims(claim(3, False)) == []
    assert career.decisions() == [(1, "rejected", day(12))]

    [withdrawn] = career.log(mission(3), confirmation(3, 21))
    assert (withdrawn.event_type, withdrawn.withdrawn) == ("claim_decided", True)
    assert career.decisions() == []


def test_evt_09_the_confirmation_record_dates_the_decision():
    career = Career()
    career.claims(claim(3, True))
    career.log(mission(3), confirmation(3, 5))
    assert career.decisions() == [(1, "confirmed", day(5))]
    [event] = career.current("claim_decided")
    assert (event.effective_time, event.event_origin) == ("18:00", "WoFF")


def test_a_confirmation_decides_a_claim_that_pilotclaims_left_open():
    career = Career()
    career.claims(claim(3), claim(3), claim(3, True))
    career.log(mission(3), confirmation(3, 5), confirmation(3, 6))
    assert career.decisions() == [(3, "confirmed", day(5)), (1, "confirmed", day(6))]


def test_evt_10_11_a_late_dossier_divides_the_days_together():
    career = Career()
    career.dossiers(dossier(0, companion()), dossier(10, companion()))
    assert career.together(PILOT, "A") == [(day(0), day(10), 10)]

    added = career.dossiers(dossier(4, companion()))
    assert [event.key_parts for event in added if event.withdrawn and "a" in event.key_parts
            and PILOT in event.key_parts] == [("a", PILOT, day(0), day(10))]
    assert career.together(PILOT, "A") == [(day(0), day(4), 4), (day(4), day(10), 6)]


def test_evt_12_a_late_dossier_moves_a_change_to_its_date():
    career = Career()
    career.dossiers(dossier(0, companion()), dossier(10, companion(status="Wounded")))
    assert career.changes("A")[1:] == [(day(10), "in service", "wounded")]
    career.dossiers(dossier(6, companion(status="In Hospital")))
    assert career.changes("A")[1:] == [(day(6), "in service", "wounded")]


def test_evt_13_a_late_dossier_moves_the_creation_and_keeps_the_draws():
    career = Career()
    career.dossiers(dossier(10, companion()))
    [first] = [event for event in career.current("character_created") if event.key_parts == ("a",)]
    career.dossiers(dossier(4, companion()))
    [second] = [event for event in career.current("character_created") if event.key_parts == ("a",)]
    assert (first.effective_at, second.effective_at) == (day(10), day(4))
    assert second.revision == 2
    assert second.facts["draws"] == first.facts["draws"]
    assert len(first.facts["draws"]) == 12


def test_evt_14_only_missions_after_activation_count():
    career = Career(activation=5)
    career.log(mission(4), mission(5), confirmation(5, 7), mission(6))
    career.claims(claim(5, True))
    assert [event.effective_at for event in career.current("mission_flown")] == [day(6)]
    assert career.current("claim_submitted") == career.current("claim_decided") == []


def test_evt_15_29_a_record_that_disappears_withdraws_nothing():
    career = Career()
    career.log(mission(3), mission(4, "10:00"))
    career.claims(claim(3, False), claim(3, False))
    career.claims(claim(3, False))
    career.log(mission(4, "10:05"))
    assert [event.key_parts[:2] for event in career.current("mission_flown")] == [
        (day(3), "10:00"), (day(4), "10:00"), (day(4), "10:05"),
    ]
    assert len(career.current("claim_submitted")) == 2
    assert not any(event.withdrawn for event in career.ledger)


def test_a_reading_that_states_less_denies_nothing():
    career = Career()
    career.log(mission(3))
    career.claims(claim(3, True))
    career.claims(claim(3, None))
    assert career.decisions() == [(1, "confirmed", day(3))]
    assert career.log(mission(3, raw_type="", result="")) == []
    assert career.log(mission(3, raw_type=" ", result="Unknown")) == []
    career.claims(claim(3, False))
    assert career.decisions() == [(1, "rejected", day(3))]


@pytest.mark.parametrize("result", ["", " ", "Unknown"])
def test_a_result_that_is_not_stated_is_unknown(result):
    career = Career()
    career.log(mission(3, result=result))
    assert career.current("mission_flown")[0].facts["result"] == "unknown"


def test_a_direct_date_replaces_the_deduced_one_even_when_equal():
    career = Career()
    career.log(mission(3), mission(5))
    career.claims(claim(3, True))
    [added] = career.log(mission(3), replace(confirmation(3, 5), time=""))
    assert (added.revision, added.event_origin) == (2, "WoFF")


def test_the_source_evidence_names_only_dossiers_that_exist():
    career = Career(activation=5)
    career.dossiers(dossier(2, companion(), rank="Captain"), dossier(9, companion()))
    named = {
        source[1] for event in career.ledger for source in event.source_evidence
        if source[0] == "Dossier"
    }
    assert named == {day(2), day(9)}
    [baseline] = career.current("rank_changed")
    assert (baseline.effective_at, baseline.source_evidence) == (day(5), (("Dossier", day(2)),))
    assert career.together(PILOT, rpg_events.GROUND_CREW[0]) == [(day(5), day(9), 4)]
    crew = [event for event in career.current("days_together")
            if set(event.key_parts[:2]) == set(rpg_events.GROUND_CREW)]
    assert [event.source_evidence for event in crew] == [(("Dossier", day(9)),)]


def test_evt_16_a_mission_without_time_needs_to_be_the_only_one():
    career = Career()
    career.log(mission(3, ""))
    assert len(career.current("mission_flown")) == 1
    career.log(mission(3, ""), mission(3, "10:00"))
    assert [event.key_parts[1] for event in career.current("mission_flown")] == ["10:00"]
    assert len(career.evidence.missions) == 2


def test_evt_17_two_worlds_share_no_event():
    careers = Career("world-1"), Career("world-2")
    for career in careers:
        career.dossiers(dossier(0, companion()), dossier(5, companion()))
        career.log(mission(3), confirmation(3, 4))
        career.claims(claim(3, True))
    first, second = ({event.event_id for event in career.ledger} for career in careers)
    assert first and first.isdisjoint(second)
    with pytest.raises(ValueError, match="another Campaign World"):
        reconcile(careers[0].world, careers[1].ledger, [], careers[0].draw)


def test_evt_21_the_confirmation_goes_to_the_claim_stated_as_confirmed():
    career = Career()
    career.log(mission(3), confirmation(3, 5))
    career.claims(claim(3, False), claim(3, True))
    assert career.decisions() == [(2, "confirmed", day(5)), (1, "rejected", day(5))]


def test_evt_24_days_and_shared_missions_use_different_dossiers():
    career = Career()
    career.log(*(mission(number) for number in (2, 4, 7)))
    career.dossiers(
        dossier(0, companion(missions=10)), dossier(5, companion()),
        dossier(10, companion(missions=12)),
    )
    assert career.together(PILOT, "A") == [(day(0), day(5), 5), (day(5), day(10), 5)]
    assert career.shared() == [("a", day(0), day(10), 2)]


def test_shared_missions_need_service_between_and_never_exceed_the_flights():
    career = Career()
    career.log(mission(2))
    career.dossiers(dossier(0, companion(missions=10)), dossier(10, companion(missions=30)))
    assert career.shared() == [("a", day(0), day(10), 1)]
    career.dossiers(dossier(5, companion(status="Wounded")))
    assert career.shared() == []


def test_shared_missions_need_a_count_from_activation_onward():
    career = Career(activation=3)
    career.log(mission(5), mission(9))
    career.dossiers(dossier(0, companion(missions=1)), dossier(6, companion(missions=5)))
    assert career.together(PILOT, "A") == [(day(3), day(6), 3)]
    assert career.shared() == []
    career.dossiers(dossier(10, companion(missions=8)))
    assert career.shared() == [("a", day(6), day(10), 1)]


def test_evt_25_a_revised_mission_does_not_revise_its_claim():
    career = Career()
    career.log(mission(3))
    career.claims(claim(3))
    added = career.log(mission(3, damaged=True))
    assert [event.event_type for event in added] == ["mission_flown"]
    [submitted] = career.current("claim_submitted")
    assert submitted.facts["mission"] == added[0].event_key


def test_evt_26_the_baseline_is_the_first_known_value():
    career = Career(activation=2)
    career.dossiers(
        dossier(0, companion("B", "Wounded")), dossier(1, companion("B")),
        dossier(3, companion("B", "Killed")),
    )
    assert career.changes("B") == [
        (day(2), "unknown", "in service"), (day(3), "in service", "killed"),
    ]


def test_a_value_first_known_after_activation_has_the_date_of_its_dossier():
    career = Career()
    career.dossiers(dossier(4, companion(status=None)), dossier(6, companion()))
    assert career.changes("A") == [(day(6), "unknown", "in service")]


def test_evt_27_30_days_need_both_in_service_and_ground_crew_always_are():
    career = Career()
    career.dossiers(dossier(0, companion()), dossier(10, companion(status="Wounded")))
    assert career.together(PILOT, "A") == []

    career = Career()
    career.dossiers(dossier(5, status=None), dossier(10, status=None))
    assert career.together(*rpg_events.GROUND_CREW) == [
        (day(0), day(5), 5), (day(5), day(10), 5),
    ]
    assert career.together(PILOT, rpg_events.GROUND_CREW[0]) == []


def test_evt_28_an_ambiguous_mission_has_no_event_until_the_doubt_ends():
    career = Career()
    assert not [event for event in career.log(mission(3), mission(3, damaged=True))
                if event.event_type == "mission_flown"]
    assert len(next(iter(career.evidence.missions.values()))) == 2
    [event] = career.log(mission(3))
    assert (event.event_type, event.revision) == ("mission_flown", 1)


def test_a_withdrawn_event_returns_with_its_draws():
    career = Career()
    career.log(mission(3))
    [first] = career.current("mission_flown")
    career.log(mission(3), mission(3, damaged=True))
    assert career.current("mission_flown") == []
    [again] = career.log(mission(3))
    assert again.revision == 3
    assert again.facts == first.facts


def test_dossiers_of_one_date_use_the_one_with_most_missions():
    career = Career()
    career.dossiers(
        dossier(4, missions=7, status="Wounded"), dossier(4, missions=6, status="In Service")
    )
    assert career.changes(PILOT) == [(day(4), "unknown", "wounded")]
    career.dossiers(dossier(4, missions=7, status="On Leave"))
    assert career.changes(PILOT) == []


def test_rank_changes_say_whether_they_are_promotions():
    career = Career()
    career.dossiers(
        dossier(0, rank="Sergeant"), dossier(2, rank="2nd Lieutenant"),
        dossier(4, rank="Wing Commander"),
    )
    assert [event.facts["promotion"] for event in career.current("rank_changed")] == [
        False, True, False,
    ]


def test_order_inside_one_date():
    career = Career()
    career.dossiers(dossier(0, rank="Captain"), dossier(3, companion(), status="Wounded"))
    career.log(mission(3), mission(3, ""), mission(2), confirmation(3, 3))
    career.claims(claim(3, True))
    career.dossiers(dossier(3, companion(), status="Wounded", rank="Major"))
    assert [event.event_type for event in current_events(career.ledger)][:3] == [
        "world_started", "character_created", "character_created",
    ]
    assert [event.event_type for event in current_events(career.ledger)
            if event.effective_at == day(3)] == [
        "character_created", "mission_flown", "claim_submitted", "claim_decided",
        "days_together", "rank_changed", "status_changed", "status_changed",
    ]


def test_encounters_and_traits_are_not_withdrawn_by_the_evidence():
    career = Career()
    career.log(mission(3))
    [flown] = career.current("mission_flown")
    encounter = replace(flown, event_type="encounter_resolved", event_key="e", event_id="e1")
    career.ledger.append(encounter)
    assert career.update() == []


def test_keys_ignore_case_spaces_and_unicode_form():
    decomposed, composed = " Rumpler Tau\u0308be ", "RUMPLER TA\u00dcBE"
    assert event_key("w", "claim_submitted", (decomposed, 1)) == event_key(
        "w", "claim_submitted", (composed, 1)
    )
    assert event_key("w", "claim_submitted", (composed, 1)) != event_key(
        "w", "claim_submitted", (composed, 2)
    )


def test_draws_outside_their_range_are_refused():
    career = Career()
    with pytest.raises(ValueError, match="draws"):
        reconcile(career.world, [], derive(career.world, career.evidence), lambda *_: [51] * 12)


@pytest.mark.parametrize("seed", range(20))
def test_any_import_order_gives_the_same_events(seed):
    """The rules side of case 19: draws and first observed dates are given by key."""
    chance = random.Random(seed)
    missions = [mission(n, damaged=chance.random() < 0.3) for n in range(1, 25, 2)]
    steps = [("log", (item,)) for item in missions]
    steps += [
        ("claims", (claim(3, True), claim(3, chance.choice([None, True])))),
        ("claims", (claim(7, None),)),
        ("log", (confirmation(3, 9),)),
        ("log", (confirmation(7, 12),)),
    ]
    steps += [
        ("dossiers", (dossier(
            n,
            companion("A", chance.choice(["In Service", "In Service", "Wounded"]), missions=n),
            companion("B", chance.choice([None, "In Service"]), rank="Sergent"),
            status=chance.choice(["In Service", "In Service", "On Leave", None]),
            missions=n, rank=chance.choice(["Lieutenant", "Captain"]),
        ),))
        for n in range(0, 26, 3)
    ]

    def result(order: list) -> list[tuple]:
        career = Career(activation=2)
        career.draw = lambda key, count, highest: [int(key[-6:], 16) % (highest + 1)] * count
        for group in [(day(3), "10:00", "nieuport 11", "fokker e.iii")]:
            for number in (1, 2):
                career.evidence.first_observed[group, number, True] = day(9)
        for method, records in order:
            getattr(career, method)(*records)
        assert career.update() == []
        assert len({event.event_id for event in career.ledger}) == len(career.ledger)
        assert len(latest_revisions(career.ledger)) <= len(career.ledger)
        return [
            (event.event_key, event.effective_at, event.effective_time, event.payload)
            for event in current_events(career.ledger)
        ]

    expected = result(steps)
    assert expected == result(steps[::-1])
    chance.shuffle(steps)
    assert expected == result(steps)


# ── Ranks ─────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("service", "tokens"),
    [
        ("British RFC and RAF", dossier_parser._GB_GENERAL_PILOT_RANKS),
        ("British RNAS", dossier_parser._GB_NAVAL_PILOT_RANKS),
        ("French", dossier_parser._FR_PILOT_RANKS),
        ("German", dossier_parser._DE_PILOT_RANKS),
        ("German naval", dossier_parser._DE_NAVAL_PILOT_RANKS),
        ("American", dossier_parser._US_PILOT_RANKS),
    ],
)
def test_every_rank_that_the_parser_recognizes_has_a_place(service, tokens):
    assert {rank for ranks in RANK_ORDER[service] for rank in ranks} == tokens


def test_the_rank_lists_never_contradict_each_other():
    ranks = {rank for order in RANK_ORDER.values() for group in order for rank in group}
    assert not [
        (one, other) for one in ranks for other in ranks
        if is_promotion(one, other) and is_promotion(other, one)
    ]


@pytest.mark.parametrize(
    ("before", "after", "expected"),
    [
        ("Leutnant", "Oberleutnant", True),
        ("Vizefeldwebel", "Feldwebel", True),
        (" sergent ", "ADJUTANT", True),
        ("Captain", "Lieutenant", False),
        ("Captain", "Captain", False),
        ("Hauptmann", "Rittmeister", False),
        ("Oberleutnant", "Rittmeister", True),
        ("Flight Lieutenant", "Captain", False),
        ("Major", "Lieutenant Colonel", False),
        ("unknown", "Captain", False),
    ],
)
def test_promotions(before, after, expected):
    assert is_promotion(before, after) is expected
