# map2plotter

Turn any city into a minimalist map poster, designed in your browser at its real size in millimetres:

- **For your pen plotter:** a stroke-only SVG with hatched or contour-filled water and parks, outlined or single-line text, and one Inkscape layer per pen colour.
- **For printing:** a filled vector SVG or a print-ready PDF with bleed, at any size from A4 to A0, to print yourself or send to a print shop.

> **Based on [maptoposter](https://github.com/originalankur/maptoposter)** by Ankur Gupta and its contributors, which is no longer maintained. map2plotter continues it under the same [MIT license](LICENSE).

| | | | |
|:-:|:-:|:-:|:-:|
| <img src="docs/images/venice.png" width="200" alt="Venice"> | <img src="docs/images/amsterdam.png" width="200" alt="Amsterdam"> | <img src="docs/images/barcelona.png" width="200" alt="Barcelona"> | <img src="docs/images/unterwoessen.png" width="200" alt="Unterwössen"> |
| Venice | Amsterdam | Barcelona | Unterwössen |

## Get started

map2plotter runs in [Docker](https://www.docker.com/), so you don't need to install Python or anything else.

1. **Install Docker Desktop** from [docker.com](https://www.docker.com/products/docker-desktop/) (Windows, macOS or Linux) and start it.
2. **Create a folder** for your posters, for example `map2plotter`.
3. **Save this file** in that folder as `compose.yaml`:

   ```yaml
   services:
     map2plotter:
       image: ghcr.io/dirnei/map2plotter:latest
       ports:
         - "127.0.0.1:8000:8000"
       volumes:
         - ./posters:/app/posters   # your finished SVGs and PDFs
         - ./cache:/app/cache       # downloaded map data, reused next time
         - ./profiles:/app/profiles # your print shop's ICC profiles (optional)
       restart: unless-stopped
   ```

4. **Open a terminal in that folder** and start it:

   ```bash
   docker compose up -d
   ```

   (On Windows: open the folder in Explorer, type `cmd` in the address bar and press Enter.)

5. **Open <http://localhost:8000>** in your browser. (If port 8000 is already in use, change the first `8000` in `compose.yaml`, e.g. to `8080`, and open that port instead.)

Enter a city, press **Load map**, pick your colours on the live preview, and export. The file appears in the `posters` folder: an SVG for your plotter software or Inkscape, or a PDF for printing.

To stop it: `docker compose down`. To update to the newest version: `docker compose pull && docker compose up -d`.

## Using the web interface

1. **Place and sheet**: city and country, how much of the city to show (map radius), and the sheet size in mm, with one-click A4 to A0 sizes. Choose the **mode**:
   - **Plotter**: pen paths only, for a pen plotter.
   - **Standard**: an ordinary poster with filled water and parks on a background colour, roads at their real width, for screens and printing.
2. **Customize**:
   - **Layers**: one colour per element (water, parks, each road class, text, and the background in standard mode). In plotter mode, elements with the same colour share a pen. Start from a theme, or use a single black pen.
   - **Lines and fills** (plotter): pen width, hatched or contour fill for water and parks, and line spacing.
   - **Print** (standard): the bleed around the PDF, the safety margin for text, the colour profile (RGB, or CMYK with your print shop's ICC profile), and optional cut and safety lines on the preview.
   - **Text**: font, the text background (a box behind each line, a halo around the letters, or in standard mode none, so the map runs under the text), and in plotter mode the city fill and the pen font of the small lines.
   - **Edit the preview**: erase parts of the map, drag the text, hide lines.
3. **Export SVG** writes the poster to `posters/`. In standard mode, **Export PDF** writes the print file.

## Plotting tips

- Every colour is its own Inkscape layer: plot one pen, swap it, plot the next.
- Paths are already sorted to keep pen-up travel short. [vpype](https://github.com/abey79/vpype) can optimise further, and keeps the layers: `vpype read poster.svg linemerge linesort write optimized.svg`.
- The city name is plotted as the outline of one of nine bundled fonts (optionally hatched or filled solid); the small lines use a single-line pen font. Fonts cover Latin script only. Other characters are skipped.
- `noir`, `blueprint`, `emerald`, `neon_cyberpunk` and `midnight_blue` have light pens, made for dark paper.

## Printing tips

- Export a PDF in **standard** mode. It has one page at the sheet size plus the bleed (3 mm by default) on every side, with the trim size set, so a print shop can use it as-is: an A2 sheet (420 × 594 mm) becomes a 426 × 600 mm PDF.
- The map runs into the bleed and is trimmed off with it; the text stays where you placed it on the sheet.
- Everything is vector: text is converted to shapes, so no fonts need to be embedded, and the poster stays sharp at any size.
- **CMYK:** put your print shop's ICC profile (for example `ISOcoated_v2_300_eci.icc`) into the `profiles` folder, or upload it in the *Print* section, and choose it as the colour profile. The PDF then uses CMYK colours made for that profile, keeps to its ink limit, prints black and grey text and lines in black ink only, and carries the profile for the shop's checks (built for PDF/X-4).
- **Safety margin:** text closer to the cut than this (3 mm by default) is marked on the preview and reported on export. Shops that measure it from the PDF edge, like "6 mm from the data format", mean bleed plus margin: 3 + 3 mm.
- Turn on **Show cut and safety lines** to see where the sheet is trimmed and where text should stay.

## Command line

The same image also runs the command-line tool. In your folder:

```bash
docker compose run --rm map2plotter -c "Venice" -C "Italy" -d 3000 -W 297 -H 420
docker compose run --rm map2plotter -c "Venice" -C "Italy" -d 3000 -W 420 -H 594 --style standard --pdf
docker compose run --rm map2plotter --help
```

Without Docker, with [uv](https://docs.astral.sh/uv/) in a clone of this repository: `uv sync`, then `uv run map2plotter …` or `uv run map2plotter-web`.

## More

- [Reference](docs/reference.md): every option, OpenStreetMap servers, edit lists, custom themes and releases
- [Changelog](CHANGELOG.md)
