# Spec Delta

## MODIFIED Requirements

### Requirement: Configuration form covers all plotter options
The page SHALL provide inputs for every poster option of the `map2plotter` CLI, split across the two steps.

**Location**:
- city and country (both required)
- latitude and longitude (optional, but both must be set together)
- distance
- width and height in mm
- OpenStreetMap server

**Customize**:
- pen colours, starting from a theme, or all themes (for export)
- country label
- display city and display country
- font family, chosen from the bundled families
- small-text line style and city title fill (plotter mode only)
- text background (text knockout mode)
- pen width, hatch spacing, water and parks fill mode (`hatch` or `concentric`), water and parks line spacing, water outline

Defaults SHALL match the CLI defaults. The page SHALL NOT offer a choice of output resolution. Plotter-only inputs SHALL be greyed out in standard mode.

#### Scenario: Defaults match CLI
- **WHEN** the page is opened
- **THEN** the theme is `terracotta`, the distance is 18000, the width is 300 mm, the height is 400 mm, the pen width is 0.3, both fill modes are `hatch`, the water outline is off, the font is Roboto, the line style is `futural`, the title fill is `outline` and the text background is `box`

#### Scenario: No print options
- **WHEN** a map is loaded and Customize is shown
- **THEN** there is no resolution or DPI input

#### Scenario: Font choice in the Text section
- **WHEN** a map is loaded and Customize is shown
- **THEN** the Text section offers a font dropdown listing every bundled family, and changing it updates the preview

#### Scenario: Plotter text options greyed out in standard mode
- **WHEN** the mode is switched to Standard
- **THEN** the line style and title fill inputs are disabled, while the font dropdown stays enabled

#### Scenario: Unknown font rejected by the server
- **WHEN** a preview or export request names a font that is not bundled
- **THEN** the server rejects it with a validation error for the font field

#### Scenario: Text background choices per mode
- **WHEN** the mode is Standard
- **THEN** the text background select offers `box`, `halo` and `none`; in Plotter mode it offers only `box` and `halo`

#### Scenario: None reset when switching to plotter
- **WHEN** the text background is `none` and the mode is switched to Plotter
- **THEN** the text background becomes `box` and the preview updates

### Requirement: Server-side validation of plotter settings
The server SHALL validate a submitted configuration before running anything, and SHALL reject invalid input with an error message per field. The rules are:
- city and country are required
- latitude and longitude must be set together, and must be parseable by the CLI's coordinate parser
- numeric values must be greater than 0
- the theme must exist
- the hatch spacing, water spacing and parks spacing must each not be less than the pen width
- fill modes must be `hatch` or `concentric`
- the text knockout mode must be `box`, `halo` or `none`, and `none` only with the standard style
- colour overrides must use pen colour keys and six-digit hex colours
- the edit list must be valid

Customize previews and exports SHALL be rejected when no location has been loaded in the current session. Fields that older pages may still send (`mode`, `format`, `dpi`, `font_family`) SHALL be ignored.

#### Scenario: Missing city
- **WHEN** a load request is submitted without a city
- **THEN** the server responds with a validation error naming the city field, and no process is started

#### Scenario: Invalid hatch spacing
- **WHEN** the pen width is 0.5 and the hatch spacing is 0.2
- **THEN** the server responds with a validation error naming the hatch spacing field

#### Scenario: Invalid per-area spacing
- **WHEN** the pen width is 0.5 and the water spacing is 0.3
- **THEN** the server responds with a validation error naming the water spacing field

#### Scenario: Invalid edit list
- **WHEN** a preview request contains an edit list with an unknown layer name
- **THEN** the server responds with a validation error for the edits, and no process is started

#### Scenario: Preview before load
- **WHEN** a preview is requested before any location was loaded
- **THEN** the server rejects it with an error saying the map must be loaded first

#### Scenario: Old print fields ignored
- **WHEN** an export request contains `"format": "png", "dpi": 300`
- **THEN** the export runs as a plotter SVG export and the executed command contains neither `--format` nor `--dpi`

#### Scenario: None rejected with plotter style
- **WHEN** a preview request has the plotter style and the text knockout `none`
- **THEN** the server responds with a validation error for the text knockout field, and no process is started

#### Scenario: Knockout passed to the CLI
- **WHEN** an export request has the standard style and the text knockout `halo`
- **THEN** the executed command contains `--text-knockout halo`
