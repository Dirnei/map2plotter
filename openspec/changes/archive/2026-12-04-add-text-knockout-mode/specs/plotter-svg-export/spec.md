# Spec Delta

## MODIFIED Requirements

### Requirement: Single-stroke typography
The city name, the country, the coordinates, the divider line and the OpenStreetMap attribution SHALL be drawn as stroked paths. The city name SHALL be drawn as the stroked outlines of the chosen font's letters, with the fill set by `--title-fill`. The country, the coordinates and the attribution SHALL be drawn with a single-line (stroke) font, chosen with `--line-font`. Their relative placement and scaling SHALL match the existing poster layout. The map SHALL be knocked out, with no strokes, within the text block region so that text is not overdrawn. The text block region SHALL be the knockout area of the chosen `--text-knockout` mode (`box` or `halo`), measured from the fonts that draw each line. City name formatting rules (letter spacing and uppercase for Latin scripts) SHALL be preserved. Characters that the font drawing a line cannot render SHALL be skipped with a printed warning, not fail the run.

#### Scenario: Text drawn as paths
- **WHEN** a plotter SVG is generated for Paris
- **THEN** the outlined "P  A  R  I  S", "FRANCE", the coordinates and "© OpenStreetMap contributors" appear as stroked paths in the text layer

#### Scenario: Map cleared behind text
- **WHEN** a plotter SVG is generated
- **THEN** no road or hatch stroke intersects the text block region

#### Scenario: Halo text block
- **WHEN** a plotter SVG is generated with `--text-knockout halo`
- **THEN** the text block region follows the letters and lines, and roads or hatching are drawn in the gaps of the bounding box farther than the padding from the text

#### Scenario: Unsupported glyphs
- **WHEN** the display city contains characters outside the chosen font (e.g. Japanese)
- **THEN** a warning is printed, unsupported characters are omitted and the SVG is still written
