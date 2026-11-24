# Proposal

## Why

All poster text is drawn with Hershey single-line fonts. That suits small text on a pen plotter, but in standard mode the letters are thin pen-width strokes instead of real type, and a plotted city title can't use a typeface with weight. Users want to pick a font: it should look like the real font in standard mode, and in plotter mode the big city title should be traced as letter outlines while small text stays a single pen line.

## What Changes

- Ship a curated set of Google Fonts families (open-licensed, Regular and Bold, Latin subset) in the package, with their license files. Roboto is the default.
- New CLI options:
  - `--font FAMILY`: the poster font family (default `Roboto`).
  - `--list-fonts`: list the bundled families.
  - `--line-font NAME`: the Hershey single-line style for small plotter text (default `futural`, as today).
  - `--title-fill outline|hatch|solid`: what the pen draws inside the outlined plotter city title (default `outline`).
- Standard mode: all text lines (city in Bold, other lines in Regular) are filled letter shapes in the chosen font, in SVG and PDF.
- Plotter mode:
  - The city title is drawn as the outlines of the chosen font's Bold letters (outer edges and counters), optionally filled with hatch lines or solid concentric strokes.
  - Country, coordinates and attribution stay single-line Hershey strokes in the chosen line style.
- Text layout (text boxes, the map cut-out around text, editor drag boxes) is measured from the font that draws each line instead of fixed Hershey numbers. Placement anchors and sizes stay as they are.
- Web UI: the Text section gets a font dropdown (both modes). It also gets a small-text line style and a title fill choice, both plotter-only and greyed out in standard mode like the other plotter fields.
- **BREAKING (spec)**: the package now bundles font files, and the web form now offers a font choice; both were explicitly excluded before. Existing CLI calls and saved settings keep working: with no new options, plotter text looks as before except for the city title, which is now outlined in Roboto Bold instead of the `futuram` stroke font.

## Capabilities

### New Capabilities
- `poster-fonts`: bundled font families, font selection, and how each text line is drawn from the chosen font in standard and plotter mode (filled letters, outlined plotter title with optional fill, single-line small text).

### Modified Capabilities
- `plotter-svg-export`: "Single-stroke typography" changes. The city title becomes an outlined (and optionally filled) font title, other lines keep a selectable single-line font, and the knockout follows the measured text.
- `package-layout`: "Bundled data without fonts" changes to bundle the curated font files with their licenses, still with no font downloads.
- `poster-web-ui`: "Configuration form covers all plotter options" changes. The form offers the font family, line style and title fill, and no longer excludes a font input.

## Impact

- `src/map2plotter/plotter.py`: text layout and rendering (`_layout`, `layout_text`, `text_boxes`, `text_polylines`), plotter `render()` and `standard_shapes()`.
- New module for loading bundled fonts and turning glyphs into shapely geometry.
- `src/map2plotter/poster.py`: CLI options, validation, `--list-fonts`.
- `src/map2plotter/web.py`: `CustomizeConfig`, validation, CLI argument mapping, the editor text boxes endpoint.
- Static UI (`index.html`, `app.js`, `form.js`) for the new fields.
- New data: `src/map2plotter/data/fonts/<family>/` with `.ttf` files and `OFL.txt`. The package data glob `data/**/*` already includes it.
- New runtime dependency: `fontTools`. Build-time only: a script that fetches, instances and subsets the fonts (needs `skia-pathops` for overlap removal; not a runtime dependency).
- Docs (`docs/reference.md`) and tests for CLI, rendering and web.
