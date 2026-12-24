#!/usr/bin/env python3
"""
WoFF Journal Editor
══════════════════════════════════════════════════════════════════
Ferramenta que permite ao utilizador editar o seu Diário de Bordo.
Exporta o diário para um ficheiro de texto, abre o editor padrão,
e importa as alterações de volta para a Base de Dados.
══════════════════════════════════════════════════════════════════
"""
import argparse
import json
import os
import platform
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from woff.career_selection import CareerResolutionError, resolve_career


def get_db_path():
    config_path = "config.json"
    if os.path.exists(config_path):
        with open(config_path, encoding="utf-8") as f:
            cfg = json.load(f)
            return cfg.get("export_path", "woff_data.db")
    return "woff_data.db"

def export_diary_to_file(conn, pilot_id: str, filepath: str) -> dict[str, tuple[str, str]]:
    """Write the diary to a text file and return the date and text of each entry by ID."""
    pilot = conn.execute(
        "SELECT name FROM pilots WHERE id = ?",
        (pilot_id,),
    ).fetchone()
    if pilot is None:
        raise ValueError(f"Selected pilot {pilot_id} no longer exists")
    pilot_name = str(pilot[0])
    cursor = conn.execute("""
        SELECT d.id, d.entry_date, d.narrative
        FROM diary_entries d
        WHERE d.pilotId = ?
        ORDER BY d.entry_date ASC
    """, (pilot_id,))
    entries = cursor.fetchall()

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(f"DIARY OF {pilot_name.upper()}\n")
        f.write(f"CAREER ID: {pilot_id}\n")
        f.write(
            "INSTRUCTIONS: Edit the text freely. An empty narrative, or one "
            "with only spaces, cancels the import and leaves the database "
            "unchanged. To DELETE an entry, delete its whole block "
            "(including the === ID === and DATE lines). Save and close the file "
            "to apply the changes.\n"
        )
        f.write("=" * 60 + "\n")
        for entry in entries:
            f.write(f"=== ID: {entry['id']} ===\n")
            f.write(f"DATE: {entry['entry_date']}\n")
            f.write(f"{entry['narrative']}\n")
            f.write("=" * 60 + "\n")
    return {
        str(entry["id"]): (str(entry["entry_date"]).strip(), str(entry["narrative"]).strip())
        for entry in entries
    }


def _database_path(conn) -> Path:
    for _, name, filename in conn.execute("PRAGMA database_list"):
        if name == "main" and filename:
            return Path(filename).resolve()
    raise RuntimeError("Diary backup requires a file-backed SQLite database")


def _reserve_backup_path(database_path: Path) -> Path:
    backup_dir = database_path.parent / ".woff-diary-backups"
    backup_dir.mkdir(mode=0o700, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    counter = 0
    while True:
        suffix = "" if counter == 0 else f".{counter}"
        candidate = backup_dir / (
            f"{database_path.name}.{timestamp}{suffix}.backup.sqlite"
        )
        try:
            descriptor = os.open(candidate, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            counter += 1
            continue
        try:
            os.close(descriptor)
        except Exception:
            candidate.unlink(missing_ok=True)
            raise
        return candidate


def _copy_database_backup(source, destination):
    source.backup(destination)


def _backup_integrity_check(conn):
    return conn.execute("PRAGMA integrity_check").fetchone()


def _commit_import(conn):
    conn.commit()


def _create_pre_import_backup(conn) -> Path:
    database_path = _database_path(conn)
    backup_path = None
    source = None
    destination = None
    try:
        backup_path = _reserve_backup_path(database_path)
        source_uri = database_path.as_uri() + "?mode=ro"
        source = sqlite3.connect(source_uri, uri=True)
        destination = sqlite3.connect(backup_path)
        _copy_database_backup(source, destination)
        if _backup_integrity_check(destination) != ("ok",):
            raise RuntimeError("Diary backup integrity check failed")
        destination.close()
        destination = None
        source.close()
        source = None
        return backup_path
    except Exception as exc:
        close_error = None
        for backup_conn in (destination, source):
            if backup_conn is not None:
                try:
                    backup_conn.close()
                except Exception as error:  # noqa: BLE001 - reported below, with the backup failure as its cause
                    close_error = error
        if backup_path is not None:
            try:
                backup_path.unlink(missing_ok=True)
            except Exception as error:  # noqa: BLE001 - raised again, with the backup failure as its cause
                raise RuntimeError(
                    f"Diary backup failed and incomplete backup could not be removed: {error}"
                ) from exc
        failure = close_error if close_error is not None else exc
        raise RuntimeError(f"Diary backup failed: {failure}") from exc

def import_diary_from_file(
    conn, filepath: str, pilot_id: str, exported: dict[str, tuple[str, str]] | None = None
):
    """Apply an edited diary file using a transaction owned by this function.

    ``exported`` is what ``export_diary_to_file`` returned for this file. Only
    differences from it are applied, so entries that were stored or changed in
    the database during the edit are kept. Without it, the file replaces the
    whole diary of the pilot.

    The supplied connection must not have an active transaction. This function
    starts, commits, or rolls back its complete import transaction itself.
    """
    if conn.in_transaction:
        raise ValueError("Diary import requires a connection without an active transaction")

    with open(filepath, encoding="utf-8") as f:
        content = f.read()

    imported_entries = []
    parsed_ids = set()
    blocks = content.split("=" * 60)[1:] # Ignora o cabeçalho inicial
    for block_number, block in enumerate(blocks, start=1):
        block = block.strip()
        if not block:
            continue

        lines = block.split("\n")
        id_line = lines[0]
        if not id_line.startswith("=== ID:") or not id_line.endswith("==="):
            raise ValueError(f"Diary block {block_number} is missing a valid ID field")
        entry_id = id_line[len("=== ID:"):-len("===")].strip()
        if not entry_id:
            raise ValueError(f"Diary block {block_number} has an empty ID field")
        if len(lines) < 2 or not lines[1].startswith(("DATE:", "DATA:")):
            raise ValueError(f"Diary block {block_number} is missing a DATE field")
        # DATA: is the label used by files exported before the English version.
        entry_date = lines[1][len("DATE:"):].strip()
        if not entry_date:
            raise ValueError(f"Diary block {block_number} has an empty DATE field")
        if entry_id in parsed_ids:
            raise ValueError(f"Duplicate diary entry ID: {entry_id}")
        parsed_ids.add(entry_id)
        narrative = "\n".join(lines[2:]).strip()
        if not narrative:
            raise ValueError(
                f"Diary entry {entry_id} has an empty narrative. "
                "Remove the entire block to delete the entry."
            )
        imported_entries.append((entry_id, entry_date, narrative))

    imported_ids = set(parsed_ids)
    cursor = conn.cursor()
    owners = []
    transaction_started = False
    backup_path = None
    try:
        cursor.execute("BEGIN IMMEDIATE")
        transaction_started = True

        pilot_exists = cursor.execute(
            "SELECT 1 FROM pilots WHERE id = ?",
            (pilot_id,),
        ).fetchone()
        if pilot_exists is None:
            raise ValueError(f"Selected pilot {pilot_id} no longer exists")

        if parsed_ids:
            placeholders = ",".join("?" for _ in parsed_ids)
            owners = cursor.execute(
                f"SELECT id, pilotId FROM diary_entries WHERE id IN ({placeholders})",
                tuple(parsed_ids),
            ).fetchall()
            foreign_ids = [row[0] for row in owners if row[1] != pilot_id]
            if foreign_ids:
                raise ValueError(
                    f"Diary entry ID {foreign_ids[0]} does not belong to the selected pilot"
                )

        existing_ids = {row[0] for row in owners}
        for entry_id, entry_date, narrative in imported_entries:
            if exported is not None and exported.get(entry_id) == (entry_date, narrative):
                continue  # Not edited: the database may hold something newer.
            if entry_id in existing_ids:
                cursor.execute(
                    """
                    UPDATE diary_entries
                    SET entry_date = ?, narrative = ?
                    WHERE id = ? AND pilotId = ?
                    """,
                    (entry_date, narrative, entry_id, pilot_id),
                )
            else:
                cursor.execute(
                    """
                    INSERT INTO diary_entries
                        (id, pilotId, missionId, entry_date, narrative)
                    VALUES (?, ?, NULL, ?, ?)
                    """,
                    (entry_id, pilot_id, entry_date, narrative),
                )

        if exported is not None:
            cursor.executemany(
                "DELETE FROM diary_entries WHERE id = ? AND pilotId = ?",
                [(entry_id, pilot_id) for entry_id in exported if entry_id not in imported_ids],
            )
        elif imported_ids:
            placeholders = ",".join("?" for _ in imported_ids)
            cursor.execute(
                f"DELETE FROM diary_entries WHERE pilotId = ? AND id NOT IN ({placeholders})",
                (pilot_id, *imported_ids),
            )
        else:
            cursor.execute(
                "DELETE FROM diary_entries WHERE pilotId = ?",
                (pilot_id,),
            )
        backup_path = _create_pre_import_backup(conn)
    except Exception:
        if transaction_started:
            conn.rollback()
        raise
    try:
        _commit_import(conn)
    except Exception as commit_error:
        try:
            conn.rollback()
        except Exception as rollback_error:  # noqa: BLE001 - raised again with the commit failure
            raise RuntimeError(
                f"Diary commit failed: {commit_error}; rollback also failed: "
                f"{rollback_error}. Verified backup retained at {backup_path}"
            ) from commit_error
        raise RuntimeError(
            f"Diary commit failed: {commit_error}. "
            f"Verified backup retained at {backup_path}"
        ) from commit_error
    return str(backup_path)

def open_editor(filepath: str):
    system = platform.system()
    if system == "Windows":
        startfile = getattr(os, "startfile", None)
        if not callable(startfile):
            raise RuntimeError("os.startfile is not available in this Windows installation")
        startfile(filepath)
    elif system == "Darwin": # macOS
        subprocess.call(["open", filepath])
    else: # Linux
        subprocess.call(["xdg-open", filepath])

    input("\nPress ENTER when you have finished editing and saved the file...")

def _has_unsaved_edits(filepath: str, exported: bytes | None) -> bool:
    """Tell whether the file holds text that exists nowhere else."""
    if exported is None:
        return False
    try:
        return Path(filepath).read_bytes() != exported
    except OSError:
        return True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="WoFF Journal Editor - Edit the pilot diary")
    selector = ap.add_mutually_exclusive_group(required=True)
    selector.add_argument("--pilot", help="Pilot name (must be unique)")
    selector.add_argument("--pilot-id", help="Persistent career ID")
    ap.add_argument("--db", default=None, help="Direct path to the SQLite database")
    args = ap.parse_args(argv)

    db_path = args.db if args.db else get_db_path()
    if not os.path.exists(db_path):
        print(f"[ERROR] Database not found: {db_path}")
        return 1

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    tmp_path = None
    exported = None
    imported = False
    try:
        try:
            career = resolve_career(
                conn,
                pilot_id=args.pilot_id,
                pilot_name=args.pilot,
            )
        except CareerResolutionError as error:
            print(f"[ERROR] {error}", file=sys.stderr)
            return 2

        with tempfile.NamedTemporaryFile(
            mode="w+", suffix=".txt", delete=False, encoding="utf-8"
        ) as tmp:
            tmp_path = tmp.name

        print(
            f"Exporting the diary of {career.name} "
            f"[{career.pilot_id}] to {tmp_path}..."
        )
        entries = export_diary_to_file(conn, career.pilot_id, tmp_path)
        exported = Path(tmp_path).read_bytes()

        print("Opening the text editor...")
        open_editor(tmp_path)

        print("Importing the changes from the file...")
        try:
            backup_path = import_diary_from_file(conn, tmp_path, career.pilot_id, entries)
        except ValueError as error:
            print(f"[ERROR] {error}", file=sys.stderr)
            return 2
        imported = True
        print(f"✓ Pre-import backup saved at: {backup_path}")
        print("✓ Diary updated in the database!")
        return 0
    finally:
        conn.close()
        if tmp_path is not None and os.path.exists(tmp_path):
            if not imported and _has_unsaved_edits(tmp_path, exported):
                print(
                    "[WARNING] The changes were not imported. The edited text "
                    f"was kept at: {tmp_path}\n"
                    "Run the editor again and copy your changes from that "
                    "file to the new one. Then delete it, because it holds the diary.",
                    file=sys.stderr,
                )
            else:
                os.unlink(tmp_path)

if __name__ == "__main__":
    raise SystemExit(main())
