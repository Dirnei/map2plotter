# Design

## Context

Text is laid out in `plotter.py` by `_layout()`: each line has an anchor (fractions of the page), a size in points, and a Hershey font (`futuram` for the city, `futural` for the rest). Glyph strokes come from the `HersheyFonts` package. Text boxes, the knockout (box buffered by `max(2, 3 × pen)`), and the editor boxes (`text_boxes()`, served by `web.py`) all use fixed Hershey metrics (`HERSHEY_CAP`, `HERSHEY_BASE`, `HERSHEY_BOTTOM`, `CAP_HEIGHT_PER_EM = 0.7`).

Both renderers start from `_prepare()`:
- the plotter renderer (`render()`) draws `text_lines` as strokes;
- the standard renderer (`standard_shapes()`) strokes the same lines at pen width.

There is no font file in the package today, and `fontTools` is not a dependency. Package data (`data/**/*`) is already included in wheels and the Docker image.

## Goals / Non-Goals

**Goals:**
- One code path that produces, per text line, either glyph polygons (from a TTF) or stroke polylines (Hershey), plus a measured box.
- Plotter output stays stroke-only; standard output gets filled glyph shapes.
- Default plotter output differs from today only in the city title.

**Non-Goals:**
- Kerning, ligatures or complex-script shaping (no HarfBuzz). Advance widths only.
- Non-Latin fonts (CJK, Arabic). The subset covers Latin and Latin Extended-A plus the signs the layout uses.
- Centerline extraction from TTF glyphs (option B from exploration).
- User-supplied font files and per-theme fonts.
- An automatic size threshold that outlines other lines on big sheets.

## Decisions

### Font files: prebuilt static, subsetted TTFs in `data/fonts/<family>/`
A dev script (`scripts/build_fonts.py`) fetches each family from the `google/fonts` GitHub repository. It turns variable fonts into static Regular (400) and Bold (700) instances with `fontTools.varLib.instancer`, removing overlapping contours (needs `skia-pathops`). It then subsets to Latin, Latin Extended-A, `°`, `′`, `″`, `©` and the digits, and drops hinting. The script writes `<Family>-Regular.ttf`, `<Family>-Bold.ttf` and `OFL.txt`, and the outputs are committed.
- Removing overlaps at build time means every glyph's contours can be combined with even-odd at runtime, which is cheap and correct.
- Subsetting keeps the nine families at roughly 1-2 MB in total.
- *Alternatives:* doing the instancing at runtime adds `skia-pathops` to the image and slows the first render. Committing the variable fonts is larger and has the overlap problem. A runtime Google Fonts download was ruled out in exploration.

### Font registry module `fonts.py`
- `FONT_FAMILIES` maps a display name to its folder, built by scanning `data/fonts/`.
- `load(family, weight)` returns a cached `TTFont`; a missing Bold falls back to Regular.
- `glyph_shapes(text, family, weight, size_pt)` uses the `glyf`/`hmtx` tables and a `RecordingPen`, flattens quadratic curves (8 segments per curve, enough at poster sizes), and builds each glyph with even-odd (symmetric difference of its contour polygons). It returns a shapely `MultiPolygon` in mm with the baseline at y = 0 (y down), the advance extent, and the list of missing characters.
- Missing characters: accents are reduced to the base letter only when the font lacks the accented letter (same rule as Hershey's `prepare_text`); anything else is skipped with a warning.
- *Alternative:* reportlab can read TTFs, but it doesn't expose outlines as geometry.

### Sizing matches the current layout
The em size is `size_pt × MM_PER_PT` scaled so the font's cap height (`OS/2.sCapHeight`) equals `0.7 em`, the cap height the Hershey layout assumes. A title therefore keeps the same cap height in every font, and anchors and the 90%-width shrink are unchanged. The line box runs from the cap line (or the highest ink, for accents) to the descender (`hhea.descent`), unioned with the ink bounds.

### One text model for both renderers
`_layout()` returns a list of `TextItem(key, kind, geom, box)`:
- `kind == "glyphs"`: `geom` is a polygon (TTF).
- `kind == "strokes"`: `geom` is polylines (Hershey) or the divider line.

`_layout(texts, W, H, settings, edits)` chooses per line:
- **standard:** every line except the divider is glyphs (city Bold, others Regular).
- **plotter:** the city is glyphs (Bold); country, coordinates and attribution are strokes in `settings.line_font`.

Consumers:
- **Plotter `render()`:** glyph items become strokes.
  - The outline is `to_polylines(geom)`: exterior and interior rings, centred on the glyph edge, so letters gain half a pen width all round, which is negligible at title size.
  - `hatch`: `hatch(geom.buffer(-pen), spacing, PARKS_HATCH_ANGLE)`, inset one pen width so fill lines don't overprint the outline.
  - `solid`: `concentric(geom, pen, pen, start=pen)`. Where the insets from both sides of a stroke meet, slivers thinner than a pen stay uncovered; each sliver's edge is traced once to close it.
- **`standard_shapes()`:** glyph items become a filled `Shape("text", ...)`; stroke items (the divider) stay a stroked `Shape` at pen width. This needs `Shape` to allow both a filled and a stroked part for `text`, done as two shapes with the same key.
- **Knockout and editor boxes:** both come from `item.box`.

`PlotterSettings` gains `font`, `line_font` and `title_fill`. `text_boxes()` takes the settings, so editor boxes match the mode and font.

### CLI and web mapping
- `poster.py`:
  - `--font` is validated against `fonts.FONT_FAMILIES`, case-insensitively, before any download. `--list-fonts` lists the families.
  - `--line-font` and `--title-fill` use argparse `choices`.
- `web.py`:
  - `CustomizeConfig` gains `font`, `line_font` and `title_fill`.
  - `customize_args` passes `--font` unless it is the default, and the plotter-only flags only in plotter mode (like the fill options today).
  - `POST /api/layout` (the editor's text boxes) receives the font and mode.
  - A new `GET /api/fonts` gives the dropdown its list, like `/api/themes`.
- UI: the Text section gets a font `<select>`. The line style and title fill selects carry the existing plotter-only marker, so they are disabled in standard mode.

### Defaults
`Roboto`, `futural`, `outline`. With no new options the plotter city changes from Hershey `futuram` to an outlined Roboto Bold. The proposal accepts that.

## Risks / Trade-offs

- [No kerning: pairs like "AV" in unspaced lines look slightly loose] → Titles are letter-spaced already; the country line is uppercase with tracking. If it shows, reading the legacy `kern` table is a contained follow-up.
- [Outline of very thin serifs, as in Playfair hairlines, at small title sizes: strokes merge into a blob] → The title stays big (60 pt base); the outline is still correct geometry. Document that delicate serif fonts plot best on larger sheets.
- [Subset drops characters needed by some Latin cities (e.g. Vietnamese with Latin Extended Additional)] → The warning path skips them; add Latin Extended Additional to the build script if needed. That costs size only.
- [Font licenses] → Every family is OFL. `OFL.txt` ships next to the files; the build script refuses families whose license isn't OFL.
- [Layout change moves the knockout slightly] → Anchors and sizes are unchanged; tests compare boxes with tolerance rather than exact old values.
- [Edits files from older posters reference text keys only, not fonts] → No migration needed; offsets still apply to the new boxes.

## Migration Plan

Additive. Existing CLI calls and saved web settings keep working; missing new fields fall back to the defaults. Rollback is reverting the change; no stored data depends on it.
