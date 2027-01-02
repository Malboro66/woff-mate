#!/usr/bin/env python3
"""
Dossier history repository (repositories/dossier.py)
══════════════════════════════════════════════════════════════════
Keeps what each Dossier stated, by campaign date:
  - dossier_records (INSERT, never updated)
  - dossier_record_members (INSERT, never updated)
══════════════════════════════════════════════════════════════════
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence

from ..identity import (
    WingmanIdentityResolutionKind,
    resolve_wingman_identity,
    wingman_identity_key,
)
from ..models import WoFFDecoration, WoFFPilot, WoFFWingman, _uid
from ..normalization import normalize_date
from .base import BaseRepository

_Member = tuple[str, str | None, str | None, int | None]


def _medals(decorations: Sequence[WoFFDecoration] | None) -> str | None:
    """The names of the medals, one on each line, or nothing when the Dossier does not state them."""
    if decorations is None:
        return None
    names = (" ".join(medal.name.split()) for medal in decorations)
    return "\n".join(sorted({
        name for name in names
        if name.casefold() not in {"n/a", "spare"} and any(character.isalpha() for character in name)
    }))


class DossierRecordRepository(BaseRepository):
    """Dated evidence. A value that the Dossier did not state is NULL."""

    @staticmethod
    def _member(wingman_id: str, wingman: WoFFWingman) -> _Member:
        stated = wingman.present_fields
        return (
            wingman_id,
            wingman.rank or None if stated is None or "rank" in stated else None,
            wingman.status or None if stated is None or "status" in stated else None,
            wingman.missions if stated is None or "missions" in stated else None,
        )

    def record(
        self,
        pilot_id: str,
        pilot: WoFFPilot,
        wingmen: Sequence[WoFFWingman],
        stored: Sequence[WoFFWingman],
        decorations: Sequence[WoFFDecoration] | None = None,
    ) -> bool:
        """Store one Dossier state and tell whether it is new.

        ``stored`` holds the career's current members, used to find the stable
        ID of each companion. Without a campaign date, or when a companion with
        complete evidence has no stable ID of his own, nothing is stored: a
        partial record would state something that the Dossier did not.
        """
        campaign_date = normalize_date(pilot.startDate)
        if not campaign_date:
            return False
        members: list[_Member] = []
        for wingman in wingmen:
            if wingman_identity_key(wingman) is None:
                continue
            resolution = resolve_wingman_identity(wingman, stored)
            if (
                resolution.kind is not WingmanIdentityResolutionKind.MATCHED
                or resolution.wingman_id is None
            ):
                return False
            members.append(self._member(resolution.wingman_id, wingman))
        members.sort(key=lambda member: member[0])
        if len({member[0] for member in members}) != len(members):
            return False

        rank = pilot.rank if pilot.rank and pilot.rank.casefold() != "n/a" else None
        values = (pilot.missions, pilot.statedStatus or None, rank)
        medals = _medals(decorations)
        # A record without medals keeps the identity that it had before they were stored.
        version, content = (1, [*values, members]) if medals is None else (2, [*values, members, medals])
        payload = json.dumps(content, ensure_ascii=False, separators=(",", ":"))
        digest = f"dossier-record-v{version}:" + hashlib.sha256(payload.encode()).hexdigest()
        with self._db.transaction():
            # Reading first keeps a known Dossier free of the write lock.
            if self._fetch_one(
                "SELECT 1 FROM dossier_records "
                "WHERE pilotId = ? AND campaign_date = ? AND content_digest = ?",
                (pilot_id, campaign_date, digest),
            ):
                return False
            record_id = _uid()
            self._query(
                """
                INSERT INTO dossier_records (
                    id, pilotId, campaign_date, content_digest, missions, status, rank, medals
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (record_id, pilot_id, campaign_date, digest, *values, medals),
            )
            self._conn.executemany(
                "INSERT INTO dossier_record_members "
                "(recordId, wingmanId, rank, status, missions) VALUES (?, ?, ?, ?, ?)",
                [(record_id, *member) for member in members],
            )
        return True
