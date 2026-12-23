"""Stored facts shown beside the closed ``ui_contracts`` screens, which have no field for them."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from .ui_contracts import FieldValue, SquadronMemberId


@dataclass(frozen=True)
class Decoration:
    name: str
    awarded_on: FieldValue[datetime]


@dataclass(frozen=True)
class CareerNotes:
    """Each fact is None when it could not be read."""

    decorations: Optional[tuple[Decoration, ...]]
    member_status: Optional[tuple[tuple[SquadronMemberId, str], ...]]
    undated_missions: Optional[int]
