#!/usr/bin/env python3
"""
Gerador de Narrativas (narrative_generator.py)
══════════════════════════════════════════════════════════════════
Gera entradas de Diário de Bordo altamente contextuais, baseadas
nos dados exatos extraídos da missão, eventos de vida e wingmen.
══════════════════════════════════════════════════════════════════
"""
import logging
import re
from collections import Counter
from collections.abc import Sequence
from typing import Any

from .normalization import status_group
from .rpg_ranks import is_promotion

log = logging.getLogger("WoFFWatch")

# The game records no contacts, so their absence proves nothing.
NO_CONTACT_TEXT = "The guns below never stop thundering.\n"
# Entries stored before issue #276 may still hold this sentence.
OLD_NO_CONTACT_TEXT = (
    "The patrol was uneventful. The sky was peaceful, "
    "though the guns below never stop thundering.\n"
)


class NarrativeGenerator:
    def __init__(self):
        pass

    def generate(self, pilot_name: str, mission_data: dict[str, Any]) -> str:
        """
        Gera uma narrativa baseada nos dados da missão.
        mission_data: dicionário com chaves como date, missionType, aircraft, etc.
        A chave "victories" contém as vitórias ligadas à missão, se houver.
        """
        date = mission_data.get("date", "Unknown date")
        mission_type = mission_data.get("missionType", "patrol")
        aircraft = str(mission_data.get("aircraft", "unknown aircraft").replace("_", " "))
        weather = str(mission_data.get("weather", "")).lower()
        claims = mission_data.get("claimsCount", 0)
        victories = mission_data.get("victories") or ()
        result = str(mission_data.get("result", "")).lower()
        wounds = int(mission_data.get("woundsReceived", 0))
        damage = int(mission_data.get("damageReceived", 0))

        shot_down = "shot down" in result
        forced_landing = re.search(
            r"\bforced?[-\s]*(?:down\b|to[-\s]+land|land)", result
        ) is not None
        crashed = "crash" in result
        never_got_going = result == "never got going"

        # Um piloto morto não escreve o próprio diário: nota da esquadrilha.
        # "Shot Down — KIA" abrange qualquer morte e não prova que foi abatido.
        if "died in line of duty" in result or "kia" in result:
            fate = (
                "Shot down by the enemy and died"
                if shot_down and "kia" not in result else "Died"
            )
            return (
                f"{date}\n{pilot_name} took off today. Mission: {mission_type}. "
                f"Aircraft: {aircraft}. {fate} in the line of duty.\n\n"
                "The squadron bids farewell to a comrade. This diary ends here."
            )

        # 1. Introdução (Data e Clima)
        weather_text = "The weather was unsettled, with heavy clouds." if "cloud" in weather or "overcast" in weather else \
                       "The sky was clear, a rarity these days." if "clear" in weather else \
                       "Visibility was poor in the mist and rain." if "rain" in weather or "fog" in weather else \
                       "The weather was typical for the season."

        narrative = f"{date}\nToday's mission: {mission_type}, in my {aircraft}. {weather_text}\n\n"

        # 2. Ação (Contactos e Vitórias)
        contacts = mission_data.get("enemyContacts", 0)
        if contacts not in (0, "0", ""):
            narrative += f"We met {contacts} enemy aircraft. "
            if victories:
                narrative += self._claims_text(victories, claims)
            elif claims not in (0, "0", ""):
                if claims in (1, "1"):
                    narrative += "I managed to corner an enemy aircraft and shoot it down. It was a hard-won victory, but one the squadron needed to keep its spirits up.\n"
                else:
                    narrative += f"Luck was with me today: I shot down {claims} enemy aircraft. The sky was ours.\n"
            else:
                narrative += "Despite the dogfights, I could not confirm a single kill. They are as slippery as eels.\n"
        elif victories:
            narrative += self._claims_text(victories, claims)
        elif not (shot_down or forced_landing or crashed or never_got_going) and damage <= 0:
            narrative += NO_CONTACT_TEXT

        # 3. Conclusão (Danos e Resultado)
        if wounds > 0:
            narrative += "\nMy aircraft was hit and I was wounded. The pain is searing, but the doctors say I will survive. I need rest."
        elif shot_down:
            narrative += "\nI was shot down by the enemy. My aircraft did not return to base."
        elif forced_landing:
            narrative += "\nI was forced to land"
            if "friendly" in result:
                narrative += ", fortunately within our own lines"
            elif "enemy" in result:
                narrative += ", on the enemy side of the lines"
            narrative += "."
            if damage > 0:
                narrative += " My aircraft was damaged and will need repair."
        elif crashed:
            narrative += "\nMy aircraft crashed, but I survived."
        elif never_got_going:
            narrative += "\nMy flight was over before it had really begun."
            if damage > 0:
                narrative += " My aircraft was damaged and will need repair."
        elif damage > 0:
            narrative += "\nI returned to base with a damaged aircraft. The workshop will be busy, but I am alive to tell the tale."
        elif result:  # Without a result, nobody knows how the flight ended.
            narrative += "\nI landed safely at base. One more day in this war that seems to have no end."

        return narrative

    @staticmethod
    def _claims_text(victories: Sequence[dict[str, Any]], claims: Any) -> str:
        """Describe the submitted claims without anticipating their outcome.

        The game confirms or rejects a claim days later, so the entry written
        on the day of the mission states only what the pilot reported.
        """
        types = Counter(
            str(victory.get("enemyType") or "").strip() for victory in victories
        )
        unknown = types.pop("", 0)
        try:
            unknown += max(0, int(claims or 0) - len(victories))
        except (TypeError, ValueError):
            pass
        total = unknown + sum(types.values())
        if total == 1:
            enemy = f"an enemy {next(iter(types))}" if types else "an enemy aircraft"
            return f"I submitted a claim for {enemy}.\n"
        if not types:
            return f"I submitted claims for {total} enemy aircraft.\n"
        parts = [f"{count} {name}" for name, count in types.items()]
        if unknown:
            parts.append(f"{unknown} of unknown type")
        listed = (
            f"{', '.join(parts[:-1])} and {parts[-1]}" if len(parts) > 1 else parts[0]
        )
        return f"I submitted claims for {total} enemy aircraft: {listed}.\n"

    def generate_arrival_event(self, rank: str | None) -> str:
        """Gera a chegada de um piloto novo. ``rank`` só quando é o da chegada."""
        role = f" as {rank}" if rank else ""
        return f"I joined the squadron{role}. I feel a mixture of nerves and patriotism. My journey in these skies begins here."

    def generate_life_event(self, new_status: str | None, old_status: str | None, new_rank: str, old_rank: str | None) -> str | None:
        """Gera texto para eventos de vida (ferimentos, promoções, etc.)"""
        event_text = ""

        # Se o piloto é novo (old_status é None)
        if old_status is None and new_status is not None:
            return self.generate_arrival_event(new_rank)

        # Mudança de Status (Ferimentos / Hospital / Licença)
        if (
            new_status is not None
            and old_status is not None
            and old_status != new_status
        ):
            new_s = new_status.lower()
            old_s = old_status.lower()

            wounded_before = status_group(old_status) == "wounded"
            if status_group(new_status) == "wounded":
                event_text += "" if wounded_before else "I woke up in searing pain. The doctor said I was hit and will need weeks to recover. I am stuck in this hospital bed while my comrades fight on in the sky.\n"
            elif "leave" in new_s:
                event_text += "My leave has been granted. I will use this time away from the front to clear my mind of these months of endless combat.\n"
            elif "in service" in new_s or "active" in new_s:
                if wounded_before:
                    event_text += "The doctors have discharged me at last! It is good to be back with the squadron. Oil and canvas never smelled so good. I am ready to fly again.\n"
                elif "leave" in old_s:
                    event_text += "I am back from leave. The peace and quiet are over, but it is good to be with the lads again.\n"

        # Promoção: sem posto anterior conhecido não há mudança a narrar.
        # Um posto mais baixo, ou que não se compara, também não é uma promoção.
        if old_rank and is_promotion(old_rank, new_rank):
            if event_text:
                event_text += "\n"
            event_text += f"I was promoted to {new_rank}! It is an honour, but also an extra weight on my shoulders. My comrades celebrated in the mess tonight."

        return event_text if event_text else None

    def generate_wingman_event(self, wingman_name: str, event_type: str) -> str | None:
        """Gera texto para eventos de vida de wingmen (mortes, ferimentos, chegadas)."""
        if event_type == "wounded":
            return f"My comrade {wingman_name} has been wounded. The squadron feels the absence."
        elif event_type == "kia":
            return f"Word has come that {wingman_name} has died. A fine comrade, who will be missed in the mess tonight."
        elif event_type == "missing":
            return f"I lost contact with {wingman_name} in the confusion of the air. I fear the worst."
        elif event_type == "new":
            return f"A new member has joined the squadron: {wingman_name}. I hope the newcomer is equal to what the skies of Flanders hold for us."
        return None

# Instância global
narrative_generator = NarrativeGenerator()
