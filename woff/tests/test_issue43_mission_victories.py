"""Issue #43: a mission diary names the enemy aircraft claimed in that mission."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from ..ingestion.outcome import ProcessingStatus
from ..narrative_generator import NarrativeGenerator
from .test_issue146_mission_diary_atomicity import Campaign

ALBATROS = "Albatros D.III"


def _claim(
    day: int,
    enemy: str = ALBATROS,
    *,
    time: str = "10;30",
    aircraft: str = "SE.5a",
    status: str = "Confirmed",
) -> str:
    # Synthetic row in the observed layout: fields 0-8 repeat the mission.
    return (
        f"{day};4;1917;{time};Arras;Filescamp;OP;{aircraft};1;{enemy};"
        f"Seen to fall. Witnessed by: Nobody Status : {status};Albatros\n"
    )


class ClaimCampaign(Campaign):
    def import_claims(self, *records: str) -> None:
        path = self.root / "Pilot1Claims.txt"
        path.write_text(f"{len(records)}\n" + "".join(records), encoding="cp1252")
        outcome = self.processor.process(str(path), "modified")
        assert outcome.status is ProcessingStatus.SUCCESS

    def import_missions(self, *days: int) -> None:
        assert self.import_log(*days).status is ProcessingStatus.SUCCESS

    def change(self, statement: str) -> None:
        """Change stored data from another connection, as the editor does."""
        connection = sqlite3.connect(self.database_path)
        try:
            with connection:
                connection.execute(statement)
        finally:
            connection.close()

    def texts(self) -> dict[int, str]:
        return dict(self.rows(
            "SELECT CAST(substr(m.date, 9) AS INTEGER), d.narrative "
            "FROM diary_entries d JOIN missions m ON m.id = d.missionId"
        ))

    def links(self) -> list[tuple]:
        return self.rows(
            "SELECT v.enemyType, m.date FROM victories v "
            "LEFT JOIN missions m ON m.id = v.missionId ORDER BY v.enemyType"
        )


@pytest.fixture
def campaign(tmp_path: Path) -> Iterator[ClaimCampaign]:
    instance = ClaimCampaign(tmp_path)
    try:
        yield instance
    finally:
        instance.database.close()


@pytest.mark.parametrize("claims_first", [True, False])
def test_claim_names_the_aircraft_in_either_import_order(
    campaign: ClaimCampaign, claims_first: bool
) -> None:
    if claims_first:
        campaign.import_claims(_claim(6))
        campaign.import_missions(5, 6)
    else:
        campaign.import_missions(5, 6)
        campaign.import_claims(_claim(6))

    texts = campaign.texts()
    assert f"I submitted a claim for an enemy {ALBATROS}." in texts[6]
    assert "uneventful" not in texts[6]
    assert "claim" not in texts[5] and "uneventful" not in texts[5]
    assert campaign.links() == [(ALBATROS, "1917-04-06")]


def test_several_claims_are_listed_once_and_survive_reimport(
    campaign: ClaimCampaign,
) -> None:
    campaign.import_missions(6)
    campaign.import_claims(_claim(6), _claim(6, "Fokker Dr.I"))
    texts, links = campaign.texts(), campaign.links()
    assert (
        "I submitted claims for 2 enemy aircraft: 1 Albatros D.III and 1 Fokker Dr.I."
        in texts[6]
    )
    campaign.import_claims(_claim(6), _claim(6, "Fokker Dr.I"))
    campaign.import_missions(6)
    campaign.restart()
    campaign.import_missions(6)
    campaign.import_claims(_claim(6), _claim(6, "Fokker Dr.I"))
    assert campaign.texts() == texts
    assert campaign.links() == links
    assert campaign.diaries() == [(6, 1)]


@pytest.mark.parametrize("other", [{"time": "15;10"}, {"aircraft": "Sopwith Pup"}])
def test_same_day_claim_of_another_mission_is_left_out(
    campaign: ClaimCampaign, other: dict
) -> None:
    campaign.import_missions(6)
    before = campaign.texts()
    campaign.import_claims(_claim(6, **other))
    assert campaign.texts() == before
    assert campaign.links() == [(ALBATROS, None)]


def test_claim_matching_two_missions_stays_unlinked(campaign: ClaimCampaign) -> None:
    campaign.import_missions(6)
    campaign.change(
        "INSERT INTO missions (id, pilotId, date, time, missionType, aircraft) "
        "SELECT 'twin', pilotId, date, time, 'Other type', aircraft FROM missions"
    )
    campaign.import_claims(_claim(6))
    assert campaign.links() == [(ALBATROS, None)]


def test_rejected_claim_is_never_told_as_a_kill(campaign: ClaimCampaign) -> None:
    campaign.import_missions(6)
    campaign.import_claims(_claim(6, status="Rejected"))
    text = campaign.texts()[6]
    assert f"I submitted a claim for an enemy {ALBATROS}." in text
    assert "shoot" not in text and "confirmed" not in text.lower()
    assert campaign.rows("SELECT confirmed FROM victories") == [(0,)]


def test_reimport_settles_a_rejected_claim_stored_without_a_decision(
    campaign: ClaimCampaign,
) -> None:
    """Earlier versions stored ``Status : Rejected`` as an unknown decision."""
    campaign.import_missions(6)
    campaign.import_claims(_claim(6, status="Rejected"))
    campaign.change("UPDATE victories SET confirmed=NULL")
    campaign.import_claims(_claim(6, status="Rejected"))
    assert campaign.rows("SELECT confirmed FROM victories") == [(0,)]


@pytest.mark.parametrize("change", [
    "UPDATE diary_entries SET narrative='My own words.'",
    "DELETE FROM diary_entries",
])
def test_late_claim_keeps_edited_and_deleted_entries(
    campaign: ClaimCampaign, change: str
) -> None:
    campaign.import_missions(6)
    campaign.change(change)
    before = campaign.texts()
    campaign.import_claims(_claim(6))
    assert campaign.texts() == before
    assert campaign.links() == [(ALBATROS, "1917-04-06")]


def test_failed_refresh_rolls_the_claims_back(
    campaign: ClaimCampaign, monkeypatch: pytest.MonkeyPatch
) -> None:
    campaign.import_missions(6)
    before = campaign.texts()

    def fail(*_args: object) -> bool:
        raise RuntimeError("injected failure")

    monkeypatch.setattr(campaign.database, "replace_mission_diary_text", fail)
    path = campaign.root / "Pilot1Claims.txt"
    path.write_text("1\n" + _claim(6), encoding="cp1252")
    outcome = campaign.processor.process(str(path), "modified")
    assert outcome.status is not ProcessingStatus.SUCCESS
    assert campaign.links() == [] and campaign.texts() == before


@pytest.mark.parametrize(("types", "expected"), [
    ([""], "I submitted a claim for an enemy aircraft."),
    (["", ""], "I submitted claims for 2 enemy aircraft."),
    ([ALBATROS, ALBATROS], "claims for 2 enemy aircraft: 2 Albatros D.III."),
    ([ALBATROS, ""], "2 enemy aircraft: 1 Albatros D.III and 1 of unknown type."),
    (["A", "B", "C"], "3 enemy aircraft: 1 A, 1 B and 1 C."),
])
def test_claim_sentences(types: list[str], expected: str) -> None:
    text = NarrativeGenerator().generate(
        "Fictional Aviator", {"victories": [{"enemyType": name} for name in types]}
    )
    assert expected in text
