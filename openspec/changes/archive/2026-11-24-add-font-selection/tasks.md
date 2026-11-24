# Tasks

## 1. Font files and dependencies

- [x] 1.1 Add `fonttools` to `pyproject.toml` runtime dependencies, regenerate `uv.lock` and `requirements.txt`, and verify `python -c "import fontTools"` works in `.venv`
- [x] 1.2 Write `scripts/build_fonts.py` (dev-only, uses `skia-pathops`): fetch the nine families from `google/fonts`, make static Regular/Bold instances with overlaps removed, subset to Latin + Latin Extended-A + `° ′ ″ ©`, and write `src/map2plotter/data/fonts/<family>/` with `OFL.txt`. Refuse non-OFL families. Verify by running it and checking each folder holds its `.ttf` files and `OFL.txt` (Bebas Neue: Regular only) and the total size stays under ~3 MB
- [x] 1.3 Commit the generated fonts and verify a built wheel contains `map2plotter/data/fonts/**` including every `OFL.txt` (package-layout "Font licenses shipped")

## 2. Font registry and glyph geometry

- [x] 2.1 Add `src/map2plotter/fonts.py`:
  - `FONT_FAMILIES`: scan `data/fonts/`, case-insensitive lookup.
  - `load(family, weight)`: cached, Bold falls back to Regular.
  - Cap-height-based scaling.

  Verify with tests that every bundled family loads in both weights and that an unknown family raises.
- [x] 2.2 Implement `glyph_shapes(text, family, weight, size_pt)`: flatten outlines, combine contours with even-odd, apply advance widths, handle spaces, reduce accents only when the accented glyph is missing, and report skipped characters. Verify with tests:
  - "O" has one hole;
  - "München" keeps the "Ü";
  - cap height equals 0.7 em for each family;
  - Japanese characters are reported missing.
- [x] 2.3 Add a line-box helper (cap line or highest ink to descender, unioned with ink bounds) and verify with a test that an accented capital extends the box upward

## 3. Layout and renderers

- [x] 3.1 Add `font`, `line_font` and `title_fill` to `PlotterSettings`. Refactor `_layout()` to return text items (glyphs or strokes plus box) per mode: standard uses glyphs for every line except the divider; plotter uses glyphs for the city and Hershey `line_font` strokes for the rest. Keep anchors, sizes and the 90%-width shrink. Update `layout_text` and `text_boxes` to take the settings, and verify the existing layout tests (with tolerance updates) and a wide-font shrink test pass
- [x] 3.2 Plotter `render()`: draw city glyphs as outline rings plus `title_fill` (`hatch` inset one pen width at the hatch spacing; `solid` concentric one pen width apart). Keep everything stroked in the text layer. Verify with tests:
  - "O" gives two closed rings;
  - hatch lines stay inside the letters and out of counters;
  - solid covers each letter with gaps ≤ pen width;
  - the stroke-only test still passes.
- [x] 3.3 `standard_shapes()`: emit text glyphs as a filled `text` shape and the divider as a stroked shape. Update `write_standard_svg`/`write_standard_pdf` if a key can now have both parts. Verify with tests: the SVG text group is filled with no `<text>`/`<font>`, the counters of "O" stay open, and the PDF has no `/FontFile` and shows text as `f*` paths
- [x] 3.4 Knockout from the measured boxes in both modes. Verify with a test that no road or fill crosses any text box, using a non-default font

## 4. CLI

- [x] 4.1 Add to `poster.py`:
  - `--font` (default Roboto), validated case-insensitively before any download, with an error listing the families;
  - `--list-fonts`;
  - `--line-font` and `--title-fill` with argparse choices;
  - pass them into `PlotterSettings`.

  Verify with `test_cli.py`: font selected, unknown font rejected with no download, list fonts, invalid line style and title fill rejected, `--cache-only --font Lora` works offline.
- [x] 4.2 Update `docs/reference.md` (new options, bundled families, how text is drawn in each mode, the license note) and verify the documented commands run as written

## 5. Web UI

- [x] 5.1 `web.py`:
  - add `font`, `line_font` and `title_fill` to `CustomizeConfig` with validation (unknown font → 422 on `font`);
  - map them in `customize_args`, with the plotter-only flags only in plotter mode;
  - add `GET /api/fonts`;
  - pass font and mode to `POST /api/layout`.

  Verify with `test_web_app.py` tests for the arguments in each mode, the font list, the 422 for an unknown font, and the layout boxes changing with the font.
- [x] 5.2 Static UI:
  - a font `<select>` in the Text section, filled from `/api/fonts`, saved and restored like other fields, triggering a preview;
  - line style and title fill selects marked plotter-only (disabled in standard mode);
  - `NUMBER_FIELDS` unaffected.

  Verify in the browser: defaults Roboto/futural/outline, switching font updates the preview, and the plotter fields are greyed out in standard mode.
- [x] 5.3 Update the web UI part of `docs/reference.md` for the new Text section fields

## 6. Integration

- [x] 6.1 Run the full test suite (`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`) and verify it passes
- [x] 6.2 Rebuild the container (`MAP2PLOTTER_BIND=0.0.0.0 docker compose up -d --build`). Export one plotter SVG (title fill `solid`) and one standard PDF with a non-default font, and verify:
  - the city outline and fill look right in the preview;
  - the PDF has no embedded font;
  - the text clears the map.
