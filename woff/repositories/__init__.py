#!/usr/bin/env python3
"""
Pacote de Repositórios (repositories/)
══════════════════════════════════════════════════════════════════
Separação de responsabilidades da camada de persistência.
Cada repositório gere uma entidade de domínio.
══════════════════════════════════════════════════════════════════
"""

from __future__ import annotations

from .claim_confirmations import ClaimConfirmationRepository
from .companions import MissionCompanionRepository
from .dossier import DossierRecordRepository
from .flight_plan import FlightPlanRepository
from .leaves import LeaveRepository
from .mission import MissionRepository
from .papers import PilotPapersRepository
from .pilot import PilotRepository
from .rpg import RpgRepository
from .rpg_world import RpgWorldRepository
from .service_records import ServiceRecordRepository
from .wingman import WingmanRepository

__all__ = [
    "ClaimConfirmationRepository",
    "DossierRecordRepository",
    "FlightPlanRepository",
    "LeaveRepository",
    "PilotPapersRepository",
    "PilotRepository",
    "MissionCompanionRepository",
    "MissionRepository",
    "RpgRepository",
    "RpgWorldRepository",
    "ServiceRecordRepository",
    "WingmanRepository",
]
