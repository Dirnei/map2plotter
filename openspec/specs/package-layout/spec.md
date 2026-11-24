# package-layout Specification

## Purpose

Defines how the map poster generator is started as a Python package, and makes sure its built-in data is found no matter which directory it is run from.

## Requirements

### Requirement: Package commands
The project SHALL be a Python package named `map2plotter` that provides two commands once the project is installed into an environment, for example with `uv sync`:
- `map2plotter`: the poster CLI, with all existing options and defaults.
- `map2plotter-web`: the web interface.

Running `python -m map2plotter` SHALL behave exactly like `map2plotter`. Installing the project SHALL NOT install a `maptoposter` package or `maptoposter` / `maptoposter-web` commands, so that it can be installed next to other projects that use those names.

#### Scenario: CLI command
- **WHEN** the user runs `uv run map2plotter -c Paris -C France -t noir` in a clone
- **THEN** a Paris poster with the noir theme is written to `posters/`

#### Scenario: Module invocation
- **WHEN** the user runs `python -m map2plotter --help` in the project environment
- **THEN** the same help as `map2plotter --help` is printed, and it names the program `map2plotter`

#### Scenario: No old names installed
- **WHEN** the project is installed into an empty environment
- **THEN** the environment contains neither a `maptoposter` command nor an importable `maptoposter` package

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
