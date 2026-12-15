# Asset Provenance

## assets/icon.png
- Date: 2026-12-15
- Tool and model: Codex CLI 0.177.4 / not exposed
- Seed: not supported
- Reference images: none
- Prompt:
```text
NEON NIGHT REPO ICON · Jev-Engineering/jev-contact-tournament

Create one square 1024 × 1024 px image of a single repository glyph.
Use a crisp, flat geometric technical silhouette inspired by TypeSafe AI's precision typed-decision engineering, with clean high-contrast vector strokes and one distinct solid accent spark.
Keep the background one perfectly flat, untextured #1E1E1E dark charcoal fill with zero vignette, texture, gradient, drop shadow, bloom, or edge glow, and keep the entire glyph comfortably inside the central 688 × 688 px square.
Size class WIDE: the glyph spans close to the full 688 px width and is about 430 to 560 px tall.

GLYPH: Tournament Elimination Bracket. A clean geometric horizontal four-to-two-to-one elimination tournament bracket tree converging smoothly from four short parallel left-hand branch stubs into two stepped intermediate joins and terminating in a single right-hand championship node.
SPARK PLACEMENT: One solid filled diamond spark locked cleanly onto the single winning apex tip on the right side of the bracket.
PALETTE: crisp bold uniform-width geometric outline strictly in TypeSafe Rose Pink #F386A1 (no muddy glow halos); one solid filled accent spark strictly in Crisp TypeSafe White #FEFEFE.
The spark is the only filled shape and the only element in #FEFEFE; keep all outline strokes strictly in #F386A1 so the glyph and spark remain razor-sharp at 20 px and 48 px sizes. Zero cyan, zero teal, zero blue.

No text, letters, numbers, words, logos, brand marks, TypeSafe AI double-cube mark, human figures, or third-party IP.

Produce one image.
Do not render the repository name or any lettering in the image.

Fill the entire background with one perfectly flat #1E1E1E colour: no vignette, texture, gradient, shadow or glow in the background.
```
- Images requested: 1 per invocation (8 candidate slots, 2 rounds); selected: slot 5 (reason: first passing round-2 candidate; round-1 3x3 hollow grid slots 1-4 triggered Tesseract OCR false positive ('oon, LI, 000'), replaced with clean elimination bracket glyph)
- Post-processing: showcase.py 1.0.0 (`content icon normalize --ground auto --strict --min-contrast 4.5` + `content icon check --strict --min-contrast 4.5 --ocr`); output sha256 `4ccd9ab2359c94b926493086f9c9e14b9bd84a2800237846b5660117c4196d3f`; size 91.1 KB

Codex session `01a2795d-dd27-7033-864c-2591bd6ec1d1`; raw candidate `$CODEX_HOME/generated_images/01a2795d-dd27-7033-864c-2591bd6ec1d1/exec-ce72b6b0-b36c-4ad6-ae1a-cff70708e3da.png` (copied to scratch before normalization).
