#!/usr/bin/env python3
"""
Parser de Logs de Missão (parsers/mission_log_parser.py)
══════════════════════════════════════════════════════════════════
Extrai dados ricos do ficheiro de log gerado pelo WoFF durante o voo.
Lê o bloco XML <Mission>, depois das linhas de log do motor que o precedem,
e o log textual no final.
══════════════════════════════════════════════════════════════════
"""

import logging
import os
import re
import xml.etree.ElementTree as ET
from typing import Any
from xml.parsers import expat

from ..models import (
    FlightPlan,
    MissionCompanion,
    OtherAirman,
    RoutePoint,
    WoFFMission,
    WoFFPilot,
)
from ..nation import normalize_nation_evidence
from ..normalization import (
    normalize_coordinates,
    normalize_date,
    normalize_time,
)

log = logging.getLogger("WoFFWatch")

class _MissionRootClosed(Exception):
    """Internal sentinel: stop Expat exactly after the XML document root."""


# The first line that begins with markup, after the engine's optional timestamp.
_FIRST_MARKUP_LINE = re.compile(
    r"^[ \t]*(?:\d{4}/\d{1,2}/\d{1,2}[ \t]+\d{1,2}:\d{2}:\d{2}(?:[.,]\d+)?[ \t]+)?(?=<)",
    re.MULTILINE,
)


def _skip_engine_lines(content: str) -> str:
    """Return the content from the mission data on, without the engine log.

    WoFF writes log lines before the mission data. Markup counts as the start
    only at the beginning of a line, so a ``<Mission>`` quoted inside a message
    is ignored. The first such line is final: whatever it holds, Expat must
    accept it as a Mission, and no later candidate is tried.
    """
    content = content.removeprefix("\ufeff")
    start = _FIRST_MARKUP_LINE.search(content)
    if start is None:
        raise ValueError("no mission data found")
    engine_lines = content[: start.end()]
    if "<!DOCTYPE" in engine_lines or "<!ENTITY" in engine_lines:
        raise ValueError("DTD and entity declarations are not supported")
    return content[start.end() :]


def split_mission_document(content: str) -> tuple[str, str]:
    """Return real Mission XML and trailing debrief using Expat's element stack.

    Engine log lines before the mission data are left out.

    Expat validates comments, CDATA, nested elements and root attributes. Its
    byte index points to the actual root end tag, not a lookalike in text.
    We stop at that event because the WoFF debrief is deliberately not XML.

    DTDs and custom/external entities are not part of the supported WoFF
    format and must be rejected before ElementTree materializes content.
    """
    document = _skip_engine_lines(content).encode("utf-8")
    # The legacy decoder has already converted source bytes to Unicode;
    # the normalized UTF-8 buffer must not be reinterpreted by an XML
    # declaration naming another source encoding.
    parser = expat.ParserCreate(encoding="utf-8")
    depth = 0
    root_end: int | None = None

    def start_element(name: str, _attributes: dict[str, str]) -> None:
        nonlocal depth
        if depth == 0 and name != "Mission":
            raise ValueError("expected Mission root element")
        depth += 1

    def end_element(_name: str) -> None:
        nonlocal depth, root_end
        depth -= 1
        if depth == 0:
            index = parser.CurrentByteIndex
            if document[index : index + 2] == b"</":
                # Expat has already established this as the real closing tag.
                # End tags contain no quoted attributes or embedded markup.
                terminator = document.find(b">", index)
                if terminator < 0:
                    raise ValueError("incomplete Mission closing tag")
                root_end = terminator + 1
            else:
                # Expat reports the end of a self-closing root after "/>".
                root_end = index
            raise _MissionRootClosed

    def reject_doctype(*_arguments: object) -> None:
        raise ValueError("DTD and entity declarations are not supported")

    def reject_external_entity(
        _context: str,
        _base: str | None,
        _system_id: str | None,
        _public_id: str | None,
    ) -> int:
        raise ValueError("external XML entities are not supported")

    parser.StartElementHandler = start_element
    parser.EndElementHandler = end_element
    parser.StartDoctypeDeclHandler = reject_doctype
    parser.EntityDeclHandler = reject_doctype
    parser.ExternalEntityRefHandler = reject_external_entity

    try:
        parser.Parse(document, True)
    except _MissionRootClosed:
        pass

    if root_end is None:
        raise ValueError("incomplete Mission root")
    return document[:root_end].decode("utf-8"), document[root_end:].decode("utf-8")


_WAYPOINTS = {kind.casefold(): kind for kind in (
    "Takeoff", "Altitude", "Chevron", "Turn", "SearchIntercept", "SearchBombing", "Loiter", "AllWeapons",
    "StartLoop", "EndLoop", "Landing")}


def _waypoint(raw: str) -> str:
    """One spelling for each kind of point; an unknown one stays as written."""
    return _WAYPOINTS.get(raw.strip().casefold(), raw.strip())


def _metres(raw: str) -> int | None:
    """No height beyond any aircraft: a damaged value must not cost the rest of the flight."""
    try:
        height = float(raw)
    except ValueError:
        return None
    return round(height) if -1_000 <= height <= 30_000 else None


def _stay(kind: str, raw: str) -> int | None:
    """Only a patrol lasts; at the other points the time may be a moment."""
    stay = re.fullmatch(r"(\d{1,2}):([0-5]\d)", raw.strip())
    if kind != "Loiter" or stay is None:
        return None
    return int(stay[1]) * 60 + int(stay[2]) or None


def _decoded(line: bytes) -> str:
    """One line at a time, because the engine, the mission data and the debrief are written apart."""
    try:
        return line.decode("utf-8")
    except UnicodeDecodeError:  # The game's other text files use cp1252.
        return line.decode("cp1252", errors="replace")


_FLIGHT = re.compile(r"(.+)-[A-Z]")  # `RFC-11-B`: the squadron, then the letter of its flight.


def _airman(unit: ET.Element) -> tuple[str, str]:
    """Name and aircraft, as written; either may be empty."""
    name = f"{unit.get('PilotFirstName', '')} {unit.get('PilotLastName', '')}"
    return " ".join(name.split()), unit.get("Type", "").strip()


def _other_flights(root: ET.Element, own: ET.Element) -> list[OtherAirman]:
    """The airmen of the squadron's other flights; a name without a flight letter proves nothing."""
    squadron = _FLIGHT.fullmatch(own.get("SquadName", "").strip())
    if squadron is None:
        return []
    airmen = []
    for formation in root.findall("AirFormation"):
        name = formation.get("SquadName", "").strip()
        other = _FLIGHT.fullmatch(name)
        if (other is None or other[1] != squadron[1] or name == squadron[0]
                or formation.get("Country") != own.get("Country")):
            continue
        airmen += [OtherAirman(name, *_airman(unit)) for unit in formation.findall("Unit") if any(_airman(unit))]
    return airmen


class WoFFMissionLogParser:
    def __init__(self):
        self.mission: WoFFMission | None = None
        self.pilot: WoFFPilot | None = None
        self.briefing: str = ""
        self.debriefing: str = ""
        self.squad_members: list[str] = []
        self.companions: list[MissionCompanion] = []
        self.other_flights: list[OtherAirman] = []
        self.route: list[RoutePoint] = []
        self.weather_file: str = ""
        # FIX: Atualizar a tipagem para aceitar dicionários (usado na Fase 3 para mapas)
        self.flight_plan: list[dict[str, Any]] = []

    def plan(self, weather: str = "") -> FlightPlan:
        """The orders as the game worded them, with the route of the player's formation."""
        return FlightPlan(" ".join(self.briefing.split()), weather, tuple(self.route))

    def base(self) -> tuple[float | None, float | None]:
        """Where the player's formation lands, or its first point when the route names no landing."""
        points = [point for point in self.route if None not in (point.latitude, point.longitude)]
        landing = [point for point in points if point.kind == "Landing"]
        place = (landing[-1:] or points[:1] or [RoutePoint("")])[0]
        return place.latitude, place.longitude

    def parse(self, path: str) -> bool:
        log.info(f"[LOG] Parsing mission log: {os.path.basename(path)}")
        try:
            with open(path, "rb") as f:
                data = f.read()
        except (OSError, ValueError) as e:
            log.error(f"  Could not read {path}: {e}")
            return False
        return self.parse_bytes(data, os.path.basename(path))

    def parse_bytes(self, data: bytes, source_name: str) -> bool:
        """Parse verified bytes without reopening their source path."""
        log.info(f"[LOG] Parsing snapshot: {source_name}")
        self.mission = None
        self.pilot = None
        self.briefing = ""
        self.debriefing = ""
        self.squad_members = []
        self.companions = []
        self.other_flights = []
        self.route = []
        self.weather_file = ""
        self.flight_plan = []
        content = "".join(_decoded(line) for line in data.splitlines(keepends=True))

        # 1. Extract the validated root boundary, not a textual closing-tag
        # match that may appear inside a comment or CDATA section.
        try:
            xml_str, text_after_xml = split_mission_document(content)
            root = ET.fromstring(xml_str)
        except (expat.ExpatError, ET.ParseError, ValueError) as error:
            log.error("  Invalid Mission XML document: %s", error)
            return False
        if root.tag != "Mission":
            log.warning("  Unsupported Mission XML root.")
            return False

        # 2. Extrair Parâmetros e Briefing
        params = root.find("Params")
        if params is None:
            log.warning("  <Params> tag not found in the log XML. Parsing stopped.")
            return False

        date_str = params.get("Date", "")  # Formato confirmado: 9/20/1915
        time_str = params.get("Time", "")
        canonical_date = normalize_date(date_str, numeric_order="month-first")
        canonical_time = normalize_time(time_str)
        if not canonical_date:
            log.warning(
                "[LOG] Mission record rejected: source=%s category=invalid-date",
                os.path.basename(source_name),
            )
            return False
        if time_str.strip() and not canonical_time:
            log.warning(
                "[LOG] Mission record rejected: source=%s category=invalid-time",
                os.path.basename(source_name),
            )
            return False

        self.mission = WoFFMission(
            date=canonical_date,
            time=canonical_time,
            source_file=os.path.basename(source_name),
        )

        self.weather_file = params.get("Weather", "")
        self.mission.weather = params.get("Weather", "Unknown").replace("OFFDynamicMissionWeather.xml", "Dynamic")

        overview = root.find("Overview")
        if overview is not None and overview.text:
            self.briefing = overview.text.strip()

        # 3. Encontrar a formação do jogador e membros do esquadrão
        # FIX: Inicializar player_unit como None para evitar 'possibly unbound'
        player_unit: ET.Element | None = None
        for formation in root.findall("AirFormation"):
            for unit in formation.findall("Unit"):
                if unit.get("IsPlayer") == "y":
                    player_unit = unit
                    break

            # Se encontramos a unidade do jogador nesta formação
            if player_unit is not None:
                self.pilot = WoFFPilot()
                self.pilot.nation = normalize_nation_evidence(
                    formation.get("Country", "")
                )
                self.pilot.squadron = formation.get("SquadName", "")

                if self.mission:
                    self.mission.sector = self.pilot.squadron
                    self.mission.aircraft = player_unit.get("Type", "")

                # Extrai membros do esquadrão (AI)
                for u in formation.findall("Unit"):
                    ac_type = u.get("Type", "")
                    fname = u.get("PilotFirstName", "")
                    lname = u.get("PilotLastName", "")
                    role = "Player" if u.get("IsPlayer") == "y" else "Wingman"
                    companion = MissionCompanion(*_airman(u))
                    if role == "Wingman" and (companion.name or companion.aircraft):
                        self.companions.append(companion)
                    if fname:
                        self.squad_members.append(f"{role}: {fname} {lname} ({ac_type})")
                    else:
                        self.squad_members.append(f"{role}: [Player] ({ac_type})")

                self.other_flights = _other_flights(root, formation)

                # Extrai Plano de Voo (Waypoints) com Coordenadas Decimais
                route = formation.find("Route")
                if route is not None:
                    for wp in route.findall("Waypoint"):
                        wp_type = wp.get("Type", "")
                        alt = wp.get("Alt", "0")
                        lat_raw = wp.get("Lat", "")
                        lon_raw = wp.get("Lon", "")

                        # Converte as coordenadas para decimal
                        lat_dec = normalize_coordinates(lat_raw)
                        lon_dec = normalize_coordinates(lon_raw)

                        # Guarda como dicionário para a Fase 3 (Mapas)
                        self.flight_plan.append({
                            "type": wp_type,
                            "altitude": alt,
                            "lat": lat_dec,
                            "lon": lon_dec,
                            "raw_lat": lat_raw,
                            "raw_lon": lon_raw
                        })
                        self.route.append(RoutePoint(
                            _waypoint(wp_type), _metres(alt) if "Alt" in wp.attrib else None,
                            _stay(_waypoint(wp_type), wp.get("Time", "")), lat_dec, lon_dec))
                break # Já processámos a formação do jogador, podemos sair do ciclo

        # 4. Extrair Debriefing do texto pós-XML

        if "forced landing on friendly field" in text_after_xml.lower():
            self.debriefing = "Forced landing on friendly field"
            if self.mission:
                self.mission.result = "Force-Landed (Friendly Lines)"
        elif "MissionEnded" in text_after_xml:
            # The engine writes this for every finished simulation, also when the
            # pilot was shot down and died, so the result stays unknown.
            self.debriefing = "Simulation ended"

        return True
