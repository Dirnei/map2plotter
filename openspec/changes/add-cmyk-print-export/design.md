# Design

## Context

The standard-mode PDF is written by `plotter.write_standard_pdf` with reportlab. It takes a list of `Shape`s, each a fill or a stroke with one hex colour, already in sheet mm. Every colour is set with `HexColor`, so the PDF is DeviceRGB. The bleed is threaded through `PlotterSettings.bleed_mm`, the CLI (`--pdf`, `--bleed`) and the web export (`CustomizeConfig.pdf`/`bleed`, `customize_args`). The Print section in `index.html` has only the bleed field and a static hint that says "at least 5 mm inside". The editor overlay (`editor.js`) is an SVG in page mm over the preview. It already knows the text boxes (`/api/layout`) and the drag offsets.

The user's print shop (WIRmachenDRUCK) supplied `ISOcoated_v2_300_eci.icc`: FOGRA39, a 300% total ink limit, CMYK, ICC v2.4, © Heidelberg. Its sample data sheet asks for 3 mm bleed and a 6 mm safety margin measured from the data-format edge, which is 3 mm inside the cut. It does not ask for PDF/X. Pillow 12 (installed through matplotlib) loads the profile with `ImageCms`. A trial conversion of `#000000` gives 85/85/35/95, which is exactly 300%.

## Goals / Non-Goals

**Goals:**
- CMYK PDF through a user-supplied ICC profile, with the profile embedded as an output intent and with PDF/X-4 metadata.
- Pure black ink for neutral text and lines; rich black stays for fills.
- A safety margin setting, separate from the bleed, that produces warnings but never changes the file.
- Cut and safety guides in the preview behind a toggle; a profile picker with upload in the Print section.

**Non-Goals:**
- Soft-proofing (showing CMYK colours on screen). The preview stays RGB.
- Certified PDF/X validation. We write the structures PDF/X-4 requires and test them structurally, but no preflight engine ships with the project.
- CMYK SVG (SVG has no device CMYK), spot colours, overprint settings, crop marks.
- Bundling any ICC profile.
- Updating the stale standard-mode SVG specs.

## Decisions

### 1. Convert per colour with Pillow `ImageCms`, not per pixel
A poster has about 10 colours, so we convert each distinct hex colour once. The transform is sRGB (Pillow's built-in `createProfile("sRGB")`) to the profile, relative colorimetric intent, with the `BLACKPOINTCOMPENSATION` flag. We apply it to a 1×1 image and get the CMYK bytes back. Values are rounded to whole percent: shops think in percent, and the files compare deterministically.

- **Alternative: a naive formula (`K = 1 - max(rgb)`).** Rejected. It ignores dot gain and the ink limit, and it is exactly what makes colours muddy.
- **Alternative: let reportlab or the viewer convert.** Rejected. Neither does colour management.
- **Dependency:** `pillow` becomes an explicit dependency (`pillow>=10`). It is already in the lock file through matplotlib, so no new package is installed.

### 2. Black handling: K-only for neutral strokes and text, matched by L*
"Neutral" means max(R, G, B) − min(R, G, B) ≤ 6. For a neutral colour on a stroked shape or on text (the filled text shape and the divider), we print black ink only, (0, 0, 0, K). To pick K:
- convert the grey sRGB → Lab;
- tabulate the profile's K-only tone scale (L* for K = 0…100, CMYK→Lab relative colorimetric);
- map the grey's L* linearly between paper white and 100% K, the same scaling black point compensation applies (100% K alone is lighter than sRGB black, so a strict L* match would push every dark grey to K 100);
- choose the closest K.

With ISO Coated v2 300%, `#000000` → K 100, `#1A1A1A` → K 93, `#3A3A3A` → K 81, `#808080` → K 55. The table is cached per profile. Fills (background, water, parks) always use the normal transform, so a black background stays rich black, which is what printers want for large solid areas.

- **Alternative: map only exact `#000000`.** Rejected. Themes use near-blacks like `#1A1A1A` and dark greys like `#3A3A3A` for roads, which are the hairlines most at risk from plate misregistration.
- **Alternative: a K-preserving rendering intent.** Rejected. LittleCMS has one, but Pillow doesn't expose it.

### 3. `write_standard_pdf(..., cmyk=None)` takes a colour converter
`write_standard_pdf` gets an optional `cmyk` argument: a `CmykConverter` from the new module `map2plotter/color_management.py`. Its methods:
- `fill(hex)` and `line(hex)` return a CMYK tuple in percent;
- `description` and `profile_bytes` return the profile's name and raw data.

When the argument is given, the writer calls `setFillColorCMYK` or `setStrokeColorCMYK` (as 0–1 values), using `line()` for strokes and the text fill and `fill()` for area fills. Text shapes are recognised by `Shape.key == "text"`. Without a converter, the writer behaves exactly as today. Keeping colour management out of `plotter.py` keeps the renderer free of ICC logic and lets the converter be unit-tested on its own.

### 4. Output intent and PDF/X-4 metadata through reportlab's object model
reportlab has no PDF/X support, but its document objects are extendable. A trial confirmed that appending `OutputIntents` to the catalog's `__NoDefault__` key list makes it serialise. The writer will:
- add `/OutputIntents [<< /Type /OutputIntent /S /GTS_PDFX /OutputConditionIdentifier (desc) /Info (desc) /DestOutputProfile <ref> >>]`, where the profile is a Flate-compressed stream with `/N 4`;
- add `/Metadata`: an uncompressed XMP stream with `pdfxid:GTS_PDFXVersion` "PDF/X-4", `xmp:CreateDate`/`ModifyDate`, `dc:title` and `pdf:Trapped` False;
- set the document info `GTS_PDFXVersion (PDF/X-4)`, `Trapped /False` and `Title` (`<City> – map2plotter`), with the info key list extended the same way;
- write the header as PDF 1.6 (`Canvas(pdfVersion=(1, 6))`), the base version of PDF/X-4;
- remove reportlab's default text preamble (`BT /F1 12 Tf … ET`) and its unused Helvetica resource. A referenced, non-embedded font fails PDF/X even when it draws nothing. We override the canvas preamble to be empty and drop `/Font` from the page resources. A test checks that no `/Font` is left.

reportlab already writes the trailer `/ID`. The hooks rely on reportlab internals, so the reportlab version is pinned `<5` (as now), and tests parse the written PDF for each structure. If an internal changes, the tests fail loudly.

- **Alternative: post-process the PDF with pikepdf.** It's cleaner, but it adds a compiled dependency (qpdf) to the image for a handful of dictionary entries. We'll keep it in mind if the reportlab hooks prove brittle.

### 5. Profile handling: `--icc-profile` on the CLI, a profiles directory for the web UI
- **CLI:** `--icc-profile` is a path. It is validated before any download: the file exists, `ImageCms.getOpenProfile` succeeds, and `profile.xcolor_space` is CMYK. It is allowed only with `--pdf`, which already requires `--style standard`.
- **Web:** profiles live in `paths.PROFILES_DIR` (`PROFILES_DIR` env, default `profiles`).
  - `GET /api/profiles` lists the valid CMYK profiles (name and description).
  - `POST /api/profiles?name=<file>` takes the raw file as the request body (`application/octet-stream`). That way no new multipart dependency is needed. It checks:
    - the name is a plain file name ending in `.icc`/`.icm`;
    - the size is at most 10 MB;
    - the file parses as a CMYK profile, validated on a temp file first.

    Only then is the file moved into place. An existing name is overwritten (re-uploading a corrected profile). It is still a single-user tool, like the rest of the server.
  - `CustomizeConfig.icc_profile` is a file name or empty, and is validated against the listing. `customize_args` passes `--icc-profile <PROFILES_DIR>/<name>` only for PDF exports.
- **Compose:** adds `./profiles:/app/profiles`.

### 6. Safety margin is a check, computed where the boxes are known
- **CLI:** `--safety-margin` (mm, default 3, not negative) is stored in `PlotterSettings`. After layout, `_prepare` already has the final text boxes, with edits applied. A helper `safety_violations(boxes, W, H, margin)` returns `(line, distance)` pairs, and the PDF export prints one warning line per violation. Plotter and SVG exports don't check, because the margin is a print-shop concept.
- **Web:** the same check runs in the browser in `editor.js`. It uses the boxes it already draws plus the drag offsets, so the warning follows the drag live without a server round trip. Default margin 3 mm: from A4 up, the default layout keeps at least 4.2 mm (A4) to 16.8 mm (A0) clear, so the default never warns.

### 7. Guides live in the editor overlay
The overlay is already in page mm. Guides are a non-interactive `<g class="guides">` with:
- the cut rectangle `0 0 W H`;
- the safety rectangle inset by the margin;
- with a bleed, a translucent band outside the cut, drawn only up to the overlay's extent. The preview shows the sheet, so the band marks where the bleed starts and does not try to show bleed content.

The group is drawn with `vector-effect: non-scaling-stroke` and dashes, so it stays legible at any zoom. It is shown only when the toggle is on and the style is standard. It is never part of `/api/preview` or the export, so the "not exported" guarantee is structural.

### 8. Print summary text
`updatePrintSize` grows to "PDF 426 × 600 mm, trimmed to 420 × 594 mm. Text stays 3 mm inside the cut (6 mm from the PDF edge)." The static "at least 5 mm" hint is removed in favour of the live numbers. The meta line in the section summary becomes e.g. "3 mm bleed, CMYK".

## Risks / Trade-offs

- **PDF/X-4 conformance is unverified by a real preflight.** We test the required structures (output intent, metadata, version, no RGB, no fonts). The shop's upload check (or Acrobat Preflight) is the real judge. Mitigation: the README says the file is built for PDF/X-4, and the shop's check is final.
- **reportlab internals (`__NoDefault__`, preamble).** These could change in a minor release. Mitigation: version pin `<5` and structural tests that fail loudly.
- **K matching by L* only.** Neutral greys printed K-only can look slightly cooler or warmer than the profile's four-ink grey. That is accepted print practice for text and line art.
- **sRGB assumption.** Theme colours are hex values without a profile, and sRGB is the only sensible reading. Documented.
- **Profile licensing.** We never ship profiles; users bring their shop's file. The upload stores it locally only.
- **Upload endpoint writes to disk.** Mitigated by the name whitelist (plain `.icc`/`.icm` names), the size limit and validation before the file is moved into place. The server is bound to loopback by default.

## Migration Plan

Additive. Without a profile, exports are byte-for-byte the same in structure as today, apart from the PDF 1.6 header and the removed font preamble, which also applies to RGB PDFs. Existing `compose.yaml` files without the profiles volume still work; uploaded profiles then just live inside the container until it is recreated.

## Open Questions

None. Settled during design: the CLI also resolves a bare `--icc-profile` file name in the profiles directory when no such file exists as given, which is convenient in Docker (`docker compose run … --icc-profile ISOcoated_v2_300_eci.icc`).
