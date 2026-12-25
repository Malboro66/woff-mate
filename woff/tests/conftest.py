# woff/tests/conftest.py
import os
import tempfile

import pytest

from .. import rpg_encounters
from ..campaign_engine import CampaignEngine
from ..database import DatabaseManager
from ..handler import FileProcessor
from ..models import WoFFMission, WoFFPilot
from .dossier_support import CompleteRosterDomainHarness


@pytest.fixture
def db_manager():
    """Cria uma Base de Dados SQLite temporária para testes."""
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    db = DatabaseManager(tmp.name)

    yield db

    db = None
    if os.path.exists(tmp.name):
        os.unlink(tmp.name)
    for ext in ["-wal", "-shm"]:
        path = tmp.name + ext
        if os.path.exists(path):
            os.unlink(path)

@pytest.fixture
def no_arrival_entry(monkeypatch):
    """Isola testes de outros eventos: sem ela, todo piloto novo já tem a chegada.

    A chegada em si é verificada em ``test_issue76_life_events.py``.
    """
    monkeypatch.setattr(
        CampaignEngine, "_plan_arrival_effects", staticmethod(lambda *_args: [])
    )

@pytest.fixture
def campaign_engine(db_manager):
    """Instancia o CampaignEngine com a DB temporária."""
    return CampaignEngine(db_manager)

@pytest.fixture
def test_pilot():
    """Cria um objeto WoFFPilot padrão para testes."""
    return WoFFPilot(name="Test Pilot", squadron="Test Sqn", rank="Captain")

@pytest.fixture
def test_mission(test_pilot):
    """Cria um objeto WoFFMission padrão associado ao piloto de teste."""
    return WoFFMission(
        id="M_TEST",
        pilotId=test_pilot.id,
        date="1917-04-06",
        time="10:30",
        missionType="OP"
    )


@pytest.fixture
def complete_roster_domain(tmp_path):
    db = DatabaseManager(str(tmp_path / "complete-domain.sqlite"))
    harness = CompleteRosterDomainHarness(
        db, CampaignEngine(db), stability_timeout=0.1, stability_interval=0.001,
    )
    yield db, harness, tmp_path / "Pilot1Dossier.txt"
    db.close()


@pytest.fixture
def dossier_runtime(tmp_path):
    database = DatabaseManager(str(tmp_path / "dossier.sqlite"))
    processor = FileProcessor(
        database,
        CampaignEngine(database),
        stability_timeout=0.1,
        stability_interval=0.001,
    )
    dossier_path = tmp_path / "Pilot1Dossier.txt"
    yield database, processor, dossier_path
    database.close()


@pytest.fixture
def only_draws(monkeypatch: pytest.MonkeyPatch) -> None:
    """Everyday life comes by the draw alone, also after a silence, for tests about something else."""
    monkeypatch.setattr(rpg_encounters, "EVERYDAY_AFTER_SILENCE", rpg_encounters.EVERYDAY_BELOW)
