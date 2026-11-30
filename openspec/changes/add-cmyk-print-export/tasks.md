## 1. Colour management

- [x] 1.1 Add `pillow>=10` as an explicit dependency in `pyproject.toml`; regenerate `uv.lock` and `requirements.txt`
- [x] 1.2 Add `paths.PROFILES_DIR` (`PROFILES_DIR` env, default `profiles`)
- [x] 1.3 New `src/map2plotter/color_management.py`:
  - `ProfileError`;
  - `load_profile(path)`: validates that the file exists, parses, and is CMYK, and returns description + bytes;
  - `resolve_profile(arg)`: tries the path as given, then a bare name in `PROFILES_DIR`;
  - `list_profiles(dir)`: only CMYK `.icc`/`.icm` files.
- [x] 1.4 `CmykConverter`:
  - sRGB→profile transform, relative colorimetric with black point compensation;
  - `fill(hex)` → CMYK percent tuple, cached per colour;
  - `line(hex)`: K-only for neutral greys (max−min ≤ 6), with K matched by L* through a cached CMYK→Lab K table; otherwise same as `fill`.
- [x] 1.5 Tests in `test/test_color_management.py`:
  - neutral detection, resolve and listing rules, and errors for a missing file, a non-ICC file and an RGB profile, using Pillow's built-in sRGB profile saved to a temp file;
  - conversion tests against a real CMYK profile taken from `MAP2PLOTTER_TEST_ICC`, skipped when it is unset: `#000000` fill ≤ 300% on ISO Coated v2 300, black line = 0/0/0/100, `#3A3A3A` line K-only with K < 100.

## 2. PDF writer

- [x] 2.1 `write_standard_pdf(..., cmyk=None, title=None)`:
  - write PDF 1.6;
  - remove reportlab's default font preamble and the unused `/Font` resource (for RGB PDFs too);
  - with a converter, set fills with `fill()` and strokes and text shapes with `line()` via `setFillColorCMYK`/`setStrokeColorCMYK`.
- [x] 2.2 With a converter, add:
  - `/OutputIntents` (GTS_PDFX, the profile stream with `/N 4`, Flate-compressed, `OutputConditionIdentifier` and `Info` from the description);
  - an XMP `/Metadata` stream (pdfxid PDF/X-4, dates, title, Trapped);
  - info entries `GTS_PDFXVersion`, `Trapped /False` and `Title`.
- [x] 2.3 Tests in `test/test_plotter_svg.py` with a stub converter (no ICC needed):
  - no `rg`/`RG` operators, only `k`/`K`;
  - the text uses the converter's line colour;
  - the output intent and metadata are present, and the profile bytes round-trip;
  - no `/Font`, and the header is `%PDF-1.6`;
  - an RGB PDF has no `/OutputIntents` and no `/Font`.

## 3. Safety margin

- [x] 3.1 Add `PlotterSettings.safety_mm` (default 3); add `safety_violations(boxes, W, H, margin)` in `plotter.py`, returning `(line key, distance mm)`
- [x] 3.2 After layout in the PDF export path, print one warning per violation (line name, distance, margin); the file is still written
- [x] 3.3 Tests:
  - the violation helper on edge cases (exactly at the margin, negative distance);
  - no warnings for A4–A0 default layouts;
  - a dragged text edit produces a warning, and the PDF is still written.

## 4. CLI

- [x] 4.1 `poster.py`:
  - `--icc-profile` (resolved and validated before any download; only with `--pdf`);
  - `--safety-margin` (≥ 0);
  - pass the converter and the poster title to `write_standard_pdf`;
  - update the help and examples.
- [x] 4.2 `test/test_cli.py`:
  - profile without `--pdf` errors;
  - a missing profile errors before download;
  - an RGB profile errors;
  - a bare name resolves from `PROFILES_DIR`;
  - a negative safety margin errors;
  - a CMYK export end to end using a stub/monkeypatched converter.

## 5. Web server

- [x] 5.1 `CustomizeConfig`:
  - add `icc_profile` (blank → none) and `safety_margin` (default 3);
  - validation: the profile must be in `list_profiles(PROFILES_DIR)`, plain names only; the margin must be ≥ 0;
  - `customize_args`: add `--icc-profile <dir>/<name>` and `--safety-margin` (non-default only) for PDF exports only.
- [x] 5.2 Profile endpoints:
  - `GET /api/profiles` → `[{name, description}]`;
  - `POST /api/profiles?name=` with a raw body: check the name, the 10 MB limit and the CMYK profile on a temp file, then move it into place; return the new list.
- [x] 5.3 Have `/api/layout` (or the load response) supply what the editor needs for the safety check; the boxes are already returned, so this only confirms that nothing is missing.
- [x] 5.4 `test/test_web_app.py`:
  - listing filters RGB and non-ICC files;
  - an upload stores the file and lists it; bad, oversize or traversal names get a 4xx and nothing is stored;
  - export args contain `--icc-profile` only for PDF; an unknown profile returns 422;
  - the safety margin is validated and passed.

## 6. Web interface

- [x] 6.1 Print section in `index.html`:
  - a safety margin field;
  - a Colour profile select ("RGB (no conversion)" plus the profiles) with an Upload button and a hidden file input;
  - a "Show cut and safety lines" toggle;
  - remove the static "5 mm" hint.
- [x] 6.2 `app.js`:
  - load the profiles at startup;
  - upload the file as a raw body and select it;
  - save the new fields;
  - the `updatePrintSize` summary shows the PDF and trimmed size, the margin from the cut and from the PDF edge, and the meta "3 mm bleed, CMYK".
- [x] 6.3 `editor.js`:
  - a guides group (cut and safety rectangles, bleed band; non-scaling dashed strokes), shown only with the toggle on in standard mode, updated on bleed/margin input;
  - safety marks on text boxes inside the zone, with a message, updated while dragging; none in plotter mode.
- [x] 6.4 `style.css` for the guides, the marked text boxes and the warning message
- [x] 6.5 Check in the browser:
  - the guides toggle and their position at A2 with a 3 mm margin;
  - the drag warning;
  - the profile upload and selection;
  - a CMYK export downloads and has no RGB operators.

## 7. Docker, docs, verification

- [x] 7.1 `compose.yaml`: add `./profiles:/app/profiles`; add the README Get started snippet volume line; add `profiles/` to `.gitignore`
- [x] 7.2 Docs:
  - README printing tips: CMYK with the shop's profile, safety margin, guides;
  - `docs/reference.md`: `--icc-profile`, `--safety-margin`, the profiles directory, black handling, and that the PDF is built for PDF/X-4 but the shop's check is final.
- [x] 7.3 Run the full test suite; rebuild with `MAP2PLOTTER_BIND=0.0.0.0 docker compose up -d --build` and check the container; export a CMYK A2 PDF with `ISOcoated_v2_300_eci.icc` and inspect its colours, output intent and boxes
