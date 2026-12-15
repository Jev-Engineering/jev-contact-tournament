<!-- showcase:banner:start -->
<p align="center">
  <img src="docs/images/banner.png" alt="jev-contact-tournament by Jev Engineering" width="100%">
</p>
<!-- showcase:banner:end -->

<!-- showcase:nav:start -->
**Jev Engineering** · [All repositories](https://github.com/Jev-Engineering) · [Contributing](https://github.com/Jev-Engineering/.github/blob/main/CONTRIBUTING.md) · [Security](https://github.com/Jev-Engineering/.github/blob/main/SECURITY.md)
<!-- showcase:nav:end -->

<div align="center">

# Jev Contact Tournament

<!-- showcase:badges:start -->
![Language Jupyter Notebook](https://img.shields.io/badge/language-Jupyter%20Notebook-E551BA)
![Type CLI tool](https://img.shields.io/badge/type-CLI%20tool-F386A1)
![License MIT](https://img.shields.io/badge/license-MIT-64748B)
<!-- showcase:badges:end -->

<!-- showcase:tagline:start -->
<!-- showcase:tagline:generated sha256=83112daf1cf688ca034788d3b5181eb01bade61fe78673ae77d4e29fc8a7710d -->
**Search dense icon contact sheets with a Jev Set-of-Mark Choice tournament for target detection.**
<!-- showcase:tagline:end -->

</div>

---

## About

**Find one `22 × 30 px` TypeSafe AI logo hidden inside 1,464 hot-pink geometric decoys (`0.04%` of a `1671 × 941` canvas) — in 21 calls, 4.99 seconds, and `$0.0038` using only TypeSafe Jev `1.14.0` and pure code.**

## Install

```bash
pip install .
```

## Quick Start

### 1. Run Offline Deterministic Replay (Zero API Key Needed)

All 21 live `jev-1.14.0` responses recorded on `2026-12-15` are bundled in `data/recorded_cache.jsonl`:

```bash
pip install -e ".[dev]"
jev-contact-tournament --mode replay --out-overlay out_lock.png
```

### 2. Run Live Against TypeSafe Jev `1.14.0`

```bash
export TYPESAFE_API_KEY="your_typesafe_api_key"
jev-contact-tournament --mode live --image assets/puzzle_1464_icons.jpg --out-overlay out_lock.png
```

### 3. Explore the Executed Notebook & Tests

- **Notebook:** [`notebooks/jev_contact_tournament_demo.ipynb`](notebooks/jev_contact_tournament_demo.ipynb) — fully executed walkthrough showing Stage 0 segmentation, Round-1 `8×10` Winning Sheet #13 (`D1`), Round-2 `4×6` Finals Sheet (`69×` margin), and native target lock.
- **Viral X Demo Video:** [`media/jev_contact_tournament_x.mp4`](media/jev_contact_tournament_x.mp4) (`1920×1080`, TypeSafe themed, exact ElevenLabs `eleven_v3` word-level active-word pop captions).
- **Test Suite:**
  ```bash
  pytest -q
  ruff check src tests
  ```

---

## Notes

### Live Demo

<p align="center">
  <a href="https://x.com/CompleteTechLLC/status/2132713865616273635" title="Watch the full 1080p demo with sound on X">
    <img src="media/jev_contact_tournament_demo.webp" alt="Jev Contact Tournament live 1,464-icon scan demo — click to watch with sound on X" width="100%" />
  </a>
  <br />
  <a href="https://x.com/CompleteTechLLC/status/2132713865616273635"><strong>▶ Watch full 1080p demo with sound on X</strong></a>
  &nbsp;·&nbsp;
  <a href="media/jev_contact_tournament_x.mp4">Download 1080p Master MP4</a>
</p>

---

### The Real Scan

<p align="center">
  <img src="assets/target_lock_overlay.png" alt="Exact target lock on ID #990 at (1176, 599) across 1,464 hot-pink icons" width="100%" />
</p>

| Metric | Live Verified Result (`jev-1.14.0`, Dec 15, 2026) |
| :--- | :--- |
| **Input Scan** | `assets/puzzle_1464_icons.jpg` (`1671 × 941 px`, **1,464** distinct hot-pink icons on black) |
| **Exact Target Found** | **Icon `#990`** at pixel **`(1176, 599)`**, size **`22 × 30 px`** (`0.042%` of image area) |
| **Pixel Lock IoU** | **`1.000`** (exact connected-component mask certified by Jev) |
| **Finals Separation** | **`0.69` vs `0.01`** (**`69×`** probability margin over runner-up decoy `#723`) |
| **Forensic Gate** | **`Noul = 0.67`** · **`Score = 2.69 / 3.00`** · tight Goldilocks **`Box`** verified |
| **API Calls** | **`21`** (`19` parallel 81-way `Choice` sheets + `1` Finals 25-way `Choice` + `1` Forensic call) |
| **Live Wall-Clock** | **`4.99 s`** end-to-end (`3 ms` segmentation + concurrent Jev burst) |
| **Total API Cost** | **`$0.00379`** (**0.38¢** — less than four tenths of a single cent) |

---

### Why Naive Localization Fails on 1,464 Icons

We benchmarked five pure **Jev `1.14.0` + code** architectures live on this exact `1671 × 941` scan (`data/benchmark_comparison.json`):

<p align="center">
  <img src="assets/benchmark_comparison.png" alt="Live benchmark comparison across 5 pure Jev + code architectures on the 1,464-icon scan" width="100%" />
</p>

| Strategy | Jev Calls | Target Lock IoU | Finals Separation | Total Cost | Result |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Single-Shot `Box` + `Noul` | `1` | `0.000` | — | `$0.00020` | **MISS** (`22×30 px` invisible at full frame) |
| Global `6×8` Grid `Choice` | `2` | `0.000` | — | `$0.00024` | **MISS** (~30 tiny icons crammed per cell) |
| `4×3` Spatial Tile SoM Pyramid | `13` | `0.000` | — | `$0.00112` | **MISS** (~120 crowded icons per tile) |
| **Contact-Sheet `8×10` Tournament** *(Winner)* | **`21`** | **`1.000`** | **`69×`** (`0.69 vs 0.01`) | **`$0.00379`** | **EXACT LOCK `#990 @ (1176, 599)`** |
| Contact-Sheet `6×8` Tournament | `33` | `1.000` | `37×` (`0.74 vs 0.02`) | `$0.00480` | Exact lock (57% more calls for same target) |

---

### How the Contact-Sheet Set-of-Mark `Choice` Tournament Works

```text
1671×941 Scan (1,464 icons, 22×30 px target = 0.04% area)
   │
   ▼  Stage 0 — Pure Code (3 ms)
Connected-component extraction segments all 1,464 icons with exact pixel boxes.
Zero heuristics dropped — 100% exhaustive recall guarantee.
   │
   ▼  Stage 1 — 19 Parallel 81-Way Jev Choice + Noul Calls (~3.2 s wall)
Pack every icon at 4× magnification onto 19 crisp 8×10 labeled Set-of-Mark
contact sheets (A1..H10 + NONE). Sheet #13 flags cell D1 (ID #990).
   │
   ▼  Stage 2 — 1 Finals 25-Way Jev Choice Call (~0.9 s)
Top 24 hexagonal lookalikes advance to a 6×-zoomed 4×6 Finals sheet.
Cell A1 (ID #990) separates 0.69 vs 0.01 (69× margin over every decoy).
   │
   ▼  Stage 3 — 1 Forensic Noul + Score + Goldilocks Box Call (~0.8 s)
Certifies isolated closeup (Noul=0.67, Score=2.69/3) and projects exact
pixel lock back onto (1176, 599, 22×30) in the original 1671×941 scan.
```

**Core Principle — Let Code Do Geometry, Let Jev Do Semantics:**
- OpenCV connected components extract exact pixel masks in `3 ms` with zero bounding-box regression jitter.
- Jev `1.14.0`'s **255-option `Choice`** primitive inspects 80 magnified icons per request in parallel, turning an impossible `1,464`-way needle search into **21 deterministic System One decisions for less than four tenths of a cent**.

---

## License

MIT — see [`LICENSE`](LICENSE).

<!-- showcase:credit:start -->
<!-- generated-by: github-showcase-skill v=1.0.0 std=ct-std-v1 -->
<p align="center"><sub>README styled with <a href="https://github.com/CompleteTech-Skills/github-showcase-skill">github-showcase-skill</a> by CompleteTech LLC · <a href="https://github.com/CompleteTech-Skills/github-showcase-skill#quick-start">Get the skill</a></sub></p>
<!-- showcase:credit:end -->

<!-- showcase:footer:start -->
<p align="center">
  <a href="https://www.complete.tech">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/CompleteTech-Skills/github-showcase-skill/main/assets/brand/logo-dark.png">
      <img src="https://raw.githubusercontent.com/CompleteTech-Skills/github-showcase-skill/main/assets/brand/logo.png" alt="CompleteTech LLC" width="200">
    </picture>
  </a>
  <br>
  Built by <a href="https://www.complete.tech">CompleteTech LLC</a> · Innovation at Every Integration
</p>
<!-- showcase:footer:end -->
