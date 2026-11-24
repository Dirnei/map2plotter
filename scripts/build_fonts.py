"""
Build the bundled poster fonts (development tool, not part of the package).

Fetches each family from the google/fonts repository, makes static Regular (400)
and Bold (700) instances with overlapping contours removed, subsets them to Latin
characters and writes them to src/map2plotter/data/fonts/<Family>/ next to the
family's OFL.txt.

Needs fonttools and skia-pathops:  pip install fonttools skia-pathops
Run from the repository root:       python scripts/build_fonts.py
"""

import io
import shutil
import sys
from pathlib import Path

import requests
from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.ttLib.removeOverlaps import removeOverlaps
from fontTools.varLib import instancer

REPO = "google/fonts"
RAW = f"https://raw.githubusercontent.com/{REPO}/main/ofl"
API = f"https://api.github.com/repos/{REPO}/contents/ofl"
OUT = Path(__file__).resolve().parents[1] / "src" / "map2plotter" / "data" / "fonts"

# Display name -> directory in google/fonts/ofl
FAMILIES = {
    "Roboto": "roboto",
    "Montserrat": "montserrat",
    "Josefin Sans": "josefinsans",
    "Raleway": "raleway",
    "Playfair Display": "playfairdisplay",
    "Lora": "lora",
    "Cormorant Garamond": "cormorantgaramond",
    "Bebas Neue": "bebasneue",
    "Space Mono": "spacemono",
}
WEIGHTS = {"Regular": 400, "Bold": 700}

# Basic Latin, Latin-1 Supplement, Latin Extended-A, and the signs the poster layout uses
UNICODES = (
    list(range(0x20, 0x7F))
    + list(range(0xA0, 0x180))
    + [0x2018, 0x2019, 0x201C, 0x201D, 0x2013, 0x2014, 0x2032, 0x2033]
)


def fetch(url):
    response = requests.get(url, timeout=60)
    response.raise_for_status()
    return response.content


def static_instances(directory):
    """{style: TTFont} for Regular and (if available) Bold, overlaps removed."""
    names = [item["name"] for item in requests.get(f"{API}/{directory}", timeout=60).json()]
    if "OFL.txt" not in names:
        sys.exit(f"{directory}: no OFL.txt, refusing to bundle a font without the Open Font License")
    variable = [n for n in names if n.endswith(".ttf") and "[" in n and "Italic" not in n]
    fonts = {}
    if variable:
        source = fetch(f"{RAW}/{directory}/{variable[0]}")
        for style, weight in WEIGHTS.items():
            font = TTFont(io.BytesIO(source))
            axes = {a.axisTag: a for a in font["fvar"].axes}
            wght = axes["wght"]
            if not wght.minValue <= weight <= wght.maxValue:
                continue
            # Pin every axis: wght to the style's weight, the others to their default
            location = {tag: a.defaultValue for tag, a in axes.items()}
            location["wght"] = weight
            fonts[style] = instancer.instantiateVariableFont(
                font, location, overlap=instancer.OverlapMode.REMOVE, updateFontNames=False
            )
    else:
        for style in WEIGHTS:
            name = next((n for n in names if n.endswith(f"-{style}.ttf")), None)
            if name:
                font = TTFont(io.BytesIO(fetch(f"{RAW}/{directory}/{name}")))
                removeOverlaps(font)
                fonts[style] = font
    if "Regular" not in fonts:
        sys.exit(f"{directory}: no Regular weight found")
    return fonts


def subset_font(font):
    options = subset.Options()
    options.hinting = False
    options.layout_features = []  # Advance widths only, no kerning or ligatures
    options.name_IDs = ["*"]
    options.notdef_outline = True
    subsetter = subset.Subsetter(options)
    subsetter.populate(unicodes=UNICODES)
    subsetter.subset(font)
    return font


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    total = 0
    for family, directory in FAMILIES.items():
        target = OUT / family
        target.mkdir(parents=True)
        (target / "OFL.txt").write_bytes(fetch(f"{RAW}/{directory}/OFL.txt"))
        for style, font in static_instances(directory).items():
            path = target / f"{family.replace(' ', '')}-{style}.ttf"
            subset_font(font).save(path)
            total += path.stat().st_size
            print(f"{path.relative_to(OUT)}  {path.stat().st_size / 1024:.0f} KB")
    print(f"Total {total / 1024:.0f} KB")


if __name__ == "__main__":
    main()
