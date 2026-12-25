#!/usr/bin/env python3
"""
Módulo de Normalização (normalization.py)
══════════════════════════════════════════════════════════════════
Contém as funções de lógica para limpar, padronizar e normalizar
dados extraídos dos ficheiros XML e TXT do WoFF BHaH II.

As tabelas de mapeamento e expressões regulares estão importadas
do módulo maps.py, garantindo uma separação clara entre dados
estáticos e lógica de processamento.
══════════════════════════════════════════════════════════════════
"""

from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from collections.abc import Iterable
from datetime import date, time
from enum import Enum
from typing import Literal

# Importar as tabelas estáticas e regex do maps.py
from .maps import (
    MISSION_TYPE_MAP,
    MONTHS_MAP,
    SEVERE_RE,
    STATUS_PATTERNS,
    VICTORY_TYPE_MAP,
    WOUND_RE,
)
from .nation import NationService, normalize_nation_evidence

log = logging.getLogger("WoFFWatch")


class ConfirmationState(Enum):
    """Semantic outcome of parsing claim-confirmation evidence."""

    POSITIVE = "positive"
    NEGATIVE = "negative"
    MISSING = "missing"
    UNKNOWN = "unknown"

    @property
    def authoritative_value(self) -> bool | None:
        if self is ConfirmationState.POSITIVE:
            return True
        if self is ConfirmationState.NEGATIVE:
            return False
        return None


def parse_confirmation(
    raw: str | None, *, embedded_marker: bool = False
) -> ConfirmationState:
    """Classify exact structured values or a verified trailing Claims marker.

    A Claims record combines the victory description and confirmation marker
    in one field.  The supported text layout places ``Confirmed`` or
    ``Unconfirmed`` at the end of that field, or ``Status : Rejected`` for a
    claim the game turned down.  Other non-empty structured
    values are unknown; ordinary Claims descriptions without a marker are
    missing confirmation evidence.
    """
    value = str(raw or "").strip()
    if not value:
        return ConfirmationState.MISSING
    normalized = value.casefold()

    if embedded_marker:
        if re.search(r"(?:^|\s)not\s+confirmed\Z", normalized):
            return ConfirmationState.UNKNOWN
        negative = re.search(
            r"(?:^|\s)(?:unconfirmed|\(unconfirmed\)|status\s*:\s*rejected)\Z",
            normalized,
        )
        if negative is not None:
            return ConfirmationState.NEGATIVE
        positive = re.search(
            r"(?:^|\s)(?:confirmed|\(confirmed\))\Z",
            normalized,
        )
        if positive is not None:
            return ConfirmationState.POSITIVE
        if re.search(r"(?<!\w)\w*confirm\w*(?!\w)", normalized):
            return ConfirmationState.UNKNOWN
        return ConfirmationState.MISSING

    if normalized in {"true", "1", "yes", "confirmed"}:
        return ConfirmationState.POSITIVE
    if normalized in {"false", "0", "no", "unconfirmed"}:
        return ConfirmationState.NEGATIVE
    if normalized == "none":
        return ConfirmationState.MISSING
    return ConfirmationState.UNKNOWN


def split_claim_text(text: str) -> tuple[str, str]:
    """The player's own words and the witness, from a claim text as the game stores it.

    The game writes ``<words> Witnessed by: <witness> Status : <decision>``. Each part
    that is missing gives an empty text.
    """
    words = re.sub(r"\s*\bstatus\s*:\s*\w+\s*\Z", "", text, flags=re.IGNORECASE)
    marks = list(re.finditer(r"\bwitnessed by:", words, re.IGNORECASE))
    if not marks:
        return words.strip(), ""
    return words[:marks[-1].start()].strip(), words[marks[-1].end():].strip()


def _match_token_alias(raw: str, mapping: dict) -> str | None:
    """Return a mapped value only for an explicit token or phrase alias."""
    normalized = raw.casefold()
    for keys, value in mapping.items():
        aliases = keys if isinstance(keys, tuple) else (keys,)
        for alias in aliases:
            pattern = rf"(?<!\w){re.escape(alias.casefold())}(?!\w)"
            if re.search(pattern, normalized):
                return value
    return None


def resolve_nation_alias(raw: str) -> str | None:
    """Return only a playable code; use NationService to retain service/raw."""
    code = NationService(raw).nation_code
    return code.value if code else None


def normalize_nation(raw: str) -> str:
    """Compatibility normalizer, not domain validation or a storage encoder."""
    value = normalize_nation_evidence(raw)
    return resolve_nation_alias(value) or value


def normalize_mission_type(raw: str) -> str:
    value = raw.strip() if raw else ""
    return _match_token_alias(value, MISSION_TYPE_MAP) or value


def resolve_legacy_mission_substring_alias(raw: str) -> str | None:
    """Return the category produced by the pre-boundary mission matcher."""
    normalized = raw.strip().lower() if raw else ""
    if not normalized:
        return None
    for keys, value in MISSION_TYPE_MAP.items():
        aliases = keys if isinstance(keys, tuple) else (keys,)
        if any(alias in normalized for alias in aliases):
            return value
    return None


def status_group(status: str | None) -> str | None:
    """Return ``killed`` or ``wounded`` for the statuses that mean one of them."""
    words = re.findall(r"[a-z]+", (status or "").lower())
    if not {"deceased", "dead", "kia", "killed"}.isdisjoint(words):
        return "killed"
    if any(word.startswith(("wound", "hospital")) for word in words):
        return "wounded"
    return None


def normalize_status(
    raw: str | None, root: ET.Element | None = None
) -> str | None:
    """Normalize an explicit status or preserve its absence as ``None``."""
    if not raw or not raw.strip():
        return None
    value = raw.strip()

    for pattern, status in STATUS_PATTERNS:
        if pattern.search(value):
            return status

    if WOUND_RE.search(value):
        severity = ""
        if root is not None:
            sev_elem = root.find(".//WoundSeverity")
            if sev_elem is None:
                sev_elem = root.find(".//Severity")
            # Corrigido: evita o DeprecationWarning do Python 3.14
            if sev_elem is not None and sev_elem.text:
                severity = sev_elem.text.lower()
        if SEVERE_RE.search(severity):
            return "Seriously Wounded"
        return "Lightly Wounded"

    return None


def resolve_victory_alias(raw: str) -> str | None:
    """Return the canonical victory type for an explicit known alias."""
    value = raw.strip() if raw else ""
    if not value:
        return None
    return _match_token_alias(value, VICTORY_TYPE_MAP)


def normalize_victory_type(raw: str) -> str:
    value = raw.strip() if raw else ""
    return resolve_victory_alias(value) or value


def _calendar_date(year: str | int, month: str | int, day: str | int) -> str:
    """Return an ISO date only when the components form a real calendar day."""
    try:
        return date(int(year), int(month), int(day)).isoformat()
    except (OverflowError, TypeError, ValueError):
        return ""


def normalize_date(
    raw: str | None,
    *,
    numeric_order: Literal["day-first", "month-first"] = "day-first",
) -> str:
    """Normalize a supported real date to ``YYYY-MM-DD``.

    Missing, unrecognized, and impossible values all return the explicit absent
    representation ``""``. Numeric day-first input remains the default;
    source-specific parsers can select month-first interpretation explicitly.
    The selected source contract is strict, so an invalid value is never
    reinterpreted under a different locale order.
    """
    value = str(raw or "").strip()
    if not value:
        return ""

    match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", value)
    if match:
        return _calendar_date(*match.groups())

    match = re.fullmatch(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})", value)
    if match:
        first, second, year = match.groups()
        candidate = (
            (year, second, first)
            if numeric_order == "day-first"
            else (year, first, second)
        )
        return _calendar_date(*candidate)

    match = re.fullmatch(r"(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})", value)
    if match:
        year, month, day = match.groups()
        return _calendar_date(year, month, day)

    lowered = value.lower()
    for name, month in sorted(MONTHS_MAP.items(), key=lambda item: -len(item[0])):
        if not re.search(rf"(?<!\w){re.escape(name)}(?!\w)", lowered):
            continue
        numbers = [int(number) for number in re.findall(r"\d+", value)]
        year = next((number for number in numbers if 1000 <= number <= 9999), None)
        day = next((number for number in numbers if 1 <= number <= 31), None)
        if year is not None and day is not None:
            canonical = _calendar_date(year, month, day)
            if canonical:
                return canonical

    log.debug("Date value rejected by canonical temporal contract")
    return ""


def normalize_time(raw: str | None) -> str:
    """Normalize a supported clock time to ``HH:MM`` or return absence.

    Both ``H:MM`` and the WoFF-style ``HhMM`` form are accepted. Calendar-free
    values such as ``24:00`` are rejected rather than persisted as raw text.
    """
    value = str(raw or "").strip()
    if not value:
        return ""
    match = re.fullmatch(r"(\d{1,2})\s*(?::|[hH])\s*(\d{1,2})", value)
    if not match:
        return ""
    try:
        parsed = time(int(match.group(1)), int(match.group(2)))
    except ValueError:
        return ""
    return parsed.strftime("%H:%M")


MissionOrderKey = tuple[str, int, str, tuple[str, ...]]


def canonical_mission_order_key(
    raw_date: object,
    raw_time: object = "",
    tie_breaker: Iterable[object] = (),
) -> MissionOrderKey | None:
    """Return a comparable key for a mission or ``None`` for an invalid date.

    Known canonical times sort after missing or malformed legacy times on the
    same date. Callers append stable semantic fields as the final tie-breaker so
    equal timestamps never depend on source or database row order.
    """
    canonical_date = normalize_date(str(raw_date or ""))
    if not canonical_date:
        return None
    canonical_time = normalize_time(str(raw_time or ""))
    stable_tie = tuple(str(value or "") for value in tie_breaker)
    return canonical_date, int(bool(canonical_time)), canonical_time, stable_tie

# ──────────────────────────────────────────────────────────────
# CONVERSÃO DE COORDENADAS (Para mapas na Fase 3)
# ──────────────────────────────────────────────────────────────

def normalize_coordinates(raw: str) -> float | None:
    """
    Converte o formato de coordenadas do WoFF (ex: N50*23'34.6102")
    para graus decimais (ex: 50.3928339), ideal para APIs de mapas.
    Suporta N, S, E, W.
    """
    if not raw:
        return None

    raw = raw.strip().upper()

    # Regex para extrair Direção, Graus, Minutos e Segundos
    # Exemplo de match: N50*23'34.6102" ou E2*36'50.609
    match = re.match(r"^([NSEW])(\d{1,3})\*(\d{1,2})'(\d{1,2}(?:\.\d+)?)[\"\u201d]?$", raw)
    if not match:
        log.debug(f"Unrecognized coordinate: '{raw}'")
        return None

    direction, deg_str, min_str, sec_str = match.groups()

    try:
        degrees = float(deg_str)
        minutes = float(min_str)
        seconds = float(sec_str)

        # Fórmula de conversão DMS para Decimal
        decimal_degrees = degrees + (minutes / 60.0) + (seconds / 3600.0)

        # Sul e Oeste são negativos
        if direction in ('S', 'W'):
            decimal_degrees *= -1

        return round(decimal_degrees, 6) # Precisão de 6 casas é suficiente para mapas

    except ValueError as e:
        log.warning(f"Could not convert coordinate '{raw}': {e}")
        return None


def normalize_place(latitude: str, longitude: str) -> tuple[float, float] | None:
    """Both coordinates in degrees; None unless each one is on its own axis and exists on Earth."""
    north, east = normalize_coordinates(latitude), normalize_coordinates(longitude)
    if (north is None or east is None or abs(north) > 90 or abs(east) > 180
            or latitude.strip()[0].upper() not in "NS" or longitude.strip()[0].upper() not in "EW"):
        return None
    return north, east
