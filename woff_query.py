#!/usr/bin/env python3
"""
WoFF Query Tool (CLI)
══════════════════════════════════════════════════════════════════
Ferramenta de linha de comando para consultar os dados extraídos
pelo WoFF Watchdog. Lê diretamente da Base de Dados SQLite.
══════════════════════════════════════════════════════════════════
"""
import argparse
import csv
import json
import os
import sqlite3
import sys
import textwrap
from pathlib import Path

from woff.career_selection import (
    CareerResolutionError,
    CareerSelection,
    list_careers,
    resolve_career,
)
from woff.command_contract import ExitCode, emit_diagnostic
from woff.config import InvalidConfigurationError, WatchdogConfig
from woff.nation import NationService
from woff.repositories.wingman import WingmanRepository
from woff.story_summary import story_lines


class QueryConfigurationError(ValueError):
    """Raised when query configuration cannot identify a safe database."""

class Colors:
    """Gestão de cores ANSI. Desativadas automaticamente se não for um TTY."""
    def __init__(self, enabled: bool = True):
        if enabled:
            self.HEADER = '\033[95m'
            self.BLUE = '\033[94m'
            self.CYAN = '\033[96m'
            self.GREEN = '\033[92m'
            self.YELLOW = '\033[93m'
            self.RED = '\033[91m'
            self.RESET = '\033[0m'
            self.BOLD = '\033[1m'
        else:
            self.HEADER = ''
            self.BLUE = ''
            self.CYAN = ''
            self.GREEN = ''
            self.YELLOW = ''
            self.RED = ''
            self.RESET = ''
            self.BOLD = ''

def get_color(c: Colors, value: int, warn: int, danger: int, reverse: bool = False) -> str:
    if reverse:
        if value <= danger:
            return c.RED
        if value <= warn:
            return c.YELLOW
        return c.GREEN
    else:
        if value >= danger:
            return c.RED
        if value >= warn:
            return c.YELLOW
        return c.GREEN

def _load_config(config_path: str) -> WatchdogConfig | None:
    """The validated configuration, or None when the file does not exist."""
    config = Path(config_path)
    if not config.exists():
        return None
    try:
        with config.open("r", encoding="utf-8") as file:
            cfg = json.load(file)
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise QueryConfigurationError(
            f"Could not read config {config_path}: {error}"
        ) from error
    try:
        return WatchdogConfig.from_dict(cfg)
    except InvalidConfigurationError as error:
        raise QueryConfigurationError(
            f"Config {config_path} is invalid: {error}"
        ) from error


def get_db_path(config_path: str, db_path: str | None) -> str:
    if db_path is not None:
        if not db_path.strip():
            raise QueryConfigurationError("The --db path cannot be empty.")
        return db_path
    config = _load_config(config_path)
    return config.export_path if config is not None else "woff_data.db"


def get_watch_paths(config_path: str) -> list[str]:
    config = _load_config(config_path)
    return list(config.watch_paths) if config is not None else []


def connect_db(db_path: str) -> sqlite3.Connection:
    """Open an existing SQLite export without creating or changing it."""
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"Database not found: {db_path}")

    uri = f"{Path(db_path).resolve().as_uri()}?mode=ro"
    conn = sqlite3.connect(uri, timeout=10.0, uri=True)
    conn.row_factory = sqlite3.Row
    return conn

def export_data(data: list, format_type: str, headers: list):
    """Exporta dados para JSON, CSV ou Markdown."""
    if format_type == "json":
        print(json.dumps(data, indent=2, ensure_ascii=False))
    elif format_type == "csv":
        writer = csv.DictWriter(
            sys.stdout,
            fieldnames=headers,
            extrasaction="ignore",
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(data)
    elif format_type == "md":
        print(f"| {' | '.join(headers)} |")
        print(f"|{'---|' * len(headers)}")
        for row in data:
            vals = [str(row.get(h, "")) for h in headers]
            print(f"| {' | '.join(vals)} |")

def list_pilots(conn, c: Colors, args):
    owns_snapshot = not conn.in_transaction
    if owns_snapshot:
        conn.execute("BEGIN")
    try:
        careers = {career.pilot_id: career for career in list_careers(conn)}
        cursor = conn.execute(
            """
            SELECT id AS pilot_id, name, rank, squadron, status, missions, killsCount
            FROM pilots
            """
        )
        pilots = []
        for row in cursor.fetchall():
            pilot = dict(row)
            pilot["slot"] = careers[str(pilot["pilot_id"])].slot
            pilots.append(pilot)
    finally:
        if owns_snapshot:
            conn.rollback()
    pilots.sort(
        key=lambda pilot: (
            str(pilot["name"]),
            pilot["slot"] is None,
            pilot["slot"] if pilot["slot"] is not None else 0,
            str(pilot["pilot_id"]),
        )
    )

    if args.format != "table":
        export_data(
            pilots,
            args.format,
            [
                "pilot_id",
                "slot",
                "name",
                "rank",
                "squadron",
                "status",
                "missions",
                "killsCount",
            ],
        )
        return

    print(f"\n{c.HEADER}{c.BOLD}✈ Pilots{c.RESET}")
    print("-" * 60)
    if not pilots:
        print(f"{c.YELLOW}No pilot found in the database.{c.RESET}")
        return

    for p in pilots:
        status_color = c.GREEN if p["status"] in ("Active", "In Service") else c.RED
        print(f"{c.BOLD}{p['name']}{c.RESET} ({p['rank']})")
        slot = p["slot"] if p["slot"] is not None else "not linked"
        print(f"  Career ID: {p['pilot_id']} | Slot: {slot}")
        print(f"  Squadron: {p['squadron']} | Status: {status_color}{p['status']}{c.RESET}")
        print(f"  Missions: {p['missions']} | Victories: {p['killsCount']}")
        print()

def _flight_minutes(conn, pilot_id: str, flown: int | None) -> int | None:
    """Add up the mission durations, or None when any flight is not accounted for.

    ``pilots.flminutes`` is not used: earlier versions filled it with the
    seconds of the campaign clock.
    """
    rows = conn.execute(
        "SELECT duration FROM missions WHERE pilotId = ?", (pilot_id,)
    ).fetchall()
    durations = [str(row["duration"] or "").strip() for row in rows]
    if len(durations) != flown or not all(
        text.isascii() and text.isdigit() for text in durations
    ):
        return None
    return sum(int(text) for text in durations)


def show_pilot_details(
    conn, career: CareerSelection, c: Colors
) -> bool:
    cursor = conn.execute("SELECT * FROM pilots WHERE id = ?", (career.pilot_id,))
    p = cursor.fetchone()

    if not p:
        emit_diagnostic("[ERROR] The selected career was not found.")
        return False

    minutes = _flight_minutes(conn, career.pilot_id, p["missions"])
    print(f"\n{c.HEADER}{c.BOLD}🧑‍✈️ Pilot Profile{c.RESET}")
    print("-" * 60)
    slot = career.slot if career.slot is not None else "not linked"
    print(f"{c.BOLD}Career ID:{c.RESET} {career.pilot_id}")
    print(f"{c.BOLD}Slot:{c.RESET} {slot}")
    print(f"{c.BOLD}Name:{c.RESET} {p['name']}")
    affiliation = NationService(p["nation"] or "").presentation()
    print(f"{c.BOLD}Nation:{c.RESET} {affiliation.nation_label or 'Empty'}")
    print(f"{c.BOLD}Service:{c.RESET} {affiliation.service_label or 'Empty'}")
    print(f"{c.BOLD}Rank:{c.RESET} {p['rank']}")
    print(f"{c.BOLD}Squadron:{c.RESET} {p['squadron']}")
    print(f"{c.BOLD}Aircraft:{c.RESET} {p['aircraft']}")
    print(f"{c.BOLD}Base:{c.RESET} {p['aerodrome']} ({p['sector']})")
    print(f"{c.BOLD}Status:{c.RESET} {p['status']}")
    print(f"{c.BOLD}Born:{c.RESET} {p['birthDate']} in {p['birthPlace']}")
    print(f"{c.BOLD}Photo ID:{c.RESET} {p['photo']}")
    print(f"\n{c.CYAN}Career Statistics:{c.RESET}")
    print(f"  Missions flown: {p['missions']}")
    print(f"  Flight minutes: {'Unknown' if minutes is None else minutes}")
    print(f"  Confirmed victories: {p['killsCount']}")
    print(f"  Claims: {p['claimsCount']}")
    print(f"  Skill: {p['skill']} | Reputation: {p['reputation']}")
    return True

def show_rpg_stats(conn, pilot_id, c: Colors):
    """The squadron story of the career, or the older values when it has none."""
    story = story_lines(conn, pilot_id)
    if story is not None:
        print(f"\n{c.CYAN}📖 Squadron story{c.RESET}")
        print("-" * 60)
        for caption, words in story:
            print(f"  {caption}: {words}")
        print("  Part of the WoFF Mate story, not a game record.")
        return

    cursor = conn.execute("SELECT * FROM pilot_rpg_stats WHERE pilotId = ?", (pilot_id,))
    stats = cursor.fetchone()

    print(f"\n{c.CYAN}🧠 RPG State (Phase 2){c.RESET}")
    print("-" * 60)
    if not stats:
        print("  No RPG data calculated.")
        return

    fatigue, morale, stress = stats["fatigue"], stats["morale"], stats["stress"]

    f_color = get_color(c, fatigue, 40, 70)
    m_color = get_color(c, morale, 60, 30, reverse=True)
    s_color = get_color(c, stress, 40, 70)

    print(f"  Fatigue: {f_color}{fatigue}/100{c.RESET} {'█' * (fatigue // 10)}")
    print(f"  Morale : {m_color}{morale}/100{c.RESET} {'█' * (morale // 10)}")
    print(f"  Stress : {s_color}{stress}/100{c.RESET} {'█' * (stress // 10)}")
    print(f"  Updated: {stats['last_updated']}")

def show_missions(conn, pilot_id, c: Colors, args):
    query = """
        SELECT m.pilotId AS pilot_id, m.date, m.time, m.missionType,
               m.aircraft, m.result, m.damageReceived, m.woundsReceived
        FROM missions m
        WHERE m.pilotId = ?
    """
    params = [pilot_id]

    if args.since:
        query += " AND m.date >= ?"
        params.append(args.since)
    if args.type:
        query += " AND m.missionType LIKE ?"
        params.append(f"%{args.type}%")
    if args.result:
        query += " AND m.result LIKE ?"
        params.append(f"%{args.result}%")

    query += " ORDER BY m.date DESC, m.time DESC LIMIT ?"
    params.append(args.limit)

    cursor = conn.execute(query, params)
    missions = [dict(row) for row in cursor.fetchall()]

    if args.format != "table":
        export_data(
            missions,
            args.format,
            [
                "pilot_id",
                "date",
                "time",
                "missionType",
                "aircraft",
                "result",
                "damageReceived",
                "woundsReceived",
            ],
        )
        return

    print(f"\n{c.CYAN}📜 Missions (Filtered: {len(missions)} results){c.RESET}")
    print("-" * 60)
    if not missions:
        print("  No missions match the given filters.")
        return

    for m in missions:
        dmg = f" {c.RED}[Damaged]{c.RESET}" if m["damageReceived"] == 1 else ""
        wnd = f" {c.RED}[Wounded]{c.RESET}" if m["woundsReceived"] == 1 else ""
        print(f"  [{m['date']} {m['time']}] {m['missionType']} ({m['aircraft']}){dmg}{wnd}")
        print(f"    Result: {m['result']}")

def show_diary(conn, pilot_id, c: Colors, args):
    query = """
        SELECT d.pilotId AS pilot_id, d.entry_date, d.narrative
        FROM diary_entries d
        WHERE d.pilotId = ?
    """
    params = [pilot_id]

    if args.since:
        query += " AND d.entry_date >= ?"
        params.append(args.since)

    query += " ORDER BY d.entry_date DESC LIMIT ?"
    params.append(args.limit)

    cursor = conn.execute(query, params)
    entries = [dict(row) for row in cursor.fetchall()]

    if args.format != "table":
        export_data(entries, args.format, ["pilot_id", "entry_date", "narrative"])
        return

    print(f"\n{c.CYAN}📝 Diary (Latest {len(entries)} entries){c.RESET}")
    print("=" * 60)
    if not entries:
        print("  The diary is empty.")
        return

    for d in entries:
        print(f"{c.YELLOW}{d['entry_date']}{c.RESET}")
        indented_narrative = textwrap.indent(d['narrative'], '  ')
        print(indented_narrative)
        print("-" * 60)

def show_wingmen(conn, pilot_id, c: Colors, args):
    owns_read = not conn.in_transaction
    if owns_read:
        conn.execute("BEGIN")
    try:
        retired = WingmanRepository.load_retired_wingman_ids(conn, pilot_id)
        cursor = conn.execute("""
            SELECT s.id, s.pilotId AS pilot_id, s.rank, s.fName, s.sName,
                   s.status, s.skill, s.bio
            FROM squad_members s
            WHERE s.pilotId = ?
        """, (pilot_id,))
        wingmen = []
        for row in cursor.fetchall():
            member = dict(row)
            if member.pop("id") not in retired:
                wingmen.append(member)
    finally:
        if owns_read:
            conn.rollback()

    if args.format != "table":
        export_data(
            wingmen,
            args.format,
            ["pilot_id", "rank", "fName", "sName", "status", "skill", "bio"],
        )
        return

    print(f"\n{c.CYAN}👥 Squadron Members (AI){c.RESET}")
    print("-" * 60)
    if not wingmen:
        print("  No wingmen found.")
        return

    for w in wingmen:
        status_color = c.GREEN if w["status"] == "In Service" else c.RED
        print(f"  {w['rank']} {w['fName']} {w['sName']} (Skill: {w['skill']}) - {status_color}{w['status']}{c.RESET}")
        if w["bio"]:
            print(f"    Bio: {w['bio'][:80]}...")

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="WoFF Query Tool - Query the WoFF Watchdog database")
    selector = ap.add_mutually_exclusive_group()
    selector.add_argument("--pilot", help="Name of the pilot to query (must be unique)")
    selector.add_argument("--pilot-id", help="Persistent ID of the career to query")
    ap.add_argument("--missions", action="store_true", help="Show the pilot's mission history")
    ap.add_argument("--diary", action="store_true", help="Show the pilot's diary")
    ap.add_argument("--wingmen", action="store_true", help="Show the squadron members (AI)")
    ap.add_argument("--config", default="config.json", help="Path to config.json")
    ap.add_argument("--db", default=None, help="Direct path to the SQLite database")
    ap.add_argument("--no-color", action="store_true", help="Disable ANSI colors in the output")

    ap.add_argument("--limit", type=int, default=10, help="Maximum number of records to show (default: 10)")
    ap.add_argument("--since", help="Show records from this date on (format: YYYY-MM-DD)")
    ap.add_argument("--type", help="Filter missions by type (e.g. Patrol, Bombing)")
    ap.add_argument("--result", help="Filter missions by result (e.g. KIA, Damaged, Completed)")
    ap.add_argument("--format", choices=["table", "json", "csv", "md"], default="table", help="Output format")

    args = ap.parse_args(argv)

    detail_count = sum((args.missions, args.diary, args.wingmen))
    has_selector = bool(args.pilot or args.pilot_id)
    if detail_count and not has_selector:
        emit_diagnostic(
            "[ERROR] --missions, --diary and --wingmen require --pilot or --pilot-id."
        )
        return int(ExitCode.USAGE_ERROR)
    if args.format != "table" and has_selector and detail_count != 1:
        emit_diagnostic(
            "[ERROR] Machine-readable pilot queries require exactly one of "
            "--missions, --diary, or --wingmen."
        )
        return int(ExitCode.USAGE_ERROR)

    use_color = sys.stdout.isatty() and not args.no_color
    c = Colors(enabled=use_color)
    conn = None

    try:
        db_path = get_db_path(args.config, args.db)
        conn = connect_db(db_path)

        if not args.pilot and not args.pilot_id:
            list_pilots(conn, c, args)
            if args.format == "table":
                print(
                    "\nTo see one pilot in detail, use: "
                    'woff-query --pilot "Pilot Name"'
                )
        else:
            try:
                career = resolve_career(
                    conn,
                    pilot_id=args.pilot_id,
                    pilot_name=args.pilot,
                )
            except CareerResolutionError as error:
                print(f"[ERROR] {error}", file=sys.stderr)
                return int(ExitCode.USAGE_ERROR)

            if args.format == "table":
                found = show_pilot_details(conn, career, c)
                if found:
                    show_rpg_stats(conn, career.pilot_id, c)
                else:
                    return int(ExitCode.RUNTIME_ERROR)
            else:
                found = True

            if found:
                if args.missions:
                    show_missions(conn, career.pilot_id, c, args)
                if args.wingmen:
                    show_wingmen(conn, career.pilot_id, c, args)
                if args.diary:
                    show_diary(conn, career.pilot_id, c, args)

            if args.format == "table" and not (args.missions or args.wingmen or args.diary):
                print(f"\n{c.YELLOW}Tip: add --missions, --wingmen or --diary to see more.{c.RESET}")

    except (QueryConfigurationError, FileNotFoundError) as error:
        emit_diagnostic(f"[ERROR] {error}")
        return int(ExitCode.USAGE_ERROR)
    except sqlite3.Error as error:
        emit_diagnostic(
            "[SQL ERROR] Could not query the database: "
            f"{error}"
        )
        return int(ExitCode.RUNTIME_ERROR)
    finally:
        if conn:
            conn.close()
    return int(ExitCode.SUCCESS)

if __name__ == "__main__":
    raise SystemExit(main())
