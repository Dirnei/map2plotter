# Design

## Context

`layout_text` in `plotter.py` returns the `TextLayout` (single-line `strokes`, letter outlines in `glyphs`, and one bounding box per line in `boxes`). It builds the knockout as the union of every box grown by `max(2.0, 3 * pen)` with mitred corners. `_prepare` then adds the editor's erase regions, and both renderers use the result: the plotter cuts roads and hatching with it, and the standard renderer subtracts it from parks, water and roads. The boxes are also used for the safety-margin check and the editor's default text positions, so they keep their meaning.

The setting goes through the same layers `title_fill` already uses: a `PlotterSettings` field, a CLI flag in `poster.py`, a `PosterConfig` field and validator in `web.py` with `text_option_args` building the CLI arguments, and a select in the Text section of `index.html` that `app.js` reads.

## Goals / Non-Goals

**Goals:**
- One knockout builder that returns the box, halo or empty geometry, so both renderers stay unchanged apart from receiving it.
- `box` output stays byte-for-byte the same as today.

**Non-Goals:**
- Per-line knockout modes, a configurable padding, or text transparency.
- Any change to the safety-margin check or to the editor's text boxes.

## Decisions

- **Knockout built from the layout, per mode.** `layout_text` takes a `knockout` mode argument (passed via `text_options(settings)`):
  - `box`: today's union of mitred, padded boxes.
  - `halo`: `glyphs.buffer(padding)` united with the single-line strokes (which include the divider) buffered by `padding + pen / 2`, since a stroke's ink already reaches half a pen past its centre line. Round joins (shapely's default) give the rounded look, with `quad_segs=8` so the arcs stay within about 0.01 mm of the padding. The strokes are noded (`shapely.node`) before buffering, because GEOS leaves stray holes when it buffers self-crossing Hershey strokes such as the loops of an "8". Holes in the halo smaller than padding² are filled: they are real but tiny gaps (letter counters), and map specks there look like dirt.
  - `none`: an empty `MultiPolygon()`. Both renderers already treat an empty knockout as "nothing to cut" (`render_roads` and `cut` check `is_empty`).
  - Alternative considered: buffering each line's box with round joins. Rejected, because it still leaves a rounded rectangle instead of following the letters.
- **Halo from the clipped geometry.** `_prepare` clips the text to the sheet afterwards, but the knockout is built from the unclipped layout, just like the box. Clipping the halo separately is not needed because the map is clipped to the page anyway.
- **Plotter + none checked early.** `poster.py` rejects the combination in its argument checks, before any download, using the same error style as the other option checks. `PlotterSettings` does not check it again.
- **Web UI.** A plain select named `text_knockout` in the Text section (not `.plotter-only`, since it applies to both styles). The `none` option is hidden and disabled in plotter mode inside the existing style-change handler; if it was selected, the value becomes `box`. `PosterConfig` gets `text_knockout: str = "box"` with a validator that defaults blank values to `box`, and the cross-field check (`none` with plotter) adds a field error for `text_knockout`. `text_option_args` adds `--text-knockout <mode>` only when the mode is not `box`, so existing commands don't change.

## Risks / Trade-offs

- [Halo geometry is heavier than boxes, and unions with many letters can be slow for large titles] → It is computed once per render on a few dozen glyphs (well under a second in tests).
- [Halo around small single-line text merges into one blob per word] → This is the expected look for small text; the spec only requires that the map is drawn farther than the padding from the text.
- [Saved configs or history entries from older pages have no `text_knockout`] → The field defaults to `box`, so they render as before.
