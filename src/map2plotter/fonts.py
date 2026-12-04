"""
Bundled fonts

Loads the font families shipped in data/fonts/<Family>/ and turns text into
shapely letter outlines in page millimetres. The fonts are static instances with
overlapping contours removed (see scripts/build_fonts.py), so each glyph's
contours combine with the even-odd rule.
"""

import unicodedata
from dataclasses import dataclass
from functools import lru_cache, reduce

from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont
from shapely import affinity
from shapely.geometry import MultiPolygon, Polygon, box

from . import paths

FONTS_DIR = paths.PACKAGE_DIR / "data" / "fonts"
DEFAULT_FONT = "Roboto"
WEIGHTS = ("Regular", "Bold")

# Plotter text options (here so the web server can validate them without the renderer)
TITLE_FILLS = ("outline", "hatch", "solid")  # What the pen draws inside the outlined city title
KNOCKOUT_MODES = ("box", "halo", "none")  # Map kept clear behind the text; "none" is standard only
# Single-line (Hershey) styles for the small plotter text lines
LINE_FONTS = ("futural", "futuram", "rowmans", "rowmand", "timesr", "scripts", "gothiceng")
DEFAULT_LINE_FONT = "futural"

MM_PER_PT = 25.4 / 72
CAP_HEIGHT_PER_EM = 0.7  # Cap height of a line relative to its size, as in the stroke-font layout
CURVE_SEGMENTS = 8  # Straight segments per quadratic curve


class FontError(ValueError):
    """An unknown font family."""


def font_families():
    """Display names of the bundled families, sorted."""
    return sorted(p.name for p in FONTS_DIR.iterdir() if p.is_dir() and any(p.glob("*.ttf")))


def resolve_family(name):
    """The bundled family matching name (case-insensitive), or raise FontError."""
    wanted = " ".join(str(name).split()).casefold()
    for family in font_families():
        if family.casefold() == wanted:
            return family
    raise FontError(f"Unknown font '{name}'. Available fonts: {', '.join(font_families())}")


@dataclass
class Face:
    """A loaded font weight with the metrics the layout needs (font units)."""

    font: TTFont
    cmap: dict
    glyphs: object
    cap_height: float
    descent: float  # Positive distance below the baseline


@lru_cache(maxsize=None)
def load(family, weight="Regular"):
    """Load a bundled family's weight; a missing Bold falls back to Regular."""
    family = resolve_family(family)
    folder = FONTS_DIR / family
    stem = family.replace(" ", "")
    path = folder / f"{stem}-{weight}.ttf"
    if not path.exists():
        path = folder / f"{stem}-Regular.ttf"
    font = TTFont(path)
    os2 = font["OS/2"]
    cap = getattr(os2, "sCapHeight", 0) or font["head"].unitsPerEm * CAP_HEIGHT_PER_EM
    return Face(font, font.getBestCmap(), font.getGlyphSet(), cap, abs(font["hhea"].descent))


class _FlattenPen(BasePen):
    """Collect glyph contours as point lists, flattening curves."""

    def __init__(self, glyph_set):
        super().__init__(glyph_set)
        self.contours = []
        self._current = []

    def _moveTo(self, pt):
        self._current = [pt]

    def _lineTo(self, pt):
        self._current.append(pt)

    def _qCurveToOne(self, pt1, pt2):
        (x0, y0), (x1, y1), (x2, y2) = self._current[-1], pt1, pt2
        for i in range(1, CURVE_SEGMENTS + 1):
            t = i / CURVE_SEGMENTS
            a, b, c = (1 - t) ** 2, 2 * (1 - t) * t, t * t
            self._current.append((a * x0 + b * x1 + c * x2, a * y0 + b * y1 + c * y2))

    def _curveToOne(self, pt1, pt2, pt3):
        (x0, y0), (x1, y1), (x2, y2), (x3, y3) = self._current[-1], pt1, pt2, pt3
        for i in range(1, CURVE_SEGMENTS + 1):
            t = i / CURVE_SEGMENTS
            a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t**3
            self._current.append(
                (a * x0 + b * x1 + c * x2 + d * x3, a * y0 + b * y1 + c * y2 + d * y3)
            )

    def _closePath(self):
        if len(self._current) >= 3:
            self.contours.append(self._current)
        self._current = []

    _endPath = _closePath


@lru_cache(maxsize=4096)
def _glyph_polygon(family, weight, glyph_name):
    """A glyph's filled area in font units (y up), contours combined even-odd."""
    face = load(family, weight)
    pen = _FlattenPen(face.glyphs)
    face.glyphs[glyph_name].draw(pen)
    rings = [Polygon(c).buffer(0) for c in pen.contours]
    rings = [r for r in rings if not r.is_empty]
    if not rings:
        return Polygon()
    return reduce(lambda a, b: a.symmetric_difference(b), rings)


def drawable(text, face):
    """Map text onto characters the font has: (list of (char, glyph name), missing chars)."""
    out, missing = [], []
    for ch in text:
        if ord(ch) in face.cmap:
            out.append(face.cmap[ord(ch)])
            continue
        base = "".join(c for c in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(c))
        if base and all(ord(c) in face.cmap for c in base):
            out.extend(face.cmap[ord(c)] for c in base)
        else:
            missing.append(ch)
    return out, missing


@dataclass
class TextShape:
    """A line of text as letter outlines in page mm (y down)."""

    geom: object  # Polygon/MultiPolygon
    extent: tuple  # (x0, x1) advance extent
    box: object  # Line box: cap line (or highest ink) to descender
    missing: list  # Characters the font cannot draw


def scale_for(face, size_pt):
    """Font units to mm, so the cap height is CAP_HEIGHT_PER_EM of the size."""
    return size_pt * MM_PER_PT * CAP_HEIGHT_PER_EM / face.cap_height


def text_shape(text, family, weight, size_pt, x, baseline, align="center"):
    """
    Lay out a line of text in a bundled font.

    Args:
        text: Text to draw
        family: Bundled family name
        weight: 'Regular' or 'Bold'
        size_pt: Size in points
        x: Anchor x in mm
        baseline: Baseline y in mm (y pointing down)
        align: 'left', 'center' or 'right'
    """
    face = load(family, weight)
    s = scale_for(face, size_pt)
    hmtx = face.font["hmtx"]
    glyph_names, missing = drawable(text, face)

    placed, advance = [], 0.0
    for name in glyph_names:
        poly = _glyph_polygon(family, weight, name)
        if not poly.is_empty:
            placed.append(affinity.translate(poly, advance, 0))
        advance += hmtx[name][0]
    total = advance * s
    x0 = {"left": x, "center": x - total / 2, "right": x - total}[align]

    parts = []
    for poly in placed:
        parts.extend(poly.geoms if hasattr(poly, "geoms") else [poly])
    geom = MultiPolygon([p for p in parts if isinstance(p, Polygon)]) if parts else MultiPolygon()
    # Font units (y up) -> page mm (y down) at the anchor
    geom = affinity.affine_transform(geom, [s, 0, 0, -s, x0, baseline])

    top = baseline - face.cap_height * s
    bottom = baseline + face.descent * s
    line_box = box(x0, top, x0 + total, bottom)
    if not geom.is_empty:
        minx, miny, maxx, maxy = geom.bounds
        line_box = box(min(x0, minx), min(top, miny), max(x0 + total, maxx), max(bottom, maxy))
    return TextShape(geom, (x0, x0 + total), line_box, missing)
