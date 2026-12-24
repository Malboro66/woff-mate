"""The pilot photo and the medal pictures, read from the installed game on request.

``CampaignData/PilotPhotos/<Country>/Pilot<number>.bmp`` holds the photo that the player chose in the
game, and ``CampaignData/Medals/(<Country>) <Name>.bmp`` one picture for each medal. Only an exact
match is used, and nothing is written, stored or copied. The game has no such picture for a medal
with bars or palms, so these show the medal itself.
"""
from __future__ import annotations

import logging
import re
from collections.abc import Mapping, Sequence
from pathlib import Path

from .career_views import DossierPictures
from .nation import NationCode, NationService
from .squadron_history import read_bitmap

log = logging.getLogger("WoFFWatch")

_COUNTRIES = {NationCode.BE: "Belgium", NationCode.GB: "Britain", NationCode.FR: "France",
              NationCode.DE: "Germany", NationCode.US: "USA"}
_MEDAL = re.compile(r"\((.*?)\)\s*(.*?)\s*\.bmp", re.IGNORECASE)
_ADDITION = re.compile(r"(.+?) (?:with the \w+ bar|avec (?:\d+ )?palmes? .+)", re.IGNORECASE)


class PilotPictures:
    """Answers which pictures the game has for one pilot.

    Files are found by listing the game folders, so a stored value is only compared, never a path.
    """

    def __init__(self, campaign_data: Path) -> None:
        self._folder = campaign_data

    def read(self, nation: str, photo: str, medals: Sequence[str]) -> DossierPictures:
        code = NationService(nation).nation_code
        if code is None:
            return DossierPictures(None, {})
        country = _COUNTRIES[code]
        wanted = f"pilot{photo}.bmp"
        photos = [path for path in self._files(f"PilotPhotos/{country}") if path.name.casefold() == wanted.casefold()]
        found: dict[str, list[Path]] = {}
        for path in self._files("Medals") if medals else ():
            match = _MEDAL.fullmatch(path.name)
            if match and match[1].strip().casefold() == country.casefold():
                found.setdefault(match[2].casefold(), []).append(path)
        pictures = {name: _only(_files_of(name.strip().casefold(), found)) for name in medals}
        return DossierPictures(_only(photos), {name: data for name, data in pictures.items() if data is not None})

    def _files(self, folder: str) -> list[Path]:
        try:
            return [path for path in (self._folder / folder).iterdir() if path.is_file()]
        except OSError:
            log.warning("pilot-pictures folder skipped: missing-or-inaccessible")
            return []


def _files_of(medal: str, found: Mapping[str, list[Path]]) -> list[Path]:
    """The files named after the medal or, when there are none, after it without its bar or palms."""
    addition = _ADDITION.fullmatch(medal)
    return found.get(medal) or (found.get(addition[1], []) if addition else [])


def _only(paths: Sequence[Path]) -> bytes | None:
    """The one picture found; two candidates are no certain match."""
    if len(paths) != 1:
        return None
    try:
        return read_bitmap(paths[0])
    except (OSError, ValueError):
        log.warning("pilot-pictures file skipped: unreadable-or-unsupported")
        return None
