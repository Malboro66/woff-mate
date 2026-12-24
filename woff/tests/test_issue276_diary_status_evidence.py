"""Issue #276: diary entries follow explicit status evidence, also from a partial roster."""

from __future__ import annotations

import pytest

from ..campaign_engine import CampaignEngine, DossierWingmanState
from ..narrative_generator import NarrativeGenerator
from .test_issue96_observed_partial_roster import _bytes

pytestmark = pytest.mark.usefixtures("no_arrival_entry")


def _events(old: str, new: str) -> list[str]:
    def member(status: str) -> dict[str, DossierWingmanState]:
        return {"b": DossierWingmanState("Blair", "Baker", status, wingman_id="b")}

    return [event for event, _ in CampaignEngine._wingman_events(member(old), member(new))]


@pytest.mark.parametrize("status", ["Deceased", "Dead", "KIA"])
def test_every_known_death_status_is_a_death(status: str) -> None:
    assert _events("In Service", status) == ["kia"]
    assert _events("Wounded", status) == ["kia"]


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("Wounded", "In Hospital"), ("In Hospital", "Wounded"),
        ("Lightly Wounded", "Seriously Wounded"), ("Dead", "Deceased"),
        ("", "Wounded"), ("", "Deceased"), ("In Service", ""), ("In Service", "Leave"),
    ],
)
def test_no_event_without_a_change_between_known_groups(old: str, new: str) -> None:
    assert _events(old, new) == []


def test_pilot_moved_to_hospital_is_not_wounded_again() -> None:
    generate = NarrativeGenerator().generate_life_event
    assert "searing pain" in (generate("Wounded", "In Service", "Captain", "Captain") or "")
    assert generate("In Hospital", "Wounded", "Captain", "Captain") is None


def _diary(db) -> list[str]:
    return [row[0] for row in db._get_conn().execute(
        "SELECT narrative FROM diary_entries ORDER BY rowid"
    )]


def _import(processor, path, **values) -> None:
    path.write_bytes(_bytes(**values))
    assert processor.process(str(path), "modified").acknowledged_generation is not None


def test_partial_dossier_reports_wound_and_death_once(dossier_runtime) -> None:
    db, processor, path = dossier_runtime
    _import(processor, path, day=10)
    assert _diary(db) == []
    _import(processor, path, day=11, second_status="Wounded")
    _import(processor, path, day=12, second_status="In Hospital")
    _import(processor, path, day=13, second_status="In Hospital")
    texts = _diary(db)
    assert len(texts) == 1 and "Blair Baker" in texts[0] and "wounded" in texts[0]
    _import(processor, path, day=14, second_status="Deceased")
    _import(processor, path, day=15, second_status="Deceased")
    texts = _diary(db)
    assert len(texts) == 2 and "Blair Baker" in texts[1] and "died" in texts[1]


def test_partial_dossier_ignores_absence_return_and_first_known_status(
    dossier_runtime,
) -> None:
    db, processor, path = dossier_runtime
    _import(processor, path, day=10, second_pilot=False)
    _import(processor, path, day=11, second_status="Deceased")
    _import(processor, path, day=12, second_pilot=False)
    _import(processor, path, day=13, second_status="Deceased")
    assert _diary(db) == []


def test_death_found_after_an_absence_is_still_reported(dossier_runtime) -> None:
    db, processor, path = dossier_runtime
    _import(processor, path, day=10)
    _import(processor, path, day=11, second_pilot=False)
    assert _diary(db) == []
    _import(processor, path, day=12, second_status="Deceased")
    assert len(_diary(db)) == 1


def test_companion_text_does_not_invent_the_cause() -> None:
    generate = NarrativeGenerator().generate_wingman_event
    texts = [generate("Blair Baker", event) or "" for event in ("kia", "wounded")]
    for invented in ("shot down", "enemy", "in combat", "hospital", "pilot"):
        assert all(invented not in text for text in texts)


def test_mission_without_recorded_contact_is_not_called_uneventful() -> None:
    text = NarrativeGenerator().generate("Synthetic Tester", {
        "date": "1917-04-06", "missionType": "Patrol", "aircraft": "Synthetic",
        "result": "Completed", "enemyContacts": 0, "claimsCount": 0,
        "woundsReceived": 0, "damageReceived": 0,
    })
    assert "uneventful" not in text and "peaceful" not in text
    assert "I landed safely at base" in text
