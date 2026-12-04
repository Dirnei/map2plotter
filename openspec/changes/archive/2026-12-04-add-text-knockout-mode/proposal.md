# Proposal

## Why

The map is always cut away in a padded rectangle around every text line, so the paper colour shows as a plain box behind the city name, the country, the coordinates, the divider and the credit line. On many posters that box looks heavy, and there is no way to let the map come closer to the letters or run under them.

## What Changes

- New option `--text-knockout` with three modes for the area kept free of map behind the text:
  - `box` (default): today's padded rectangle per text line. Existing posters render unchanged.
  - `halo`: the same padding, but around the letters and lines themselves, with round corners, so the map follows the shape of the text.
  - `none`: no area is kept free; the map runs under the text.
- `none` is only for standard mode (SVG and PDF). With `--style plotter` the CLI rejects it with an error, because the pen would draw roads and hatching through the letters.
- Erase regions from the editor still clear the map in every mode; they are not part of the text knockout.
- The web UI gets a "Text background" select in the Text section. In plotter mode it offers only `box` and `halo`; switching to plotter while `none` is selected resets it to `box`. The server rejects `none` together with the plotter style.

## Capabilities

### New Capabilities
- `text-knockout`: how the map is kept clear behind the poster text, the three knockout modes and which output styles allow them.

### Modified Capabilities
- `plotter-svg-export`: the text block region the plotter map is cleared from is now the region chosen by the knockout mode (`box` or `halo`).
- `poster-web-ui`: the Customize form gains the text background select (with `none` hidden in plotter mode), and server validation rejects unknown modes and `none` with the plotter style.

## Impact

- `src/map2plotter/plotter.py`: `PlotterSettings` gains the mode; `layout_text` builds the knockout per mode (needs the letter and stroke geometry, not only the boxes).
- `src/map2plotter/poster.py`: new CLI flag and its validation.
- `src/map2plotter/web.py`, `static/index.html`, `static/app.js`: config field, validation, CLI argument, select and its plotter-mode behaviour.
- Tests in `test/test_plotter_svg.py`, `test/test_cli.py`, `test/test_web_app.py`; `docs/reference.md` and README option lists.
