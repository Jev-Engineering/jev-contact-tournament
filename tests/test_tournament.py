"""Deterministic unit and recorded-replay tests for jev-contact-tournament."""

from __future__ import annotations

from pathlib import Path

from jev_contact_tournament import (
    BoxRect,
    ContactSheetTournament,
    JevClient,
    box_iou,
    extract_foreground_icons,
    prepare_for_jev,
)
from jev_contact_tournament.tournament import make_pink_on_black_reference
from jev_contact_tournament.vision import MAX_SIDE, MIN_SIDE, load_upright_rgb

ROOT = Path(__file__).resolve().parents[1]
PUZZLE = ROOT / "assets" / "puzzle_1464_icons.jpg"
LOGO = ROOT / "assets" / "typesafe-ai-logo.png"
CACHE = ROOT / "data" / "recorded_cache.jsonl"


def test_extracts_all_1464_icons_deterministically() -> None:
    img = load_upright_rgb(PUZZLE)
    assert img.size == (1671, 941)
    icons = extract_foreground_icons(img)
    assert len(icons) == 1464
    target = icons[990]
    assert (target["x"], target["y"], target["w"], target["h"]) == (1176, 599, 22, 30)


def test_prepare_for_jev_enforces_bounds_and_roundtrips() -> None:
    img = load_upright_rgb(PUZZLE)
    src = BoxRect(0.65, 0.55, 0.78, 0.75)
    prep = prepare_for_jev(img, src, max_side=480, fmt="PNG")
    assert MIN_SIDE <= prep.canvas_w <= MAX_SIDE
    assert MIN_SIDE <= prep.canvas_h <= MAX_SIDE
    global_box = prep.local_to_global({"left": 0.0, "top": 0.0, "right": 1.0, "bottom": 1.0})
    assert box_iou(global_box, src) > 0.90


def test_contact_sheet_tournament_replay_locks_exact_logo() -> None:
    puzzle = load_upright_rgb(PUZZLE)
    ref_pb, ref_off = make_pink_on_black_reference(LOGO)
    gt = BoxRect(1176 / 1671, 599 / 941, 1198 / 1671, 629 / 941)

    engine = ContactSheetTournament()
    with JevClient(cache_path=CACHE, mode="replay") as client:
        res = engine.run(puzzle, client, ref_pb, ref_off)

    assert res.found is True
    assert res.total_icons == 1464
    assert res.total_sheets == 19
    assert res.ledger["calls"] == 21
    assert res.ledger["cache_hits"] == 21
    assert res.winner is not None
    assert res.winner.icon_id == 990
    assert (res.winner.x, res.winner.y, res.winner.w, res.winner.h) == (1176, 599, 22, 30)
    assert res.winner_box is not None
    assert box_iou(res.winner_box, gt) == 1.0
    assert res.finals_prob >= 0.50
    assert res.finals_prob / max(1e-4, res.runner_up_prob) >= 20.0
    assert res.forensic_noul >= 0.55
    assert res.ledger["estimated_cost_usd"] < 0.005
