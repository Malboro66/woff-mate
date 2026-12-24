"""A fictional campaign database, written only through the application's own schema."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from woff.database import DatabaseManager

DIGEST = "a" * 64
NAMESPACE = "root-v1:" + "0" * 64
OWNER, HOMONYM = "career-aster-1", "career-aster-2"
IMPORTED = "2026-01-02T09:30:00"


def career_database(folder: Path) -> Path:
    """Two homonyms: the first with a full history, the second without any flight."""
    path = folder / "careers.db"
    DatabaseManager(str(path)).close()
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.executemany(
            """INSERT INTO pilots (id, name, nation, squadron, status, missions, flminutes, claimsCount,
                                   killsCount, skill, reputation, last_updated)
               VALUES (?, 'Fictional Aster', ?, ?, ?, ?, 28, 0, ?, 4, -3, ?)""",
            [(OWNER, "RFC", "Cedar Squadron", "Active", 3, 1, IMPORTED),
             (HOMONYM, "Germany", "Birch Squadron", "Deceased", 0, 0, IMPORTED)])
        connection.executemany(
            "INSERT INTO pilot_slot_bindings VALUES (?, ?, ?, ?, ?)",
            [(NAMESPACE, 4, OWNER, DIGEST, IMPORTED), (NAMESPACE, 7, HOMONYM, DIGEST, IMPORTED)])
        connection.executemany(
            """INSERT INTO missions (id, pilotId, date, time, missionType, aircraft, duration, claimsCount, result)
               VALUES (?, ?, ?, ?, ?, 'Fictional Scout', ?, 0, 'Completed')""",
            [("m-1", OWNER, "1917-04-01", "06:30", "Dawn Patrol", "40"),
             ("m-2", OWNER, "1917-04-03", "05:10", "Escort", "50"),
             ("m-3", OWNER, "1917-04-03", "16:45", "Balloon Busting", "14")])
        connection.executemany(
            "INSERT INTO victories (id, pilotId, date, missionId, confirmed) VALUES (?, ?, ?, ?, ?)",
            [("v-1", OWNER, "1917-04-01", "m-1", 1), ("v-2", OWNER, "1917-04-03", "m-2", None)])
        connection.execute(
            "INSERT INTO decorations (id, pilotId, name, date) VALUES ('d-1', ?, 'Fictional Cross', '1917-04-02')",
            (OWNER,))
        connection.executemany(
            "INSERT INTO diary_entries VALUES (?, ?, ?, ?, ?)",
            [("e-0", OWNER, None, "1917-04-01", "I joined the squadron."),
             ("e-1", OWNER, "m-1", "1917-04-01", "The dawn was quiet."),
             ("e-3", OWNER, "m-3", "1917-04-03", "The balloon came down.")])
        connection.executemany(
            """INSERT INTO squad_members (id, pilotId, rank, fName, sName, status, birthDate)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            [("w-1", OWNER, "Captain", "Fictional", "Birch", "In Service", "1890-01-01"),
             ("w-2", OWNER, "Lieutenant", "Fictional", "Retired", "In Service", None)])
        connection.executemany(
            "INSERT INTO meta VALUES (?, ?)",
            [(f"dossier_roster:{OWNER}", '{"version": 2, "retired_wingman_ids": ["w-2"],'
              ' "wingmen": [["w-1", "Fictional", "Birch", "In Service"]]}'),
             (f"dossier_partial_digest:{OWNER}", DIGEST)])
    DatabaseManager(str(path)).close()  # The application itself must accept this database.
    return path


def change(path: Path, sql: str, *parameters: object) -> None:
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute(sql, parameters)
