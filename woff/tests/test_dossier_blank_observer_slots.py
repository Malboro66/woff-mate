"""Exact blank observer template from a real single-seat squadron Dossier.

A German scout career declared no detailed observers, but ten observer slots held
the same 32-field template without rank, names or status instead of ``N/A``.
Only that literal template is vacancy evidence. All people here are synthetic.
"""
from __future__ import annotations

import pytest

from ..ingestion.outcome import ProcessingStatus
from ..parsers.dossier_parser import DossierValidationStatus, WoFFDossierParser
from .test_dossier_parser import _encode_dossier
from .test_dossier_transactions import dossier_runtime  # noqa: F401
from .test_issue96_observed_partial_roster import _member, _physical_lines

pytestmark = pytest.mark.usefixtures("no_arrival_entry")

BLANK: str = ";;;0;0;;0;0;0;0;0;0;0;0;0;0;;;;;0;0;0;0;;;;;;;;"


def _scout_dossier(changes: dict[int, str] | None = None) -> bytes:
    lines = _physical_lines(second_pilot=False)
    lines[1], lines[2], lines[3] = "Germany", "Jasta 2", "Feldwebel"
    lines[4], lines[5], lines[83] = "Fictional", "Aviator", "Jasta 2"
    lines[63] = _member("Rittmeister", "Emil", "Example")
    lines[81] = "1"
    lines[113:123] = [BLANK] * 10
    lines[123:129] = ["N/A"] * 6
    for index, value in (changes or {}).items():
        lines[index] = value
    return _encode_dossier(lines, "Pilot1Dossier.txt")


@pytest.mark.parametrize("verified", [False, True], ids=["diagnostic", "runtime"])
@pytest.mark.parametrize("observer", [False, True], ids=["none", "one-real"])
def test_blank_observer_slots_are_vacant(verified: bool, observer: bool) -> None:
    changes = (
        {118: _member("Leutnant", "Olive", "Observer", observer=True)}
        if observer else {}
    )
    parser = WoFFDossierParser()
    assert parser.parse_bytes(
        _scout_dossier(changes), "Pilot1Dossier.txt", require_verified_layout=verified
    )
    assert parser.validation_status is DossierValidationStatus.SUPPORTED_FULL
    assert [member.rank for member in parser.wingmen] == (
        ["Rittmeister", "Leutnant"] if observer else ["Rittmeister"]
    )
    # A vacant detail slot is still not a census of the squadron.
    assert parser.roster_complete is False


def _with_field(index: int, value: str) -> str:
    fields = BLANK.split(";")
    fields[index] = value
    return ";".join(fields)


@pytest.mark.parametrize("verified", [False, True], ids=["diagnostic", "runtime"])
@pytest.mark.parametrize(
    "changes",
    [
        {113: _with_field(0, "Leutnant")},
        {113: _with_field(1, "Olive")},
        {113: _with_field(5, "In Service")},
        {113: _with_field(11, "3")},
        {113: _with_field(3, "")},
        {113: _with_field(25, "Arras")},
        {113: BLANK + ";"},
        {113: BLANK[:-1]},
        {64: BLANK, 81: "2"},
        {64: BLANK + ";;;;", 81: "2"},
    ],
    ids=[
        "rank", "name", "status", "missions", "missing-zero", "location",
        "33-fields", "31-fields", "pilot-slot-32", "pilot-slot-36",
    ],
)
def test_any_other_blank_like_record_is_rejected(
    changes: dict[int, str], verified: bool
) -> None:
    parser = WoFFDossierParser()
    assert not parser.parse_bytes(
        _scout_dossier(changes), "Pilot1Dossier.txt", require_verified_layout=verified
    )
    assert parser.validation_status is DossierValidationStatus.INVALID_ROSTER
    assert parser.wingmen == []


def test_runtime_imports_career_without_inventing_members(dossier_runtime) -> None:  # noqa: F811
    db, processor, path = dossier_runtime
    path.write_bytes(_scout_dossier())
    for _ in range(2):
        assert processor.process(str(path), "modified").status is ProcessingStatus.SUCCESS
    connection = db._get_conn()
    assert connection.execute("SELECT fName, squadron FROM pilots").fetchall() == [
        ("Fictional", "Jasta 2")
    ]
    assert connection.execute("SELECT rank FROM squad_members").fetchall() == [
        ("Rittmeister",)
    ]
    assert connection.execute("SELECT COUNT(*) FROM diary_entries").fetchone() == (0,)
