# poster-fonts Specification

## Purpose
Lets the user choose the typeface of the poster text and defines how each text line is drawn from that font in standard mode (filled letters) and plotter mode (outlined title, single-line small text).

## Requirements

### Requirement: Bundled font families
The package SHALL ship a fixed set of font families, each with a Regular and, where the family has one, a Bold weight. The set SHALL include Roboto, Montserrat, Josefin Sans, Raleway, Playfair Display, Lora, Cormorant Garamond, Bebas Neue and Space Mono. Fonts SHALL be read from the package only; no font SHALL be downloaded at runtime.

#### Scenario: Fonts available offline
- **WHEN** the user renders a poster with `--cache-only` and `--font Lora`
- **THEN** the poster is written using Lora, and no network request is made for fonts

#### Scenario: Family without bold
- **WHEN** the user picks Bebas Neue, which has only one weight
- **THEN** the city title uses the Regular weight and the run succeeds

### Requirement: Choose the font family
The CLI SHALL accept `--font FAMILY` with a bundled family name, matched case-insensitively, defaulting to `Roboto`. An unknown family SHALL be rejected with an error that lists the available families, before any download. `--list-fonts` SHALL print the bundled families and exit.

#### Scenario: Font selected
- **WHEN** the user runs with `--font montserrat`
- **THEN** the poster text that uses the chosen font is drawn in Montserrat

#### Scenario: Unknown font rejected
- **WHEN** the user runs with `--font Comic`
- **THEN** the tool prints an error naming the available families and exits with a non-zero status without downloading map data

#### Scenario: List fonts
- **WHEN** the user runs `map2plotter --list-fonts`
- **THEN** every bundled family is printed and the command exits successfully

### Requirement: Standard-mode text uses the chosen font
In standard mode (SVG and PDF), the city name SHALL be drawn in the Bold weight and the country, coordinates and attribution in the Regular weight of the chosen family. Each line SHALL be a filled shape of the letter outlines, with counters (such as the hole in "O") left open, in the theme's text colour. The divider SHALL stay a line. Text SHALL be paths, not `<text>` elements or embedded fonts.

#### Scenario: Filled letters in SVG
- **WHEN** a standard-mode SVG is generated
- **THEN** the text group is filled with the text colour, has no stroke on the letters, and contains no `<text>` or `<font>` element

#### Scenario: Counters open
- **WHEN** the city name contains an "O"
- **THEN** the inside of the "O" shows the background, not the text colour

#### Scenario: PDF text as paths
- **WHEN** a standard-mode PDF is exported
- **THEN** the PDF contains no embedded font, and the text appears as filled paths

### Requirement: Outlined plotter title
In plotter mode, the city name SHALL be drawn as the outlines of the chosen family's Bold letters: every outer edge and every counter edge as a closed stroke. All strokes SHALL stay single pen strokes in the text layer.

#### Scenario: Outer and inner edges
- **WHEN** a plotter SVG is generated for a city whose name contains an "O"
- **THEN** the "O" is drawn as two closed strokes, one for the outer edge and one for the counter

### Requirement: Plotter title fill
The CLI SHALL accept `--title-fill` with `outline` (default), `hatch` or `solid`, for the plotter city title. `outline` draws only the letter edges. `hatch` adds parallel lines at the hatch spacing inside each letter. `solid` adds closed contours one pen width apart until the letter is covered. Fill lines SHALL stay inside the letters and out of counters. In standard mode the option SHALL have no effect.

#### Scenario: Hatched title
- **WHEN** the user passes `--title-fill hatch --hatch-spacing 1`
- **THEN** each city letter contains parallel lines 1 mm apart, clipped to the letter

#### Scenario: Solid title
- **WHEN** the user passes `--title-fill solid --pen-width 0.3`
- **THEN** each city letter is covered by nested contours no more than 0.3 mm apart

#### Scenario: Invalid fill rejected
- **WHEN** the user passes `--title-fill dots`
- **THEN** the tool prints an error and exits with a non-zero status

### Requirement: Single-line style for small plotter text
In plotter mode, the country, coordinates and attribution SHALL be drawn as single-line strokes with the Hershey style given by `--line-font`. The choices SHALL be `futural` (default), `futuram`, `rowmans`, `rowmand`, `timesr`, `scripts` and `gothiceng`. Any other value SHALL be rejected. In standard mode the option SHALL have no effect.

#### Scenario: Default line style
- **WHEN** a plotter SVG is generated without `--line-font`
- **THEN** the country, coordinates and attribution are drawn with the `futural` single-line font, as before this change

#### Scenario: Serif line style
- **WHEN** the user passes `--line-font rowmans`
- **THEN** the small text lines are drawn with the `rowmans` single-line font

#### Scenario: Invalid line style rejected
- **WHEN** the user passes `--line-font arial`
- **THEN** the tool prints an error and exits with a non-zero status

### Requirement: Layout measured from the drawing font
Each text line SHALL keep its current anchor position and size, and SHALL still be scaled down to fit 90% of the page width. Its bounding box SHALL be measured from the font that draws it. The map cut-out around the text and the editor's text boxes SHALL use these measured boxes.

#### Scenario: Wide font shrinks to fit
- **WHEN** a long city name in a wide font would exceed 90% of the page width
- **THEN** the title is scaled down so its width is at most 90% of the page width

#### Scenario: Map cleared around real letters
- **WHEN** a poster is generated with any bundled font
- **THEN** no map stroke or fill crosses the measured text box of any line

#### Scenario: Editor boxes match
- **WHEN** the editor requests the text boxes for a loaded map with `--font Playfair Display`
- **THEN** the returned box of the city line matches the extent of the drawn Playfair Display title

### Requirement: Characters missing from the font
Characters that the font drawing a line cannot render SHALL be left out with a printed warning; the run SHALL NOT fail. Accented Latin letters SHALL be drawn when the font has them.

#### Scenario: Umlaut drawn
- **WHEN** the city is "München" with the default font
- **THEN** the title contains the "Ü" letter shape

#### Scenario: Unsupported script
- **WHEN** the display city is written in Japanese
- **THEN** a warning is printed, the missing characters are omitted and the poster is still written
