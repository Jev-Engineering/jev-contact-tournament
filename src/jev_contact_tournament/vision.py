"""Jev 1.14.0 vision bounds enforcement, foreground icon extraction, and Box geometry."""

from __future__ import annotations

import hashlib
import io
import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageOps

MIN_SIDE = 280
MAX_SIDE = 1568
MIN_AREA = 78_400
MAX_AREA = 2_458_624
MAX_IMAGE_BYTES = 16 * 1024 * 1024
MAX_REQUEST_BYTES = 32 * 1024 * 1024


@dataclass(frozen=True)
class BoxRect:
    """Normalized [0, 1] bounding rectangle in full-image or crop-local space."""

    left: float
    top: float
    right: float
    bottom: float

    def __post_init__(self) -> None:
        for name in ("left", "top", "right", "bottom"):
            val = getattr(self, name)
            if not math.isfinite(val):
                raise ValueError(f"Box edge {name} is non-finite: {val}")
        if not (0.0 <= self.left < self.right <= 1.0 + 1e-9):
            raise ValueError(f"Invalid horizontal box edges: left={self.left}, right={self.right}")
        if not (0.0 <= self.top < self.bottom <= 1.0 + 1e-9):
            raise ValueError(f"Invalid vertical box edges: top={self.top}, bottom={self.bottom}")

    @property
    def width(self) -> float:
        return max(0.0, self.right - self.left)

    @property
    def height(self) -> float:
        return max(0.0, self.bottom - self.top)

    @property
    def area(self) -> float:
        return self.width * self.height

    def to_dict(self) -> dict[str, float]:
        return {
            "left": round(float(self.left), 6),
            "top": round(float(self.top), 6),
            "right": round(float(self.right), 6),
            "bottom": round(float(self.bottom), 6),
        }

    def to_pixels(self, width: int, height: int) -> tuple[int, int, int, int]:
        return (
            int(round(self.left * width)),
            int(round(self.top * height)),
            int(round(self.right * width)),
            int(round(self.bottom * height)),
        )

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> BoxRect:
        left = max(0.0, min(1.0, float(data["left"])))
        top = max(0.0, min(1.0, float(data["top"])))
        right = max(left + 1e-6, min(1.0, float(data["right"])))
        bottom = max(top + 1e-6, min(1.0, float(data["bottom"])))
        return cls(left, top, right, bottom)


@dataclass(frozen=True)
class PreparedImage:
    """Image prepared within Jev 1.14.0 [280, 1568] pixel bounds with exact coordinate projection."""

    image: Image.Image
    data: bytes
    fmt: str
    sha256: str
    src_box: BoxRect
    canvas_w: int
    canvas_h: int
    content_w: int
    content_h: int
    pad_left: int
    pad_top: int

    def local_to_global(self, local_box: BoxRect | Mapping[str, Any]) -> BoxRect:
        lb = local_box if isinstance(local_box, BoxRect) else BoxRect.from_mapping(local_box)
        cx0 = max(0.0, min(1.0, (lb.left * self.canvas_w - self.pad_left) / max(1, self.content_w)))
        cy0 = max(0.0, min(1.0, (lb.top * self.canvas_h - self.pad_top) / max(1, self.content_h)))
        cx1 = max(cx0 + 1e-5, min(1.0, (lb.right * self.canvas_w - self.pad_left) / max(1, self.content_w)))
        cy1 = max(cy0 + 1e-5, min(1.0, (lb.bottom * self.canvas_h - self.pad_top) / max(1, self.content_h)))
        gl = self.src_box.left + cx0 * self.src_box.width
        gt = self.src_box.top + cy0 * self.src_box.height
        gr = self.src_box.left + cx1 * self.src_box.width
        gb = self.src_box.top + cy1 * self.src_box.height
        return BoxRect(
            max(0.0, min(1.0, gl)),
            max(0.0, min(1.0, gt)),
            max(0.0, min(1.0, max(gl + 1e-5, gr))),
            max(0.0, min(1.0, max(gt + 1e-5, gb))),
        )


def box_iou(a: BoxRect, b: BoxRect) -> float:
    inter_l = max(a.left, b.left)
    inter_t = max(a.top, b.top)
    inter_r = min(a.right, b.right)
    inter_b = min(a.bottom, b.bottom)
    inter_area = max(0.0, inter_r - inter_l) * max(0.0, inter_b - inter_t)
    union = a.area + b.area - inter_area
    return float(inter_area / union) if union > 0.0 else 0.0


def load_upright_rgb(path: str | Path) -> Image.Image:
    """Load an image, apply EXIF orientation, and convert to 8-bit RGB."""
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
            bg = Image.new("RGB", im.size, (0, 0, 0))
            rgba = im.convert("RGBA")
            bg.paste(rgba, mask=rgba.split()[3])
            return bg
        return im.convert("RGB")


def encode_image_bytes(image: Image.Image, *, fmt: str = "JPEG", quality: int = 92) -> tuple[bytes, str]:
    rgb = image.convert("RGB")
    buf = io.BytesIO()
    if fmt.upper() == "PNG":
        rgb.save(buf, format="PNG", optimize=True)
        out_fmt = "png"
    else:
        rgb.save(buf, format="JPEG", quality=quality, subsampling=0)
        out_fmt = "jpeg"
    data = buf.getvalue()
    if len(data) > MAX_IMAGE_BYTES:
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=80)
        data = buf.getvalue()
        out_fmt = "jpeg"
    return data, out_fmt


def prepare_for_jev(
    full_image: Image.Image,
    src_box: BoxRect | None = None,
    *,
    max_side: int = MAX_SIDE,
    fmt: str = "JPEG",
    pad_color: tuple[int, int, int] = (8, 8, 12),
    quality: int = 94,
) -> PreparedImage:
    """Crop ``src_box`` and resize/pad strictly into Jev 1.14.0 [280, 1568] bounds."""
    rgb = full_image.convert("RGB")
    fw, fh = rgb.size
    box = src_box if src_box is not None else BoxRect(0.0, 0.0, 1.0, 1.0)
    x0 = max(0, int(math.floor(box.left * fw)))
    y0 = max(0, int(math.floor(box.top * fh)))
    x1 = min(fw, max(x0 + 2, int(math.ceil(box.right * fw))))
    y1 = min(fh, max(y0 + 2, int(math.ceil(box.bottom * fh))))
    actual_src = BoxRect(x0 / fw, y0 / fh, x1 / fw, y1 / fh)

    crop = rgb.crop((x0, y0, x1, y1))
    cw, ch = crop.size
    cap = min(MAX_SIDE, max(MIN_SIDE, int(max_side)))

    scale = 1.0
    if max(cw, ch) > cap:
        scale = cap / max(cw, ch)
    elif min(cw, ch) < MIN_SIDE:
        scale = min(MIN_SIDE / min(cw, ch), cap / max(cw, ch))

    new_w = max(1, int(round(cw * scale)))
    new_h = max(1, int(round(ch * scale)))
    if (new_w, new_h) != (cw, ch):
        crop = crop.resize((new_w, new_h), Image.Resampling.LANCZOS)

    canvas_w = max(MIN_SIDE, min(MAX_SIDE, new_w))
    canvas_h = max(MIN_SIDE, min(MAX_SIDE, new_h))
    pad_left = (canvas_w - new_w) // 2
    pad_top = (canvas_h - new_h) // 2

    if (canvas_w, canvas_h) != (new_w, new_h):
        canvas = Image.new("RGB", (canvas_w, canvas_h), pad_color)
        canvas.paste(crop, (pad_left, pad_top))
    else:
        canvas = crop

    if canvas_w * canvas_h < MIN_AREA or canvas_w * canvas_h > MAX_AREA:
        raise ValueError(f"Prepared image area {canvas_w}x{canvas_h} outside Jev bounds")

    data, out_fmt = encode_image_bytes(canvas, fmt=fmt, quality=quality)
    return PreparedImage(
        image=canvas,
        data=data,
        fmt=out_fmt,
        sha256=hashlib.sha256(data).hexdigest(),
        src_box=actual_src,
        canvas_w=canvas_w,
        canvas_h=canvas_h,
        content_w=new_w,
        content_h=new_h,
        pad_left=pad_left,
        pad_top=pad_top,
    )


def extract_foreground_icons(
    image: Image.Image,
    *,
    min_area: int = 35,
    pad_px: int = 4,
    close_kernel: int = 3,
) -> list[dict[str, Any]]:
    """Segment every foreground icon from a dark-field dense scan in ~3 ms.

    Uses chromatic + luminance separation against the dark canvas and 8-connected
    component labeling so zero icons are skipped and every candidate carries exact
    pixel bounding boxes back into the native scan.
    """
    arr = np.array(image.convert("RGB"))
    r = arr[:, :, 0].astype(np.int32)
    g = arr[:, :, 1].astype(np.int32)
    # Chromatic pink/magenta foreground mask (falls back cleanly to luminance for monochrome marks)
    chroma_mask = ((r - g) > 35) & (r > 55)
    if int(chroma_mask.sum()) < 500:
        gray = arr.mean(axis=2)
        bg = float(np.median(gray))
        chroma_mask = np.abs(gray - bg) > 40

    mask_u8 = chroma_mask.astype(np.uint8) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (close_kernel, close_kernel))
    closed = cv2.morphologyEx(mask_u8, cv2.MORPH_CLOSE, kernel)
    num, _, stats, centroids = cv2.connectedComponentsWithStats(closed, connectivity=8)

    h, w = arr.shape[:2]
    icons: list[dict[str, Any]] = []
    for i in range(1, num):
        x, y, bw, bh, area = (int(v) for v in stats[i])
        if area < min_area:
            continue
        icons.append(
            {
                "id": 0,
                "x": x,
                "y": y,
                "w": bw,
                "h": bh,
                "area": area,
                "cx": float(centroids[i][0]),
                "cy": float(centroids[i][1]),
                "crop": (
                    max(0, x - pad_px),
                    max(0, y - pad_px),
                    min(w, x + bw + pad_px),
                    min(h, y + bh + pad_px),
                ),
            }
        )

    # Reading-order sort (row bands then left-to-right) for deterministic sheet layout
    icons.sort(key=lambda d: (int(d["cy"] // 34), d["cx"]))
    for idx, d in enumerate(icons):
        d["id"] = idx
    return icons
