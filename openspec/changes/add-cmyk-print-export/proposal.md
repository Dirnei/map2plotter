# Proposal

## Why

Print shops print in CMYK and many ask for CMYK data made for their press profile. The standard-mode PDF is RGB today, so the shop converts it with its own defaults. Colours can then come out flatter than expected, and black hairline roads and small type become a four-ink mix that blurs when the printing plates are slightly misaligned. The export also has no notion of a safety margin. Text dragged towards the edge can end up in the zone the shop may cut into, and nothing shows where the cut is.

## What Changes

- **CMYK PDF with the shop's ICC profile.**
  - A standard-mode PDF can be written in CMYK, converted through an ICC output profile the user supplies (for example `ISOcoated_v2_300_eci.icc`, FOGRA39 with a 300% ink limit).
  - Every colour in the PDF becomes a device CMYK value from that profile.
  - Without a profile, the PDF stays RGB as today.
- **Pure black for text and lines.**
  - Text, the divider and roads whose colour is black or a neutral dark grey are printed with the black ink only (0/0/0/K).
  - Filled areas, such as a dark background, keep the profile's rich black.
- **Profile embedded as an output intent.**
  - The CMYK PDF carries the ICC profile as its output intent, with the metadata PDF/X-4 requires.
  - The goal is that preflight tools and shops see which press condition the file was made for.
- **Profiles supplied by the user, not bundled.**
  - ICC profiles are copyrighted and differ between shops.
  - CLI: `--icc-profile <path>`.
  - Web UI: picks a profile from a `profiles/` directory (persisted as a Docker volume) and can upload one there.
- **Separate safety margin.**
  - A new safety margin setting (mm inside the cut, default 3) sits next to the bleed (CLI `--safety-margin`, web UI Print section).
  - The Print summary shows the margin measured from both the cut and the PDF edge, because shops quote either (e.g. WIRmachenDRUCK: 6 mm from the data format with 3 mm bleed).
  - Text inside the safety zone produces a warning in the preview and on PDF export. It does not block the export or move the text.
- **Cut and safety guides.**
  - A toggle in the Print section, off by default, draws the cut line and the safety line on the standard-mode preview.
  - The guides never appear in exported files.

## Capabilities

### New Capabilities
- `print-export`: The standard-mode print PDF:
  - sheet size, bleed, trim and bleed boxes;
  - RGB or CMYK colour with an ICC output profile and output intent;
  - black handling;
  - the safety margin check;
  - the print options in the CLI and the web UI Print section, including the profile directory and the cut/safety guides.

### Modified Capabilities
- `poster-web-ui`: The Compose file also persists the `profiles/` directory for ICC profiles ("Container hosts the web interface").

Several current behaviours have no spec yet: standard mode, the existing RGB PDF with bleed, and the PDF listing in the history. The `print-export` capability specifies the PDF behaviour it builds on. Bringing the older standard-mode SVG requirements up to date is out of scope.

## Impact

- **Code:**
  - `plotter.py`: PDF writer with a colour-conversion step, output intent and metadata.
  - New `color_management.py`: profile loading, RGB→CMYK conversion and black handling.
  - `poster.py`: new options.
  - `web.py`: config fields, profile list and upload endpoints, export args, safety check data.
  - `static/` (Print section, guides overlay, warnings).
- **Dependencies:** none new. Pillow (already installed via matplotlib) provides LittleCMS through `PIL.ImageCms`. It becomes an explicit dependency in `pyproject.toml`. reportlab writes the CMYK colours, and the output intent is added through its PDF object model.
- **Docker:** a new `./profiles:/app/profiles` volume in `compose.yaml`, and a `PROFILES_DIR` environment variable.
- **Docs:** README printing tips and `docs/reference.md` (new options, profiles, safety margin).
