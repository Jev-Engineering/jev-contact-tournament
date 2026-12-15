"""Jev Contact-Sheet Set-of-Mark Choice Tournament for ultra-dense visual search."""

from .jev_client import DEFAULT_MODEL, JevClient, LedgerStats
from .tournament import ContactSheetTournament, IconCandidate, TournamentResult
from .vision import BoxRect, PreparedImage, box_iou, extract_foreground_icons, prepare_for_jev

__all__ = [
    "BoxRect",
    "ContactSheetTournament",
    "DEFAULT_MODEL",
    "IconCandidate",
    "JevClient",
    "LedgerStats",
    "PreparedImage",
    "TournamentResult",
    "box_iou",
    "extract_foreground_icons",
    "prepare_for_jev",
]
