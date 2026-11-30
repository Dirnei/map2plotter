## ADDED Requirements

### Requirement: Print PDF with bleed
With `--style standard --pdf` (or an `--output` ending in `.pdf`), the CLI SHALL write a one-page vector PDF. The page (MediaBox and BleedBox) SHALL be the sheet size plus the bleed on every side. The TrimBox SHALL be the sheet itself. `--bleed` sets the bleed in mm (default 3, not negative). The map and the background SHALL run to the page edge, and the text SHALL stay placed on the sheet. The PDF SHALL NOT contain crop marks, embedded fonts or raster images. Text SHALL be filled paths.

#### Scenario: A2 with default bleed
- **WHEN** the user exports a standard PDF with `-W 420 -H 594`
- **THEN** the MediaBox is 426 × 600 mm and the TrimBox spans 3 to 423 mm horizontally and 3 to 597 mm vertically

#### Scenario: No bleed
- **WHEN** the user passes `--bleed 0`
- **THEN** MediaBox and TrimBox are both the sheet size

#### Scenario: PDF needs standard style
- **WHEN** the user passes `--pdf` with `--style plotter`
- **THEN** the tool prints an error and exits with a non-zero status without writing a file

### Requirement: CMYK conversion with an ICC output profile
The CLI SHALL accept `--icc-profile <path>` for a standard-mode PDF, pointing to an ICC output profile with a CMYK data colour space. With a profile, every colour in the PDF SHALL be DeviceCMYK, converted from sRGB through the profile (relative colorimetric, black point compensation), and the PDF SHALL contain no RGB colour. Without a profile, the PDF SHALL stay RGB. The option SHALL be rejected for SVG output.

#### Scenario: CMYK PDF
- **WHEN** the user exports a standard PDF with `--icc-profile ISOcoated_v2_300_eci.icc`
- **THEN** every fill and stroke colour in the page content is a CMYK colour, and none is RGB

#### Scenario: Colour matches the profile
- **WHEN** the theme's water colour is `#4682B4` and the profile is ISO Coated v2 300%
- **THEN** the water is filled with the CMYK value that the profile's sRGB to CMYK transform (relative colorimetric, black point compensation) gives for `#4682B4`, rounded to whole percent

#### Scenario: Ink limit respected
- **WHEN** a filled area is black (`#000000`) and the profile has a 300% ink limit
- **THEN** the sum of its C, M, Y and K percentages is at most 300

#### Scenario: Bare name from the profiles directory
- **WHEN** the user passes `--icc-profile ISOcoated_v2_300_eci.icc`, no such file exists in the working directory, and the profiles directory contains it
- **THEN** the profile from the profiles directory is used

#### Scenario: Missing or wrong profile
- **WHEN** the path does not exist, cannot be read as an ICC profile, or names an RGB profile
- **THEN** the tool prints an error naming the file and the problem, and exits with a non-zero status without downloading map data

#### Scenario: Profile without PDF
- **WHEN** the user passes `--icc-profile` without `--pdf`
- **THEN** the tool prints an error that the profile applies to PDF output only and exits with a non-zero status

### Requirement: Black-only text and lines
In a CMYK PDF, lines and text in a neutral grey (R, G and B within 6 of 255) SHALL use the black ink only, with K taken from the profile's K-only tone scale to match the grey's lightness scaled between paper white and 100% K. Filled areas SHALL keep the profile's conversion (rich black). Other colours SHALL be converted normally.

#### Scenario: Black text
- **WHEN** the text colour is `#000000` in a CMYK PDF
- **THEN** the letters and the divider are filled or stroked with C 0, M 0, Y 0, K 100

#### Scenario: Dark grey road
- **WHEN** residential roads are `#3A3A3A`
- **THEN** they are stroked with C = M = Y = 0 and a K below 100 that matches the lightness of `#3A3A3A`

#### Scenario: Dark background stays rich
- **WHEN** the background colour is `#000000`
- **THEN** the background fill uses the profile's rich black, with more than one ink above 0

#### Scenario: Coloured text
- **WHEN** the text colour is `#C0392B`
- **THEN** the text uses the profile's four-ink conversion of that colour

### Requirement: Output intent
A CMYK PDF SHALL embed the ICC profile as its output intent (subtype `GTS_PDFX`), with an output condition identifier taken from the profile's description. It SHALL carry the document metadata PDF/X-4 requires: the PDF/X version in the document info and in XMP metadata, a title, a creation and modification date, `Trapped` set to `False`, and a file identifier. RGB PDFs SHALL NOT have an output intent.

#### Scenario: Profile embedded
- **WHEN** a CMYK PDF is exported with ISO Coated v2 300%
- **THEN** the document catalog has one `/OutputIntents` entry of subtype `/GTS_PDFX`, whose `/DestOutputProfile` stream holds the bytes of the given profile and whose `/OutputConditionIdentifier` names it

#### Scenario: PDF/X metadata
- **WHEN** a CMYK PDF is exported
- **THEN** its document info has `GTS_PDFXVersion` `PDF/X-4`, `Trapped` `/False` and a title, its XMP metadata states `pdfxid:GTS_PDFXVersion` `PDF/X-4`, and its trailer has an `/ID`

#### Scenario: RGB PDF unchanged
- **WHEN** a PDF is exported without a profile
- **THEN** it has no `/OutputIntents`

### Requirement: Safety margin
The CLI SHALL accept `--safety-margin` in mm (default 3, not negative), measured inside the cut. When any text line's box lies closer to the sheet edge than the safety margin, a PDF export SHALL print a warning naming the line and its distance from the cut, and SHALL still write the file. The safety margin SHALL NOT move or resize text, and SHALL NOT change the file.

#### Scenario: Text inside the safety zone
- **WHEN** the city name was dragged to 1.5 mm from the bottom edge and the safety margin is 3 mm
- **THEN** the export prints a warning that the city name is 1.5 mm from the cut, inside the 3 mm safety margin, and the PDF is written

#### Scenario: Default layout is clear
- **WHEN** an A4, A3, A2, A1 or A0 standard poster is exported with the default layout and a 3 mm safety margin
- **THEN** no safety warning is printed

### Requirement: Print section in the web interface
In standard mode the Print section SHALL offer:
- the bleed on each side;
- the safety margin inside the cut (default 3 mm);
- a colour profile choice of "RGB (no conversion)" or an ICC profile from the profiles directory, with an action to upload one;
- a "Show cut and safety lines" toggle, off by default.

Its summary SHALL state the PDF size, the trimmed size and the safety margin from both the cut and the PDF edge. The server SHALL validate these fields and pass them to the CLI.

#### Scenario: Print summary
- **WHEN** the sheet is 420 × 594 mm, the bleed is 3 mm and the safety margin is 3 mm
- **THEN** the summary reads that the PDF is 426 × 600 mm, trimmed to 420 × 594 mm, and that text stays 3 mm inside the cut (6 mm from the PDF edge)

#### Scenario: Profile chosen
- **WHEN** the user selects `ISOcoated_v2_300_eci.icc` and exports a PDF
- **THEN** the CLI runs with `--icc-profile` pointing at that file in the profiles directory, and the PDF is CMYK

#### Scenario: Upload a profile
- **WHEN** the user uploads a valid CMYK `.icc` file
- **THEN** it is stored in the profiles directory, appears in the profile list and is selected

#### Scenario: Invalid upload rejected
- **WHEN** the user uploads a file that is not a CMYK ICC profile, or one larger than 10 MB
- **THEN** the server responds with an error message, stores nothing, and the list is unchanged

#### Scenario: Unknown profile rejected
- **WHEN** an export request names a profile that is not in the profiles directory, or a name with path separators
- **THEN** the server responds with a validation error and no job starts

### Requirement: Cut and safety guides in the preview
When **Show cut and safety lines** is on in standard mode, the preview SHALL draw the cut line (the sheet edge) and the safety line (the safety margin inside the cut). With a bleed, the preview SHALL also show the bleed area outside the cut. The guides SHALL be drawn in the editor overlay only, never in preview renders or exported files. They SHALL update when the bleed or safety margin changes, without a new preview render.

#### Scenario: Guides on
- **WHEN** the user turns on the toggle with a 3 mm safety margin
- **THEN** a line is drawn at the sheet edge and a second line 3 mm inside it

#### Scenario: Guides off by default
- **WHEN** the user opens the page
- **THEN** no guides are drawn

#### Scenario: Not exported
- **WHEN** guides are on and the user exports SVG or PDF
- **THEN** the exported file contains no guide lines

### Requirement: Safety warning in the editor
In standard mode, the editor SHALL mark every text line whose box lies inside the safety zone, whether or not the guides are shown, and SHALL show a short message naming the line and its distance from the cut. The mark SHALL update while a text line is dragged.

#### Scenario: Dragging into the zone
- **WHEN** the user drags the country line to 2 mm from the left edge with a 3 mm safety margin
- **THEN** the country line is marked and a message says it is 2 mm from the cut, inside the 3 mm safety margin

#### Scenario: Plotter mode
- **WHEN** the mode is plotter
- **THEN** no safety marks or messages are shown

### Requirement: Profiles directory
ICC profiles for the web interface SHALL live in a profiles directory, `profiles/` by default, overridable with the `PROFILES_DIR` environment variable. The server SHALL list only `.icc` and `.icm` files whose data colour space is CMYK. The server SHALL accept profile names only as plain file names inside that directory. No ICC profile SHALL be bundled with the package.

#### Scenario: Listing
- **WHEN** `profiles/` holds `ISOcoated_v2_300_eci.icc`, an RGB profile `sRGB.icc` and `notes.txt`
- **THEN** the profile list contains `ISOcoated_v2_300_eci.icc` only, with its description

#### Scenario: Empty directory
- **WHEN** no profiles exist
- **THEN** only "RGB (no conversion)" is offered, with a hint how to add the print shop's profile
