#!/usr/bin/env python3
"""
Catalogador de Medalhas (medal_cataloger.py)
══════════════════════════════════════════════════════════════════
Lê a pasta de imagens de medalhas do jogo e popula a tabela 
'medals_catalog' na Base de Dados SQLite.
Permite que a app saiba que medalhas existem e associe os ícones.
══════════════════════════════════════════════════════════════════
"""

from __future__ import annotations

import logging
import os
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .database import DatabaseManager

log = logging.getLogger("WoFFWatch")

# "(Country) Name.bmp"
_MEDAL_FILENAME = re.compile(r"\((.*?)\)\s*(.*?)\.bmp", re.IGNORECASE)


def catalog_medals(medals_dir: str, db_manager: DatabaseManager) -> None:
    """Add the medals of one folder to the catalog, all of them or none.

    The caller owns ``db_manager`` and closes it.
    """
    if not os.path.exists(medals_dir):
        log.warning(f"Medals folder not found: {medals_dir}")
        return

    log.info(f"Cataloging medals from: {medals_dir}")

    medals: list[tuple[str, str, str, str]] = []
    for filename in os.listdir(medals_dir):
        match = _MEDAL_FILENAME.match(filename)
        if match and filename.lower().endswith(".bmp"):
            country = match.group(1).strip()
            name = match.group(2).strip()
            medal_id = f"{country}_{name}".replace(" ", "_").lower()
            medals.append((medal_id, country, name, filename))

    count = 0
    with db_manager.transaction() as conn:
        for medal in medals:
            count += conn.execute(
                "INSERT OR IGNORE INTO medals_catalog (id, country, name, filename) "
                "VALUES (?, ?, ?, ?)",
                medal,
            ).rowcount
    log.info(f"✓ {count} new medals cataloged in the database.")
