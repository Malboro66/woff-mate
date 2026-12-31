"""A Dossier may hold observers that the game left over from another career.

Synthetic data only. In the real case, a French escadrille got the six observers
of a British squadron opened earlier in the same game session.
"""
from __future__ import annotations

import pytest

from ..parsers.dossier_parser import DossierValidationStatus, WoFFDossierParser
from .test_dossier_parser import _encode_dossier
from .test_issue96_observed_partial_roster import _member, _physical_lines

FRENCH, BRITISH, UNSTATED = "1", "2", "0"


def _man(rank: str, first: str, last: str, nation: str, *, observer: bool = False) -> str:
    fields = _member(rank, first, last, observer=observer).split(";")
    fields[15] = nation
    return ";".join(fields)


def _dossier(
    observers: list[str], *, day: int = 10, pilots: tuple[str, str] = (FRENCH, FRENCH),
) -> bytes:
    lines = _physical_lines(second_pilot=True, day=day)
    lines[1], lines[2], lines[3], lines[83] = "France", "Esc 999", "Adjutant", "Escadrille N 999"
    lines[63] = _man("Capitaine", "Alain", "Exemple", pilots[0])
    lines[65] = _man("Sergent", "Benoit", "Exemple", pilots[1])
    lines[113:129] = [*observers, *["N/A"] * (16 - len(observers))]
    return _encode_dossier(lines, "Pilot1Dossier.txt")


FRENCHMAN = _man("Caporal", "Claude", "Exemple", FRENCH, observer=True)
STRANGER = _man("Captain", "Casey", "Clark", BRITISH, observer=True)


def _parse(data: bytes) -> WoFFDossierParser:
    parser = WoFFDossierParser()
    parser.parse_bytes(data, "Pilot1Dossier.txt", require_verified_layout=True)
    return parser


def test_observers_of_another_nation_are_left_out_and_the_rest_is_read(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level("INFO"):
        parser = _parse(_dossier([STRANGER, FRENCHMAN]))

    assert parser.validation_status is DossierValidationStatus.SUPPORTED_FULL
    assert [man.fName for man in parser.wingmen] == ["Alain", "Benoit", "Claude"]
    assert parser.roster_complete is False
    assert "observers of another nation left out: source=Pilot1Dossier.txt count=1" in caplog.text
    assert "Clark" not in caplog.text


def test_a_stranger_is_left_out_also_when_his_rank_exists_in_the_squadron() -> None:
    stranger = _man("Lieutenant", "Casey", "Clark", BRITISH, observer=True)

    assert [man.fName for man in _parse(_dossier([stranger])).wingmen] == ["Alain", "Benoit"]


@pytest.mark.parametrize("pilots", [(FRENCH, BRITISH), (UNSTATED, UNSTATED)])
def test_without_one_nation_of_the_pilots_nobody_is_left_out(pilots: tuple[str, str]) -> None:
    observer = _man("Lieutenant", "Casey", "Clark", BRITISH, observer=True)

    assert len(_parse(_dossier([observer], pilots=pilots)).wingmen) == 3


@pytest.mark.parametrize("nation", [FRENCH, UNSTATED, "Null", ""])
def test_a_wrong_rank_without_another_nation_still_refuses_the_dossier(nation: str) -> None:
    observer = _man("Captain", "Casey", "Clark", nation, observer=True)

    assert _parse(_dossier([observer])).validation_status is DossierValidationStatus.INVALID_ROSTER


def test_a_pilot_of_another_nation_still_refuses_the_dossier() -> None:
    lines = _physical_lines(second_pilot=True)
    lines[1], lines[3], lines[83] = "France", "Adjutant", "Escadrille N 999"
    lines[63] = _man("Capitaine", "Alain", "Exemple", FRENCH)
    lines[65] = _man("Captain", "Blair", "Baker", BRITISH)
    parser = _parse(_encode_dossier(lines, "Pilot1Dossier.txt"))

    assert parser.validation_status is DossierValidationStatus.INVALID_ROSTER


def test_the_observers_already_stored_stay_and_no_stranger_enters(dossier_runtime) -> None:
    database, processor, path = dossier_runtime
    for data in (_dossier([FRENCHMAN]), _dossier([STRANGER], day=12)):
        path.write_bytes(data)
        processor.process(str(path), "modified")
    names = database._get_conn().execute("SELECT fName FROM squad_members ORDER BY fName").fetchall()
    dates = database._get_conn().execute("SELECT startDate FROM pilots").fetchall()

    assert [row[0] for row in names] == ["Alain", "Benoit", "Claude"]
    assert [row[0] for row in dates] == ["1915-11-12"]
