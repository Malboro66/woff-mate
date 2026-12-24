#!/usr/bin/env python3
"""
Repositório RPG (repositories/rpg.py)
══════════════════════════════════════════════════════════════════
Responsável por:
  - pilot_rpg_stats (UPSERT)
  - diary_entries (INSERT com deduplicação via UNIQUE constraint)
══════════════════════════════════════════════════════════════════
"""

from __future__ import annotations

import logging
import sqlite3
from datetime import datetime

from ..models import _uid
from .base import BaseRepository

log = logging.getLogger("WoFFWatch")


class RpgRepository(BaseRepository):
    """Repositório especializado em dados RPG e Diário de Bordo."""

    def update_pilot_rpg_stats(
        self, pilot_id: str, fatigue: int, morale: int, stress: int
    ) -> None:
        """Atualiza ou insere o estado RPG do piloto."""
        try:
            with self._db.transaction():
                self._query(
                    """
                    INSERT INTO pilot_rpg_stats (
                        pilotId, fatigue, morale, stress, last_updated
                    ) VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(pilotId) DO UPDATE SET
                        fatigue=excluded.fatigue,
                        morale=excluded.morale,
                        stress=excluded.stress,
                        last_updated=excluded.last_updated
                    """,
                    (pilot_id, fatigue, morale, stress, datetime.now().isoformat()),
                )
        except sqlite3.Error:
            log.exception("Could not save RPG stats")
            raise

    def mission_has_diary(self, pilot_id: str, mission_id: str) -> bool:
        """Tell whether one mission already owns its diary entry."""
        with self._lock:
            return self._fetch_one(
                "SELECT 1 FROM diary_entries WHERE pilotId = ? AND missionId = ?",
                (pilot_id, mission_id),
            ) is not None

    def count_diary_entries(self, pilot_id: str, narrative: str) -> int:
        """Count the entries of one career that hold exactly this text."""
        with self._lock:
            row = self._fetch_one(
                "SELECT COUNT(*) FROM diary_entries WHERE pilotId = ? AND narrative = ?",
                (pilot_id, narrative),
            )
            return int(row[0]) if row else 0

    def replace_mission_diary_text(
        self, pilot_id: str, mission_id: str, expected: str, narrative: str
    ) -> bool:
        """Replace one entry only while it still holds the expected text."""
        with self._db.transaction():
            updated = self._query(
                """
                UPDATE diary_entries SET narrative = ?
                WHERE pilotId = ? AND missionId = ? AND narrative = ?
                """,
                (narrative, pilot_id, mission_id, expected),
            )
            return updated.rowcount > 0

    def save_diary_entry(
        self,
        pilot_id: str,
        mission_id: str | None,
        entry_date: str,
        narrative: str,
        *,
        replace_existing: bool = False,
    ) -> bool:
        """Insert a diary entry or replace one for an updated mission."""
        with self._db.transaction():
            if replace_existing and mission_id is not None:
                updated = self._query(
                    """
                    UPDATE diary_entries
                    SET entry_date = ?, narrative = ?
                    WHERE pilotId = ? AND missionId = ?
                    """,
                    (entry_date, narrative, pilot_id, mission_id),
                )
                if updated.rowcount:
                    return True
            try:
                entry_id = _uid()
                self._query(
                    """
                    INSERT INTO diary_entries (id, pilotId, missionId, entry_date, narrative)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (entry_id, pilot_id, mission_id, entry_date, narrative),
                )
                return True
            except sqlite3.IntegrityError:
                duplicate = mission_id is not None and self._fetch_one(
                    """
                    SELECT 1 FROM diary_entries
                    WHERE pilotId = ? AND missionId = ?
                    """,
                    (pilot_id, mission_id),
                ) is not None
                if not duplicate:
                    raise
                log.info(f"  ⏭ Duplicate entry ignored: mission {mission_id}.")
                return False
            except Exception:
                log.exception("Could not save the diary")
                raise
