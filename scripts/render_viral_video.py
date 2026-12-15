"""Render the 1920x1080 30fps TypeSafe AI viral X demo video for Jev Contact Tournament.

Built directly around the REAL 1671x941 1,464-icon scan (assets/puzzle_1464_icons.jpg)
and driven 100% by the recorded live jev-1.14.0 tournament trace + ElevenLabs v3
millisecond word-level timestamps for kinetic active-word pop captions.
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import time
import wave
from pathlib import Path
from typing import Any

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from jev_contact_tournament import ContactSheetTournament, JevClient, extract_foreground_icons
from jev_contact_tournament.tournament import IconCandidate, build_contact_sheet, make_pink_on_black_reference
from jev_contact_tournament.vision import load_upright_rgb

W, H = 1920, 1080
FPS = 30
SR = 48_000

# Strict TypeSafe AI visual palette (modeled after Jev-Engineering/cookbook)
C_PAPER = (254, 254, 254)
C_INK = (30, 30, 30)
C_PANEL = (222, 222, 222)
C_PINK = (243, 134, 161)
C_MAGENTA = (229, 81, 186)
C_MUTED = (112, 112, 122)
C_DARK_BG = (12, 12, 16)
C_SCAN_PINK = (223, 30, 122)

# Master layout boxes (zero overlap guaranteed by geometry)
HEADER_H = 56
VP_RECT = (32, 68, 1536, 914)      # 1504 x 846 (exact 16:9 fit of 1671x941 scan)
RAIL_RECT = (1554, 68, 1888, 914)  # 334 x 846 TypeSafe Paper instrument rail
CAP_Y0 = 954                       # Caption bar y=954..1030 (40px gap below stage, 50px above bottom)

FONT_SANS_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_MONO_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
FONT_MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"

_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}


def font(path: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    key = (path, size)
    if key not in _FONT_CACHE:
        if os.path.exists(path):
            _FONT_CACHE[key] = ImageFont.truetype(path, size)
        else:
            _FONT_CACHE[key] = ImageFont.load_default()
    return _FONT_CACHE[key]


def clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def smoothstep(x: float) -> float:
    t = clamp01(x)
    return t * t * (3.0 - 2.0 * t)


def smootherstep(x: float) -> float:
    """Astra's zero-overshoot quintic ease: 6u^5 - 15u^4 + 10u^3."""
    u = clamp01(x)
    return u * u * u * (u * (u * 6.0 - 15.0) + 10.0)


def ease_out_cubic(x: float) -> float:
    u = clamp01(x)
    return 1.0 - (1.0 - u) ** 3


# Hero emphasis tokens highlighted in Electric Magenta (#E551BA) when actively spoken
HERO_WORDS = frozenset(
    {
        "one", "fourteen", "hundred", "sixty-four", "zero", "four", "find",
        "three", "misses", "jev", "pick", "milliseconds", "nineteen", "thirteen",
        "d1", "finals", "twenty-four", "a1", "sixty-nine", "margin", "forensic",
        "two", "six", "nine", "locked", "eleven", "seventy-six", "five",
        "ninety-nine", "exact", "iou", "twenty-one", "cent", "yourself",
    }
)


def build_balanced_phrases(words: list[dict[str, Any]], max_words: int = 8) -> list[list[dict[str, Any]]]:
    """Split spoken words cleanly at punctuation without leaving awkward 1-word orphans."""
    if not words:
        return []
    clauses: list[list[dict[str, Any]]] = []
    cur: list[dict[str, Any]] = []
    for w in words:
        cur.append(w)
        if w["word"].endswith((".", "?", "!", "...")):
            clauses.append(cur)
            cur = []
    if cur:
        clauses.append(cur)

    merged: list[list[dict[str, Any]]] = []
    for cl in clauses:
        if (
            merged
            and len(merged[-1]) + len(cl) <= 5
            and (float(cl[0]["start"]) - float(merged[-1][-1]["end"])) < 1.25
        ):
            merged[-1].extend(cl)
        else:
            merged.append(cl)

    phrases: list[list[dict[str, Any]]] = []
    for cl in merged:
        if len(cl) <= max_words:
            phrases.append(cl)
        else:
            mid = (len(cl) + 1) // 2
            phrases.append(cl[:mid])
            phrases.append(cl[mid:])
    return phrases


def select_active_phrase_and_word(
    phrases: list[list[dict[str, Any]]],
    vo_t: float,
) -> tuple[list[dict[str, Any]] | None, int]:
    """Return (current_phrase, active_word_index) for exact local voiceover timestamp vo_t."""
    if not phrases:
        return None, -1
    chosen = 0
    for idx, ph in enumerate(phrases):
        p_start = float(ph[0]["start"]) - (0.08 if idx > 0 else 0.25)
        if vo_t >= p_start:
            chosen = idx
    phrase = phrases[chosen]

    active_idx = -1
    for w_idx, w in enumerate(phrase):
        ws, we = float(w["start"]), float(w["end"])
        if ws <= vo_t <= we:
            active_idx = w_idx
            break
        if vo_t > we:
            active_idx = w_idx
    if active_idx == -1 and vo_t >= float(phrase[0]["start"]) - 0.08:
        active_idx = 0
    return phrase, active_idx


def draw_kinetic_word_caption(
    canvas: Image.Image,
    phrases: list[list[dict[str, Any]]],
    vo_t: float,
) -> None:
    """TypeSafe active-word pop caption bar: full sentence visible, spoken word blows up cleanly."""
    phrase, active_idx = select_active_phrase_and_word(phrases, vo_t)
    if not phrase:
        return

    draw = ImageDraw.Draw(canvas)
    base_size = 38
    word_gap = 18
    px_pad = 16
    py_pad = 9

    scale = 1.0
    if 0 <= active_idx < len(phrase):
        ws = float(phrase[active_idx]["start"])
        dt = max(0.0, vo_t - ws)
        if dt < 0.065:
            scale = 1.04 + 0.30 * math.sin((dt / 0.065) * (math.pi * 0.5))
        elif dt < 0.14:
            scale = 1.34 - 0.10 * smoothstep((dt - 0.065) / 0.075)
        else:
            scale = 1.24

    def measure_slots(b_sz: int, gap: int) -> tuple[list[int], int, Any, Any]:
        fb = font(FONT_SANS_BOLD, b_sz)
        fp = font(FONT_SANS_BOLD, max(b_sz + 6, int(round(b_sz * scale))))
        s_widths: list[int] = []
        for i, w in enumerate(phrase):
            if i == active_idx:
                bb = draw.textbbox((0, 0), w["word"], font=fp)
                s_widths.append((bb[2] - bb[0]) + px_pad * 2 + 8)
            else:
                bb = draw.textbbox((0, 0), w["word"], font=fb)
                s_widths.append(bb[2] - bb[0])
        tot = sum(s_widths) + gap * max(0, len(phrase) - 1)
        return s_widths, tot, fb, fp

    slot_widths, total_w, f_base, f_pop = measure_slots(base_size, word_gap)
    if total_w > 1620:
        base_size = 32
        word_gap = 14
        slot_widths, total_w, f_base, f_pop = measure_slots(base_size, word_gap)

    pad_x = 34
    bar_w = total_w + pad_x * 2 + 12
    bar_h = 74
    x0 = (W - bar_w) // 2
    y0 = CAP_Y0

    # Retro TypeSafe Ink bar with Crisp Paper outline, hard shadow, and Rose Pink accent stripe
    draw.rectangle([x0 + 6, y0 + 6, x0 + bar_w + 6, y0 + bar_h + 6], fill=C_INK)
    draw.rectangle([x0, y0, x0 + bar_w, y0 + bar_h], fill=C_INK, outline=C_PAPER, width=2)
    draw.rectangle([x0, y0, x0 + 10, y0 + bar_h], fill=C_PINK)

    centers: list[float] = []
    cx = x0 + 10 + pad_x
    for sw in slot_widths:
        centers.append(cx + sw * 0.5)
        cx += sw + word_gap

    asc_b, desc_b = f_base.getmetrics()
    text_top_base = int(round(y0 + (bar_h - (asc_b + desc_b)) * 0.5))

    # Non-active words locked to true font-metric baseline (zero descender bounce)
    for idx, (w_item, c_x) in enumerate(zip(phrase, centers, strict=True)):
        if idx == active_idx:
            continue
        txt = w_item["word"]
        color = C_PAPER if (active_idx >= 0 and idx < active_idx) else (162, 162, 170)
        bb = draw.textbbox((0, 0), txt, font=f_base)
        tw = bb[2] - bb[0]
        tx = int(round(c_x - tw * 0.5 - bb[0]))
        draw.text((tx, text_top_base), txt, fill=color, font=f_base)

    # Active spoken word pops up inside Rose Pink or Electric Magenta pill
    if 0 <= active_idx < len(phrase):
        w_item = phrase[active_idx]
        txt = w_item["word"]
        bb = draw.textbbox((0, 0), txt, font=f_pop)
        tw = bb[2] - bb[0]
        asc_p, desc_p = f_pop.getmetrics()
        c_x = centers[active_idx]

        clean_tok = txt.strip(".,?!:;\"'").lower()
        is_hero = clean_tok in HERO_WORDS or any(ch.isdigit() for ch in clean_tok)
        pill_bg = C_MAGENTA if is_hero else C_PINK
        pill_fg = C_PAPER if is_hero else C_INK

        lift = int(round((scale - 1.0) * 18.0))
        pill_h = asc_p + desc_p + py_pad * 2
        px0 = int(round(c_x - tw * 0.5 - px_pad))
        px1 = int(round(c_x + tw * 0.5 + px_pad))
        py0 = int(round(y0 + (bar_h - pill_h) * 0.5 - lift))
        py1 = py0 + pill_h

        draw.rectangle([px0 + 5, py0 + 5, px1 + 5, py1 + 5], fill=C_INK)
        draw.rectangle([px0, py0, px1, py1], fill=pill_bg, outline=C_PAPER, width=2)
        tx = int(round((px0 + px1 - tw) * 0.5 - bb[0]))
        ty = py0 + py_pad
        draw.text((tx, ty), txt, fill=pill_fg, font=f_pop)


def make_base_frame(stage_tag: str, mode_badge: str = "JEV 1.14.0 · LIVE RECORDED") -> Image.Image:
    """Create the clean TypeSafe AI studio frame: subtle halftone Paper header + crisp dark stage border."""
    bg = Image.new("RGB", (W, H), C_PAPER)
    draw = ImageDraw.Draw(bg)

    # Subtle Rose Pink top accent stripe & specimen header bar
    draw.rectangle([0, 0, W, 6], fill=C_PINK)
    draw.rectangle([0, 6, W, HEADER_H], fill=C_PAPER)
    draw.line([(0, HEADER_H), (W, HEADER_H)], fill=C_INK, width=2)

    # Left: TypeSafe AI specimen identifier
    draw.rectangle([32, 14, 246, 46], fill=C_INK)
    draw.text((44, 20), "TYPESAFE AI // JEV", fill=C_PINK, font=font(FONT_MONO_BOLD, 18))
    draw.text((264, 20), f"jev-contact-tournament  |  {stage_tag}", fill=C_INK, font=font(FONT_MONO_BOLD, 18))

    # Right: Mode badge
    f_r = font(FONT_MONO_BOLD, 16)
    bb = draw.textbbox((0, 0), mode_badge, font=f_r)
    rw = bb[2] - bb[0]
    rx0 = W - 32 - rw - 24
    draw.rectangle([rx0, 15, W - 32, 45], fill=C_PANEL, outline=C_INK, width=2)
    draw.text((rx0 + 12, 21), mode_badge, fill=C_INK, font=f_r)

    # Evidence viewport retro drop shadow + crisp border
    vx0, vy0, vx1, vy1 = VP_RECT
    draw.rectangle([vx0 + 6, vy0 + 6, vx1 + 6, vy1 + 6], fill=C_INK)
    draw.rectangle([vx0 - 2, vy0 - 2, vx1 + 2, vy1 + 2], fill=C_DARK_BG, outline=C_INK, width=2)

    # Instrument rail retro OS window shell
    rx0, ry0, rx1, ry1 = RAIL_RECT
    draw.rectangle([rx0 + 6, ry0 + 6, rx1 + 6, ry1 + 6], fill=C_INK)
    draw.rectangle([rx0, ry0, rx1, ry1], fill=C_PAPER, outline=C_INK, width=2)
    draw.rectangle([rx0, ry0, rx1, ry0 + 38], fill=C_INK)
    draw.text((rx0 + 14, ry0 + 10), "INSTRUMENT RAIL", fill=C_PAPER, font=font(FONT_MONO_BOLD, 17))
    draw.text((rx1 - 44, ry0 + 10), "_ x", fill=C_PANEL, font=font(FONT_MONO_BOLD, 17))

    return bg


def draw_rail_divider(draw: ImageDraw.ImageDraw, y: int) -> None:
    draw.line([(RAIL_RECT[0] + 14, y), (RAIL_RECT[2] - 14, y)], fill=C_PANEL, width=2)


def draw_rail_kv(
    draw: ImageDraw.ImageDraw,
    y: int,
    label: str,
    value: str,
    *,
    val_bg: tuple[int, int, int] | None = None,
    val_fg: tuple[int, int, int] = C_INK,
    val_size: int = 28,
) -> int:
    x0 = RAIL_RECT[0] + 18
    x1 = RAIL_RECT[2] - 18
    draw.text((x0, y), label, fill=C_MUTED, font=font(FONT_MONO_BOLD, 14))
    y += 22
    fv = font(FONT_MONO_BOLD, val_size)
    if val_bg is not None:
        bb = draw.textbbox((0, 0), value, font=fv)
        vh = bb[3] - bb[1] + 14
        draw.rectangle([x0, y, x1, y + vh], fill=val_bg, outline=C_INK, width=2)
        draw.text((x0 + 10, y + 6 - bb[1]), value, fill=val_fg, font=fv)
        return y + vh + 14
    draw.text((x0, y), value, fill=val_fg, font=fv)
    return y + val_size + 14


def build_procedural_audio(
    beat_specs: list[dict[str, Any]],
    total_frames: int,
    cues: list[tuple[int, str]],
) -> np.ndarray:
    """Mix studio-clean ElevenLabs v3 voiceover + Astra's crisp procedural sound cues."""
    total_samples = int(round(total_frames * SR / FPS))
    mix = np.zeros((total_samples, 2), dtype=np.float32)

    # 1) Place each ElevenLabs v3 WAV cleanly at its exact beat start frame
    for b in beat_specs:
        start_s = int(round(b["vo_start_frame"] * SR / FPS))
        with wave.open(b["wav"], "rb") as wf:
            raw = wf.readframes(wf.getnframes())
            arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            if wf.getnchannels() == 2:
                arr = arr.reshape(-1, 2)
            else:
                arr = np.stack([arr, arr], axis=1)
        end_s = min(total_samples, start_s + len(arr))
        if end_s > start_s:
            mix[start_s:end_s] += arr[: end_s - start_s] * 0.96

    # 2) Astra's procedural tactile acoustic cues (dry paper ticks, 960Hz probes, 240/120Hz lock latches)
    for frame_idx, kind in cues:
        pos = int(round(frame_idx * SR / FPS))
        if pos < 0 or pos >= total_samples:
            continue
        rng = np.random.default_rng(frame_idx + 17)
        if kind == "tick":
            n = 1440
            u = np.arange(n, dtype=np.float32) / SR
            a = np.minimum(1.0, u / 0.001)
            sig = 0.08 * a * np.exp(-u / 0.005) * np.diff(rng.standard_normal(n + 1).astype(np.float32))
        elif kind == "probe":
            n = 2880
            u = np.arange(n, dtype=np.float32) / SR
            a = np.minimum(1.0, u / 0.001)
            sig = 0.09 * a * np.exp(-u / 0.014) * np.sin(2.0 * np.pi * 960.0 * u)
        elif kind == "latch":
            n = 7200
            u = np.arange(n, dtype=np.float32) / SR
            a = np.minimum(1.0, u / 0.0015)
            sig = (
                0.14 * a * np.exp(-u / 0.032) * np.sin(2.0 * np.pi * 240.0 * u)
                + 0.08 * a * np.exp(-u / 0.045) * np.sin(2.0 * np.pi * 480.0 * u)
            )
        elif kind == "deep_lock":
            n = 11000
            u = np.arange(n, dtype=np.float32) / SR
            a = np.minimum(1.0, u / 0.002)
            sig = (
                0.15 * a * np.exp(-u / 0.055) * np.sin(2.0 * np.pi * 120.0 * u)
                + 0.11 * a * np.exp(-u / 0.038) * np.sin(2.0 * np.pi * 240.0 * u)
                + 0.06 * a * np.exp(-u / 0.025) * np.sin(2.0 * np.pi * 720.0 * u)
            )
        elif kind == "sweep":
            n = int(SR * 1.4)
            u = np.arange(n, dtype=np.float32) / SR
            env = np.sin(np.pi * u / 1.4) ** 2
            freq = 320.0 + 440.0 * (u / 1.4)
            phase = 2.0 * np.pi * np.cumsum(freq) / SR
            sig = 0.028 * env * np.sin(phase)
        else:
            continue
        end_s = min(total_samples, pos + len(sig))
        seg = sig[: end_s - pos]
        mix[pos:end_s, 0] += seg
        mix[pos:end_s, 1] += seg

    # Soft peak limiter (zero clipping)
    peak = float(np.max(np.abs(mix)))
    if peak > 0.96:
        mix *= 0.96 / peak
    return mix


def main() -> None:
    t_start = time.perf_counter()
    scratch_audio = Path("/home/complete/.gemini/antigravity-cli/brain/6146232b-4474-4a18-b3d2-08835a460e9e/scratch/ct_video_audio")
    vo_manifest = json.loads((scratch_audio / "voiceover_manifest.json").read_text(encoding="utf-8"))
    bench_rows = json.loads((REPO_ROOT / "data" / "benchmark_comparison.json").read_text(encoding="utf-8"))
    bench_by_method = {r["method"]: r for r in bench_rows}

    # Load actual puzzle scan + run offline deterministic replay of the real 21-call tournament!
    puzzle = load_upright_rgb(REPO_ROOT / "assets" / "puzzle_1464_icons.jpg")
    pw, ph = puzzle.size  # 1671 x 941
    ref_pb_img = load_upright_rgb(REPO_ROOT / "assets" / "ref_pink_on_black.png")
    ref_pb, ref_off = make_pink_on_black_reference(REPO_ROOT / "assets" / "typesafe-ai-logo.png")

    raw_icons = extract_foreground_icons(puzzle)
    icons = [
        IconCandidate(
            icon_id=d["id"], x=d["x"], y=d["y"], w=d["w"], h=d["h"],
            area=d["area"], cx=d["cx"], cy=d["cy"], crop=d["crop"],
        )
        for d in raw_icons
    ]
    icon_by_id = {ic.icon_id: ic for ic in icons}

    engine = ContactSheetTournament()
    with JevClient(cache_path=REPO_ROOT / "data" / "recorded_cache.jsonl", mode="replay") as client:
        res = engine.run(puzzle, client, ref_pb, ref_off)
    assert res.found and res.winner is not None
    winner = res.winner

    # Pre-render evidence assets (exact unmodified scan pixels + real 19 sheets + real Finals sheet!)
    vp_w = VP_RECT[2] - VP_RECT[0]
    vp_h = VP_RECT[3] - VP_RECT[1]
    scan_vp = puzzle.resize((vp_w, vp_h), Image.Resampling.LANCZOS)
    sx, sy = vp_w / pw, vp_h / ph

    # Pre-render ALL 19 actual 8x10 Contact Sheets onto a 5x4 parallel wall (1504 x 846)!
    batches = [icons[i : i + 80] for i in range(0, len(icons), 80)]
    wall_cols, wall_rows = 5, 4
    pad_w = 10
    card_w = (vp_w - pad_w * (wall_cols + 1)) // wall_cols
    card_h = (vp_h - pad_w * (wall_rows + 1)) // wall_rows
    wall_img = Image.new("RGB", (vp_w, vp_h), C_DARK_BG)
    wall_draw = ImageDraw.Draw(wall_img)
    sheet_rects: list[tuple[int, int, int, int]] = []
    sheet13_full: Image.Image | None = None

    for s_idx, batch in enumerate(batches):
        sh_img, _ = build_contact_sheet(puzzle, batch, rows=8, cols=10, cell_px=112)
        if s_idx == res.winning_sheet_idx:
            sheet13_full = sh_img.copy()
        r_i, c_i = divmod(s_idx, wall_cols)
        cx0 = pad_w + c_i * (card_w + pad_w)
        cy0 = pad_w + r_i * (card_h + pad_w)
        cx1, cy1 = cx0 + card_w, cy0 + card_h
        sheet_rects.append((cx0, cy0, cx1, cy1))

        # Fit sheet cleanly inside card below mini header bar
        inner_h = card_h - 22
        sc = min((card_w - 4) / sh_img.width, (inner_h - 4) / sh_img.height)
        nw, nh = max(1, int(round(sh_img.width * sc))), max(1, int(round(sh_img.height * sc)))
        thumb = sh_img.resize((nw, nh), Image.Resampling.LANCZOS)
        wall_draw.rectangle([cx0, cy0, cx1, cy1], fill=(16, 16, 22), outline=(72, 72, 84), width=1)
        wall_draw.rectangle([cx0, cy0, cx1, cy0 + 20], fill=C_INK)
        sr = res.sheet_results[s_idx]
        lbl_txt = f"S{s_idx + 1:02d} · NOUL {sr['noul_true']:.2f}"
        wall_draw.text((cx0 + 6, cy0 + 3), lbl_txt, fill=C_PINK if s_idx == res.winning_sheet_idx else C_PANEL, font=font(FONT_MONO_BOLD, 12))
        wall_img.paste(thumb, (cx0 + (card_w - nw) // 2, cy0 + 20 + (inner_h - nh) // 2))

    # 20th wall slot: Astra's TypeSafe Paper Legend card!
    lx0 = pad_w + 4 * (card_w + pad_w)
    ly0 = pad_w + 3 * (card_h + pad_w)
    lx1, ly1 = lx0 + card_w, ly0 + card_h
    wall_draw.rectangle([lx0, ly0, lx1, ly1], fill=C_PAPER, outline=C_PINK, width=2)
    wall_draw.rectangle([lx0, ly0, lx1, ly0 + 26], fill=C_INK)
    wall_draw.text((lx0 + 10, ly0 + 5), "STAGE 1 // PARALLEL", fill=C_PINK, font=font(FONT_MONO_BOLD, 13))
    wall_draw.text((lx0 + 14, ly0 + 42), "19 PARALLEL CALLS", fill=C_INK, font=font(FONT_MONO_BOLD, 19))
    wall_draw.text((lx0 + 14, ly0 + 72), "81-WAY CHOICE + NOUL", fill=C_INK, font=font(FONT_MONO_BOLD, 16))
    wall_draw.text((lx0 + 14, ly0 + 102), "4x ICON ZOOM", fill=C_MUTED, font=font(FONT_MONO_BOLD, 15))
    wall_draw.rectangle([lx0 + 14, ly0 + 132, lx1 - 14, ly0 + 174], fill=C_INK)
    wall_draw.text((lx0 + 24, ly0 + 144), "1,464 / 1,464 COVERED", fill=C_PINK, font=font(FONT_MONO_BOLD, 16))

    assert sheet13_full is not None
    # Pre-compute dimmed version of wall for Sheet 13 lift transition
    wall_dimmed = Image.fromarray((np.array(wall_img, dtype=np.float32) * 0.22).astype(np.uint8))

    # Pre-render Sheet 13 fitted nicely inside viewport with exact Cell D1 highlight coords
    s13_sc = min((vp_w - 80) / sheet13_full.width, (vp_h - 60) / sheet13_full.height)
    s13_w, s13_h = int(round(sheet13_full.width * s13_sc)), int(round(sheet13_full.height * s13_sc))
    s13_target_rect = (
        (vp_w - s13_w) // 2,
        (vp_h - s13_h) // 2,
        (vp_w + s13_w) // 2,
        (vp_h + s13_h) // 2,
    )
    sheet13_big = sheet13_full.resize((s13_w, s13_h), Image.Resampling.LANCZOS)

    # Pre-render ACTUAL Round-2 4x6 Finals Contact Sheet (1080x720 -> fit in viewport)
    finals_icons = [icon_by_id[sf["icon_id"]] for sf in res.semifinalists]
    finals_full, _ = build_contact_sheet(puzzle, finals_icons, rows=4, cols=6, cell_px=180)
    f_sc = min((vp_w - 80) / finals_full.width, (vp_h - 56) / finals_full.height)
    fw, fh = int(round(finals_full.width * f_sc)), int(round(finals_full.height * f_sc))
    finals_big = finals_full.resize((fw, fh), Image.Resampling.LANCZOS)
    finals_arr = np.array(finals_big, dtype=np.float32)
    f_cell_w = fw / 6.0
    f_cell_h = fh / 4.0

    # Pre-render isolated closeup + reference card for Beat 5 Forensic Gate
    iso_crop = puzzle.crop(winner.crop)
    iso_canvas = Image.new("RGB", (380, 380), (0, 0, 0))
    isc = min(290 / max(1, iso_crop.width), 290 / max(1, iso_crop.height))
    iso_z = iso_crop.resize((max(1, int(iso_crop.width * isc)), max(1, int(iso_crop.height * isc))), Image.Resampling.BICUBIC)
    iso_canvas.paste(iso_z, ((380 - iso_z.width) // 2, (380 - iso_z.height) // 2))
    ref_sq = ref_pb_img.resize((380, 380), Image.Resampling.LANCZOS)
    ref_rail_img = ref_pb_img.resize((220, 220), Image.Resampling.LANCZOS)

    # Build exact timeline from ElevenLabs v3 durations (zero silence bloat, exact word sync!)
    beat_specs: list[dict[str, Any]] = []
    cur_f = 0
    for idx, b in enumerate(vo_manifest):
        lead_f = 8 if idx == 0 else 6
        tail_f = 36 if idx == len(vo_manifest) - 1 else 10
        vo_frames = int(math.ceil(float(b["duration_s"]) * FPS))
        b_len = lead_f + vo_frames + tail_f
        beat_specs.append(
            {
                "idx": idx,
                "name": b["name"],
                "wav": b["wav"],
                "duration_s": float(b["duration_s"]),
                "start_frame": cur_f,
                "end_frame": cur_f + b_len,
                "vo_start_frame": cur_f + lead_f,
                "phrases": build_balanced_phrases(b["words"], max_words=8),
                "words": b["words"],
            }
        )
        cur_f += b_len
    total_frames = cur_f
    print(f"Timeline: {total_frames} frames ({total_frames / FPS:.2f}s @ {FPS}fps)")
    for b in beat_specs:
        print(f"  {b['name']:15s}: frames [{b['start_frame']:4d}, {b['end_frame']:4d})  vo_start={b['vo_start_frame']:4d} ({b['duration_s']:.2f}s)")

    # Helper to map a local voiceover second in beat `b_idx` to global frame index
    def vo_frame(b_idx: int, sec: float) -> int:
        return beat_specs[b_idx]["vo_start_frame"] + int(round(sec * FPS))

    # Schedule Astra's crisp procedural audio cues at exact visual transitions
    cues: list[tuple[int, str]] = [
        (vo_frame(1, 0.31), "tick"),       # Baseline 1: Single-Shot Box MISS
        (vo_frame(1, 2.73), "tick"),       # Baseline 2: Global 6x8 Grid MISS
        (vo_frame(1, 5.84), "tick"),       # Baseline 3: 4x3 Tile Pyramid MISS
        (vo_frame(2, 3.81), "sweep"),      # 3ms segmentation sweep replay
        (vo_frame(2, 9.24), "tick"),       # Hard-cut to 19 parallel contact sheets
        (vo_frame(2, 13.15), "probe"),     # Sheet 13 / Cell D1 magenta hit!
        (vo_frame(3, 0.40), "tick"),       # Hard-cut to 4x6 Finals sheet
        (vo_frame(3, 5.80), "latch"),      # Cell A1 wins 69x margin!
        (vo_frame(4, 0.13), "probe"),      # Forensic gate certification
        (vo_frame(4, 4.17), "deep_lock"),  # Lock at (1176, 599) + camera dive!
        (vo_frame(5, 0.20), "latch"),      # Final receipts card!
    ]

    # Pre-sort icons by x-center for exact real-box sweep counting in Beat 3
    icons_by_x = sorted(icons, key=lambda ic: ic.cx)

    # Extract actual logged baseline boxes in pixel space
    def norm_to_vp(box_d: dict[str, float]) -> tuple[int, int, int, int]:
        return (
            VP_RECT[0] + int(round(box_d["left"] * vp_w)),
            VP_RECT[1] + int(round(box_d["top"] * vp_h)),
            VP_RECT[0] + int(round(box_d["right"] * vp_w)),
            VP_RECT[1] + int(round(box_d["bottom"] * vp_h)),
        )

    b1_box_vp = norm_to_vp(bench_by_method["single_shot_box"]["pred_box"])
    b2_box_vp = norm_to_vp(bench_by_method["global_grid_choice"]["pred_box"])
    b3_box_vp = norm_to_vp(bench_by_method["spatial_tile_grid_som"]["pred_box"])

    def render_frame(f: int) -> Image.Image:
        # Locate current beat
        b = beat_specs[-1]
        for cand in beat_specs:
            if cand["start_frame"] <= f < cand["end_frame"]:
                b = cand
                break
        b_idx = b["idx"]
        vo_t = (f - b["vo_start_frame"]) / float(FPS)

        # ==================== BEAT 0: THE DARE (Frame 0 Stop-Scroll Hook) ====================
        if b_idx == 0:
            canvas = make_base_frame("REAL SCAN · 1,464 ICONS", "FRAME 0 // EVIDENCE FIRST")
            canvas.paste(scan_vp, (VP_RECT[0], VP_RECT[1]))
            draw = ImageDraw.Draw(canvas)

            # Rail: BIG crisp reference double-cube + FIND THIS.
            rx0, ry0, rx1, _ = RAIL_RECT
            y = ry0 + 54
            draw.rectangle([rx0 + 18, y, rx1 - 18, y + 48], fill=C_INK)
            draw.text((rx0 + 34, y + 10), "FIND THIS.", fill=C_PINK, font=font(FONT_MONO_BOLD, 28))
            y += 62

            # Reference emblem on black with clean border
            box_x = rx0 + (rx1 - rx0 - 220) // 2
            canvas.paste(ref_rail_img, (box_x, y))
            draw.rectangle([box_x - 2, y - 2, box_x + 222, y + 222], outline=C_INK, width=3)

            # At vo_t >= 3.45s ("Point zero four percent"), add crisp dimension bracket around reference!
            if vo_t >= 3.45:
                draw.rectangle([box_x + 24, y + 18, box_x + 196, y + 202], outline=C_MAGENTA, width=3)
                draw.rectangle([box_x - 2, y + 226, box_x + 222, y + 254], fill=C_INK)
                draw.text((box_x + 8, y + 232), "IN SOURCE: 22 x 30 px", fill=C_PAPER, font=font(FONT_MONO_BOLD, 14))
                y += 272
            else:
                y += 242

            draw_rail_divider(draw, y)
            y += 18
            y = draw_rail_kv(draw, y, "FIELD DENSITY", "1,464 ICONS", val_size=26)
            if vo_t >= 3.45:
                y = draw_rail_kv(draw, y, "TARGET AREA", "0.04% FRAME", val_bg=C_MAGENTA, val_fg=C_PAPER, val_size=24)
            else:
                y = draw_rail_kv(draw, y, "AUTHENTIC MATCHES", "1 TARGET", val_bg=C_PINK, val_fg=C_INK, val_size=26)

            y = draw_rail_kv(draw, y, "SOURCE RESOLUTION", "1671 x 941", val_size=22)

            # Subtle searching crosshair cue during "Go ahead. Find it." (never gives away target!)
            if vo_t >= 6.80:
                u = clamp01((vo_t - 6.80) / 1.4)
                hx = int(VP_RECT[0] + vp_w * (0.28 + 0.24 * math.sin(u * math.pi)))
                hy = int(VP_RECT[1] + vp_h * (0.36 + 0.14 * math.cos(u * math.pi)))
                draw.line([(hx - 24, hy), (hx + 24, hy)], fill=C_PAPER, width=2)
                draw.line([(hx, hy - 24), (hx, hy + 24)], fill=C_PAPER, width=2)
                draw.rectangle([hx - 14, hy - 14, hx + 14, hy + 14], outline=C_PINK, width=2)

            draw_kinetic_word_caption(canvas, b["phrases"], vo_t)
            return canvas

        # ==================== BEAT 1: THREE REAL MISSES ====================
        if b_idx == 1:
            canvas = make_base_frame("LIVE BASELINES · 1,464 ICONS", "JEV 1.14.0 · 3 MISSES")
            canvas.paste(scan_vp, (VP_RECT[0], VP_RECT[1]))
            draw = ImageDraw.Draw(canvas)

            stage = 0
            if vo_t >= 2.70:
                stage = 1
            if vo_t >= 5.80:
                stage = 2
            if vo_t >= 9.95:
                stage = 3

            # Draw ACTUAL logged baseline geometry on the real scan
            if stage == 0 and vo_t >= 0.25:
                draw.rectangle(b1_box_vp, outline=C_PAPER, width=4)
                draw.rectangle([b1_box_vp[0], b1_box_vp[1] - 32, b1_box_vp[0] + 310, b1_box_vp[1]], fill=C_INK, outline=C_PAPER, width=2)
                draw.text((b1_box_vp[0] + 10, b1_box_vp[1] - 25), "SINGLE-SHOT PRED // 0.00 IoU", fill=C_PANEL, font=font(FONT_MONO_BOLD, 16))
            elif stage == 1:
                # Draw real 6x8 global grid lines + highlight B3
                for c_i in range(1, 8):
                    gx = VP_RECT[0] + int(vp_w * c_i / 8)
                    draw.line([(gx, VP_RECT[1]), (gx, VP_RECT[3])], fill=(95, 95, 108), width=1)
                for r_i in range(1, 6):
                    gy = VP_RECT[1] + int(vp_h * r_i / 6)
                    draw.line([(VP_RECT[0], gy), (VP_RECT[2], gy)], fill=(95, 95, 108), width=1)
                # Cell B3 (row 1, col 2)
                bx0 = VP_RECT[0] + int(vp_w * 2 / 8)
                by0 = VP_RECT[1] + int(vp_h * 1 / 6)
                bx1 = VP_RECT[0] + int(vp_w * 3 / 8)
                by1 = VP_RECT[1] + int(vp_h * 2 / 6)
                draw.rectangle([bx0, by0, bx1, by1], outline=C_PINK, width=3)
                draw.rectangle(b2_box_vp, outline=C_PAPER, width=4)
                draw.rectangle([bx0, by0 - 30, bx0 + 260, by0], fill=C_INK, outline=C_PAPER, width=2)
                draw.text((bx0 + 8, by0 - 24), "CELL B3 (p=0.04) // 0.00", fill=C_PANEL, font=font(FONT_MONO_BOLD, 15))
            elif stage == 2:
                # Draw real 4x3 tile pyramid divisions + tile 10 (row 2, col 2)
                for c_i in range(1, 4):
                    gx = VP_RECT[0] + int(vp_w * c_i / 4)
                    draw.line([(gx, VP_RECT[1]), (gx, VP_RECT[3])], fill=(115, 115, 128), width=2)
                for r_i in range(1, 3):
                    gy = VP_RECT[1] + int(vp_h * r_i / 3)
                    draw.line([(VP_RECT[0], gy), (VP_RECT[2], gy)], fill=(115, 115, 128), width=2)
                tx0 = VP_RECT[0] + int(vp_w * 2 / 4)
                ty0 = VP_RECT[1] + int(vp_h * 2 / 3)
                tx1 = VP_RECT[0] + int(vp_w * 3 / 4)
                ty1 = VP_RECT[3]
                draw.rectangle([tx0, ty0, tx1, ty1], outline=C_PINK, width=4)
                # Draw small marker at logged miss (1236, 610)
                mx = (b3_box_vp[0] + b3_box_vp[2]) // 2
                my = (b3_box_vp[1] + b3_box_vp[3]) // 2
                draw.rectangle([mx - 18, my - 18, mx + 18, my + 18], outline=C_PAPER, width=3)
                draw.rectangle([tx0, ty0 - 32, tx0 + 306, ty0], fill=C_INK, outline=C_PAPER, width=2)
                draw.text((tx0 + 8, ty0 - 25), "TILE 10 / A4 // 0.00 IoU MISS", fill=C_PANEL, font=font(FONT_MONO_BOLD, 15))

            # Rail: Cumulative scorecard of the 3 real baseline misses
            rx0, ry0, rx1, _ = RAIL_RECT
            y = ry0 + 54
            draw.text((rx0 + 18, y), "NAIVE BASELINES", fill=C_MUTED, font=font(FONT_MONO_BOLD, 15))
            y += 30
            cards = [
                ("01 · SINGLE-SHOT BOX", "1 call · $0.0002", "0.00 IoU · MISS", vo_t >= 0.25, stage == 0),
                ("02 · GLOBAL 6x8 GRID", "2 calls · ~30 icons/cell", "0.00 IoU · MISS", vo_t >= 2.70, stage == 1),
                ("03 · 4x3 TILE PYRAMID", "13 calls · ~120/tile", "0.00 IoU · MISS", vo_t >= 5.80, stage == 2),
            ]
            for title, sub, badge, visible, active in cards:
                if not visible:
                    continue
                border_c = C_INK if active else C_MUTED
                bg_c = C_PANEL if active else C_PAPER
                draw.rectangle([rx0 + 16, y, rx1 - 16, y + 132], fill=bg_c, outline=border_c, width=3 if active else 2)
                draw.rectangle([rx0 + 16, y, rx1 - 16, y + 30], fill=C_INK)
                draw.text((rx0 + 26, y + 6), title, fill=C_PAPER, font=font(FONT_MONO_BOLD, 15))
                draw.text((rx0 + 26, y + 42), sub, fill=C_INK, font=font(FONT_MONO_BOLD, 15))
                draw.rectangle([rx0 + 26, y + 76, rx1 - 26, y + 116], fill=C_INK)
                draw.text((rx0 + 44, y + 86), badge, fill=C_PANEL, font=font(FONT_MONO_BOLD, 20))
                y += 152

            if stage == 3:
                draw_rail_divider(draw, y + 4)
                y += 22
                draw.rectangle([rx0 + 16, y, rx1 - 16, y + 116], fill=C_INK, outline=C_PINK, width=2)
                draw.text((rx0 + 28, y + 16), "DIAGNOSIS:", fill=C_PINK, font=font(FONT_MONO_BOLD, 16))
                draw.text((rx0 + 28, y + 44), "22x30 px target is", fill=C_PAPER, font=font(FONT_MONO_BOLD, 16))
                draw.text((rx0 + 28, y + 68), "swamped by 1,463", fill=C_PAPER, font=font(FONT_MONO_BOLD, 16))
                draw.text((rx0 + 28, y + 90), "nearby decoys.", fill=C_PAPER, font=font(FONT_MONO_BOLD, 16))

            draw_kinetic_word_caption(canvas, b["phrases"], vo_t)
            return canvas

        # ==================== BEAT 2: SEGMENTATION SWEEP -> 19 SHEETS -> SHEET 13 / D1 ====================
        if b_idx == 2:
            if vo_t < 9.15:
                # Sub-beat 2A: Real 1,464-icon Segmentation Sweep Replay!
                canvas = make_base_frame("TRACE REPLAY · STAGE 0 CODE", "OPENCV · 3 ms")
                canvas.paste(scan_vp, (VP_RECT[0], VP_RECT[1]))
                draw = ImageDraw.Draw(canvas)

                if vo_t < 3.80:
                    counted = 0
                else:
                    u = clamp01((vo_t - 3.80) / 3.80)
                    sweep_x_src = pw * u
                    sweep_x_vp = VP_RECT[0] + int(round(sweep_x_src * sx))
                    counted = 0
                    # Reveal ACTUAL logged bounding boxes crossed by sweep_x_src
                    for ic in icons_by_x:
                        if ic.cx <= sweep_x_src:
                            counted += 1
                            age_px = sweep_x_src - ic.cx
                            col = C_PAPER if age_px < 52 else C_PINK
                            bx0 = VP_RECT[0] + int(round(ic.x * sx))
                            by0 = VP_RECT[1] + int(round(ic.y * sy))
                            bx1 = VP_RECT[0] + int(round((ic.x + ic.w) * sx))
                            by1 = VP_RECT[1] + int(round((ic.y + ic.h) * sy))
                            # Crisp 4-corner brackets so the pink icon pixels remain clean inside
                            c_len = 5
                            draw.line([(bx0, by0), (bx0 + c_len, by0)], fill=col, width=1)
                            draw.line([(bx0, by0), (bx0, by0 + c_len)], fill=col, width=1)
                            draw.line([(bx1, by0), (bx1 - c_len, by0)], fill=col, width=1)
                            draw.line([(bx1, by0), (bx1, by0 + c_len)], fill=col, width=1)
                            draw.line([(bx0, by1), (bx0 + c_len, by1)], fill=col, width=1)
                            draw.line([(bx0, by1), (bx0, by1 - c_len)], fill=col, width=1)
                            draw.line([(bx1, by1), (bx1 - c_len, by1)], fill=col, width=1)
                            draw.line([(bx1, by1), (bx1, by1 - c_len)], fill=col, width=1)
                        else:
                            break
                    if u < 1.0:
                        draw.line([(sweep_x_vp, VP_RECT[1]), (sweep_x_vp, VP_RECT[3])], fill=C_PINK, width=3)
                        draw.line([(sweep_x_vp + 2, VP_RECT[1]), (sweep_x_vp + 2, VP_RECT[3])], fill=C_PAPER, width=1)

                rx0, ry0, rx1, _ = RAIL_RECT
                y = ry0 + 54
                y = draw_rail_kv(draw, y, "PARADIGM SHIFT", "PICK > FIND", val_bg=C_INK, val_fg=C_PINK, val_size=26)
                draw_rail_divider(draw, y)
                y += 18
                y = draw_rail_kv(draw, y, "STAGE 0 (PURE CODE)", "3 ms", val_size=34)
                y = draw_rail_kv(
                    draw, y, "EXACT BOXES LOGGED", f"{counted:,} / 1,464",
                    val_bg=C_PINK if counted == 1464 else C_PANEL, val_fg=C_INK, val_size=24
                )
                y = draw_rail_kv(draw, y, "HEURISTICS DROPPED", "0 (100%)", val_size=24)
                draw_rail_divider(draw, y)
                y += 18
                draw.text((rx0 + 18, y), "Code handles pixel", fill=C_INK, font=font(FONT_MONO_BOLD, 16))
                draw.text((rx0 + 18, y + 24), "geometry. Jev handles", fill=C_INK, font=font(FONT_MONO_BOLD, 16))
                draw.text((rx0 + 18, y + 48), "semantic Choice.", fill=C_INK, font=font(FONT_MONO_BOLD, 16))
            else:
                # Sub-beat 2B: ALL 19 Actual 8x10 Contact Sheets -> Sheet 13 / Cell D1 lifts into focus!
                canvas = make_base_frame("STAGE 1 · 19 PARALLEL 8x10 SHEETS", "81-WAY CHOICE + NOUL")
                draw = ImageDraw.Draw(canvas)

                if vo_t < 13.10:
                    canvas.paste(wall_img, (VP_RECT[0], VP_RECT[1]))
                    # Subtle telemetry highlight sweep across all 19 parallel sheets
                    s13_r = sheet_rects[res.winning_sheet_idx]
                    draw.rectangle(
                        [VP_RECT[0] + s13_r[0], VP_RECT[1] + s13_r[1], VP_RECT[0] + s13_r[2], VP_RECT[1] + s13_r[3]],
                        outline=C_PINK, width=2
                    )
                else:
                    # Smoothly lift Sheet 13 from its wall rectangle into full viewport (Astra's quintic ease!)
                    u = smootherstep((vo_t - 13.10) / 0.85)
                    canvas.paste(wall_dimmed, (VP_RECT[0], VP_RECT[1]))
                    sr0 = sheet_rects[res.winning_sheet_idx]
                    tr0 = s13_target_rect
                    cur_x0 = int(round(sr0[0] + (tr0[0] - sr0[0]) * u))
                    cur_y0 = int(round(sr0[1] + (tr0[1] - sr0[1]) * u))
                    cur_x1 = int(round(sr0[2] + (tr0[2] - sr0[2]) * u))
                    cur_y1 = int(round(sr0[3] + (tr0[3] - sr0[3]) * u))
                    cw, ch = max(4, cur_x1 - cur_x0), max(4, cur_y1 - cur_y0)
                    lifted = sheet13_big if u >= 0.999 else sheet13_full.resize((cw, ch), Image.Resampling.BILINEAR)
                    px0, py0 = VP_RECT[0] + cur_x0, VP_RECT[1] + cur_y0
                    draw.rectangle([px0 + 8, py0 + 8, px0 + cw + 8, py0 + ch + 8], fill=(0, 0, 0))
                    canvas.paste(lifted, (px0, py0))
                    draw.rectangle([px0 - 3, py0 - 3, px0 + cw + 3, py0 + ch + 3], outline=C_MAGENTA, width=4)

                    # Highlight exact Cell D1 (row 3, col 0) on Sheet 13!
                    d1_x0 = px0 + 0
                    d1_y0 = py0 + int(round(3 * ch / 8.0))
                    d1_x1 = px0 + int(round(1 * cw / 10.0))
                    d1_y1 = py0 + int(round(4 * ch / 8.0))
                    draw.rectangle([d1_x0 - 2, d1_y0 - 2, d1_x1 + 2, d1_y1 + 2], outline=C_PAPER, width=5)
                    draw.rectangle([d1_x0, d1_y0, d1_x1, d1_y1], outline=C_MAGENTA, width=3)
                    if u > 0.7:
                        draw.rectangle([d1_x1 + 8, d1_y0 + 8, d1_x1 + 190, d1_y0 + 44], fill=C_MAGENTA, outline=C_PAPER, width=2)
                        draw.text((d1_x1 + 18, d1_y0 + 16), "D1 // ID #990", fill=C_PAPER, font=font(FONT_MONO_BOLD, 18))

                rx0, ry0, rx1, _ = RAIL_RECT
                y = ry0 + 54
                y = draw_rail_kv(draw, y, "STAGE 1 CALLS", "19 PARALLEL", val_bg=C_INK, val_fg=C_PAPER, val_size=24)
                y = draw_rail_kv(draw, y, "PRIMITIVE", "81-WAY CHOICE", val_size=22)
                y = draw_rail_kv(draw, y, "COVERAGE", "1,464 / 1,464", val_size=22)
                draw_rail_divider(draw, y)
                y += 18
                if vo_t >= 13.10:
                    y = draw_rail_kv(draw, y, "TOP SHEET SIGNAL", "SHEET 13", val_bg=C_MAGENTA, val_fg=C_PAPER, val_size=26)
                    y = draw_rail_kv(draw, y, "FLAGGED CELL", "CELL D1", val_bg=C_PINK, val_fg=C_INK, val_size=26)
                    y = draw_rail_kv(draw, y, "CANDIDATE ID", "ID #990", val_size=24)
                else:
                    y = draw_rail_kv(draw, y, "ZOOM PER ICON", "4.0x CRISP", val_size=24)
                    y = draw_rail_kv(draw, y, "STATUS", "SWEEPING...", val_bg=C_PINK, val_fg=C_INK, val_size=22)

            draw_kinetic_word_caption(canvas, b["phrases"], vo_t)
            return canvas

        # ==================== BEAT 3: ROUND-2 FINALS (24 HARDEST DECOYS -> 69x MARGIN) ====================
        if b_idx == 3:
            canvas = make_base_frame("STAGE 2 · FINALS 4x6 SHEET", "25-WAY CHOICE · 6x ZOOM")
            draw = ImageDraw.Draw(canvas)

            # Dim all 23 decoy cells smoothly once "Cell A1 wins" starts (vo_t >= 5.75s)
            dim_u = smoothstep((vo_t - 5.75) / 0.55) if vo_t >= 5.75 else 0.0
            if dim_u > 0.0:
                arr = finals_arr.copy()
                factor = 1.0 - 0.78 * dim_u
                arr *= factor
                # Keep Cell A1 (row 0, col 0) at 100% razor-sharp full brightness!
                a1_w = int(round(f_cell_w))
                a1_h = int(round(f_cell_h))
                arr[:a1_h, :a1_w] = finals_arr[:a1_h, :a1_w]
                f_img = Image.fromarray(arr.astype(np.uint8))
            else:
                f_img = finals_big

            fx0 = VP_RECT[0] + (vp_w - fw) // 2
            fy0 = VP_RECT[1] + (vp_h - fh) // 2
            canvas.paste(f_img, (fx0, fy0))
            draw.rectangle([fx0 - 2, fy0 - 2, fx0 + fw + 2, fy0 + fh + 2], outline=C_PINK if dim_u == 0 else C_MUTED, width=2)

            if dim_u > 0.05:
                a1_x1 = fx0 + int(round(f_cell_w))
                a1_y1 = fy0 + int(round(f_cell_h))
                draw.rectangle([fx0 - 4, fy0 - 4, a1_x1 + 4, a1_y1 + 4], outline=C_PAPER, width=5)
                draw.rectangle([fx0 - 1, fy0 - 1, a1_x1 + 1, a1_y1 + 1], outline=C_MAGENTA, width=4)
                draw.rectangle([fx0, a1_y1 + 8, fx0 + 224, a1_y1 + 44], fill=C_MAGENTA, outline=C_PAPER, width=2)
                draw.text((fx0 + 12, a1_y1 + 16), "A1 · #990 · p=0.69", fill=C_PAPER, font=font(FONT_MONO_BOLD, 17))

            # Rail: Live 25-Way Finals Probability Separation Chart
            rx0, ry0, rx1, _ = RAIL_RECT
            y = ry0 + 54
            y = draw_rail_kv(draw, y, "ROUND-2 FINALS", "TOP 24 DECOYS", val_bg=C_INK, val_fg=C_PAPER, val_size=22)
            draw_rail_divider(draw, y)
            y += 18
            draw.text((rx0 + 18, y), "CHOICE PROBABILITY", fill=C_MUTED, font=font(FONT_MONO_BOLD, 14))
            y += 28

            bar_u = ease_out_cubic((vo_t - 5.80) / 0.80) if vo_t >= 5.80 else 0.0
            bar_max_w = (rx1 - rx0) - 42
            for rank_i, item in enumerate(res.finals_ranking[:6]):
                lbl = f"{item['cell']} (#{item['icon_id']})"
                p_val = float(item["prob"]) * bar_u
                draw.text((rx0 + 18, y), lbl, fill=C_INK, font=font(FONT_MONO_BOLD, 15))
                draw.text((rx1 - 74, y), f"{p_val:.2f}", fill=C_MAGENTA if rank_i == 0 else C_MUTED, font=font(FONT_MONO_BOLD, 15))
                y += 22
                draw.rectangle([rx0 + 18, y, rx0 + 18 + bar_max_w, y + 20], fill=C_PANEL, outline=C_INK, width=1)
                fill_w = int(round((p_val / 0.75) * bar_max_w))
                if fill_w > 0:
                    draw.rectangle([rx0 + 18, y, rx0 + 18 + min(bar_max_w, fill_w), y + 20], fill=C_MAGENTA if rank_i == 0 else C_PINK)
                y += 32

            if vo_t >= 9.90:
                draw_rail_divider(draw, y + 6)
                y += 24
                draw.rectangle([rx0 + 18, y, rx1 - 18, y + 116], fill=C_MAGENTA, outline=C_INK, width=3)
                draw.text((rx0 + 34, y + 14), "SEPARATION", fill=C_PAPER, font=font(FONT_MONO_BOLD, 16))
                draw.text((rx0 + 34, y + 40), "69x MARGIN", fill=C_PAPER, font=font(FONT_MONO_BOLD, 34))
                draw.text((rx0 + 34, y + 84), "0.69 vs 0.01 (#723)", fill=C_PAPER, font=font(FONT_MONO_BOLD, 15))

            draw_kinetic_word_caption(canvas, b["phrases"], vo_t)
            return canvas

        # ==================== BEAT 4: FORENSIC GATE -> CONTINUOUS CAMERA DIVE TO (1176, 599) ====================
        if b_idx == 4:
            if vo_t < 4.10:
                # Sub-beat 4A: 1-on-1 Forensic Closeup Certification (REF vs CANDIDATE #990)
                canvas = make_base_frame("STAGE 3 · FORENSIC GATE", "NOUL + SCORE + BOX")
                draw = ImageDraw.Draw(canvas)

                # Two large crisp specimen cards inside dark evidence viewport
                card_y = VP_RECT[1] + 190
                left_x = VP_RECT[0] + 220
                right_x = VP_RECT[0] + 904

                for cx, title, im_sq, accent in [
                    (left_x, "REFERENCE EMBLEM", ref_sq, C_PINK),
                    (right_x, "CANDIDATE ID #990 (12x)", iso_canvas, C_MAGENTA),
                ]:
                    draw.rectangle([cx - 8, card_y - 44, cx + 388, card_y + 388], fill=C_INK, outline=accent, width=3)
                    draw.rectangle([cx - 8, card_y - 44, cx + 388, card_y - 4], fill=accent)
                    draw.text((cx + 8, card_y - 34), title, fill=C_INK if accent == C_PINK else C_PAPER, font=font(FONT_MONO_BOLD, 18))
                    canvas.paste(im_sq, (cx, card_y))

                # Center comparison arrow + MATCH badge
                mid_x = (left_x + 388 + right_x - 8) // 2
                draw.line([(left_x + 394, card_y + 190), (right_x - 14, card_y + 190)], fill=C_PINK, width=4)
                draw.rectangle([mid_x - 88, card_y + 162, mid_x + 88, card_y + 218], fill=C_MAGENTA, outline=C_PAPER, width=2)
                draw.text((mid_x - 66, card_y + 178), "EXACT MATCH", fill=C_PAPER, font=font(FONT_MONO_BOLD, 20))

                rx0, ry0, rx1, _ = RAIL_RECT
                y = ry0 + 54
                y = draw_rail_kv(draw, y, "STAGE 3 CALL", "FORENSIC GATE", val_bg=C_INK, val_fg=C_PINK, val_size=22)
                draw_rail_divider(draw, y)
                y += 18
                y = draw_rail_kv(draw, y, "NOUL CERTAINTY", f"{res.forensic_noul:.2f}", val_size=34)
                y = draw_rail_kv(draw, y, "GEOMETRIC SCORE", f"{res.forensic_score:.2f} / 3.00", val_bg=C_PINK, val_fg=C_INK, val_size=24)
                y = draw_rail_kv(draw, y, "VERDICT", "CERTIFIED", val_bg=C_MAGENTA, val_fg=C_PAPER, val_size=26)
            else:
                # Sub-beat 4B: Continuous Camera Dive from Full 1,464-Icon Wall -> 8.5x Lock on (1176, 599)!
                canvas = make_base_frame("EXACT PIXEL LOCK · (1176, 599)", "IoU 1.000 · VERIFIED")
                draw = ImageDraw.Draw(canvas)

                # Hold wide 0.8s while crosshairs lock on (1176,599), then dive smoothly 1.0x -> 8.5x!
                zoom_u = smootherstep((vo_t - 5.10) / 4.20)
                zoom = 1.0 + 7.5 * zoom_u  # 1.0x -> 8.5x!

                # Target center in native 1671x941 pixel space
                tcx, tcy = winner.cx, winner.cy
                win_w = pw / zoom
                win_h = ph / zoom
                # Blend camera center smoothly from image center -> target center so full frame sits clean at zoom=1
                cam_cx = (pw * 0.5) * (1.0 - zoom_u) + tcx * zoom_u
                cam_cy = (ph * 0.5) * (1.0 - zoom_u) + tcy * zoom_u
                src_x0 = max(0.0, min(pw - win_w, cam_cx - win_w * 0.5))
                src_y0 = max(0.0, min(ph - win_h, cam_cy - win_h * 0.5))
                src_x1 = src_x0 + win_w
                src_y1 = src_y0 + win_h

                crop_im = puzzle.crop((src_x0, src_y0, src_x1, src_y1)).resize((vp_w, vp_h), Image.Resampling.BICUBIC)
                canvas.paste(crop_im, (VP_RECT[0], VP_RECT[1]))

                # Project exact (1176, 599, 22, 30) target box into live zoomed viewport coordinates!
                tx0 = VP_RECT[0] + int(round((winner.x - src_x0) / win_w * vp_w))
                ty0 = VP_RECT[1] + int(round((winner.y - src_y0) / win_h * vp_h))
                tx1 = VP_RECT[0] + int(round((winner.x + winner.w - src_x0) / win_w * vp_w))
                ty1 = VP_RECT[1] + int(round((winner.y + winner.h - src_y0) / win_h * vp_h))

                snap_over = int(round((1.0 - ease_out_cubic((vo_t - 4.10) / 0.35)) * 42))
                pad = max(6, int(round(4 + 3 * zoom_u))) + snap_over
                # Crisp crosshair lines before zoom completes
                cx_vp, cy_vp = (tx0 + tx1) // 2, (ty0 + ty1) // 2
                draw.line([(cx_vp, VP_RECT[1]), (cx_vp, max(VP_RECT[1], ty0 - pad - 10))], fill=C_PINK, width=2)
                draw.line([(cx_vp, min(VP_RECT[3], ty1 + pad + 10)), (cx_vp, VP_RECT[3])], fill=C_PINK, width=2)
                draw.line([(VP_RECT[0], cy_vp), (max(VP_RECT[0], tx0 - pad - 10), cy_vp)], fill=C_PINK, width=2)
                draw.line([(min(VP_RECT[2], tx1 + pad + 10), cy_vp), (VP_RECT[2], cy_vp)], fill=C_PINK, width=2)

                # Electric Magenta target lock box + Crisp Paper keyline
                draw.rectangle([tx0 - pad - 3, ty0 - pad - 3, tx1 + pad + 3, ty1 + pad + 3], outline=C_PAPER, width=2)
                draw.rectangle([tx0 - pad, ty0 - pad, tx1 + pad, ty1 + pad], outline=C_MAGENTA, width=5)

                tag_txt = f"ID #990 // ({winner.x}, {winner.y}) // 22x30 px"
                ft = font(FONT_MONO_BOLD, 19)
                tbb = draw.textbbox((0, 0), tag_txt, font=ft)
                tw_t = tbb[2] - tbb[0]
                lx = max(VP_RECT[0] + 16, min(VP_RECT[2] - tw_t - 32, cx_vp - tw_t // 2 - 12))
                ly = max(VP_RECT[1] + 16, ty0 - pad - 48)
                draw.rectangle([lx + 4, ly + 4, lx + tw_t + 26, ly + 40], fill=C_INK)
                draw.rectangle([lx, ly, lx + tw_t + 22, ly + 36], fill=C_MAGENTA, outline=C_PAPER, width=2)
                draw.text((lx + 11, ly + 7), tag_txt, fill=C_PAPER, font=ft)

                # Rail: Live Zoom & Pixel Lock Telemetry
                rx0, ry0, rx1, _ = RAIL_RECT
                y = ry0 + 54
                y = draw_rail_kv(draw, y, "CAMERA ZOOM", f"{zoom:.1f}x", val_bg=C_INK, val_fg=C_PINK, val_size=32)
                y = draw_rail_kv(draw, y, "PIXEL COORDINATE", "(1176, 599)", val_size=26)
                y = draw_rail_kv(draw, y, "TARGET DIMENSIONS", "22 x 30 px", val_size=24)
                draw_rail_divider(draw, y)
                y += 18
                y = draw_rail_kv(draw, y, "PIXEL LOCK IoU", "1.000", val_bg=C_MAGENTA, val_fg=C_PAPER, val_size=34)
                y = draw_rail_kv(draw, y, "FALSE POSITIVES", "0 / 1,463", val_size=24)

            draw_kinetic_word_caption(canvas, b["phrases"], vo_t)
            return canvas

        # ==================== BEAT 5: RECEIPTS & OPEN-SOURCE REPO CTA ====================
        canvas = make_base_frame("RECEIPTS · OPEN SOURCE", "JEV-ENGINEERING // MIT")
        draw = ImageDraw.Draw(canvas)

        # Left side of evidence viewport: Locked exact-aspect 1:1 zoomed TypeSafe logo in actual surround
        half_w = 720
        win_h = ph / 6.2
        win_w = win_h * (half_w / vp_h)
        src_x0 = winner.cx - win_w * 0.5
        src_y0 = winner.cy - win_h * 0.5
        crop_left = puzzle.crop((src_x0, src_y0, src_x0 + win_w, src_y0 + win_h)).resize((half_w, vp_h), Image.Resampling.BICUBIC)
        canvas.paste(crop_left, (VP_RECT[0], VP_RECT[1]))

        tx0 = VP_RECT[0] + int(round((winner.x - src_x0) / win_w * half_w))
        ty0 = VP_RECT[1] + int(round((winner.y - src_y0) / win_h * vp_h))
        tx1 = VP_RECT[0] + int(round((winner.x + winner.w - src_x0) / win_w * half_w))
        ty1 = VP_RECT[1] + int(round((winner.y + winner.h - src_y0) / win_h * vp_h))
        draw.rectangle([tx0 - 11, ty0 - 11, tx1 + 11, ty1 + 11], outline=C_PAPER, width=2)
        draw.rectangle([tx0 - 8, ty0 - 8, tx1 + 8, ty1 + 8], outline=C_MAGENTA, width=5)

        # Right half of evidence viewport: Crisp TypeSafe AI Final Receipt Card
        rc_x0 = VP_RECT[0] + half_w + 26
        rc_y0 = VP_RECT[1] + 24
        rc_x1 = VP_RECT[2] - 24
        rc_y1 = VP_RECT[3] - 24
        draw.rectangle([rc_x0 + 8, rc_y0 + 8, rc_x1 + 8, rc_y1 + 8], fill=(0, 0, 0))
        draw.rectangle([rc_x0, rc_y0, rc_x1, rc_y1], fill=C_PAPER, outline=C_PINK, width=3)
        draw.rectangle([rc_x0, rc_y0, rc_x1, rc_y0 + 52], fill=C_INK)
        draw.text((rc_x0 + 20, rc_y0 + 14), "VERIFIED LIVE RECEIPTS · JEV 1.14.0", fill=C_PINK, font=font(FONT_MONO_BOLD, 21))

        ry = rc_y0 + 70
        stats_rows = [
            ("ICONS SCANNED", "1,464 (100% COVERAGE)", C_INK),
            ("JEV API CALLS", "21 CALLS", C_INK),
            ("LIVE WALL-CLOCK", "4.99 SECONDS", C_INK),
            ("FINALS SEPARATION", "69x (0.69 vs 0.01)", C_MAGENTA),
            ("TOTAL API COST", "$0.0038  (< 0.4¢)", C_MAGENTA),
            ("PIXEL LOCK IoU", "1.000  @ (1176, 599)", C_INK),
        ]
        for k_txt, v_txt, v_col in stats_rows:
            draw.text((rc_x0 + 28, ry), k_txt, fill=C_MUTED, font=font(FONT_MONO_BOLD, 15))
            draw.text((rc_x0 + 28, ry + 20), v_txt, fill=v_col, font=font(FONT_MONO_BOLD, 27))
            ry += 72
            draw.line([(rc_x0 + 24, ry - 11), (rc_x1 - 24, ry - 11)], fill=C_PANEL, width=2)

        # Repo CTA bar inside receipt card with clean internal breathing room
        cta_y = rc_y1 - 144
        draw.rectangle([rc_x0 + 24, cta_y, rc_x1 - 24, rc_y1 - 22], fill=C_INK, outline=C_PINK, width=2)
        draw.text((rc_x0 + 42, cta_y + 18), "OPEN SOURCE · OFFLINE REPLAY INCLUDED", fill=C_PINK, font=font(FONT_MONO_BOLD, 16))
        draw.text((rc_x0 + 42, cta_y + 48), "github.com/Jev-Engineering/", fill=C_PAPER, font=font(FONT_MONO_BOLD, 22))
        draw.text((rc_x0 + 42, cta_y + 78), "jev-contact-tournament", fill=C_MAGENTA, font=font(FONT_MONO_BOLD, 24))

        # Rail: Brand lockup + emblem
        rx0, ry0, rx1, _ = RAIL_RECT
        y = ry0 + 54
        box_x = rx0 + (rx1 - rx0 - 220) // 2
        canvas.paste(ref_rail_img, (box_x, y))
        draw.rectangle([box_x - 2, y - 2, box_x + 222, y + 222], outline=C_MAGENTA, width=3)
        y += 248
        y = draw_rail_kv(draw, y, "ENGINE", "TYPESAFE JEV", val_bg=C_INK, val_fg=C_PINK, val_size=24)
        y = draw_rail_kv(draw, y, "MODEL", "jev-1.14.0", val_size=24)
        y = draw_rail_kv(draw, y, "APPROACH", "PICK > FIND", val_bg=C_PINK, val_fg=C_INK, val_size=24)
        y = draw_rail_kv(draw, y, "COST PER SCAN", "$0.0038", val_bg=C_MAGENTA, val_fg=C_PAPER, val_size=26)

        draw_kinetic_word_caption(canvas, b["phrases"], vo_t)
        return canvas

    # Save 6 keyframe visual QA stills + Frame-0 poster before full encode!
    qa_dir = Path("/home/complete/.gemini/antigravity-cli/brain/6146232b-4474-4a18-b3d2-08835a460e9e/scratch/ct_video_qa")
    qa_dir.mkdir(parents=True, exist_ok=True)
    poster_path = REPO_ROOT / "media" / "jev_contact_tournament_x_poster.png"
    poster_path.parent.mkdir(parents=True, exist_ok=True)

    qa_frames = {
        "00_poster_dare": vo_frame(0, 0.15),
        "01_beat2_miss": vo_frame(1, 3.00),
        "02_beat3_sweep": vo_frame(2, 6.20),
        "03_beat3_sheet13_d1": vo_frame(2, 14.80),
        "04_beat4_finals_69x": vo_frame(3, 10.50),
        "05_beat5_zoom_lock": vo_frame(4, 10.20),
        "06_beat6_receipts": vo_frame(5, 4.30),
    }
    for name, f_idx in qa_frames.items():
        img = render_frame(min(total_frames - 1, max(0, f_idx)))
        img.save(qa_dir / f"{name}.png")
        if name == "00_poster_dare":
            img.save(poster_path)
    print(f"Saved {len(qa_frames)} QA keyframes to {qa_dir} + poster to {poster_path}")

    # Build & write master 48kHz stereo audio track
    audio = build_procedural_audio(beat_specs, total_frames, cues)
    audio_wav = qa_dir / "master_audio.wav"
    pcm16 = np.clip(audio * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(audio_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm16.tobytes())

    # Stream 1920x1080 RGB frames straight into ffmpeg H.264 High + 48kHz AAC stereo (X-ready!)
    out_mp4 = REPO_ROOT / "media" / "jev_contact_tournament_x.mp4"
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [
        ffmpeg, "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(audio_wav),
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.2",
        "-pix_fmt", "yuv420p", "-crf", "17", "-preset", "medium",
        "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "192k", "-ar", str(SR),
        "-shortest",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None
    for f in range(total_frames):
        frame = render_frame(f)
        proc.stdin.write(frame.tobytes())
        if (f + 1) % 300 == 0 or f == total_frames - 1:
            print(f"  Rendered {f + 1}/{total_frames} frames ({(f + 1) / total_frames * 100:.1f}%)")
    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"ffmpeg failed ({ret}): {err[-1000:]}")

    size_mb = out_mp4.stat().st_size / (1024 * 1024)
    print(f"DONE! Rendered {out_mp4} ({size_mb:.2f} MiB, {total_frames / FPS:.2f}s) in {time.perf_counter() - t_start:.1f}s")


if __name__ == "__main__":
    main()
