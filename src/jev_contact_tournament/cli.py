"""Command-line interface for running the Jev Contact-Sheet Set-of-Mark Choice Tournament."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .jev_client import DEFAULT_MODEL, JevClient
from .style import render_detection_overlay
from .tournament import ContactSheetTournament, make_pink_on_black_reference
from .vision import load_upright_rgb


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def build_parser() -> argparse.ArgumentParser:
    root = _repo_root()
    p = argparse.ArgumentParser(
        prog="jev-contact-tournament",
        description="Locate a needle-in-a-haystack logo across 1,464+ dense icons using Jev 1.14.0.",
    )
    p.add_argument(
        "--image",
        type=Path,
        default=root / "assets" / "puzzle_1464_icons.jpg",
        help="Path to the dense target scan image.",
    )
    p.add_argument(
        "--logo",
        type=Path,
        default=root / "assets" / "typesafe-ai-logo.png",
        help="Path to the official reference logo image.",
    )
    p.add_argument(
        "--cache",
        type=Path,
        default=root / "data" / "recorded_cache.jsonl",
        help="Content-addressed Jev response cache JSONL.",
    )
    p.add_argument(
        "--mode",
        choices=("replay", "auto", "live"),
        default="replay",
        help="Execution mode: offline recorded replay, auto, or live Jev API.",
    )
    p.add_argument("--model", default=DEFAULT_MODEL, help="Jev model ID (default: jev-1.14.0).")
    p.add_argument(
        "--out-overlay",
        type=Path,
        default=None,
        help="Optional output path to save a TypeSafe-styled target lock overlay image.",
    )
    p.add_argument(
        "--artifacts-dir",
        type=Path,
        default=None,
        help="Optional directory to save Round-1 winning sheet, Finals sheet, and closeup crops.",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    puzzle = load_upright_rgb(args.image)
    ref_pb, ref_off = make_pink_on_black_reference(args.logo)
    engine = ContactSheetTournament()

    with JevClient(model=args.model, cache_path=args.cache, mode=args.mode) as client:
        result = engine.run(
            puzzle,
            client,
            ref_pb,
            ref_off,
            save_artifacts_dir=args.artifacts_dir,
        )

    if args.out_overlay is not None and result.winner is not None:
        w = result.winner
        render_detection_overlay(
            puzzle,
            (w.x, w.y, w.w, w.h),
            label=f"ID #{w.icon_id} // ({w.x},{w.y}) // JEV LOCK",
            out_path=args.out_overlay,
        )

    print(json.dumps(result.to_summary_dict(), indent=2))
    return 0 if result.found else 1


if __name__ == "__main__":
    raise SystemExit(main())
