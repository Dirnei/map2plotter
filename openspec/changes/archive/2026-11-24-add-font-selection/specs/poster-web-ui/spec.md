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
- pen width, hatch spacing, water and parks fill mode (`hatch` or `concentric`), water and parks line spacing, water outline

Defaults SHALL match the CLI defaults. The page SHALL NOT offer a choice of output resolution. Plotter-only inputs SHALL be greyed out in standard mode.

#### Scenario: Defaults match CLI
- **WHEN** the page is opened
- **THEN** the theme is `terracotta`, the distance is 18000, the width is 300 mm, the height is 400 mm, the pen width is 0.3, both fill modes are `hatch`, the water outline is off, the font is Roboto, the line style is `futural` and the title fill is `outline`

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
