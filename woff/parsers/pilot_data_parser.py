#!/usr/bin/env python3
"""
Parser de Dados do Piloto (parsers/pilot_data_parser.py)
══════════════════════════════════════════════════════════════════
"""
import logging
import os
import re

from ..models import (
    WoFFClaimConfirmation,
    WoFFMission,
    WoFFPilot,
    WoFFServiceRecord,
    WoFFVictory,
    stable_source_record_key,
)
from ..normalization import (
    ConfirmationState,
    normalize_date,
    normalize_mission_type,
    normalize_place,
    normalize_time,
    normalize_victory_type,
    parse_confirmation,
    split_claim_text,
)

log = logging.getLogger("WoFFWatch")

STATUS_LENGTH = 500  # Characters of a mission report that may state how the flight ended.

# The second one is that of a two-seater.
_LANDED_HOME = (
    "final status: you landed at your home field",
    "final status: your observer is relieved - you landed back at your home field",
)
_NEVER_GOING = (
    "final status: you landed on the ground - but you never really got going",
    "final status: still at home field - you never really got going",
)
_OBSERVED_OUTCOMES = (
    *_LANDED_HOME, *_NEVER_GOING,
    "final status: you were shot down", "final status: you were forced to land",
)


class WoFFPilotDataParser:
    def __init__(self):
        self.pilot: WoFFPilot | None = None
        self.missions: list[WoFFMission] = []
        self.victories: list[WoFFVictory] = []
        self.confirmations: list[WoFFClaimConfirmation] = []
        self.service_records: list[WoFFServiceRecord] = []
        self.valid_empty = False
        self.rejected_records = 0
        self.declared_records: int | None = None
        self.observed_records = 0

    @property
    def has_rejected_records(self) -> bool:
        """Report whether any candidate record was rejected in the last parse."""

        return self.rejected_records > 0

    @property
    def is_complete(self) -> bool:
        """Report whether every physical record satisfies the source contract."""

        count_matches = (
            self.declared_records is None
            or self.declared_records == self.observed_records
        )
        return not self.has_rejected_records and count_matches

    def _reset_parse_status(self) -> None:
        self.valid_empty = False
        self.rejected_records = 0
        self.declared_records = None
        self.observed_records = 0

    @staticmethod
    def _raw_fields(line: str) -> list[str]:
        """Split a record while preserving internal empty fields.

        A terminal semicolon creates exactly one synthetic empty field.  Remove
        that field only; an empty field immediately before it remains intact.
        """
        parts = line.split(";")
        if not parts[-1].strip():
            parts.pop()
        return parts

    @classmethod
    def _normalized_fields(cls, line: str) -> list[str]:
        return [part.strip() for part in cls._raw_fields(line)]

    @staticmethod
    def _mission_result(marker: str, notes: str) -> str:
        """Classify one mission, preferring the simulator's own fixed wording.

        The death marker and report openings were observed in real logs. The
        first ``Final Status:`` sentence states the player's own fate; the rest
        of the report may describe other airmen, so it cannot prove a death.
        """
        died = marker.casefold() == "died in line of duty"
        opening = notes.casefold()
        shot_down = opening.startswith("final status: you were shot down")
        if died:
            return (
                "Shot Down — Died in Line of Duty" if shot_down
                else "Died in Line of Duty"
            )
        if shot_down:
            return "Shot Down"
        if opening.startswith(_LANDED_HOME):
            return "Completed"
        # The commander's report may describe another airman's crash.
        crashed = "crash" in re.split(
            r"[kc]ommandant report|c\.o\. report", opening, maxsplit=1
        )[0]
        if opening.startswith(_NEVER_GOING):
            return "Crash Landing — Survived" if crashed else "Never Got Going"
        own_fate = (
            re.split(r"[.!]", opening, maxsplit=1)[0]
            if opening.startswith("final status:") else opening
        )
        if "killed" in own_fate and not own_fate.startswith("final status: your observer"):
            return "Shot Down — KIA"
        if own_fate.startswith("final status: you were forced to land"):
            if crashed:
                return "Crash Landing — Survived"
            if "within friendly lines" in own_fate:
                return "Force-Landed (Friendly Lines)"
            return "Force-Landed"
        if crashed:
            return "Crash Landing — Survived"
        # A fate that the simulator states in unknown words is not a safe landing.
        return "" if opening.startswith("final status:") else "Completed"

    @staticmethod
    def _read_outcome(mission: WoFFMission, marker: str, notes: str) -> None:
        """Tell a result that the report states from one given for lack of evidence."""
        opening = notes.casefold()
        reported = opening.startswith(_OBSERVED_OUTCOMES)
        mission.resultStated = reported or marker.casefold() == "died in line of duty"
        mission.landedHome = opening.startswith(_LANDED_HOME) if reported else None

    @staticmethod
    def _reports_damage(notes: str) -> bool:
        """Accept damage only right after the simulator's own status sentence."""
        return re.match(
            r"final status: (?:you|your observer is relieved - you) [^.!]*[.!]\s+aircraft (?!not\b)(?:\w+ )?damaged\b",
            notes.lstrip(),
            re.I,
        ) is not None

    @staticmethod
    def _is_zero_mission_header(parts: list[str]) -> bool:
        expected = ("day", "month", "year", "hour", "minute")
        return len(parts) == 10 and tuple(value.lower() for value in parts[:5]) == expected

    # Attested zero-count PilotClaims v1.38 metadata, not a victory row.
    _ZERO_CLAIMS_HEADER = (
        "day", "month", "year", "hour", "minute",
        "missionregion", "missionbase", "missiontype", "aircraftname",
        "claimqty", "enemycraftname", "circumstances", "aircrafttruncatedname",
    )

    @classmethod
    def _is_zero_claims_header(cls, parts: list[str]) -> bool:
        return tuple(field.casefold() for field in parts) == cls._ZERO_CLAIMS_HEADER

    @staticmethod
    def _claim_text(fields: list[str]) -> tuple[str, list[str]]:
        """The text of a claim, as the player typed it, and the fields after it.

        The player's own words may hold semicolons. The game ends the text with the
        witness and its decision, so the last field with one of them closes it.
        """
        ends = [index for index, part in enumerate(fields) if re.search(
            r"\bwitnessed by:|\bstatus\s*:\s*\w+\s*\Z", part, re.I)]
        end = ends[-1] + 1 if ends else 1
        return ";".join(fields[:end]).strip(), [part.strip() for part in fields[end:]]

    @staticmethod
    def _has_claim_confirmation_signature(parts: list[str]) -> bool:
        return len(parts) > 5 and parts[5].lower().startswith(
            "confirmation received of claim submitted on:"
        )

    @classmethod
    def _claim_confirmation(cls, parts: list[str], line: str) -> WoFFClaimConfirmation | None:
        """Read a confirmation record, or nothing when any of it is in doubt.

        After its own date, the record repeats the claim: mission date and time,
        region, base, mission type, aircraft, number, enemy aircraft, the
        player's text with the game's decision at its end, and other details.
        """
        claim = [parts[5].partition(":")[2], *parts[6:]]
        # The player's text may hold semicolons, or words that look like a decision.
        # The game writes its decision after that text, so only the last one counts.
        decisions = [
            part for part in claim[11:] if re.search(r"\bstatus\s*:|confirmed\b", part, re.I)
        ]
        if not decisions or not re.search(r"\bstatus\s*:\s*confirmed\Z", decisions[-1], re.I):
            return None
        try:
            date, time = cls._validated_date_time(parts)
            mission_date, mission_time = cls._validated_date_time(claim)
        except ValueError:
            return None
        if not claim[8] or not claim[10] or (date, time) < (mission_date, mission_time):
            return None
        return WoFFClaimConfirmation(
            mission_date, mission_time, claim[8], claim[10], date, time,
            split_claim_text(cls._claim_text(cls._raw_fields(line)[16:])[0])[0],
        )

    @staticmethod
    def _formation_count(sentence: str, report: str) -> int | None:
        """A count that the report states exactly once."""
        counts = re.findall(sentence, report)
        return int(counts[0]) if len(counts) == 1 else None

    @classmethod
    def _read_formation(cls, mission: WoFFMission, report: str) -> None:
        """Read the formation's outcome from the whole report.

        Only the sentences observed in a real log count. Other wording stays unknown.
        """
        mission.formationTookOff = cls._formation_count(
            r"\bA total of ([0-9]{1,3}) machines took off successfully\.", report
        )
        mission.formationLanded = cls._formation_count(
            r"(?<!\S)([0-9]{1,3}) machines landed safely!", report
        )
        mission.formationShotDownEnemy = (
            "We managed to shoot down some enemy aircraft!" in report
        )

    @staticmethod
    def _declared_record_count(lines: list[str]) -> int | None:
        for raw_line in lines:
            marker = raw_line.strip()
            if marker:
                return int(marker) if marker.isdigit() else None
        return None

    @staticmethod
    def _validated_date_time(parts: list[str]) -> tuple[str, str]:
        day = parts[0].replace("/", "").strip()
        month = parts[1].replace("/", "").strip()
        year = parts[2].strip()
        hour = parts[3].lower().removesuffix("h").strip()
        minute = parts[4].strip()
        if not all(
            value.isascii() and value.isdigit()
            for value in (day, month, year, hour, minute)
        ):
            raise ValueError("date or time contains a non-numeric component")
        canonical_date = normalize_date(f"{day}/{month}/{year}")
        canonical_time = normalize_time(f"{hour}:{minute}")
        if not canonical_date or not canonical_time:
            raise ValueError("date or time is outside the calendar contract")
        return canonical_date, canonical_time

    @staticmethod
    def _log_rejected(path: str, line_number: int, category: str,
                      field_count: int, reason: str) -> None:
        log.warning(
            "[TXT] PilotLog record rejected: source=%s line=%d "
            "category=%s fields=%d reason=%s",
            os.path.basename(path), line_number, category, field_count, reason,
        )

    @staticmethod
    def _log_source_rejected(
        path: str,
        line_number: int,
        source_kind: str,
        field_count: int,
        reason: str,
    ) -> None:
        log.warning(
            "[TXT] %s record rejected: source=%s line=%d fields=%d reason=%s",
            source_kind,
            os.path.basename(path),
            line_number,
            field_count,
            reason,
        )

    def _log_count_mismatch(self, path: str, source_kind: str) -> None:
        if (
            self.declared_records is not None
            and self.declared_records != self.observed_records
        ):
            log.warning(
                "[TXT] %s record count mismatch: source=%s declared=%d "
                "observed=%d",
                source_kind,
                os.path.basename(path),
                self.declared_records,
                self.observed_records,
            )

    def parse(self, path: str) -> bool:
        self._reset_parse_status()
        try:
            with open(path, "rb") as source:
                data = source.read()
        except (OSError, ValueError) as e:
            log.error(f"  Could not read {path}: {e}")
            return False
        return self.parse_bytes(data, os.path.basename(path))

    def parse_bytes(self, data: bytes | str, source_name: str) -> bool:
        """Parse verified bytes without reopening their source path."""
        self._reset_parse_status()
        fname = os.path.basename(source_name).lower()
        if "dossier" in fname:
            return False

        pilot_match = re.match(r"(pilot\d+)", fname, re.I)
        if not pilot_match:
            return False

        pilot_name = pilot_match.group(1).replace("pilot", "Pilot ")

        content = data.decode("cp1252", errors="replace") if isinstance(data, bytes) else data
        lines = content.splitlines(keepends=True)
        if "squads" in fname:
            return self._parse_squads(lines, source_name, pilot_name)
        elif "log" in fname:
            return self._parse_log(lines, source_name, pilot_name)
        elif "claims" in fname:
            return self._parse_claims(lines, source_name, pilot_name)
        return False

    def _parse_squads(self, lines: list[str], path: str, pilot_name: str) -> bool:
        log.info(f"[TXT] Parsing squadrons: {os.path.basename(path)}")
        try:
            self.declared_records = self._declared_record_count(lines)
            latest_pilot: WoFFPilot | None = None
            for line_number, raw_line in enumerate(lines, start=1):
                line = raw_line.rstrip("\r\n")
                if not line.strip() or line.strip().isdigit():
                    continue

                self.observed_records += 1
                parts = self._normalized_fields(line)
                if len(parts) < 12:
                    self.rejected_records += 1
                    self._log_source_rejected(
                        path,
                        line_number,
                        "PilotSquads",
                        len(parts),
                        "incomplete record",
                    )
                    continue

                try:
                    start_date, start_time = self._validated_date_time(parts)
                    p = WoFFPilot()
                    p.name = pilot_name
                    p.source_file = os.path.basename(path)
                    p.squadron = parts[7]
                    p.aircraft = parts[8]
                    p.aerodrome = parts[6]
                    p.sector = parts[5]
                    rank_match = re.search(r"rank:\s*([^\.]+)", parts[10], re.I)
                    if rank_match:
                        p.rank = rank_match.group(1).strip()
                    p.startDate = start_date
                    latest_pilot = p
                    self.service_records.append(WoFFServiceRecord(
                        start_date, start_time, parts[5], parts[6], parts[7], parts[8], parts[10], parts[11]))
                except (ValueError, IndexError) as exc:
                    self.rejected_records += 1
                    self._log_source_rejected(
                        path,
                        line_number,
                        "PilotSquads",
                        len(parts),
                        str(exc),
                    )

            self._log_count_mismatch(path, "PilotSquads")
            if latest_pilot is not None:
                self.pilot = latest_pilot
            return latest_pilot is not None
        except Exception as e:  # noqa: BLE001 - parser boundary: log and return False
            log.error(f"  Could not read {path}: {e}")
            return False

    def _parse_log(self, lines: list[str], path: str, pilot_name: str) -> bool:
        log.info(f"[TXT] Parsing mission log: {os.path.basename(path)}")
        try:
            self.declared_records = self._declared_record_count(lines)
            saw_zero_header = False
            for line_number, raw_line in enumerate(lines, start=1):
                line = raw_line.rstrip("\r\n")
                if not line.strip() or line.strip().isdigit():
                    continue
                parts = self._normalized_fields(line)
                if self._is_zero_mission_header(parts):
                    saw_zero_header = True
                    continue
                self.observed_records += 1
                if self._has_claim_confirmation_signature(parts):
                    if len(parts) < 26:
                        self.rejected_records += 1
                        self._log_rejected(
                            path, line_number, "truncated-claim-confirmation",
                            len(parts),
                            "claim confirmation has fewer than 26 fields",
                        )
                    elif confirmation := self._claim_confirmation(parts, line):
                        self.confirmations.append(confirmation)
                    else:
                        log.warning(
                            "[TXT] PilotLog confirmation not understood: "
                            "source=%s line=%d category=unknown-confirmation",
                            os.path.basename(path),
                            line_number,
                        )
                    continue

                if len(parts) < 20:
                    self.rejected_records += 1
                    self._log_rejected(
                        path, line_number, "incomplete", len(parts),
                        "unsupported logical field count",
                    )
                    continue

                try:
                    mission_date, mission_time = self._validated_date_time(parts)
                    m = WoFFMission()
                    m.source_file = os.path.basename(path)
                    m.pilotId = pilot_name
                    m.date = mission_date
                    m.time = mission_time
                    m.sector = parts[5]
                    m.aircraft = parts[8]
                    m.rawMissionType = parts[7]
                    m.missionType = normalize_mission_type(m.rawMissionType)
                    m.duration = parts[10]
                    m.squadron = parts[13]
                    m.woundsReceived = False
                    m.aerodrome = parts[6]
                    m.targetType = parts[14]
                    m.targetName = parts[15]
                    if normalize_place(parts[16], parts[17]) is not None:
                        m.targetLatitude, m.targetLongitude = parts[16], parts[17]
                    m.notes = ";".join(parts[19:])
                    self._read_formation(m, m.notes)
                    # The outcome keeps coming from the part that earlier versions stored,
                    # so that reading a flight again never changes its result.
                    status = m.notes[:STATUS_LENGTH]
                    m.damageReceived = self._reports_damage(status)
                    m.result = self._mission_result(parts[9], status)
                    self._read_outcome(m, parts[9], status)
                    self.missions.append(m)
                except (ValueError, IndexError) as exc:
                    self.rejected_records += 1
                    self._log_rejected(
                        path, line_number, "malformed", len(parts), str(exc),
                    )

            self._log_count_mismatch(path, "PilotLog")

            # FIX: Criar placeholder pilot se não existir para que o handler e DB o possam usar
            if not self.pilot:
                self.pilot = WoFFPilot(name=pilot_name, source_file=os.path.basename(path))

            self.valid_empty = (
                not self.missions
                and not self.has_rejected_records
                and self.is_complete
                and (self.declared_records == 0 or saw_zero_header)
            )
            return bool(self.missions)
        except Exception as e:  # noqa: BLE001 - parser boundary: log and return False
            log.error(f"  Could not read {path}: {e}")
            return False

    def _parse_claims(self, lines: list[str], path: str, pilot_name: str) -> bool:
        log.info(f"[TXT] Parsing victories (claims): {os.path.basename(path)}")
        try:
            self.declared_records = self._declared_record_count(lines)
            # Metadata admission is restricted to the first two nonempty
            # lines: an explicit zero count and one exact ordered header.
            first_nonempty = next(
                (i for i, raw in enumerate(lines) if raw.strip()), None
            )
            zero_prelude = (
                first_nonempty is not None
                and lines[first_nonempty].strip() == "0"
            )
            header_line = None
            if zero_prelude and first_nonempty is not None:
                second_nonempty = next(
                    (i for i in range(first_nonempty + 1, len(lines))
                     if lines[i].strip()), None
                )
                if second_nonempty is not None and self._is_zero_claims_header(
                    self._normalized_fields(lines[second_nonempty].rstrip("\r\n"))
                ):
                    header_line = second_nonempty
            for line_number, raw_line in enumerate(lines, start=1):
                line = raw_line.rstrip("\r\n")
                if not line.strip():
                    continue
                if header_line is not None and line_number == header_line + 1:
                    continue
                if line.strip().isdigit():
                    # Only the initial counter is source metadata. Subsequent
                    # numeric lines are malformed candidate records.
                    if line_number - 1 == first_nonempty:
                        continue

                self.observed_records += 1
                parts = self._normalized_fields(line)
                if len(parts) < 12:
                    self.rejected_records += 1
                    self._log_source_rejected(
                        path,
                        line_number,
                        "PilotClaims",
                        len(parts),
                        "incomplete record",
                    )
                    continue

                try:
                    victory_date, victory_time = self._validated_date_time(parts)
                    v = WoFFVictory()
                    v.source_file = os.path.basename(path)
                    v.source_record_key = stable_source_record_key(
                        "victory", path, line_number
                    )
                    v.pilotId = pilot_name
                    v.date = victory_date
                    v.time = victory_time
                    v.sector = parts[5]
                    v.aircraft = parts[8]
                    v.enemyType = parts[10]
                    v.victoryType = normalize_victory_type(parts[11])
                    told, enemy = self._claim_text(self._raw_fields(line)[11:])
                    v.account, v.witnesses = split_claim_text(told)
                    confirmation = parse_confirmation(told, embedded_marker=True)
                    v.confirmed = confirmation.authoritative_value
                    if confirmation is ConfirmationState.UNKNOWN:
                        log.warning(
                            "[TXT] PilotClaims confirmation unresolved: "
                            "source=%s line=%d category=unknown-confirmation",
                            os.path.basename(path),
                            line_number,
                        )
                    if len(enemy) > 8:
                        v.enemyUnit = enemy[6]
                        v.enemyAirman = f"{enemy[7]} {enemy[8]}".strip()
                    if len(parts) > 20:
                        v.formerWitnesses = f"{parts[18]} - {parts[19]} {parts[20]}".strip()
                    self.victories.append(v)
                except (ValueError, IndexError) as exc:
                    self.rejected_records += 1
                    self._log_source_rejected(
                        path,
                        line_number,
                        "PilotClaims",
                        len(parts),
                        str(exc),
                    )

            self._log_count_mismatch(path, "PilotClaims")

            # FIX: Criar placeholder pilot se não existir
            if not self.pilot:
                self.pilot = WoFFPilot(name=pilot_name, source_file=os.path.basename(path))

            self.valid_empty = (
                not self.victories
                and self.declared_records == 0
                and not self.has_rejected_records
                and self.is_complete
            )
            return bool(self.victories)
        except Exception as e:  # noqa: BLE001 - parser boundary: log and return False
            log.error(f"  Could not read {path}: {e}")
            return False
