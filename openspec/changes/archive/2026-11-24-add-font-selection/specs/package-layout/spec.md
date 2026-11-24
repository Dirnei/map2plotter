# Spec Delta

## RENAMED Requirements

- FROM: `### Requirement: Bundled data without fonts`
- TO: `### Requirement: Bundled data and fonts`

## MODIFIED Requirements

### Requirement: Bundled data and fonts
The built-in themes, the bundled font families with their license files, and the web interface's static files SHALL be part of the package. They SHALL be found relative to the package, not to the current working directory. The package SHALL NOT download any font files: poster text uses only the bundled fonts and the single-line pen fonts of the plotter renderer. Map data SHALL still be cached in `cache` in the current working directory, or in `CACHE_DIR` when that is set. Posters without `--output` SHALL still be written to `posters` in the current working directory.

#### Scenario: Themes from another directory
- **WHEN** the user runs `map2plotter --list-themes` in a directory that has no `themes/` folder
- **THEN** all built-in themes are listed

#### Scenario: Text without font files
- **WHEN** the user renders a poster in a directory that has no `fonts/` folder, with no network access other than the map data
- **THEN** the poster text is drawn with the bundled fonts, and no font file is downloaded

#### Scenario: Font licenses shipped
- **WHEN** the project is built as a wheel
- **THEN** the wheel contains every bundled font file and the license file of its family
