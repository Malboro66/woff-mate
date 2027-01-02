#!/usr/bin/env python3
r"""
Parser de Dossier Binário (parsers/dossier_parser.py)
══════════════════════════════════════════════════════════════════
Faz a leitura e desencriptação do ficheiro Pilot{N}Dossier.txt.
Implementação baseada na engenharia reversa do código Java do
Pilot Log Editor (JJJ65).

O WoFF ofusca este ficheiro com:
1. Pares hexadecimais intercalados com bytes de contador.
2. Cifra XOR usando uma chave gerada pelo nome do ficheiro.
3. Chave invertida a cada linha.
══════════════════════════════════════════════════════════════════
"""

import logging
import ntpath
import re
from dataclasses import replace
from datetime import date, datetime, timedelta
from enum import Enum

from ..models import (
    DAYS_BETWEEN_LEAVES,
    OBSERVER,
    WoFFDecoration,
    WoFFPilot,
    WoFFWingman,
)
from ..nation import NationCode, ServiceCode, normalize_nation_evidence

# FIX: Importa as funções de normalização para aplicar aos dados do Dossier.
from ..normalization import normalize_date
from .numeric import (
    SIGNED_SQLITE_INTEGER,
    UNSIGNED_SQLITE_INTEGER,
    IntegerPolicy,
    InvalidIntegerError,
    parse_integer,
)

log = logging.getLogger("WoFFWatch")

_DOSSIER_MISSING_TOKENS = frozenset({"null"})
_DOSSIER_LAYOUT = "fixed-index-v1"
_DOSSIER_REQUIRED_LAST_INDEX = 5
_DOSSIER_CURRENT_FIXED_LAST_INDEX = 100
# Six validated generations share these physical slots. This is not a
# universal contract for all WOFF careers or versions.
_OBSERVED_ROSTER_POSITIONS = frozenset((*range(63, 79), *range(113, 129)))
_OBSERVED_OBSERVER_POSITIONS = frozenset(range(113, 129))
# Days since the enlistment or the last leave. Four careers count from the enlistment, and one
# from the day of a leave that its player took.
_DAYS_SINCE_LEAVE = 153
# The same number in every record of a squadron; 0 in a vacant one. Just before the birth date.
# Seen: 1 France and USA, 2 Britain and the German Navy, 3 Germany and Belgium.
_MEMBER_NATION_FIELD = 15
# Six slots with the names of the medals, seen filled in the record of a real pilot. An observer's
# shorter record ends after the fourth, where only blank slots were seen.
_MEMBER_MEDAL_FIELDS = slice(28, 34)
_BIRTHPLACE, _MEMBER_BIRTHPLACE_FIELD = 92, 25
# Literal vacant observer record from a real scout-squadron (Jasta 2) capture.
# Only this exact template means absence: a partially filled record, or the same
# shape in a pilot slot, stays malformed evidence and rejects the generation.
_BLANK_OBSERVER_RECORD = ";;;0;0;;0;0;0;0;0;0;0;0;0;0;;;;;0;0;0;0;;;;;;;;"
# Legacy, already-admitted observed-family ranks: retained only when British
# source evidence cannot distinguish RFC/RAF from RNAS. Do not widen this
# ambiguous legacy case or use the diagnostic wingmen vocabulary here.
_OBSERVED_PILOT_RANKS = frozenset({
    "Squadron Commander", "Flight Commander", "Flight Lieutenant",
    "Flight Sub-Lieutenant",
})
_OBSERVED_OBSERVER_RANKS = frozenset({"2nd Lieutenant", "Captain", "Lieutenant"})

# Literal rank tokens transcribed from maintainer-supplied base-v1.38
# CampaignData/Pilots/*Ranks.txt catalogues. Names are not normalized:
# "Adjutant", "Sous Lieutenant" and "Lt Colonel" are exact WOFF tokens.
_GB_GENERAL_PILOT_RANKS = frozenset({
    "Sergeant", "2nd Lieutenant", "Lieutenant", "Captain", "Major",
})
_GB_NAVAL_PILOT_RANKS = _OBSERVED_PILOT_RANKS
_FR_PILOT_RANKS = frozenset({
    "Caporal", "Sergent", "Adjutant", "Sous Lieutenant",
    "Lieutenant", "Capitaine",
})
_FR_OBSERVER_RANKS = _FR_PILOT_RANKS - {"Capitaine"}
_DE_PILOT_RANKS = frozenset({
    "Gefreiter", "Unteroffizier", "Vizefeldwebel", "Feldwebel",
    "Leutnant", "Oberleutnant", "Hauptmann", "Rittmeister",
})
_DE_OBSERVER_RANKS = frozenset({"Leutnant", "Oberleutnant", "Hauptmann"})
_DE_NAVAL_PILOT_RANKS = frozenset({
    "Flugmaat", "Oberflugmaat", "Vizeflugmeister", "Flugmeister",
    "Oberflugmeister", "Leutnant zur See", "Oberleutnant zur See",
})
# "1.eme Lieutenant" and the two spellings of adjudant are the game's own.
_BE_PILOT_RANKS = frozenset({
    "Caporal", "Sergent", "Adjudant", "Sous Lieutenant", "1.eme Lieutenant", "Capitaine",
})
_BE_OBSERVER_RANKS = _FR_OBSERVER_RANKS
# Index 2 keeps the name of the squadron's file, while index 83 follows the name of the day.
_DE_NAVAL_SOURCE = re.compile(r"mfj i{1,3}")
_DE_MFJ_I_BEFORE_1917 = frozenset({"iii mlfa", "marine kek"})
_US_PILOT_RANKS = frozenset({
    "2nd Lieutenant", "1st Lieutenant", "Captain", "Major", "Lt Colonel",
})

# Whitelisted context anchors, not a generic substring-based service guess.
# The RFC and RNAS strings are attested in the maintainer's actual career
# captures. The German naval v1.38 sample identifies its source unit at
# index 2 as MFJ I and its squadron at index 83 as III MLFA. Both are needed:
# naval labels alone and unverified aliases must never select a new profile.
_GB_RFC_SQUADRON = frozenset({"16 rfc"})
# The Dossier names a numbered squadron twice: "RFC-11" (index 2) and "11 RFC"
# (index 83). Careers of 2, 11, 13 and 16 attest the pair. The game's squadron
# files keep the first name for the whole war, while the second becomes
# "11 RAF" on 1 April 1918; 85 is RAF in both. Both names must carry the same
# number; either of them alone never selects the ranks.
_GB_NUMBERED_SOURCE = re.compile(r"(?:rfc|raf)-([1-9][0-9]{0,2})")
_GB_NUMBERED_DISPLAY = re.compile(r"([1-9][0-9]{0,2}) (rfc|raf)")
# A home flight of the RNAS may hold the ranks of the army: RNAS Yarmouth states them. So do the home
# defence squadrons and the Australian ones, for which the game has no other British list. "3 Sqn" is
# also the source of a naval squadron, whose name of the day may be "3 Naval" or "203 RAF".
_GB_HOME_FLIGHT = re.compile(r"(?:defence|war) flight +[a-z]+")
_GB_NUMBER_ALONE = re.compile(r"[1-9][0-9]{0,2} sqn")
_GB_AUSTRALIAN_SOURCE = re.compile(r"afc-[1-9]")
_GB_RNAS_SQUADRON = frozenset({"1 sqn rnas", "hq sqn 1 wing rnas"})


def _last_leave(pilot: WoFFPilot, counted: str) -> str:
    """The day the last leave began, or nothing when the pilot has had none.

    The simulator counts the days since the enlistment, and starts again at a leave.
    """
    if not re.fullmatch(r"[0-9]{1,4}", counted) or not pilot.startDate or not pilot.enlisted:
        return ""
    began = date.fromisoformat(pilot.startDate) - timedelta(days=int(counted))
    served = (began - date.fromisoformat(pilot.enlisted)).days
    # On the day itself he has not come back yet.
    return began.isoformat() if int(counted) and served >= DAYS_BETWEEN_LEAVES else ""


def _medals(fields: list[str]) -> str:
    """The medals of a pilot or observer record, one on each line."""
    return "\n".join(name for name in fields[_MEMBER_MEDAL_FIELDS]
                     if name.casefold() not in _DOSSIER_MISSING_TOKENS | {"n/a", "spare"}
                     and any(char.isalpha() for char in name))


def _drawn_day(value: str) -> str:
    """A day of a member. The game draws some that never existed, such as 29 February 1890.

    They are kept as written, because the day is part of what tells one man from another; no
    screen can show them as a date.
    """
    real = normalize_date(value)
    drawn = re.fullmatch(r"([0-9]{1,2})/([0-9]{1,2})/([0-9]{4})", value.strip())
    if real or drawn is None:
        return real
    day, month, year = map(int, drawn.groups())
    return f"{year:04}-{month:02}-{day:02}" if 1 <= day <= 31 and 1 <= month <= 12 else ""


def _mended(name: str, nation: NationCode | None) -> str:
    """A name from the Belgian lists of the game, whose accents are UTF-8 read as single letters.

    The name is part of who a companion is. In the other nations a broken one made only of letters was
    already admitted and stored, so it stays as it is, or he would no longer match himself.
    """
    if nation is not NationCode.BE and all(char.isalpha() or char in _DOSSIER_NAME_SEPARATORS for char in name):
        return name
    try:
        return name.encode("cp1252").decode("utf-8")
    except UnicodeError:
        return name


def _stated_nation(record: str) -> str | None:
    """The nation number of a pilot or observer record, or None if it states none."""
    value = record.split(";")[_MEMBER_NATION_FIELD].strip()
    return value if re.fullmatch(r"[1-9][0-9]*", value) else None


def _pilots_nation(player_data: list[str]) -> str | None:
    """The nation number that every pilot of the Dossier shares, or None.

    The game may write into a Dossier the observers of another career opened
    earlier in the same session. Their nation number gives them away. Those of
    another career of the same nation cannot be recognized.
    """
    nations = {
        _stated_nation(record)
        for index, record in enumerate(player_data)
        if index in _OBSERVED_ROSTER_POSITIONS - _OBSERVED_OBSERVER_POSITIONS
        and record.count(";") == 35
    }
    return nations.pop() if len(nations) == 1 else None


def _observed_rank_profile(
    nation: NationCode | None,
    service: ServiceCode | None,
    squadron: str,
    source_unit: str,
) -> tuple[frozenset[str], frozenset[str]]:
    """Choose role-specific ranks from source evidence, never member rank.

    Unknown/conflicting identities do not receive a union or global fallback.
    British country-only legacy inputs retain ONLY the ranks admitted before
    #185, until specific squadron/service evidence exists.
    """
    unit = squadron.strip().casefold()
    context_unit = source_unit.strip().casefold()
    if nation is NationCode.GB:
        # A known service code cannot override a contradictory unit pair.
        source_number = _GB_NUMBERED_SOURCE.fullmatch(context_unit)
        display = _GB_NUMBERED_DISPLAY.fullmatch(unit)
        # "RAF" beside another source stays with the rules below: a former
        # RNAS squadron may carry it.
        australian = context_unit.startswith("afc-")  # Known as 68 to 71 RFC until 1918.
        if source_number or (
            display and display[2] == "rfc" and unit not in _GB_RFC_SQUADRON and not australian
        ):
            if not (source_number and display and source_number[1] == display[1]):
                return frozenset(), frozenset()
            named = ServiceCode.RFC if display[2] == "rfc" else ServiceCode.RAF
            if service not in (None, named):
                return frozenset(), frozenset()
            return _GB_GENERAL_PILOT_RANKS, _OBSERVED_OBSERVER_RANKS
        if service is ServiceCode.RNAS:
            if unit in _GB_RFC_SQUADRON or unit == "raf":
                return frozenset(), frozenset()
            return _GB_NAVAL_PILOT_RANKS, _OBSERVED_OBSERVER_RANKS
        if service in (ServiceCode.RFC, ServiceCode.RAF):
            if unit in _GB_RNAS_SQUADRON:
                return frozenset(), frozenset()
            if service is ServiceCode.RAF and unit in _GB_RFC_SQUADRON:
                return frozenset(), frozenset()
            if service is ServiceCode.RFC and unit == "raf":
                # Explicitly contradictory service evidence must not select
                # the shared British general catalogue.
                return frozenset(), frozenset()
            return _GB_GENERAL_PILOT_RANKS, _OBSERVED_OBSERVER_RANKS
        if _GB_HOME_FLIGHT.fullmatch(context_unit) or (
            _GB_NUMBER_ALONE.fullmatch(context_unit)
            and "rnas" not in unit and unit not in _GB_RFC_SQUADRON and unit != "raf"
        ):
            return _GB_GENERAL_PILOT_RANKS | _GB_NAVAL_PILOT_RANKS, _OBSERVED_OBSERVER_RANKS
        if unit in _GB_RFC_SQUADRON or unit == "raf" or _GB_AUSTRALIAN_SOURCE.fullmatch(context_unit):
            return _GB_GENERAL_PILOT_RANKS, _OBSERVED_OBSERVER_RANKS
        if unit in _GB_RNAS_SQUADRON:
            return _GB_NAVAL_PILOT_RANKS, _OBSERVED_OBSERVER_RANKS
        return _OBSERVED_PILOT_RANKS, _OBSERVED_OBSERVER_RANKS
    if nation is NationCode.FR:
        return _FR_PILOT_RANKS, _FR_OBSERVER_RANKS
    if nation is NationCode.DE:
        if _DE_NAVAL_SOURCE.fullmatch(context_unit) and (
            unit == context_unit or unit.startswith(f"{context_unit} ")
            or (context_unit == "mfj i" and unit in _DE_MFJ_I_BEFORE_1917)
        ):
            # Real v1.38 naval roster: pilot ranks are naval, but detailed
            # observers use the German observer catalogue. Never interpret
            # the pilot's own rank as an authority for choosing a profile.
            # The other names of the unit are those of its file in the game.
            return _DE_NAVAL_PILOT_RANKS, _DE_OBSERVER_RANKS
        if (
            unit.endswith(" mlfa") or unit.startswith("marine")
            or context_unit.startswith("mfj ")
        ):
            # Known naval-shaped but unverified/conflicting context.
            # No broad pattern inference beyond the units above.
            return frozenset(), frozenset()
        return _DE_PILOT_RANKS, _DE_OBSERVER_RANKS
    if nation is NationCode.BE:
        return _BE_PILOT_RANKS, _BE_OBSERVER_RANKS
    if nation is NationCode.US:
        return _US_PILOT_RANKS, _US_PILOT_RANKS
    if nation is None:
        # Historically admissible synthetic/legacy Dossiers with missing
        # nation already passed the original bounded role sets. Preserve
        # only that existing behavior; never widen it to a new profile.
        return _OBSERVED_PILOT_RANKS, _OBSERVED_OBSERVER_RANKS
    return frozenset(), frozenset()
_DOSSIER_NAME_SEPARATORS = frozenset({" ", "-", "'", "’", "."})
# Sanitized evidence confirms only reputation as signed-capable. Counts,
# flight minutes, skill, and morale remain nonnegative until new samples prove
# a broader domain.
_DOSSIER_SIGNED_INTEGER = replace(
    SIGNED_SQLITE_INTEGER,
    missing_tokens=_DOSSIER_MISSING_TOKENS,
)
_DOSSIER_UNSIGNED_INTEGER = replace(
    UNSIGNED_SQLITE_INTEGER,
    missing_tokens=_DOSSIER_MISSING_TOKENS,
)


class DossierValidationStatus(str, Enum):
    UNPARSED = "unparsed"
    SUPPORTED_FULL = "supported-full"
    SUPPORTED_PARTIAL = "supported-partial"
    TRUNCATED = "truncated"
    INVALID_ROSTER = "invalid-roster"
    UNSUPPORTED_LAYOUT = "unsupported-layout"
    DECRYPTION_FAILED = "decryption-failed"


class WoFFDossierParser:
    def __init__(self):
        self.pilot: WoFFPilot | None = None
        self.raw_strings: list[str] = []
        self.wingmen: list[WoFFWingman] = []
        self.decorations: list[WoFFDecoration] = []
        self.validation_status = DossierValidationStatus.UNPARSED
        self.roster_complete = False
        self.has_verified_structure = False

    def _reset_parse_state(self) -> None:
        self.pilot = None
        self.raw_strings = []
        self.wingmen = []
        self.decorations = []
        self.validation_status = DossierValidationStatus.UNPARSED
        self.roster_complete = False
        self.has_verified_structure = False

    def _reject(
        self,
        status: DossierValidationStatus,
        source_name: str,
        record_count: int,
    ) -> bool:
        self._reset_parse_state()
        self.validation_status = status
        log.warning(
            "[BIN] Dossier rejected: source=%s category=%s "
            "layout=%s records=%d",
            source_name,
            status.value,
            _DOSSIER_LAYOUT,
            record_count,
        )
        return False

    def _create_key_from_sum(self, sum_val: int) -> str:
        plainkey = "78CrztPRVzYQpYu90MnyW"

        pos = sum_val % 10
        if pos == 0:
            pos = 9

        length = sum_val % 12
        if length == 0:
            length = 4

        prekey = ""
        ind = pos
        for _ in range(length):
            prekey += plainkey[ind - 1]
            ind += 1

        postkey = ""
        in_val = pos
        lengt = length
        for _ in range(in_val):
            postkey += plainkey[lengt - 1]
            lengt += 1

        sp = chr(sum_val)
        return prekey + sp + plainkey + postkey

    def _create_key(self, pName: str) -> str:
        """Gera a chave de cifra exatamente como o jogo faz (createkey)."""
        return self._create_key_from_sum(sum(ord(c) for c in pName) % 128)

    def _decode_lines(self, raw_lines: list[bytes], key: str) -> list[str]:
        current_key = key
        player_data: list[str] = []

        for raw_line in raw_lines:
            # Keep encoded counter bytes (notably CP1252 0xA0) until consumed.
            # Only CR/LF terminate a physical source line.
            line = raw_line.decode("cp1252", errors="replace").rstrip("\r\n")
            if not line:
                # Empty physical lines still occupy a positional field and
                # reverse the XOR key. Dropping them shifts all later indices.
                player_data.append("")
                current_key = current_key[::-1]
                continue

            decoded_line = ""
            hex_buffer = ""
            key_index = 0

            for char in line:
                code = ord(char)
                if code > 71:  # Byte de contador/separador
                    if hex_buffer:
                        if len(hex_buffer) < 2:
                            hex_buffer = "0" + hex_buffer
                        val = int(hex_buffer, 16)
                        key_char = ord(current_key[key_index])
                        fin_val = val ^ key_char  # Cifra XOR
                        decoded_line += chr(fin_val)

                        key_index += 1
                        if key_index == len(current_key):
                            key_index = 0
                        hex_buffer = ""
                elif code != 32:
                    # Preserve legacy wider hex values (e.g. Unicode in
                    # synthetic fixtures), but never discard invalid tokens.
                    if char not in "0123456789ABCDEF":
                        raise ValueError("Malformed Dossier hexadecimal token")
                    hex_buffer += char

            if hex_buffer:
                raise ValueError("Unterminated Dossier hexadecimal token")

            current_key = current_key[::-1]
            player_data.append(decoded_line)

        return player_data

    @staticmethod
    def _has_valid_decoded_text(player_data: list[str]) -> bool:
        if not any(value.strip() for value in player_data):
            return False

        # The game copies a birthplace from its own lists, some of whose lines hold a TAB
        # ("Austin,\tTX, USA\t"). It reaches index 92 for the pilot and field 25 of a member.
        # Every other control remains a decode failure.
        observed_layout = len(player_data) == 161 and player_data[0] == "160"
        for record_index, value in enumerate(player_data):
            if "\ufffd" in value:
                return False
            if all(character.isprintable() for character in value):
                continue
            if not observed_layout:
                return False
            if record_index == _BIRTHPLACE:
                fields, place = [value], 0
            elif record_index in _OBSERVED_ROSTER_POSITIONS:
                fields, place = value.split(";"), _MEMBER_BIRTHPLACE_FIELD
                if len(fields) != (36 if record_index < 79 else 32):
                    return False
            else:
                return False
            if not fields[place].strip() or any(
                not character.isprintable()
                and not (field_index == place and character == "\t")
                for field_index, field in enumerate(fields)
                for character in field
            ):
                return False
        return True

    @staticmethod
    def _has_supported_identity(player_data: list[str]) -> bool:
        if len(player_data) <= _DOSSIER_REQUIRED_LAST_INDEX:
            return False
        return all(
            value
            and value.casefold() not in _DOSSIER_MISSING_TOKENS
            and any(character.isalpha() for character in value)
            and all(
                character.isalpha()
                or character in _DOSSIER_NAME_SEPARATORS
                for character in value
            )
            for value in (player_data[4], player_data[5])
        )

    @staticmethod
    def _has_roster_shape(parts: list[str]) -> bool:
        """Recognize supported positional records independently of rank validity.

        The caller scopes this to the variable region after the fixed pilot
        fields. The six-field base form and a complete layout through evidence
        location are recognizable regardless of their values. Other partial
        extended forms retain positional recognition. This is not a blanket
        rule for arbitrary records with six or more semicolon-separated fields.
        Recognition is deliberately weaker than required-field validation.
        """
        if len(parts) == 6 or len(parts) >= 26:
            return True
        if len(parts) < 6:
            return False

        def numeric_slot(value: str) -> bool:
            return (
                not value
                or value.casefold() in _DOSSIER_MISSING_TOKENS
                or (value.isascii() and value.lstrip("+-").isdigit())
            )

        named_record = all(any(c.isalpha() for c in part) for part in parts[1:3])
        return (
            named_record and all(numeric_slot(part) for part in parts[3:5])
        ) or (
            len(parts) >= 13
            and sum(numeric_slot(part) for part in parts[6:11]) >= 3
        )

    def _partial_key_is_ambiguous(
        self,
        raw_lines: list[bytes],
        selected_key: str,
    ) -> bool:
        for sum_val in range(128):
            candidate_key = self._create_key_from_sum(sum_val)
            if candidate_key == selected_key:
                continue

            candidate_data = self._decode_lines(raw_lines, candidate_key)
            if not self._has_valid_decoded_text(candidate_data):
                continue
            candidate_data = [value.strip() for value in candidate_data]
            if self._has_supported_identity(candidate_data):
                return True

        return False

    def parse(self, path: str) -> bool:
        self._reset_parse_state()
        source_name = ntpath.basename(path)
        log.info(f"[BIN] Parsing Dossier: {source_name}")
        try:
            with open(path, "rb") as f:
                data = f.read()
        except (OSError, ValueError) as e:
            log.error(f"  Could not read {path}: {e}")
            return False
        return self.parse_bytes(data, source_name)

    def parse_bytes(
        self, data: bytes, source_name: str, *, require_verified_layout: bool = False,
    ) -> bool:
        """Decode a diagnostic input, or enforce the runtime structural contract.

        Legacy fixed-index decoding remains diagnostic compatibility only. Its
        variable tail has no proven census authority. Runtime callers require
        the observed, maintainer-attested BH&H II base v1.38 family.
        """
        self._reset_parse_state()
        raw_lines = data.splitlines(keepends=True)
        fname = ntpath.basename(source_name)
        pName = fname.replace(".txt", "")
        selected_key = self._create_key(pName)
        try:
            player_data = self._decode_lines(raw_lines, selected_key)
        except ValueError:
            # Reject the entire source, not just the affected physical field.
            # Never include original encoded records in diagnostics.
            return self._reject(
                DossierValidationStatus.DECRYPTION_FAILED, fname, len(raw_lines)
            )

        if not self._has_valid_decoded_text(player_data):
            return self._reject(
                DossierValidationStatus.DECRYPTION_FAILED,
                fname,
                len(player_data),
            )

        player_data = [value.strip() for value in player_data]
        # A 161-position payload has a verified marker and partial roster.
        # A different marker is unsupported, never a complete-roster fallback.
        if len(player_data) == 161 and player_data[0] != "160":
            return self._reject(
                DossierValidationStatus.UNSUPPORTED_LAYOUT, fname, len(player_data)
            )
        observed_layout = len(player_data) == 161
        if require_verified_layout and not observed_layout:
            return self._reject(
                DossierValidationStatus.UNSUPPORTED_LAYOUT, fname, len(player_data)
            )
        if observed_layout:
            # This is a count of detailed pilot records, not all active airmen.
            present_pilots = sum(
                bool(record and record.casefold() != "n/a")
                for record in player_data[63:79]
            )
            if player_data[81] != str(present_pilots):
                return self._reject(
                    DossierValidationStatus.INVALID_ROSTER, fname, len(player_data)
                )
        if len(player_data) > _DOSSIER_REQUIRED_LAST_INDEX:
            first_name = player_data[4].strip()
            last_name = player_data[5].strip()
            if any(
                not all(
                    character.isalpha()
                    or character.isdigit()
                    or character in _DOSSIER_NAME_SEPARATORS
                    for character in value
                )
                for value in (first_name, last_name)
            ):
                return self._reject(
                    DossierValidationStatus.DECRYPTION_FAILED,
                    fname,
                    len(player_data),
                )
            if not self._has_supported_identity(player_data):
                return self._reject(
                    DossierValidationStatus.UNSUPPORTED_LAYOUT,
                    fname,
                    len(player_data),
                )

            if (
                len(player_data) <= _DOSSIER_CURRENT_FIXED_LAST_INDEX
                and self._partial_key_is_ambiguous(raw_lines, selected_key)
            ):
                return self._reject(
                    DossierValidationStatus.DECRYPTION_FAILED,
                    fname,
                    len(player_data),
                )

            self.pilot = WoFFPilot()
            self.pilot.source_file = fname
            self.pilot.last_updated = datetime.now().isoformat()

            def safe_get(idx):
                value = (
                    player_data[idx]
                    if len(player_data) > idx and player_data[idx]
                    else ""
                )
                if value.casefold() in _DOSSIER_MISSING_TOKENS:
                    return ""
                return value

            def parse_pilot_integer(
                idx: int, field: str, policy: IntegerPolicy
            ) -> int | None:
                try:
                    return parse_integer(safe_get(idx), policy=policy)
                except InvalidIntegerError as exc:
                    log.warning(
                        "[BIN] Numeric field rejected: source=%s field=%s reason=%s",
                        fname,
                        field,
                        exc,
                    )
                    return None

            # 1. Índices fixos para estatísticas (confirmados no Java)
            self.pilot.fName = first_name
            self.pilot.sName = last_name
            self.pilot.name = f"{self.pilot.fName} {self.pilot.sName}".strip()
            # fixed-index-v1: index 1 is covered by current/short sanitized
            # fixtures and #38 alias tests. Never scan names or birthplaces.
            self.pilot.nation = normalize_nation_evidence(safe_get(1))
            self.pilot.rank = safe_get(3)
            self.pilot.squadron = safe_get(83)
            self.pilot.aircraft = safe_get(84)
            self.pilot.aerodrome = safe_get(88)
            self.pilot.sector = safe_get(89)
            self.pilot.missions = parse_pilot_integer(
                46, "missions", _DOSSIER_UNSIGNED_INTEGER
            )
            self.pilot.claimsCount = parse_pilot_integer(
                16, "claimsCount", _DOSSIER_UNSIGNED_INTEGER
            )
            self.pilot.killsCount = parse_pilot_integer(
                17, "killsCount", _DOSSIER_UNSIGNED_INTEGER
            )
            # Indexes 9-11 are the campaign clock (hour, minute, second). No
            # Dossier field is known to hold the flight time of the career.
            self.pilot.skill = parse_pilot_integer(
                41, "skill", _DOSSIER_UNSIGNED_INTEGER
            )
            self.pilot.reputation = parse_pilot_integer(
                52, "reputation", _DOSSIER_SIGNED_INTEGER
            )
            self.pilot.birthPlace = " ".join(safe_get(_BIRTHPLACE).split())

            # Extração do ID da Foto centralizada (Índice 100)
            photo_id = safe_get(100)
            if photo_id and photo_id.isascii() and photo_id.isdigit():
                self.pilot.photo = photo_id

            # Datas: 6-8 é a data atual da campanha, que avança com o jogo;
            # 12-14 é o alistamento, a chegada ao esquadrão.
            d, m, y = safe_get(6), safe_get(7), safe_get(8)
            if d and m and y:
                self.pilot.startDate = normalize_date(f"{d}/{m}/{y}")

            d, m, y = safe_get(12), safe_get(13), safe_get(14)
            if d and m and y:
                self.pilot.enlisted = normalize_date(f"{d}/{m}/{y}")

            if observed_layout:
                self.pilot.unit = safe_get(2)
                self.pilot.leaveStarted = _last_leave(self.pilot, safe_get(_DAYS_SINCE_LEAVE))

            # 2. Heurísticas Dinâmicas com 'break' (para não capturar valores errados)
            for s in player_data:
                s_clean = s.strip()
                if not s_clean:
                    continue

                if self.pilot.status is None and s_clean in (
                    "Active", "In Service", "Wounded", "KIA", "Leave",
                    "Prisoner", "Dead", "Deceased", "Retired",
                ):
                    self.pilot.status = s_clean
                    continue
                # FIX: Aplica normalize_date() para converter "11/09/1896" -> "1896-09-11".
                if not self.pilot.birthDate and "/" in s_clean and len(s_clean) == 10 and s_clean[2] == "/" and s_clean[5] == "/":
                    self.pilot.birthDate = normalize_date(s_clean)
                    continue
                if not self.pilot.notes and ("joined" in s_clean.lower() or "enlisted" in s_clean.lower()):
                    self.pilot.notes = s_clean
                    continue

            # The one real Dossier examined states the status at index 34. Its
            # own words count, never a match found anywhere else in the file.
            stated = safe_get(34) if observed_layout else self.pilot.status or ""
            if (
                re.fullmatch(r"[A-Za-z][A-Za-z \-]{0,39}", stated)
                and stated.casefold() not in {"none", "unknown"}
            ):
                self.pilot.statedStatus = stated

            self.raw_strings = player_data

            # 3. Extrair Membros do Esquadrão (AI Wingmen)
            self.wingmen = []
            # Verified detailed-member slots are NOT a complete active roster.
            # Neither legacy diagnostics nor observed detail slots prove a census.
            self.roster_complete = False

            # FIX: Lista de patentes expandida para cobrir Britânicos, Franceses e Alemães
            wingmen_ranks = [
                # British (RFC/RNAS/RAF)
                "Lieutenant", "2nd Lieutenant", "Captain", "Major", "Colonel",
                "Flight Lieutenant", "Flight Sergeant", "Sergeant", "Corporal",
                "Private", "Air Mechanic",
                # French. Q2 evidence also confirms source spelling variants
                # without punctuation and with the historical "Adjutant" form.
                "Capitaine", "Sous-Lieutenant", "Sous Lieutenant",
                "Adjudant", "Adjutant", "Sergent", "Caporal",
                "Maréchal-des-logis", "Brigadier",
                # German
                "Hauptmann", "Oberleutnant", "Leutnant", "Rittmeister",
                "Vizefeldwebel", "Feldwebel", "Unteroffizier", "Gefreiter"
            ]

            observed_pilot_ranks, observed_observer_ranks = (
                _observed_rank_profile(
                    self.pilot.nation_code,
                    self.pilot.service_code,
                    self.pilot.squadron,
                    player_data[2],
                )
                if observed_layout else (frozenset(), frozenset())
            )

            squadron_nation = _pilots_nation(player_data) if observed_layout else None
            strangers = 0
            for record_index, s in enumerate(player_data):
                if observed_layout:
                    if record_index not in _OBSERVED_ROSTER_POSITIONS:
                        continue
                    if not s or s.casefold() == "n/a":
                        continue
                    if (
                        record_index in _OBSERVED_OBSERVER_POSITIONS
                        and s == _BLANK_OBSERVER_RECORD
                    ):
                        continue
                    # An invalid slot remains an error, not evidence of absence.
                    expected_count = 36 if record_index < 79 else 32
                    if len(s.split(";")) != expected_count:
                        return self._reject(
                            DossierValidationStatus.INVALID_ROSTER, fname, len(player_data)
                        )
                    if (
                        record_index in _OBSERVED_OBSERVER_POSITIONS
                        and squadron_nation is not None
                        and _stated_nation(s) not in (None, squadron_nation)
                    ):
                        # Not a man of this squadron: see _pilots_nation.
                        strangers += 1
                        continue
                elif record_index <= _DOSSIER_CURRENT_FIXED_LAST_INDEX or ";" not in s:
                    continue
                source_parts = s.strip().split(";")
                parts = [p.strip() for p in source_parts]
                parts[1:3] = (_mended(name, self.pilot.nation_code) for name in parts[1:3])
                known_rank = (
                    parts[0] in (
                        observed_pilot_ranks
                        if record_index < 79 else observed_observer_ranks
                    )
                    if observed_layout else parts[0] in wingmen_ranks
                )
                # Keep rejecting recognized truncated records as well.
                if self._has_roster_shape(parts) or (known_rank and len(parts) >= 3):
                    if not known_rank or any(
                        not name
                        or name.casefold() in _DOSSIER_MISSING_TOKENS
                        or not any(char.isalpha() for char in name)
                        or any(
                            not char.isalpha() and char not in _DOSSIER_NAME_SEPARATORS
                            for char in name
                        )
                        for name in parts[1:3]
                    ):
                        return self._reject(
                            DossierValidationStatus.INVALID_ROSTER, fname, len(player_data)
                        )
                    if len(parts) >= 6:
                        # An explicit missing token may preserve stored status,
                        # but an empty required slot is malformed source input.
                        if not parts[5]:
                            return self._reject(
                                DossierValidationStatus.INVALID_ROSTER,
                                fname,
                                len(player_data),
                            )
                        wingman_numeric: dict[str, int] = {}
                        numeric_field = "unknown"
                        try:
                            for index, numeric_field in (
                                (3, "skill"),
                                (4, "morale"),
                            ):
                                raw_value = parts[index] if len(parts) > index else None
                                parsed_value = parse_integer(
                                    raw_value, policy=_DOSSIER_UNSIGNED_INTEGER
                                )
                                if parsed_value is None:
                                    raise InvalidIntegerError("missing integer value")
                                wingman_numeric[numeric_field] = parsed_value

                            for index, numeric_field in (
                                (11, "missions"),
                                (12, "flminutes"),
                            ):
                                parsed_value = parse_integer(
                                    parts[index] if len(parts) > index else None,
                                    policy=_DOSSIER_UNSIGNED_INTEGER,
                                )
                                if parsed_value is not None:
                                    wingman_numeric[numeric_field] = parsed_value
                        except InvalidIntegerError as exc:
                            log.warning(
                                "[BIN] Numeric field rejected: source=%s "
                                "field=wingman.%s reason=%s",
                                fname,
                                numeric_field,
                                exc,
                            )
                            return self._reject(
                                DossierValidationStatus.INVALID_ROSTER,
                                fname,
                                len(player_data),
                            )

                        w = WoFFWingman()
                        # In the observed layout, [4] is shown as Kills,
                        # not morale. [3] is also not proven to mean skill.
                        # Do not overwrite richer stored values with guesses.
                        present_fields = (
                            {"rank"} if observed_layout else {"rank", "skill", "morale"}
                        )
                        w.rank = parts[0]
                        w.fName = parts[1]
                        if observed_layout:
                            # The slot is the only place where the game says it.
                            w.role = OBSERVER if record_index in _OBSERVED_OBSERVER_POSITIONS else ""
                            present_fields.add("role")
                            w.medals = _medals(parts)
                            present_fields.add("medals")
                        w.sName = parts[2]
                        if not observed_layout:
                            w.skill = wingman_numeric["skill"]
                            w.morale = wingman_numeric["morale"]
                        if parts[5].casefold() not in _DOSSIER_MISSING_TOKENS | {"n/a"}:
                            w.status = parts[5]
                            present_fields.add("status")

                        # Q2: preserve stronger personal/biographical source
                        # evidence without promoting it to a native source ID.
                        if len(parts) > 18:
                            birth_parts = parts[16:19]
                            if all(
                                value
                                and value.casefold() not in _DOSSIER_MISSING_TOKENS
                                for value in birth_parts
                            ):
                                w.birthDate = _drawn_day(
                                    f"{birth_parts[0]}/{birth_parts[1]}/{birth_parts[2]}"
                                )
                        if (
                            len(parts) > 24
                            and parts[24]
                            and parts[24].casefold() not in _DOSSIER_MISSING_TOKENS
                        ):
                            w.evidenceDate = _drawn_day(parts[24])
                        if (
                            len(parts) > 25
                            and parts[25]
                            and parts[25].casefold() not in _DOSSIER_MISSING_TOKENS
                        ):
                            w.evidenceLocation = parts[25]

                        # Biography is field 19 in the supported roster layout.
                        # Empty is authoritative; Null/absent is unavailable.
                        if (
                            len(parts) > 19
                            and parts[19].casefold() not in _DOSSIER_MISSING_TOKENS
                        ):
                            w.bio = source_parts[19]
                            present_fields.add("bio")

                        if "missions" in wingman_numeric:
                            w.missions = wingman_numeric["missions"]
                            present_fields.add("missions")
                        if "flminutes" in wingman_numeric:
                            w.flminutes = wingman_numeric["flminutes"]
                            present_fields.add("flminutes")
                        w.present_fields = frozenset(present_fields)

                        self.wingmen.append(w)
                    else:
                        # A recognized occurrence cannot become absence evidence.
                        return self._reject(
                            DossierValidationStatus.INVALID_ROSTER,
                            fname,
                            len(player_data),
                        )

            if strangers:
                log.info("[BIN] observers of another nation left out: source=%s count=%d", fname, strangers)

            # 4. Extrair Medalhas Recebidas (Índices 19 a 26)
            self.decorations = []
            for i in range(19, 27):
                medal_str = safe_get(i)
                if medal_str and medal_str.lower() != "null":
                    parts = medal_str.split(";")
                    medal_name = parts[0].strip()
                    if medal_name:
                        d = WoFFDecoration()
                        d.name = medal_name
                        d.date = normalize_date(parts[1]) if len(parts) > 1 else ""
                        d.source_file = fname
                        self.decorations.append(d)

            self.has_verified_structure = observed_layout
            self.validation_status = (
                DossierValidationStatus.SUPPORTED_FULL
                if len(player_data) > _DOSSIER_CURRENT_FIXED_LAST_INDEX
                else DossierValidationStatus.SUPPORTED_PARTIAL
            )
            log.info(
                "[BIN] Dossier accepted: source=%s category=%s "
                "layout=%s records=%d authority=%s",
                fname,
                self.validation_status.value,
                _DOSSIER_LAYOUT,
                len(player_data),
                "runtime" if require_verified_layout else "diagnostic",
            )
            return True

        return self._reject(
            DossierValidationStatus.TRUNCATED,
            fname,
            len(player_data),
        )
