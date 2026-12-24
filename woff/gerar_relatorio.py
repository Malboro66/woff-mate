#!/usr/bin/env python3
"""Generate an extraction report from one explicitly selected configuration."""

from __future__ import annotations

import argparse
import logging
import os
import uuid
from fnmatch import fnmatchcase
from pathlib import Path
from typing import TextIO

from .command_contract import ExitCode
from .config import InvalidConfigurationError, load_config
from .parsers.dossier_parser import WoFFDossierParser
from .parsers.mission_log_parser import WoFFMissionLogParser
from .parsers.pilot_data_parser import WoFFPilotDataParser

logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
log = logging.getLogger("ReportGen")

OUTPUT_FILE = "woff_data_report.txt"
PILOT_DOSSIER_PATTERN = "pilot*dossier.txt"
PILOT_TEXT_PATTERNS = (
    "pilot*log.txt",
    "pilot*claims.txt",
    "pilot*squads.txt",
)
SUPPORTED_PILOT_PATTERNS = (PILOT_DOSSIER_PATTERN, *PILOT_TEXT_PATTERNS)


class ReportGenerationError(RuntimeError):
    """Raised when a selected source exists but cannot be parsed."""


def _display_value(value: object) -> object:
    """Preserve valid falsey values while labelling actually missing fields."""

    return "Empty" if value is None or value == "" else value


def _write_report(report: TextIO, valid_paths: list[str]) -> None:
    pilot_files: list[str] = []
    mission_log_path: str | None = None

    for path in valid_paths:
        pilot_files.extend(
            str(entry)
            for entry in Path(path).iterdir()
            if entry.is_file()
            and any(
                fnmatchcase(entry.name.lower(), pattern)
                for pattern in SUPPORTED_PILOT_PATTERNS
            )
        )
        potential_log = os.path.join(path, "mission.log")
        if os.path.isfile(potential_log):
            mission_log_path = potential_log

    report.write("═" * 60 + "\n")
    report.write("DATA EXTRACTION REPORT - WoFF BHaH II Watchdog\n")
    report.write("═" * 60 + "\n\n")

    for pilot_file in sorted(pilot_files):
        filename = os.path.basename(pilot_file).lower()

        if fnmatchcase(filename, PILOT_DOSSIER_PATTERN):
            report.write(
                f"📦 SOURCE: {filename} (Encrypted Binary File)\n"
            )
            report.write("-" * 60 + "\n")
            parser = WoFFDossierParser()
            if not parser.parse(pilot_file):
                raise ReportGenerationError(
                    f"Could not process the dossier {filename}."
                )
            pilot = parser.pilot
            report.write(
                "Non-authoritative diagnostic: "
                + ("verified" if parser.has_verified_structure else "unverified legacy")
                + " structure; detailed members are not a complete roster.\n"
            )
            if pilot:
                affiliation = pilot.affiliation.presentation()
                data = [
                    ("Full Name", pilot.name, "Indexes 4, 5"),
                    ("Nation", affiliation.nation_label, "Index 1"),
                    ("Service", affiliation.service_label, "Index 1"),
                    ("Rank", pilot.rank, "Index 3"),
                    ("RPG Status", pilot.status, "Dynamic Mapping"),
                    ("Date of Birth", pilot.birthDate, "Dynamic Mapping"),
                    ("Place of Birth", pilot.birthPlace, "Index 92"),
                    ("Photo ID", pilot.photo, "Index 100"),
                    ("Current Squadron", pilot.squadron, "Index 83"),
                    ("Current Aircraft", pilot.aircraft, "Index 84"),
                    ("Total Missions", pilot.missions, "Index 46"),
                    ("Confirmed Victories", pilot.killsCount, "Index 17"),
                    ("Skill", pilot.skill, "Index 41"),
                ]
                for name, value, origin in data:
                    report.write(
                        f"  -> {name}: {_display_value(value)} "
                        f"(Source: {origin})\n"
                    )
                if parser.decorations:
                    report.write("  -> Medals:\n")
                    for decoration in parser.decorations:
                        report.write(f"     - {decoration.name}\n")
                if parser.wingmen:
                    report.write("  -> Wingmen:\n")
                    for wingman in parser.wingmen:
                        report.write(
                            f"     - {wingman.rank} {wingman.fName} "
                            f"{wingman.sName}\n"
                        )
            report.write("\n")
            continue

        if any(fnmatchcase(filename, pattern) for pattern in PILOT_TEXT_PATTERNS):
            report.write(f"📦 SOURCE: {filename} (Delimited Text File)\n")
            report.write("-" * 60 + "\n")
            parser = WoFFPilotDataParser()
            parsed = parser.parse(pilot_file)
            if not parser.is_complete or (
                not parsed and not parser.valid_empty
            ):
                raise ReportGenerationError(
                    f"Could not process the pilot file {filename}."
                )
            if parser.pilot:
                report.write(f"  -> Squadron: {parser.pilot.squadron}\n")
                report.write(f"  -> Base: {parser.pilot.aerodrome}\n")
            report.write(f"  -> Missions extracted: {len(parser.missions)}\n")
            report.write(f"  -> Victories extracted: {len(parser.victories)}\n\n")

    if mission_log_path:
        report.write("🛫 SOURCE: mission.log (Flight Plan)\n")
        report.write("=" * 60 + "\n")
        parser = WoFFMissionLogParser()
        if not parser.parse(mission_log_path):
            raise ReportGenerationError("Could not process mission.log.")
        mission = parser.mission
        if mission:
            report.write(f"  -> Date: {mission.date}\n")
            report.write(f"  -> Aircraft: {mission.aircraft}\n")
            if parser.pilot:
                report.write(f"  -> Squadron: {parser.pilot.squadron}\n")
            report.write(f"  -> Waypoints extracted: {len(parser.flight_plan)}\n")
            for waypoint in parser.flight_plan[:3]:
                report.write(
                    f"     -> {waypoint['type']} "
                    f"(Lat: {waypoint['lat']}, Lon: {waypoint['lon']})\n"
                )
        report.write("\n")

    report.write("═" * 60 + "\n")
    report.write("END OF REPORT\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate an auditable report from the configured WoFF files."
    )
    parser.add_argument(
        "--config",
        default="config.json",
        help="Path to config.json (default: config.json)",
    )
    args = parser.parse_args(argv)

    log.info("Starting report generation...")
    try:
        config = load_config(args.config)
    except InvalidConfigurationError as error:
        log.error("Invalid configuration: %s", error)
        return int(ExitCode.USAGE_ERROR)

    valid_paths = [path for path in config.watch_paths if os.path.isdir(path)]
    if not valid_paths:
        log.error("No valid path found in the selected configuration.")
        return int(ExitCode.USAGE_ERROR)

    output_path = Path.cwd() / OUTPUT_FILE
    # The name is chosen here because, on Windows, ``tempfile`` before Python 3.13
    # retries almost without end in a folder that refuses new files.
    temporary_path = output_path.with_name(f".{OUTPUT_FILE}.{uuid.uuid4().hex}.tmp")
    try:
        with open(temporary_path, "x", encoding="utf-8") as report:
            _write_report(report, valid_paths)
            report.flush()
            os.fsync(report.fileno())
        os.replace(temporary_path, output_path)
    except Exception as error:  # noqa: BLE001 - command boundary: log and exit with an error
        log.error("Could not generate the report: %s", error)
        return int(ExitCode.RUNTIME_ERROR)
    finally:
        # Always tried: an interruption can arrive while ``open`` is returning.
        try:
            temporary_path.unlink(missing_ok=True)
        except OSError as error:
            if os.path.lexists(temporary_path):
                log.warning("Could not remove %s: %s", temporary_path, error)

    log.info("Report generated: %s", output_path.resolve())
    return int(ExitCode.SUCCESS)


if __name__ == "__main__":
    raise SystemExit(main())
