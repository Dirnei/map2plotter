# Tasks

## 1. Knockout geometry

- [x] 1.1 Add `KNOCKOUT_MODES = ("box", "halo", "none")` and `PlotterSettings.text_knockout = "box"` in `plotter.py`; `text_options(settings)` passes it on and `layout_text` builds the knockout per mode as in design.md (box unchanged, halo from glyphs and padded strokes with round joins, none empty). Verify with the existing plotter tests passing unchanged.
- [x] 1.2 Tests in `test/test_plotter_svg.py`: `box` gives the same knockout as before; `halo` lies inside the box knockout, keeps the padding around every letter and stroke, and leaves part of the city name's box free; `none` is empty; in a standard render with `none` the map layers equal those with all text hidden, and an erase region still cuts; a plotter render with `halo` has no road or hatch stroke within the padding of the text. Verify with `pytest test/test_plotter_svg.py`.

## 2. CLI

- [x] 2.1 Add `--text-knockout {box,halo,none}` (default `box`) to `poster.py`, pass it into `PlotterSettings`, and reject `--style plotter --text-knockout none` with an error before any download. Verify with `map2plotter --help` listing the option.
- [x] 2.2 Tests in `test/test_cli.py`: the flag reaches the settings, an unknown value is rejected, and plotter + none exits with an error naming standard mode. Verify with `pytest test/test_cli.py`.
- [x] 2.3 Document the option in the CLI help examples/option list in `poster.py`, `docs/reference.md` and the README option list. Verify the documented command runs.

## 3. Web UI

- [x] 3.1 `web.py`: `CustomizeConfig.text_knockout = "box"` (blank to `box`); `text_option_errors` rejects unknown modes and `none` with the plotter style; `text_option_args` adds `--text-knockout <mode>` when it is not `box`; the load endpoint passes it too. Verify with the web tests below.
- [x] 3.2 Tests in `test/test_web_app.py`: unknown mode and plotter + none give a `text_knockout` field error with no job started; standard + halo puts `--text-knockout halo` in the command; the default adds no flag. Verify with `pytest test/test_web_app.py`.
- [x] 3.3 `index.html` / `app.js`: a "Text background" select (`box` "Full box", `halo` "Halo around letters", `none` "None") in the Text section, sent with previews and exports and loads; in plotter mode the `none` option is hidden and disabled and a selected `none` becomes `box` with a preview refresh. Verify in the running app (Docker rebuild) that the preview changes for each mode and that switching to plotter resets `none`.

## 4. Integration

- [x] 4.1 Run the full test suite and rebuild the container with `docker compose up -d --build`; verify the tests pass and the web UI renders a standard preview in all three modes.
