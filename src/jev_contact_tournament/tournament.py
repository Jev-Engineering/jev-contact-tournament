"""Contact-Sheet Set-of-Mark Choice Tournament for ultra-dense visual search with Jev 1.14.0.

Architecture (21 Jev API calls total across 1,464 icons):
  Stage 0 (Pure Code, ~3 ms)   : Connected-component extraction -> exact pixel bounding boxes.
  Stage 1 (19 parallel calls)  : 8x10 magnified Set-of-Mark contact sheets (81-way Choice + Noul).
  Stage 2 (1 Finals call)      : Top-24 semifinalists on a 6x-zoomed 4x6 Finals sheet (25-way Choice).
  Stage 3 (1 Forensic call)    : Isolated closeup Noul + Score + tight Goldilocks Box certification.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

from .jev_client import JevClient
from .style import RGB_INK, RGB_PAPER, RGB_PINK, load_mono_font
from .vision import BoxRect, PreparedImage, extract_foreground_icons, load_upright_rgb, prepare_for_jev


@dataclass(frozen=True)
class IconCandidate:
    """One segmented foreground icon candidate in full-image pixel space."""

    icon_id: int
    x: int
    y: int
    w: int
    h: int
    area: int
    cx: float
    cy: float
    crop: tuple[int, int, int, int]

    def to_box_rect(self, img_w: int, img_h: int) -> BoxRect:
        return BoxRect(
            self.x / img_w,
            self.y / img_h,
            (self.x + self.w) / img_w,
            (self.y + self.h) / img_h,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.icon_id,
            "x": self.x,
            "y": self.y,
            "w": self.w,
            "h": self.h,
            "area": self.area,
            "cx": round(self.cx, 2),
            "cy": round(self.cy, 2),
            "crop": list(self.crop),
        }


@dataclass
class TournamentResult:
    """Complete verified result and trace from a Contact-Sheet Choice Tournament."""

    found: bool
    total_icons: int
    total_sheets: int
    winner: IconCandidate | None
    winner_box: BoxRect | None
    jev_goldilocks_box: BoxRect | None
    finals_prob: float
    runner_up_prob: float
    forensic_noul: float
    forensic_score: float
    wall_seconds: float
    ledger: dict[str, Any]
    sheet_results: list[dict[str, Any]] = field(default_factory=list)
    semifinalists: list[dict[str, Any]] = field(default_factory=list)
    finals_ranking: list[dict[str, Any]] = field(default_factory=list)
    winning_sheet_idx: int = -1
    winning_sheet_cell: str = ""

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "found": self.found,
            "total_icons": self.total_icons,
            "total_sheets": self.total_sheets,
            "winner": self.winner.to_dict() if self.winner else None,
            "winner_box": self.winner_box.to_dict() if self.winner_box else None,
            "jev_goldilocks_box": self.jev_goldilocks_box.to_dict() if self.jev_goldilocks_box else None,
            "finals_prob": round(self.finals_prob, 4),
            "runner_up_prob": round(self.runner_up_prob, 4),
            "separation_ratio": round(
                self.finals_prob / max(1e-4, self.runner_up_prob), 2
            ),
            "forensic_noul": round(self.forensic_noul, 4),
            "forensic_score": round(self.forensic_score, 3),
            "winning_sheet_idx": self.winning_sheet_idx,
            "winning_sheet_cell": self.winning_sheet_cell,
            "wall_seconds": round(self.wall_seconds, 3),
            "ledger": self.ledger,
            "finals_top6": self.finals_ranking[:6],
        }


def make_pink_on_black_reference(logo_path: str | Path) -> tuple[PreparedImage, PreparedImage]:
    """Build polarity-matched pink-on-black reference + official logo reference."""
    logo = load_upright_rgb(logo_path)
    arr = np.array(logo)
    gray = arr.mean(axis=2)
    stroke_mask = gray < 100
    out = np.zeros_like(arr)
    out[stroke_mask] = np.array([223, 30, 122], dtype=np.uint8)
    canvas = Image.new("RGB", (480, 480), (0, 0, 0))
    emblem = Image.fromarray(out).resize((360, 360), Image.Resampling.LANCZOS)
    canvas.paste(emblem, (60, 60))
    return (
        prepare_for_jev(canvas, max_side=400, fmt="PNG"),
        prepare_for_jev(logo, max_side=400, fmt="PNG"),
    )


def build_contact_sheet(
    puzzle: Image.Image,
    batch: list[IconCandidate],
    *,
    rows: int = 8,
    cols: int = 10,
    cell_px: int = 112,
) -> tuple[Image.Image, dict[str, IconCandidate]]:
    """Render a crisp TypeSafe Set-of-Mark magnified contact sheet (A1..H10)."""
    sheet = Image.new("RGB", (cols * cell_px, rows * cell_px), (6, 6, 10))
    draw = ImageDraw.Draw(sheet)
    f = load_mono_font(max(14, cell_px // 8))
    mapping: dict[str, IconCandidate] = {}

    for idx, icon in enumerate(batch):
        r = idx // cols
        c = idx % cols
        label = f"{chr(ord('A') + r)}{c + 1}"
        mapping[label] = icon
        x0, y0 = c * cell_px, r * cell_px

        crop = puzzle.crop(icon.crop)
        cw, ch = crop.size
        inner = cell_px - 28
        scale = min(inner / max(1, cw), inner / max(1, ch))
        nw = max(1, int(round(cw * scale)))
        nh = max(1, int(round(ch * scale)))
        zoomed = crop.resize((nw, nh), Image.Resampling.BICUBIC)
        sheet.paste(zoomed, (x0 + (cell_px - nw) // 2, y0 + 22 + (inner - nh) // 2))

        draw.rectangle([x0, y0, x0 + cell_px - 1, y0 + cell_px - 1], outline=(55, 55, 68), width=1)
        bw = 38 if cell_px <= 140 else 46
        bh = 21 if cell_px <= 140 else 28
        draw.rectangle([x0 + 2, y0 + 2, x0 + bw, y0 + bh], fill=RGB_INK, outline=RGB_PINK, width=1)
        draw.text((x0 + 5, y0 + 3), label, fill=RGB_PAPER, font=f)

    return sheet, mapping


class ContactSheetTournament:
    """Exhaustive 100%-coverage Set-of-Mark Contact-Sheet Choice Tournament on Jev 1.14.0."""

    def __init__(
        self,
        *,
        sheet_rows: int = 8,
        sheet_cols: int = 10,
        cell_px: int = 112,
        semifinalists_k: int = 24,
        max_workers: int = 12,
        noul_threshold: float = 0.45,
    ) -> None:
        self.sheet_rows = sheet_rows
        self.sheet_cols = sheet_cols
        self.cell_px = cell_px
        self.semifinalists_k = semifinalists_k
        self.max_workers = max_workers
        self.noul_threshold = noul_threshold

    def run(
        self,
        puzzle: Image.Image,
        client: JevClient,
        ref_pink_black: PreparedImage,
        ref_official: PreparedImage,
        *,
        save_artifacts_dir: str | Path | None = None,
    ) -> TournamentResult:
        client.reset_stats()
        t0 = time.perf_counter()
        width, height = puzzle.size

        # Stage 0: Pure-code segmentation (~3 ms)
        raw_icons = extract_foreground_icons(puzzle)
        icons = [
            IconCandidate(
                icon_id=d["id"],
                x=d["x"],
                y=d["y"],
                w=d["w"],
                h=d["h"],
                area=d["area"],
                cx=d["cx"],
                cy=d["cy"],
                crop=d["crop"],
            )
            for d in raw_icons
        ]
        if not icons:
            return TournamentResult(
                found=False,
                total_icons=0,
                total_sheets=0,
                winner=None,
                winner_box=None,
                jev_goldilocks_box=None,
                finals_prob=0.0,
                runner_up_prob=0.0,
                forensic_noul=0.0,
                forensic_score=0.0,
                wall_seconds=time.perf_counter() - t0,
                ledger=client.stats.to_dict(),
            )

        per_sheet = self.sheet_rows * self.sheet_cols
        batches = [icons[i : i + per_sheet] for i in range(0, len(icons), per_sheet)]
        icon_by_id = {ic.icon_id: ic for ic in icons}
        art_dir = Path(save_artifacts_dir) if save_artifacts_dir else None
        if art_dir is not None:
            art_dir.mkdir(parents=True, exist_ok=True)

        # Stage 1: Exhaustive Parallel 81-Way Choice + Noul Contact-Sheet Sweep
        def eval_sheet(sheet_idx: int, batch: list[IconCandidate]) -> dict[str, Any]:
            sheet_img, mapping = build_contact_sheet(
                puzzle,
                batch,
                rows=self.sheet_rows,
                cols=self.sheet_cols,
                cell_px=self.cell_px,
            )
            sheet_prep = prepare_for_jev(sheet_img, max_side=1200, fmt="JPEG", quality=94)
            criteria: dict[str, Any] = {lbl: None for lbl in mapping}
            criteria["NONE"] = "No cell contains the exact interlocking double-cube TypeSafe AI logo"
            resp = client.decide(
                state={
                    "ref_logo_pink_on_black": "<ref_pb>",
                    "ref_logo_official": "<ref_off>",
                    "contact_sheet": "<sheet>",
                },
                assets={
                    "<ref_pb>": ref_pink_black,
                    "<ref_off>": ref_official,
                    "<sheet>": sheet_prep,
                },
                questions={
                    "present": {
                        "type": "noul",
                        "instructions": (
                            "Does ANY cell in `contact_sheet` contain the EXACT TypeSafe AI logo shown in "
                            "`ref_logo_pink_on_black` (two interlocking offset isometric hexagonal cubes forming a tall "
                            "diagonal figure-8 double-cube wireframe — NOT a single cube, NOT a single hexagon, NOT a circle)?"
                        ),
                    },
                    "cell": {
                        "type": "choice",
                        "instructions": (
                            "Which single labeled cell in `contact_sheet` contains the EXACT TypeSafe AI logo "
                            "(two interlocking offset isometric hexagonal cubes as in `ref_logo_pink_on_black`)? "
                            "Pick NONE if no cell is an exact match."
                        ),
                        "criteria": criteria,
                    },
                },
            )
            ans = resp["answers"]
            p_present = float(ans["present"]["noul"])
            probs = {k: float(v) for k, v in ans["cell"]["probabilities"].items()}
            ranked = sorted(
                [(lbl, p) for lbl, p in probs.items() if lbl != "NONE"],
                key=lambda kv: kv[1],
                reverse=True,
            )
            return {
                "sheet_idx": sheet_idx,
                "noul_true": round(p_present, 4),
                "p_none": round(float(probs.get("NONE", 1.0)), 4),
                "top_cell": ranked[0][0] if ranked else "NONE",
                "top_prob": round(ranked[0][1], 4) if ranked else 0.0,
                "top3": [(lbl, round(p, 4)) for lbl, p in ranked[:3]],
                "mapping": {k: v.icon_id for k, v in mapping.items()},
                "icon_ids": [ic.icon_id for ic in batch],
            }

        sheet_results: list[dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            futs = [pool.submit(eval_sheet, i, b) for i, b in enumerate(batches)]
            for fut in as_completed(futs):
                sheet_results.append(fut.result())
        sheet_results.sort(key=lambda r: r["sheet_idx"])

        # Collect top semifinalists across all sheets
        candidates: list[dict[str, Any]] = []
        for sr in sheet_results:
            for lbl, p_cell in sr["top3"]:
                score = p_cell * (0.35 + 0.65 * sr["noul_true"])
                ic = icon_by_id[sr["mapping"][lbl]]
                candidates.append(
                    {
                        "icon": ic.to_dict(),
                        "icon_id": ic.icon_id,
                        "sheet_idx": sr["sheet_idx"],
                        "cell": lbl,
                        "p_cell": p_cell,
                        "noul_true": sr["noul_true"],
                        "score": round(score, 5),
                    }
                )
        candidates.sort(key=lambda c: c["score"], reverse=True)
        seen: set[int] = set()
        semifinalists: list[dict[str, Any]] = []
        for cand in candidates:
            if cand["icon_id"] not in seen:
                seen.add(cand["icon_id"])
                semifinalists.append(cand)
            if len(semifinalists) >= self.semifinalists_k:
                break

        # Stage 2: 6x-Magnified 4x6 Finals Contact Sheet (25-way Choice + Noul)
        finals_icons = [icon_by_id[sf["icon_id"]] for sf in semifinalists]
        finals_sheet, finals_map = build_contact_sheet(
            puzzle, finals_icons, rows=4, cols=6, cell_px=180
        )
        if art_dir is not None:
            finals_sheet.save(art_dir / "finals_sheet.png")
        finals_prep = prepare_for_jev(finals_sheet, max_side=1200, fmt="PNG")
        f_criteria: dict[str, Any] = {lbl: None for lbl in finals_map}
        f_criteria["NONE"] = "None of the cells is the exact interlocking double-cube TypeSafe AI logo"
        finals_resp = client.decide(
            state={
                "ref_logo_pink_on_black": "<ref_pb>",
                "ref_logo_official": "<ref_off>",
                "finals_sheet": "<finals>",
            },
            assets={
                "<ref_pb>": ref_pink_black,
                "<ref_off>": ref_official,
                "<finals>": finals_prep,
            },
            questions={
                "present": {
                    "type": "noul",
                    "instructions": (
                        "Does ANY cell in `finals_sheet` match the EXACT interlocking double-cube "
                        "geometry of `ref_logo_pink_on_black`?"
                    ),
                },
                "winner": {
                    "type": "choice",
                    "instructions": (
                        "Carefully inspect every single cell in `finals_sheet` against `ref_logo_pink_on_black`. "
                        "Pick the EXACT cell showing the TypeSafe AI logo (two interlocking offset isometric "
                        "hexagonal cubes forming a tall diagonal double-cube wireframe). Pick NONE only if none matches."
                    ),
                    "criteria": f_criteria,
                },
            },
        )
        f_probs = sorted(
            [
                (lbl, float(p))
                for lbl, p in finals_resp["answers"]["winner"]["probabilities"].items()
                if lbl != "NONE"
            ],
            key=lambda kv: kv[1],
            reverse=True,
        )
        finals_ranking = [
            {
                "cell": lbl,
                "prob": round(p, 4),
                "icon_id": finals_map[lbl].icon_id,
                "xywh": [finals_map[lbl].x, finals_map[lbl].y, finals_map[lbl].w, finals_map[lbl].h],
            }
            for lbl, p in f_probs
        ]
        win_lbl, win_prob = f_probs[0]
        runner_prob = f_probs[1][1] if len(f_probs) > 1 else 0.0
        winner = finals_map[win_lbl]

        # Track which Round-1 sheet & cell originally discovered the winner
        win_sheet_idx, win_sheet_cell = -1, ""
        for sf in semifinalists:
            if sf["icon_id"] == winner.icon_id:
                win_sheet_idx = sf["sheet_idx"]
                win_sheet_cell = sf["cell"]
                break
        if art_dir is not None and win_sheet_idx >= 0:
            win_sheet_img, _ = build_contact_sheet(
                puzzle,
                batches[win_sheet_idx],
                rows=self.sheet_rows,
                cols=self.sheet_cols,
                cell_px=self.cell_px,
            )
            win_sheet_img.save(art_dir / f"winning_sheet_{win_sheet_idx:02d}.png")

        # Stage 3: Forensic Closeup Noul + Score + Tight Goldilocks Native Box Certification
        cx, cy = int(round(winner.cx)), int(round(winner.cy))
        half = 48
        gx0 = max(0, min(width - 2 * half, cx - half))
        gy0 = max(0, min(height - 2 * half, cy - half))
        gx1 = min(width, gx0 + 2 * half)
        gy1 = min(height, gy0 + 2 * half)
        scene_prep = prepare_for_jev(
            puzzle, BoxRect(gx0 / width, gy0 / height, gx1 / width, gy1 / height), max_side=480, fmt="PNG"
        )

        iso = puzzle.crop(winner.crop)
        iso_canvas = Image.new("RGB", (320, 320), (0, 0, 0))
        sc = min(240 / max(1, iso.width), 240 / max(1, iso.height))
        iso_z = iso.resize(
            (max(1, int(iso.width * sc)), max(1, int(iso.height * sc))),
            Image.Resampling.BICUBIC,
        )
        iso_canvas.paste(iso_z, ((320 - iso_z.width) // 2, (320 - iso_z.height) // 2))
        iso_prep = prepare_for_jev(iso_canvas, max_side=320, fmt="PNG")
        if art_dir is not None:
            iso_canvas.save(art_dir / "winner_closeup.png")
            scene_prep.image.save(art_dir / "winner_goldilocks_crop.png")

        v_resp = client.decide(
            state={
                "ref_logo_pink_on_black": "<ref_pb>",
                "candidate_closeup": "<iso>",
                "scene_crop": "<scene>",
            },
            assets={
                "<ref_pb>": ref_pink_black,
                "<iso>": iso_prep,
                "<scene>": scene_prep,
            },
            questions={
                "exact_match": {
                    "type": "noul",
                    "instructions": (
                        "Is `candidate_closeup` the EXACT TypeSafe AI interlocking double-cube logo shown "
                        "in `ref_logo_pink_on_black`?"
                    ),
                },
                "similarity": {
                    "type": "score",
                    "instructions": (
                        "Rate geometric fidelity between `candidate_closeup` and `ref_logo_pink_on_black`."
                    ),
                    "criteria": [
                        "Unrelated geometric icon",
                        "Single hexagon or single cube decoy",
                        "Partial or distorted double shape",
                        "Exact TypeSafe AI interlocking double-cube logo",
                    ],
                },
                "logo_box": {
                    "type": "box",
                    "instructions": (
                        "Locate the exact bounding box of the `ref_logo_pink_on_black` TypeSafe AI logo "
                        "inside `scene_crop`."
                    ),
                },
            },
        )
        va = v_resp["answers"]
        p_exact = float(va["exact_match"]["noul"])
        score_val = float(va["similarity"]["score"])
        jev_box = scene_prep.local_to_global(va["logo_box"].get("box") or va["logo_box"])
        found = p_exact >= self.noul_threshold and win_prob >= 0.15

        return TournamentResult(
            found=found,
            total_icons=len(icons),
            total_sheets=len(batches),
            winner=winner if found else None,
            winner_box=winner.to_box_rect(width, height) if found else None,
            jev_goldilocks_box=jev_box if found else None,
            finals_prob=win_prob,
            runner_up_prob=runner_prob,
            forensic_noul=p_exact,
            forensic_score=score_val,
            wall_seconds=time.perf_counter() - t0,
            ledger=client.stats.to_dict(),
            sheet_results=sheet_results,
            semifinalists=semifinalists,
            finals_ranking=finals_ranking,
            winning_sheet_idx=win_sheet_idx,
            winning_sheet_cell=win_sheet_cell,
        )
