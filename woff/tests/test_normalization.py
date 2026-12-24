#!/usr/bin/env python3
"""
Testes Unitários para a Normalização (tests/test_normalization.py)
══════════════════════════════════════════════════════════════════
"""

import unittest
import xml.etree.ElementTree as ET

from ..normalization import (
    ConfirmationState,
    normalize_date,
    normalize_mission_type,
    normalize_nation,
    normalize_status,
    normalize_time,
    normalize_victory_type,
    parse_confirmation,
)


class TestNormalization(unittest.TestCase):

    def test_structured_confirmation_values_are_exact(self):
        cases = (
            ("true", ConfirmationState.POSITIVE, True),
            ("1", ConfirmationState.POSITIVE, True),
            ("yes", ConfirmationState.POSITIVE, True),
            ("confirmed", ConfirmationState.POSITIVE, True),
            ("false", ConfirmationState.NEGATIVE, False),
            ("0", ConfirmationState.NEGATIVE, False),
            ("no", ConfirmationState.NEGATIVE, False),
            ("unconfirmed", ConfirmationState.NEGATIVE, False),
            (None, ConfirmationState.MISSING, None),
            ("none", ConfirmationState.MISSING, None),
            ("confirmation pending", ConfirmationState.UNKNOWN, None),
            ("reconfirmed", ConfirmationState.UNKNOWN, None),
            ("ok", ConfirmationState.UNKNOWN, None),
            ("ja", ConfirmationState.UNKNOWN, None),
            ("oui", ConfirmationState.UNKNOWN, None),
            ("nein", ConfirmationState.UNKNOWN, None),
            ("non", ConfirmationState.UNKNOWN, None),
        )

        for raw, expected_state, expected_value in cases:
            with self.subTest(raw=raw):
                state = parse_confirmation(raw)
                self.assertIs(state, expected_state)
                self.assertIs(state.authoritative_value, expected_value)

    def test_claims_confirmation_requires_a_trailing_explicit_marker(self):
        cases = (
            ("Forced to land Confirmed", ConfirmationState.POSITIVE, True),
            ("Forced to land (Confirmed)", ConfirmationState.POSITIVE, True),
            ("Driven Down Unconfirmed", ConfirmationState.NEGATIVE, False),
            ("Driven Down (Unconfirmed)", ConfirmationState.NEGATIVE, False),
            ("Witnessed by: Nobody Status : Rejected ", ConfirmationState.NEGATIVE, False),
            ("Witnessed by: Nobody Status: Rejected", ConfirmationState.NEGATIVE, False),
            ("Claim rejected", ConfirmationState.MISSING, None),
            ("Status : Rejected by the wing", ConfirmationState.MISSING, None),
            ("Status : Pending", ConfirmationState.MISSING, None),
            ("Driven Down not confirmed", ConfirmationState.UNKNOWN, None),
            ("Destroyed in flames", ConfirmationState.MISSING, None),
            ("Confirmation pending", ConfirmationState.UNKNOWN, None),
            ("Confirmed by pending review", ConfirmationState.UNKNOWN, None),
            ("Reconfirmed", ConfirmationState.UNKNOWN, None),
            ("Driven Down (Confirmed", ConfirmationState.UNKNOWN, None),
            ("Driven Down Unconfirmed)", ConfirmationState.UNKNOWN, None),
            ("Forced to land Confirmed.", ConfirmationState.UNKNOWN, None),
            ("Driven Down (Unconfirmed)!", ConfirmationState.UNKNOWN, None),
        )

        for raw, expected_state, expected_value in cases:
            with self.subTest(raw=raw):
                state = parse_confirmation(raw, embedded_marker=True)
                self.assertIs(state, expected_state)
                self.assertIs(state.authoritative_value, expected_value)

    # ── Testes de Nação ──

    def test_normalize_nation_known(self):
        cases = (
            ("RFC", "GB"),
            ("Britain", "GB"),
            ("RNAS", "GB"),
            ("RAF", "GB"),
            ("france", "FR"),
            ("German", "DE"),
            ("USA", "US"),
            ("Belgium", "BE"),
        )

        for raw, expected in cases:
            with self.subTest(raw=raw):
                self.assertEqual(normalize_nation(raw), expected)

    def test_normalize_nation_unknown(self):
        self.assertEqual(normalize_nation("  Martian  "), "Martian")
        self.assertEqual(normalize_nation(""), "")
        self.assertEqual(normalize_nation("   "), "")

    def test_short_nation_aliases_do_not_match_inside_other_names(self):
        self.assertEqual(normalize_nation("Austria"), "Austria")
        self.assertEqual(normalize_nation("Russia"), "Russia")

    # ── Testes de Tipo de Missão ──

    def test_normalize_mission_type_known(self):
        cases = (
            ("Offensive Patrol", "Offensive Patrol (OP)"),
            ("fighter op", "Offensive Patrol (OP)"),
            ("Defensive Patrol", "Defensive Patrol"),
            ("CAS", "Close Air Support (CAS)"),
            ("Artillery", "Artillery Observation (Art.Obs.)"),
            ("Photographic", "Photographic Reconnaissance"),
            ("Strategic Recon", "Strategic Reconnaissance"),
            ("Bombing", "Bombing Raid (Tactical)"),
            ("Balloon", "Balloon Busting"),
            ("Escort", "Escort Duty"),
            ("Ground Attack", "Ground Attack / Strafing"),
            ("Strafing", "Ground Attack / Strafing"),
        )

        for raw, expected in cases:
            with self.subTest(raw=raw):
                self.assertEqual(normalize_mission_type(raw), expected)

    def test_normalize_mission_type_unknown(self):
        """Testa se retorna o texto original (limpo) para tipos desconhecidos."""
        self.assertEqual(normalize_mission_type(" Reconnaissance "), "Reconnaissance")
        self.assertEqual(normalize_mission_type(""), "")

    def test_short_mission_aliases_require_token_boundaries(self):
        self.assertEqual(normalize_mission_type("Troop Support"), "Troop Support")
        self.assertEqual(
            normalize_mission_type("Cooperation Flight"),
            "Cooperation Flight",
        )

    # ── Testes de Status do Piloto ──

    def test_normalize_status_kia(self):
        self.assertEqual(normalize_status("Killed in Action"), "KIA")
        self.assertEqual(normalize_status("KIA"), "KIA")

    def test_normalize_status_pow_mia(self):
        self.assertEqual(normalize_status("Captured by enemy"), "PoW")
        self.assertEqual(normalize_status("Missing in action"), "MIA")

    def test_normalize_status_false_positive(self):
        """Garantia que a palavra 'deadline' não ativa o status 'dead'."""
        self.assertIsNone(normalize_status("Missed a deadline"))

    def test_normalize_status_wounded_no_root(self):
        """Testa ferimentos quando não há nó XML para avaliar gravidade."""
        self.assertEqual(normalize_status("In Hospital"), "Lightly Wounded")
        self.assertEqual(normalize_status("lightly wounded"), "Lightly Wounded")

    def test_normalize_status_severe_wound_with_root(self):
        """Testa se a gravidade é lida corretamente do nó XML."""
        xml_str = "<Root><WoundSeverity>Serious</WoundSeverity></Root>"
        root = ET.fromstring(xml_str)
        self.assertEqual(normalize_status("In Hospital", root), "Seriously Wounded")

        xml_str = "<Root><WoundSeverity>Light</WoundSeverity></Root>"
        root = ET.fromstring(xml_str)
        self.assertEqual(normalize_status("wound", root), "Lightly Wounded")

    def test_normalize_status_active(self):
        self.assertEqual(normalize_status("Active"), "Active")
        self.assertEqual(normalize_status("  Active  "), "Active")
        self.assertEqual(normalize_status("In Service"), "Active")
        self.assertEqual(normalize_status("true"), "Active")
        self.assertIsNone(normalize_status(""))

    # ── Testes de Tipo de Vitória ──

    def test_normalize_victory_type_known(self):
        cases = (
            ("went down in flames", "Destroyed — In Flames"),
            ("structural failure", "Destroyed — Structural Failure"),
            ("OOC", "Out of Control (OOC)"),
            ("out of control", "Out of Control (OOC)"),
            ("forced to land", "Forced to Land"),
            ("Driven down", "Driven Down (Unconfirmed)"),
            ("balloon", "Balloon Destroyed (Flames)"),
        )

        for raw, expected in cases:
            with self.subTest(raw=raw):
                self.assertEqual(normalize_victory_type(raw), expected)

    def test_normalize_victory_type_unknown(self):
        self.assertEqual(normalize_victory_type("  Engine exploded  "), "Engine exploded")
        self.assertEqual(normalize_victory_type(""), "")

    def test_victory_aliases_require_token_boundaries(self):
        self.assertEqual(normalize_victory_type("Spinning away"), "Spinning away")
        self.assertEqual(normalize_victory_type("Firewood damage"), "Firewood damage")

    # ── Testes de Normalização de Datas ──

    def test_normalize_date_iso(self):
        self.assertEqual(normalize_date("1917-04-06"), "1917-04-06")

    def test_normalize_date_dd_mm_yyyy(self):
        self.assertEqual(normalize_date("06/04/1917"), "1917-04-06")
        self.assertEqual(normalize_date("6.4.1917"), "1917-04-06")

    def test_normalize_date_month_first_is_explicit_for_ambiguous_sources(self):
        self.assertEqual(normalize_date("9/10/1915"), "1915-10-09")
        self.assertEqual(
            normalize_date("9/10/1915", numeric_order="month-first"),
            "1915-09-10",
        )

    def test_normalize_date_yyyy_mm_dd(self):
        self.assertEqual(normalize_date("1917/04/06"), "1917-04-06")

    def test_normalize_date_text_english(self):
        self.assertEqual(normalize_date("6 April 1917"), "1917-04-06")
        self.assertEqual(normalize_date("April 15, 1917"), "1917-04-15")
        self.assertEqual(normalize_date("Sep 1 1918"), "1918-09-01")

    def test_normalize_date_text_french(self):
        self.assertEqual(normalize_date("6 Avril 1917"), "1917-04-06")
        self.assertEqual(normalize_date("15 mai 1918"), "1918-05-15")

    def test_normalize_date_empty(self):
        self.assertEqual(normalize_date(""), "")

    def test_normalize_date_invalid(self):
        self.assertEqual(normalize_date("Tomorrow"), "")
        self.assertEqual(normalize_date("1917-02-30"), "")
        self.assertEqual(normalize_date("1918-02-29"), "")

    def test_normalize_date_validates_leap_years(self):
        self.assertEqual(normalize_date("1916-02-29"), "1916-02-29")

    def test_normalize_time_uses_canonical_hour_and_minute(self):
        self.assertEqual(normalize_time("9:30"), "09:30")
        self.assertEqual(normalize_time("09:30"), "09:30")
        self.assertEqual(normalize_time("9h30"), "09:30")

    def test_normalize_time_distinguishes_absence_from_accepted_values(self):
        self.assertEqual(normalize_time(""), "")
        self.assertEqual(normalize_time("24:00"), "")
        self.assertEqual(normalize_time("09:60"), "")
        self.assertEqual(normalize_time("Later"), "")

if __name__ == "__main__":
    unittest.main()
