#!/usr/bin/env python3
"""
Motor de Campanha (campaign_engine.py)
══════════════════════════════════════════════════════════════════
Orquestra a Fase 2 e 3. Lê a Base de Dados, chama o RPGSystem e
o NarrativeGenerator, e guarda os resultados.
══════════════════════════════════════════════════════════════════
"""
import logging
from collections.abc import Collection, Mapping, Sequence
from typing import Any, Literal

from .database import DatabaseManager, DossierState, DossierWingmanState
from .identity import PilotIdentityEvidence, PilotIdentityKind
from .models import WoFFDecoration, WoFFPilot, WoFFWingman
from .narrative_generator import (
    NO_CONTACT_TEXT,
    OLD_NO_CONTACT_TEXT,
    narrative_generator,
)
from .normalization import normalize_date, status_group
from .rpg_import import RpgImport
from .rpg_system import rpg_system

log = logging.getLogger("WoFFWatch")

_RosterAction = Literal["keep", "baseline", "pending-baseline", "candidate"]


class _DiaryWriteRejected(Exception):
    pass


class _DossierWriteRejected(Exception):
    pass


class CampaignEngine:
    def __init__(self, db_manager: DatabaseManager):
        self.db_manager = db_manager
        self.rpg = RpgImport(db_manager)

    def process_mission_end(
        self,
        pilot_id: str,
        mission_id: str,
        *,
        replace_existing_diary: bool = False,
        before: Mapping[str, Any] | None = None,
        linked_victory_ids: Collection[str] = (),
    ):
        """Derive the state and the diary entry of one mission.

        ``before`` is what a corrected mission said. Its entry is replaced only while it
        still holds the text generated from that, so the player's own text is never lost.
        """
        log.info(f"[RPG] Processing the end of a mission for pilot {pilot_id}...")

        db_result = self.db_manager.get_mission_and_history(pilot_id, mission_id)

        if not db_result or not isinstance(db_result, tuple) or len(db_result) != 3:
            log.error(
                "DatabaseManager.get_mission_and_history returned an unexpected format. "
                "RPG processing stopped."
            )
            return

        pilot_dict, current_mission, m_list = db_result

        if not pilot_dict or not current_mission:
            log.warning(
                f"Mission {mission_id} not found in the database for pilot {pilot_id}. "
                "RPG processing stopped."
            )
            return

        mission_date = normalize_date(str(current_mission.get("date", "")))
        if not mission_date:
            log.warning(
                "Mission-derived state rejected: category=invalid-game-date"
            )
            return False
        current_mission = dict(current_mission)
        current_mission["date"] = mission_date

        real_pilot_id = pilot_dict["id"]
        current_mission["victories"] = self.db_manager.get_mission_victories(
            real_pilot_id, mission_id
        )

        fatigue = rpg_system.calculate_fatigue(m_list)
        morale = rpg_system.calculate_morale(
            m_list, pilot_dict.get("status")
        )
        stress = rpg_system.calculate_stress(m_list)

        narrative = narrative_generator.generate(
            pilot_dict["name"], current_mission
        )
        if not narrative:
            return False

        entry_date = mission_date

        try:
            with self.db_manager.transaction():
                self.db_manager.update_pilot_rpg_stats(
                    real_pilot_id, fatigue, morale, stress
                )
                if replace_existing_diary and self.db_manager.mission_has_diary(
                    real_pilot_id, mission_id
                ):
                    self._replace_generated_text(
                        pilot_dict, {**current_mission, **(before or {})}, narrative, linked_victory_ids
                    )
                elif not self.db_manager.save_diary_entry(
                    pilot_id=real_pilot_id,
                    mission_id=mission_id,
                    entry_date=entry_date,
                    narrative=narrative,
                ):
                    raise _DiaryWriteRejected
        except _DiaryWriteRejected:
            return False

        log.info(
            f"  ✓ RPG updated: Fatigue={fatigue} | Morale={morale} | Stress={stress}"
        )
        return True

    def record_mission_diaries(
        self, pilot_id: str, mission_ids: Collection[str]
    ) -> bool:
        """Write the diary entry of each newly stored mission, oldest first.

        The pilot's RPG state is not touched: it follows the latest mission
        only, through process_mission_end. All entries commit or none do.
        """
        missions = self.db_manager.get_missions_by_ids(pilot_id, mission_ids)
        if len(missions) != len(mission_ids):
            return False
        try:
            with self.db_manager.transaction():
                for mission in missions:
                    mission["victories"] = self.db_manager.get_mission_victories(
                        pilot_id, mission["id"]
                    )
                    narrative = narrative_generator.generate(
                        mission["pilotName"], mission
                    )
                    if not narrative or not self.db_manager.save_diary_entry(
                        pilot_id=pilot_id,
                        mission_id=mission["id"],
                        entry_date=mission["date"],
                        narrative=narrative,
                    ):
                        raise _DiaryWriteRejected
        except _DiaryWriteRejected:
            return False
        return True

    def _replace_generated_text(
        self,
        pilot: Mapping[str, Any],
        former: Mapping[str, Any],
        narrative: str,
        linked_victory_ids: Collection[str],
    ) -> None:
        """Replace the entry of one mission only while it holds a text generated from ``former``."""
        earlier = [v for v in former["victories"] if v["id"] not in linked_victory_ids]
        for victories in (earlier, former["victories"]):
            text = narrative_generator.generate(pilot["name"], {**former, "victories": victories})
            for expected in dict.fromkeys((text, text.replace(NO_CONTACT_TEXT, OLD_NO_CONTACT_TEXT))):
                if self.db_manager.replace_mission_diary_text(
                    pilot["id"], former["id"], expected, narrative
                ):
                    return

    def refresh_claim_diaries(
        self, pilot_id: str, linked_victory_ids: Collection[str]
    ) -> None:
        """Add newly linked claims to the diary entries of their missions.

        WoFF writes the claims in their own file, often after the mission entry
        exists. Only an entry that still holds the generated text is replaced,
        so text edited by the user is never lost.
        """
        mission_ids = self.db_manager.get_missions_of_victories(
            pilot_id, linked_victory_ids
        )
        for mission in self.db_manager.get_missions_by_ids(pilot_id, mission_ids):
            victories = self.db_manager.get_mission_victories(pilot_id, mission["id"])
            earlier = [v for v in victories if v["id"] not in linked_victory_ids]
            previous, current = (
                narrative_generator.generate(
                    mission["pilotName"], {**mission, "victories": known}
                )
                for known in (earlier, victories)
            )
            if current and current != previous:
                for expected in dict.fromkeys(
                    (previous, previous.replace(NO_CONTACT_TEXT, OLD_NO_CONTACT_TEXT))
                ):
                    if self.db_manager.replace_mission_diary_text(
                        pilot_id, mission["id"], expected, current
                    ):
                        break

    @staticmethod
    def _roster_map(
        wingmen: Sequence[DossierWingmanState],
    ) -> dict[str, DossierWingmanState]:
        members: dict[str, DossierWingmanState] = {}
        for wingman in wingmen:
            if not wingman.wingman_id or wingman.wingman_id in members:
                raise _DossierWriteRejected("unresolved-roster-identity")
            members[wingman.wingman_id] = wingman
        return members

    @staticmethod
    def _wingman_events(
        old_map: dict[str, DossierWingmanState],
        new_map: dict[str, DossierWingmanState],
    ) -> list[tuple[str, DossierWingmanState]]:
        events: list[tuple[str, DossierWingmanState]] = []
        for member_id in sorted(old_map):
            previous = old_map[member_id]
            current = new_map.get(member_id)
            if current is not None:
                # A status known for the first time is not evidence of a change.
                group = status_group(current.status)
                before = status_group(previous.status)
                known = previous.status.strip().lower() not in {"", "n/a", "null"}
                if known and before not in {group, "killed"}:
                    if group == "wounded":
                        events.append(("wounded", current))
                    elif group == "killed":
                        events.append(("kia", current))
            else:
                events.append(("missing", previous))

        for member_id in sorted(new_map.keys() - old_map.keys()):
            events.append(("new", new_map[member_id]))
        return events

    @staticmethod
    def _is_roster_transfer(stored: DossierState, pilot: WoFFPilot) -> bool:
        # Roster metadata wins, including an explicitly unknown squadron.
        # Only databases without any roster metadata use the legacy pilot row.
        previous_squadron = stored.roster_squadron
        if not previous_squadron and not stored.roster_metadata_present:
            previous_squadron = stored.squadron
        return bool(
            previous_squadron
            and pilot.squadron
            and previous_squadron != pilot.squadron
        )

    def _plan_dossier_diary_effects(
        self,
        stored: DossierState,
        pilot: WoFFPilot,
        wingmen: Sequence[DossierWingmanState],
        *,
        roster_complete: bool = True,
        legacy_partial_upgrade: bool = False,
        previous_members: Sequence[DossierWingmanState] = (),
    ) -> tuple[list[tuple[str, str]], bool, _RosterAction]:
        """Derive effects from resolved IDs before committing the Dossier transaction."""
        effects: list[tuple[str, str]] = []
        # Partial detailed rows cannot establish an authoritative transfer.
        transfer = roster_complete and self._is_roster_transfer(stored, pilot)
        roster_action: _RosterAction = "keep"
        roster_events: list[tuple[str, DossierWingmanState]] = []

        if not roster_complete:
            # Preserve trusted complete history and any existing candidate.
            # Only a first/legacy untrusted import establishes a pending
            # baseline. Partial rows prove no arrival or absence, but a changed
            # status of the same resolved member is explicit evidence.
            roster_action = (
                "pending-baseline"
                if legacy_partial_upgrade or not stored.roster_metadata_present
                else "keep"
            )
            # A dead pilot's diary has ended, so nothing follows it.
            if status_group(pilot.status or stored.status) != "killed":
                roster_events = [
                    event
                    for event in self._wingman_events(
                        self._roster_map(previous_members), self._roster_map(wingmen)
                    )
                    if event[0] in {"wounded", "kia"}
                ]
        elif transfer:
            roster_action = "baseline" if wingmen else "pending-baseline"
        elif wingmen:
            # An untrusted legacy list has no comparison identity. Establish a
            # fresh baseline without attributing historical events to its names.
            # A trusted legacy baseline/candidate must instead fail closed.
            untrusted_legacy = (
                stored.roster_baseline_pending
                and not stored.roster_squadron
                and any(w.wingman_id is None for w in stored.wingmen)
            )
            old_map = self._roster_map(() if untrusted_legacy else stored.wingmen)
            new_map = self._roster_map(wingmen)
            all_events = self._wingman_events(old_map, new_map)

            if not pilot.squadron:
                roster_action = "pending-baseline"
                roster_events = [
                    event for event in all_events if event[0] in {"wounded", "kia"}
                ]
            elif stored.roster_baseline_pending or not stored.roster_squadron:
                roster_action = "baseline"
                roster_events = [
                    event for event in all_events if event[0] in {"wounded", "kia"}
                ]
            else:
                candidate = stored.roster_candidate
                candidate_map = (
                    self._roster_map(candidate.wingmen) if candidate is not None else {}
                )
                candidate_matches = bool(
                    candidate is not None
                    and candidate.squadron == pilot.squadron
                    and {key: value.status for key, value in candidate_map.items()}
                    == {key: value.status for key, value in new_map.items()}
                )
                has_unconfirmed_absence = bool(old_map.keys() - new_map.keys())
                if has_unconfirmed_absence and not candidate_matches:
                    roster_action = "candidate"
                else:
                    roster_action = "baseline"
                    roster_events = all_events

        for event_type, member in roster_events:
            # Restored files can state the same death again.
            if event_type == "kia" and self.db_manager.companion_death_recorded(
                member.wingman_id or ""
            ):
                continue
            name = f"{member.first_name} {member.last_name}".strip()
            narrative = narrative_generator.generate_wingman_event(name, event_type)
            if narrative:
                effects.append((f"wingman:{event_type}:{member.wingman_id}", narrative))

        status_changed = (
            pilot.status is not None
            and stored.status is not None
            and stored.status != pilot.status
        )
        # A rank learned for the first time is not evidence of a promotion.
        rank_changed = bool(
            stored.rank and pilot.rank and stored.rank != pilot.rank
        )
        if status_changed or rank_changed:
            event_status = pilot.status if status_changed else stored.status
            narrative = narrative_generator.generate_life_event(
                event_status,
                stored.status,
                pilot.rank,
                stored.rank,
            )
            if narrative:
                effects.append(("life", narrative))
        return effects, transfer, roster_action

    @staticmethod
    def _arrival_date(pilot: WoFFPilot) -> str | None:
        """Return the enlistment date, or the campaign date of an unflown career.

        ``startDate`` follows the campaign clock, so once missions have been
        flown it no longer says when the pilot arrived.
        """
        enlisted = normalize_date(pilot.enlisted)
        if enlisted or pilot.missions != 0:
            return enlisted or None
        return normalize_date(pilot.startDate) or None

    @staticmethod
    def _plan_arrival_effects(
        pilot: WoFFPilot, arrival_date: str | None
    ) -> list[tuple[str, str]]:
        """Derive the arrival entry of a career seen for the first time."""
        if not arrival_date:
            # The career itself is valid, so an unknown date only omits the entry.
            log.warning("Arrival event omitted: category=missing-arrival-date")
            return []
        # The Dossier states the current rank. It is known to be the arrival
        # rank only while the source reports that no mission has been flown.
        arrival_rank = pilot.rank if pilot.missions == 0 else None
        return [("life", narrative_generator.generate_arrival_event(arrival_rank))]

    def process_dossier_import(
        self,
        pilot: WoFFPilot,
        decorations: list[WoFFDecoration],
        wingmen: list[WoFFWingman],
        identity: PilotIdentityEvidence,
        *,
        roster_complete: bool = True,
    ) -> str | None:
        """Persist one Dossier generation and all derived diary effects atomically."""
        if (
            identity.kind is not PilotIdentityKind.DOSSIER
            or identity.slot is None
            or identity.campaign_namespace is None
        ):
            raise ValueError("Dossier import requires verified Dossier identity")

        effects: list[tuple[str, str]] = []
        transferred = False
        replayed = False
        roster_action: _RosterAction = (
            "baseline"
            if roster_complete and pilot.squadron and wingmen
            else "pending-baseline" if pilot.squadron or wingmen else "keep"
        )
        real_pilot_id: str | None = None
        try:
            with self.db_manager.transaction():
                stored = self.db_manager.load_dossier_state(
                    pilot.name,
                    identity.campaign_namespace,
                    identity.slot,
                )
                if stored is not None and stored.pilot_id == identity.replaced_pilot_id:
                    stored = None  # Same name, another pilot: nothing of that career is theirs.
                same_digest = bool(
                    stored is not None
                    and stored.dossier_digest == identity.dossier_digest
                )
                partial_marker_present = bool(
                    not roster_complete
                    and stored is not None
                    and self.db_manager.partial_dossier_digest_recorded(
                        stored.pilot_id, identity.dossier_digest or ""
                    )
                )
                legacy_partial_upgrade = bool(
                    not roster_complete
                    and stored is not None
                    # Only the exact observed digest proves that the legacy
                    # generation was partial. v1 alone says nothing about its
                    # coverage and cannot retire a trusted complete baseline.
                    and same_digest
                    and not partial_marker_present
                )
                if same_digest and (roster_complete or partial_marker_present):
                    real_pilot_id = stored.pilot_id if stored is not None else None
                    replayed = True
                else:
                    event_date: str | None = None
                    if stored is not None:
                        # The day of the Dossier that reports the change. The clock of the
                        # simulator goes on after the pilot's death, and his diary does not.
                        last_day = self.db_manager.get_pilot_game_date(stored.pilot_id)
                        stated_day = normalize_date(pilot.startDate)
                        dead = status_group(pilot.status or stored.status) == "killed"
                        event_date = (last_day or stated_day) if dead else (stated_day or last_day)

                    retired_ids = stored.retired_wingman_ids if stored else frozenset()
                    # Companions stored before schema 3.5 have no evidence of who they are.
                    # One of the same name would refuse every later Dossier of the career.
                    if stored is not None and not roster_complete and (
                        self.db_manager.identityless_wingman_ids(stored.pilot_id) - retired_ids
                    ):
                        legacy_partial_upgrade = True
                    if legacy_partial_upgrade and stored is not None:
                        # Legacy detailed-only rosters were once marked as
                        # complete. An identity-less historical row cannot be
                        # joined by name without risking personality/memory.
                        # Retain it intact, but retire it from new ID matching.
                        retired_ids |= self.db_manager.identityless_wingman_ids(
                            stored.pilot_id
                        )
                    if (
                        roster_complete
                        and stored is not None
                        and self._is_roster_transfer(stored, pilot)
                    ):
                        # An explicit boundary retires only evidence-less historical
                        # candidates, never their rows or personality/memory links.
                        # Persist the scope even when the new baseline is pending.
                        retired_ids |= self.db_manager.identityless_wingman_ids(
                            stored.pilot_id
                        )
                    # The merge overwrites the last known status of each member.
                    previous_members = tuple(
                        DossierWingmanState(
                            str(row["fName"] or ""), str(row["sName"] or ""),
                            str(row["status"] or ""), wingman_id=str(row["id"]),
                        )
                        for row in (
                            self.db_manager.get_wingmen_with_identity_by_pilot(
                                stored.pilot_id
                            )
                            if stored is not None and not roster_complete
                            else ()
                        )
                    )
                    real_pilot_id = self.db_manager.merge_and_write(
                        pilot=pilot,
                        missions=[],
                        victories=[],
                        decorations=decorations,
                        wingmen=wingmen,
                        identity=identity,
                        retired_wingman_ids=retired_ids,
                    )
                    if not real_pilot_id:
                        raise _DossierWriteRejected("core-write")
                    if stored is not None and real_pilot_id != stored.pilot_id:
                        raise RuntimeError(
                            "Dossier identity changed inside one transaction"
                        )
                    resolved_roster = self.db_manager.load_resolved_dossier_roster(
                        real_pilot_id, wingmen
                    )
                    if stored is not None:
                        effects, transferred, roster_action = (
                            self._plan_dossier_diary_effects(
                                stored, pilot, resolved_roster,
                                roster_complete=roster_complete,
                                legacy_partial_upgrade=legacy_partial_upgrade,
                                previous_members=previous_members,
                            )
                        )
                        if not roster_complete and not event_date:
                            # An unknown date omits the companion entry, and
                            # never the Dossier that reported it.
                            dated = [e for e in effects if not e[0].startswith("wingman:")]
                            if len(dated) != len(effects):
                                log.warning(
                                    "Companion events omitted: category=missing-game-date"
                                )
                            effects = dated
                        if effects and not event_date:
                            raise _DossierWriteRejected("missing-game-date")
                    else:
                        event_date = self._arrival_date(pilot)
                        effects = self._plan_arrival_effects(pilot, event_date)
                    if roster_action == "candidate":
                        if stored is None:
                            raise RuntimeError(
                                "Roster candidate requires persisted trusted state"
                            )
                        self.db_manager.save_dossier_roster_candidate(
                            real_pilot_id,
                            stored.roster_squadron,
                            stored.wingmen,
                            pilot.squadron,
                            resolved_roster,
                            retired_wingman_ids=retired_ids,
                        )
                    elif roster_action in {"baseline", "pending-baseline"}:
                        self.db_manager.save_dossier_roster_state(
                            real_pilot_id,
                            pilot.squadron,
                            resolved_roster,
                            baseline_pending=(roster_action == "pending-baseline"),
                            retired_wingman_ids=retired_ids,
                        )
                    if not roster_complete:
                        # Provenance is written only after successful merge and
                        # roster-state reconciliation in the same transaction.
                        self.db_manager.record_partial_dossier_digest(
                            real_pilot_id, identity.dossier_digest or ""
                        )

                    for category, narrative in effects:
                        if category.startswith("wingman:kia:"):
                            self.db_manager.record_companion_death(
                                category.removeprefix("wingman:kia:"), event_date or ""
                            )
                        if not self.db_manager.save_diary_entry(
                            pilot_id=real_pilot_id,
                            mission_id=None,
                            entry_date=event_date or "",
                            narrative=narrative,
                        ):
                            raise _DossierWriteRejected("diary-write")
                # Also for a generation already applied: a career stored before
                # this history existed gets the record of its current Dossier.
                # And a story that waits is tried again, or one without flights would wait for a change.
                if real_pilot_id is not None and (
                    self.db_manager.record_dossier(real_pilot_id, pilot, wingmen, decorations)
                    or self.db_manager.rpg_worlds.waits(real_pilot_id)
                ):
                    self.rpg.dossier_added(real_pilot_id)
        except _DossierWriteRejected as error:
            log.warning("Dossier import rejected: category=%s", error)
            return None

        if real_pilot_id is None:
            return None
        if replayed:
            log.info("Dossier generation already applied for verified career.")
            return real_pilot_id
        if transferred:
            log.info(
                "Dossier squadron transfer persisted without roster absence events."
            )
        if effects:
            log.info(
                "Dossier import committed with %d derived diary event(s).",
                len(effects),
            )
        return real_pilot_id

    def process_life_events(
        self, pilot_id: str, new_status: str | None, new_rank: str,
        old_status: str | None, old_rank: str | None,
        event_date: str | None = None
    ):
        """Chamado quando o Dossier é atualizado. Verifica mudanças de status/rank."""
        narrative = narrative_generator.generate_life_event(
            new_status, old_status, new_rank, old_rank
        )

        if not narrative:
            return

        log.info("[RPG] Life event detected for the verified career.")

        today = (
            normalize_date(event_date)
            if event_date is not None
            else self.db_manager.get_pilot_game_date(pilot_id)
        )
        if not today:
            log.warning("Life event rejected: category=missing-game-date")
            return False

        saved = self.db_manager.save_diary_entry(
            pilot_id=pilot_id,
            mission_id=None,
            entry_date=today,
            narrative=narrative
        )
        if not saved:
            return False
        log.info("  📝 Diary updated with a life event.")
        return True

    def process_wingmen_changes(
        self,
        pilot_id: str,
        new_wingmen: list[WoFFWingman],
        event_date: str | None = None,
    ):
        """
        Compara os wingmen recém-extraídos com os guardados na DB.
        Gera entradas de diário para mortes, ferimentos e chegadas.
        """
        log.info("[RPG] Checking wingman changes for the verified career...")

        if not new_wingmen:
            log.warning(
                "  Empty wingman list. Comparison skipped to avoid "
                "false positives."
            )
            return

        # Parsed Dossier IDs are generation-local until the atomic import
        # resolves them. This compatibility entry point accepts explicit IDs only.
        if any(
            w.present_fields is not None or w.pilotId != pilot_id for w in new_wingmen
        ):
            log.warning("Wingman events rejected: category=unresolved-roster-identity")
            return False
        with self.db_manager.transaction():
            retired = self.db_manager._load_retired_wingman_ids(pilot_id)
            if any(member.id in retired for member in new_wingmen):
                log.warning("Wingman events rejected: category=retired-roster-identity")
                return False
            old_wingmen = self.db_manager.get_wingmen_with_identity_by_pilot(pilot_id)
        try:
            old_map = self._roster_map(
                tuple(
                    DossierWingmanState(
                        str(w["fName"] or ""),
                        str(w["sName"] or ""),
                        str(w["status"] or ""),
                        wingman_id=str(w["id"]),
                    )
                    for w in old_wingmen
                )
            )
            new_map = self._roster_map(
                tuple(
                    DossierWingmanState(w.fName, w.sName, w.status, wingman_id=w.id)
                    for w in new_wingmen
                )
            )
        except _DossierWriteRejected:
            return False
        events = self._wingman_events(old_map, new_map)

        if not events:
            return True

        today = (
            normalize_date(event_date)
            if event_date is not None
            else self.db_manager.get_pilot_game_date(pilot_id)
        )
        if not today:
            log.warning("Wingman events rejected: category=missing-game-date")
            return False

        for event_type, member in events:
            name = f"{member.first_name} {member.last_name}".strip()
            narrative = narrative_generator.generate_wingman_event(name, event_type)
            if narrative:
                self.db_manager.save_diary_entry(pilot_id, None, today, narrative)
                log.info(f"  📝 Wingman event recorded: {event_type}")
        return True
