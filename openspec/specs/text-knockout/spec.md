# text-knockout Specification

## Purpose

Defines how the map is kept clear behind the poster text (city name, country, coordinates, divider and credit line), the knockout modes the user can choose and which output styles allow each mode.

## Requirements

### Requirement: Text knockout mode option
The CLI SHALL accept `--text-knockout` with `box` (default), `halo` or `none`, selecting the area behind the text where no map (roads, water, parks) is drawn. Any other value SHALL be rejected. The mode SHALL apply to all text lines and the divider together.

#### Scenario: Default is box
- **WHEN** a poster is generated without `--text-knockout`
- **THEN** the output is the same as with `--text-knockout box`

#### Scenario: Unknown mode rejected
- **WHEN** the CLI is run with `--text-knockout blur`
- **THEN** it exits with an error naming the allowed modes

### Requirement: Box knockout
In `box` mode, the map SHALL be cleared within the bounding box of each text line and of the divider, grown by the knockout padding with square corners. The padding SHALL be the larger of 2 mm and three pen widths.

#### Scenario: Rectangle behind the title
- **WHEN** a standard SVG is generated with `--text-knockout box`
- **THEN** no road, water or park shape lies inside the padded bounding box of the city name

### Requirement: Halo knockout
In `halo` mode, the map SHALL be cleared within the knockout padding around the drawn text itself: the letter shapes of font-drawn text, the strokes of single-line text and the divider line, with rounded corners. The map SHALL still be drawn in parts of a line's bounding box that are farther than the padding from the text, except in enclosed gaps smaller than the padding squared (such as letter counters), which SHALL stay clear.

#### Scenario: Map follows the letters
- **WHEN** a standard SVG is generated with `--text-knockout halo`
- **THEN** no map shape lies within the padding of any letter, and map shapes do appear inside the city name's padded bounding box away from the letters

#### Scenario: Halo in plotter mode
- **WHEN** a plotter SVG is generated with `--text-knockout halo`
- **THEN** no road or hatch stroke comes within the padding of any text stroke

#### Scenario: No map specks inside letters
- **WHEN** the halo leaves an enclosed gap smaller than the padding squared, such as inside the counter of "P"
- **THEN** no map is drawn in that gap

### Requirement: No knockout
In `none` mode, the text SHALL NOT clear the map; the map SHALL be drawn under the text as if there were no text. Erase regions from the editor SHALL still clear the map.

#### Scenario: Map under the text
- **WHEN** a standard SVG is generated with `--text-knockout none`
- **THEN** the map layers are the same as for a poster whose text lines are all hidden

#### Scenario: Erase region kept
- **WHEN** a standard SVG is generated with `--text-knockout none` and an erase region
- **THEN** no map shape lies inside the erase region

### Requirement: No knockout only in standard mode
`none` SHALL only be allowed in standard mode. With `--style plotter`, `--text-knockout none` SHALL be rejected with an error before any map data is downloaded.

#### Scenario: Plotter rejects none
- **WHEN** the CLI is run with `--style plotter --text-knockout none`
- **THEN** it exits with an error saying `none` is only available in standard mode
