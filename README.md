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

Jev Contact Tournament finds one small logo in a dense image. OpenCV finds each foreground icon and its exact pixel box. The tool arranges the icon crops on labeled contact sheets, and TypeSafe Jev 1.14.0 picks the likely matches. Jev then compares the finalists on one sheet and checks the winner in a close-up.

The included sample is a 1671 × 941 px image with 1,464 hot-pink icons on black. The target is a 22 × 30 px TypeSafe AI logo, icon #990, which covers about 0.04% of the image.

The segmentation assumes a dark background with pink or magenta foreground. If the image has fewer than 500 pink pixels, it uses luminance contrast instead. Components smaller than 35 pixels are dropped, so very small marks can be missed. Results depend on the input matching these assumptions. The tool does not guarantee detection in other images.

## Install

Requires Python 3.11 or later. From the repository root, run:

```bash
pip install -e .
```

The `-e` flag makes an editable install that links to this checkout. The default input paths (`assets/` and `data/`) are inside the checkout, so they resolve only this way. A regular `pip install .` also installs the command, but then pass `--image`, `--logo` and `--cache` with explicit paths.

For the tests and the notebook tools, install the development extras:

```bash
pip install -e ".[dev]"
```

## Quick Start

Start with the recorded replay. It needs no API key. Replay is the default mode. It reads the Jev responses in `data/recorded_cache.jsonl` and makes no API calls. If a request is not in that file, the run stops with an error.

```bash
jev-contact-tournament --mode replay --out-overlay out_lock.png
```

To run live inference, set a TypeSafe API key and select live mode:

```bash
export TYPESAFE_API_KEY="your_typesafe_api_key"
jev-contact-tournament --mode live --image assets/puzzle_1464_icons.jpg --out-overlay out_lock.png
```

Live mode does not read the cache. It calls Jev for each request and appends the response to the cache file, which is `data/recorded_cache.jsonl` by default. Use `--cache` to write to another file.

The command prints a JSON summary. It exits with status 0 when it finds the target and 1 when it does not. The overlay is written only when a target is found.

## Usage

```bash
jev-contact-tournament --help
```

| Option | Default | Description |
| --- | --- | --- |
| `--image PATH` | `assets/puzzle_1464_icons.jpg` | Dense target scan image. |
| `--logo PATH` | `assets/typesafe-ai-logo.png` | Official reference logo image. |
| `--cache PATH` | `data/recorded_cache.jsonl` | Content-addressed Jev response cache in JSON Lines format. |
| `--mode replay\|auto\|live` | `replay` | `replay` uses only cached responses and fails on a cache miss. `auto` uses cached responses and calls Jev for the rest. `live` calls Jev for every request. |
| `--model ID` | `jev-1.14.0` | Jev model identifier. |
| `--out-overlay PATH` | unset | Save a TypeSafe-styled target lock image when a target is found. |
| `--artifacts-dir PATH` | unset | Save the winning round-1 sheet, the Finals sheet and the close-up crops to this directory. |

### Output

The JSON summary includes:

- `found`, and `winner` with the icon id and its pixel box (`x`, `y`, `w`, `h`).
- `winner_box`: the same box as fractions of the image width and height, from 0 to 1 (`left`, `top`, `right`, `bottom`).
- `jev_goldilocks_box`: the box Jev estimated for the logo in the final check. It is reported separately and is not used for the lock.
- `total_icons` and `total_sheets`: the number of icons found and of contact sheets used (1,464 and 19 in the sample).
- `winning_sheet_idx` and `winning_sheet_cell`: the round-1 sheet, counted from 0, and the cell where the winner was first found (`12` and `D1` in the sample).
- `finals_prob`, `runner_up_prob`, `separation_ratio`, `forensic_noul` and `forensic_score`.
- `ledger`: call counts, cache hits, token counts and the estimated cost.

## Configuration

Live mode needs a TypeSafe API key. Auto mode needs one only when a request is missing from the cache. Replay never needs one.

| Name | Used by | Description |
| --- | --- | --- |
| `TYPESAFE_API_KEY` | `live`, `auto` (cache misses only) | TypeSafe API key, read from the environment. The program does not print or store it. |

Without the key, a live call stops with `TYPESAFE_API_KEY is required for live Jev inference (or pass --mode replay).` The client retries HTTP 408, 429, 500, 502, 503, 504 and 529 up to four attempts in total. The TypeSafe SDK client is also set to `max_retries=3`. Each client allows 200 live requests. After that it raises an error.

## Development

Install the development extras (see Install). From the repository root, run:

```bash
pytest -q
ruff check src tests
```

The tests cover deterministic icon extraction, image bounds for Jev, and a recorded tournament replay. The replay test runs offline and checks icon #990 at (1176, 599) with a 22 × 30 px box.

## Notes

### Live Demo

<p align="center">
  <a href="https://x.com/CompleteTechLLC/status/2132713865616273635" title="Watch the full 1080p demo with sound on X">
    <img src="https://raw.githubusercontent.com/Jev-Engineering/jev-contact-tournament/main/media/jev_contact_tournament_demo.webp" alt="Jev Contact Tournament live 1,464-icon scan demo, click to watch with sound on X" width="100%" />
  </a>
  <br />
  <a href="https://x.com/CompleteTechLLC/status/2132713865616273635"><strong>Watch the full 1080p demo with sound on X</strong></a>
  &nbsp;·&nbsp;
  <a href="media/jev_contact_tournament_x.mp4">Download 1080p master MP4</a>
</p>

### Recorded Sample

The sample run was recorded on 2026-12-15 with `jev-1.14.0`. Replay reproduces these results from the bundled cache.

| Item | Result |
| --- | --- |
| Input scan | `assets/puzzle_1464_icons.jpg`, 1671 × 941 px, 1,464 icons on black |
| Target | Icon #990 at (1176, 599), 22 × 30 px, 0.042% of the image area |
| Finals separation | 0.69 for icon #990, 0.01 for the runner-up, icon #723 (69×) |
| Forensic check | Noul 0.67, similarity score 2.69 of 3 |
| Jev calls | 21: 19 contact sheets, 1 Finals sheet, 1 forensic check |
| Estimated cost | $0.003785 (0.38¢) from recorded token usage |

The reported `winner_box` for icon #990 matches the known target box with IoU 1.000. The test suite checks this.

<p align="center">
  <img src="https://raw.githubusercontent.com/Jev-Engineering/jev-contact-tournament/main/assets/target_lock_overlay.png" alt="Exact target lock on icon #990 at (1176, 599) across 1,464 hot-pink icons" width="100%" />
</p>

- **Notebook:** [`notebooks/jev_contact_tournament_demo.ipynb`](notebooks/jev_contact_tournament_demo.ipynb) is an executed walkthrough of segmentation, the round-1 winning sheet #13 (`D1`), the 4×6 Finals sheet with its 69× margin, and the target lock.
- **Viral X demo video:** [`media/jev_contact_tournament_x.mp4`](media/jev_contact_tournament_x.mp4) is 1920 × 1080, TypeSafe themed, with captions timed from ElevenLabs v3 word timestamps. `scripts/render_viral_video.py` renders it.

### Recorded Benchmark

`data/benchmark_comparison.json` records five strategies run on this scan on 2026-12-15. Only the two contact-sheet tournaments pick the target icon. These are recorded results, not performance guarantees.

<p align="center">
  <img src="assets/benchmark_comparison.png" alt="Benchmark comparison of five Jev and code search strategies on the 1,464-icon scan" width="100%" />
</p>

| Strategy | Jev calls | Target lock IoU | Finals separation | Estimated cost | Recorded result |
| :--- | :---: | :---: | :---: | :---: | :--- |
| Single-shot `Box` + `Noul` | `1` | `0.000` | — | `$0.00020` | Miss. The 22 × 30 px target is small at full frame. |
| Global `6×8` grid `Choice` | `2` | `0.000` | — | `$0.00024` | Miss. About 30 icons per cell. |
| `4×3` spatial tile SoM pyramid | `13` | `0.000` | — | `$0.00112` | Miss. About 120 icons per tile. |
| Contact-sheet `8×10` tournament (default) | `21` | `1.000` | `30×` (`0.60` vs `0.02`) | `$0.00379` | Picks icon `#990` at `(1176, 599)`. |
| Contact-sheet `6×8` tournament | `33` | `1.000` | `37×` (`0.74` vs `0.02`) | `$0.00480` | Picks the same icon, with 57% more calls. |

The table uses the values in `data/benchmark_comparison.json`. For the contact-sheet rows, the target lock IoU is the segmented icon box. Jev's own box for the logo had IoU 0.018 with the target. The `found` field in that file is false for all five rows. Replaying the cache (see Recorded Sample) gives a `69×` margin for the 8×10 run, `0.69` vs `0.01`.

Costs are estimates. The client multiplies input tokens by `INPUT_COST_PER_MILLION_USD` (0.042 USD per million tokens) and counts output tokens at 0, as set in `src/jev_contact_tournament/jev_client.py`.

### How the Tournament Works

```text
Input image
  → OpenCV connected-component segmentation
  → 8×10 labeled contact sheets (run up to 12 at a time)
  → up to 24 semifinalists on a 4×6 Finals sheet
  → forensic check with Noul, similarity score and box
  → pixel coordinates and optional overlay
```

Code finds the icons and their pixel boxes. Jev makes the matching decisions.

**Segmentation.** OpenCV labels each foreground component with its exact pixel box. Components smaller than 35 pixels are dropped. The icons are numbered in reading order.

**Round 1.** Each sheet holds up to 80 icons, labeled `A1` to `H10`, plus a `NONE` choice. Each request asks Jev whether any cell matches the reference logo (Noul), and which cell does (Choice). The three most likely cells on each sheet become candidates. Each candidate is scored as its cell probability times `0.35 + 0.65 × Noul`. The top 24 distinct icons advance.

**Finals.** The 24 semifinalists go on a 4 × 6 sheet, with their cells plus a `NONE` choice. Jev picks the best cell. The target counts as found only when the winner's Finals probability is at least 0.15 and the forensic Noul is at least 0.45.

**Forensic check.** The winner is sent as a close-up, together with a 96 × 96 px crop of the scene. Jev answers whether the close-up is an exact match (Noul), rates its similarity, and boxes the logo in the scene crop. That box is reported as `jev_goldilocks_box`. The lock uses the segmented icon box, `winner_box`.

Jev never receives the full scan. Every image sent to Jev is scaled and padded so that each side is between 280 and 1,568 pixels. In the sample run, the winning round-1 sheet was sheet 13 (index 12), cell `D1`. In the Finals sheet, icon #990 scored 0.69 and the runner-up scored 0.01.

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
