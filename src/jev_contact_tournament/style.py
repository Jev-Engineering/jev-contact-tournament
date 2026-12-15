"""TypeSafe AI visual system (modeled after Jev-Engineering/cookbook)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from PIL import Image, ImageDraw, ImageFont

PAPER = "#FEFEFE"
INK = "#1E1E1E"
PANEL = "#DEDEDE"
ROSE_PINK = "#F386A1"
MAGENTA = "#E551BA"
MUTED = "#6E6E78"

RGB_PAPER = (254, 254, 254)
RGB_INK = (30, 30, 30)
RGB_PANEL = (222, 222, 222)
RGB_PINK = (243, 134, 161)
RGB_MAGENTA = (229, 81, 186)


def jev_colormap() -> LinearSegmentedColormap:
    return LinearSegmentedColormap.from_list(
        "typesafe_jev",
        ["#141418", "#5A2444", ROSE_PINK, MAGENTA],
        N=256,
    )


def apply_typesafe_matplotlib() -> None:
    mpl.rcParams.update(
        {
            "figure.facecolor": PAPER,
            "axes.facecolor": PAPER,
            "axes.edgecolor": INK,
            "axes.linewidth": 1.3,
            "axes.labelcolor": INK,
            "axes.titlecolor": INK,
            "axes.titlesize": 12,
            "axes.titleweight": "bold",
            "xtick.color": INK,
            "ytick.color": INK,
            "text.color": INK,
            "font.family": "monospace",
            "grid.color": PANEL,
            "grid.linewidth": 0.9,
            "savefig.facecolor": PAPER,
            "savefig.dpi": 160,
        }
    )


def load_mono_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ):
        if os.path.exists(candidate):
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def render_detection_overlay(
    puzzle: Image.Image,
    winner_xywh: tuple[int, int, int, int],
    *,
    label: str = "ID #990 // JEV TOURNAMENT LOCK",
    out_path: str | Path | None = None,
) -> Image.Image:
    """Draw a high-contrast TypeSafe target lock + magnified callout inset onto the full scan."""
    canvas = puzzle.copy().convert("RGB")
    draw = ImageDraw.Draw(canvas)
    x, y, w, h = winner_xywh

    # Outer glow frame + crisp Electric Magenta lock box
    pad = 8
    draw.rectangle([x - pad - 3, y - pad - 3, x + w + pad + 3, y + h + pad + 3], outline=RGB_PAPER, width=2)
    draw.rectangle([x - pad, y - pad, x + w + pad, y + h + pad], outline=RGB_MAGENTA, width=4)

    # Crosshair guide lines
    cx, cy = x + w // 2, y + h // 2
    draw.line([(cx, max(0, y - 48)), (cx, y - pad - 5)], fill=RGB_PINK, width=2)
    draw.line([(cx, y + h + pad + 5), (cx, min(canvas.height, y + h + 48))], fill=RGB_PINK, width=2)
    draw.line([(max(0, x - 48), cy), (x - pad - 5, cy)], fill=RGB_PINK, width=2)
    draw.line([(x + w + pad + 5, cy), (min(canvas.width, x + w + 48), cy)], fill=RGB_PINK, width=2)

    # Retro TypeSafe inset magnification window (top-left corner)
    inset_size = 240
    crop_half = 55
    W, H = canvas.size
    gx0 = max(0, min(W - 2 * crop_half, cx - crop_half))
    gy0 = max(0, min(H - 2 * crop_half, cy - crop_half))
    zoomed = puzzle.crop((gx0, gy0, gx0 + 2 * crop_half, gy0 + 2 * crop_half)).resize(
        (inset_size, inset_size), Image.Resampling.BICUBIC
    )
    ix, iy = 28, 28
    # Retro OS window frame
    draw.rectangle([ix + 6, iy + 6, ix + inset_size + 14, iy + inset_size + 42], fill=RGB_INK)
    draw.rectangle([ix, iy, ix + inset_size + 8, iy + inset_size + 36], fill=RGB_PAPER, outline=RGB_INK, width=2)
    draw.rectangle([ix, iy, ix + inset_size + 8, iy + 28], fill=RGB_INK)
    f = load_mono_font(14)
    draw.text((ix + 10, iy + 6), f"ZOOM 4.4x @ ({x},{y})", fill=RGB_PAPER, font=f)
    canvas.paste(zoomed, (ix + 4, iy + 32))
    # Draw target box inside zoomed inset
    sc = inset_size / (2 * crop_half)
    zx0 = ix + 4 + int(round((x - gx0) * sc))
    zy0 = iy + 32 + int(round((y - gy0) * sc))
    zx1 = ix + 4 + int(round((x + w - gx0) * sc))
    zy1 = iy + 32 + int(round((y + h - gy0) * sc))
    draw.rectangle([zx0 - 4, zy0 - 4, zx1 + 4, zy1 + 4], outline=RGB_MAGENTA, width=3)

    # Connector line from inset to target lock
    draw.line([(ix + inset_size + 8, iy + inset_size // 2 + 20), (x - pad - 4, cy)], fill=RGB_PINK, width=2)

    # Tag pill above target
    f_lbl = load_mono_font(15)
    bb = draw.textbbox((0, 0), label, font=f_lbl)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    lx = min(W - tw - 24, max(16, x - 30))
    ly = max(16, y - pad - th - 22)
    draw.rectangle([lx + 3, ly + 3, lx + tw + 19, ly + th + 15], fill=RGB_INK)
    draw.rectangle([lx, ly, lx + tw + 16, ly + th + 12], fill=RGB_MAGENTA, outline=RGB_PAPER, width=2)
    draw.text((lx + 8, ly + 5 - bb[1]), label, fill=RGB_PAPER, font=f_lbl)

    if out_path is not None:
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        canvas.save(out_path)
    return canvas


def save_benchmark_chart(rows: list[dict[str, Any]], out_path: str | Path) -> None:
    """Render a TypeSafe-styled comparison chart of scan strategies on the 1,464-icon puzzle."""
    apply_typesafe_matplotlib()
    labels = [r["label"] for r in rows]
    ious = [float(r.get("iou_icon_box", r.get("iou", 0.0))) for r in rows]
    costs = [float(r["stats"]["estimated_cost_usd"]) * 100.0 for r in rows]  # in cents

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.2), gridspec_kw={"width_ratios": [1.25, 1.0]})
    fig.patch.set_facecolor(PAPER)

    colors1 = [MAGENTA if v >= 0.9 else PANEL for v in ious]
    bars1 = ax1.barh(labels[::-1], ious[::-1], color=colors1[::-1], edgecolor=INK, linewidth=1.4, height=0.58)
    ax1.set_xlim(0, 1.34)
    ax1.set_xlabel("Exact Target Lock IoU (1-in-1,464)")
    ax1.set_title("Localization Accuracy on Real 1,464-Icon Scan")
    ax1.grid(axis="x", linestyle="--", alpha=0.6)
    ax1.set_axisbelow(True)
    for bar, v in zip(bars1, ious[::-1], strict=True):
        txt = f"{v:.2f} LOCK" if v >= 0.9 else "0.00 MISS"
        ax1.text(v + 0.03, bar.get_y() + bar.get_height() / 2, txt, va="center", fontsize=9.5, fontweight="bold")

    colors2 = [ROSE_PINK if v >= 0.9 else PANEL for v in ious]
    bars2 = ax2.barh(labels[::-1], costs[::-1], color=colors2[::-1], edgecolor=INK, linewidth=1.4, height=0.58)
    ax2.set_xlim(0, max(costs) * 1.38)
    ax2.set_xlabel("Total Jev 1.14.0 API Cost (cents USD)")
    ax2.set_title("Total Cost per 1,464-Icon Scan")
    ax2.grid(axis="x", linestyle="--", alpha=0.6)
    ax2.set_axisbelow(True)
    ax2.set_yticklabels([])
    for bar, c_val in zip(bars2, costs[::-1], strict=True):
        ax2.text(
            c_val + 0.015,
            bar.get_y() + bar.get_height() / 2,
            f"{c_val:.2f}¢",
            va="center",
            fontsize=9.5,
            fontweight="bold",
        )

    fig.tight_layout(pad=1.6)
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=180)
    plt.close(fig)
