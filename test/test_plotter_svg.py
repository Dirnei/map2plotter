"""Unit tests for plotter_svg (no network access required)."""

import math
import random
import xml.etree.ElementTree as ET

import geopandas as gpd
import numpy as np
import pytest
from shapely.geometry import LineString, MultiLineString, Point, Polygon, box
from shapely.ops import unary_union

import map2plotter.plotter as ps

SVG = "{http://www.w3.org/2000/svg}"
INK = "{http://www.inkscape.org/namespaces/inkscape}"

THEME = {
    "bg": "#F5EDE4",
    "text": "#8B4513",
    "gradient_color": "#F5EDE4",
    "water": "#A8C4C4",
    "parks": "#E8E0D0",
    "road_motorway": "#A0522D",
    "road_primary": "#B8653A",
    "road_secondary": "#C9846A",
    "road_tertiary": "#D9A08A",
    "road_residential": "#E5C4B0",
    "road_default": "#D9A08A",
}

TEXTS = {
    "city": ("P  A  R  I  S", 60),
    "country": ("FRANCE", 22),
    "coords": ("48.8566° N / 2.3522° E", 14),
    "attribution": ("© OpenStreetMap contributors", 8),
}


def all_points(polylines):
    return [pt for p in polylines for pt in p]


def test_module_imports():
    settings = ps.PlotterSettings(300, 400, 0.3, 0.3)
    assert settings.width_mm == 300


# --- 2.1 page transform -----------------------------------------------------


def test_page_transform_maps_corners_with_y_flip():
    xlim, ylim = (1000, 1300), (5000, 5400)
    line = LineString([(1000, 5400), (1300, 5000)])
    out = ps.page_transform(line, xlim, ylim, 300)
    (x0, y0), (x1, y1) = out.coords
    assert (x0, y0) == pytest.approx((0, 0))
    assert (x1, y1) == pytest.approx((300, 400))


# --- 2.2 hatch --------------------------------------------------------------


def test_hatch_lines_inside_polygon_and_spaced():
    square = box(0, 0, 10, 10)
    lines = ps.hatch(square, 1.0, 0)
    assert lines
    for p in lines:
        assert square.buffer(1e-9).contains(LineString(p))
    ys = sorted({round(p[0][1], 6) for p in lines})
    assert np.allclose(np.diff(ys), 1.0)


def test_hatch_angled_spacing():
    lines = ps.hatch(box(0, 0, 20, 20), 1.5, 45)
    # Perpendicular distance between adjacent parallel lines equals spacing
    offsets = sorted({round((p[0][1] - p[0][0]) / math.sqrt(2), 6) for p in lines})
    assert np.allclose(np.diff(offsets), 1.5)


def test_hatch_skips_holes():
    donut = Polygon(box(0, 0, 10, 10).exterior.coords, [box(3, 3, 7, 7).exterior.coords])
    hole = box(3.01, 3.01, 6.99, 6.99)
    for p in ps.hatch(donut, 0.5, 30):
        assert not hole.intersects(LineString(p))


# --- 2.3 / 2.4 road strokes -------------------------------------------------


def test_wide_road_fully_covered():
    pen, width = 0.3, 1.2
    center = LineString([(0, 5), (50, 5)])
    area = center.buffer(width / 2)
    strokes = ps.fill_area(area, pen, center)
    ink = MultiLineString(strokes)
    assert len(strokes) > 1
    for x in np.linspace(5, 45, 9):
        for y in np.linspace(5 - width / 2, 5 + width / 2, 25):
            assert ink.distance(Point(x, y)) <= pen / 2 + 1e-6


def test_thin_road_is_single_centerline():
    pen = 0.3
    line = LineString([(0, 0), (30, 0), (30, 20)])
    strokes, _ = ps.render_roads(
        {"road_residential": MultiLineString([line])}, pen, box(-10, -10, 100, 100), Polygon(), 150, 150
    )
    assert ps.road_width_mm("road_residential", 150, 150) <= pen
    assert len(strokes["road_residential"]) == 1
    assert LineString(strokes["road_residential"][0]).equals(line)


def test_thicker_pen_uses_fewer_strokes():
    center = LineString([(0, 5), (50, 5)])
    area = center.buffer(0.6)
    assert len(ps.fill_area(area, 0.6, center)) < len(ps.fill_area(area, 0.3, center))


# --- 2.5 ordering -----------------------------------------------------------


def test_ordering_reduces_travel():
    rng = random.Random(1)
    polys = []
    for _ in range(200):
        x, y = rng.uniform(0, 100), rng.uniform(0, 100)
        polys.append([(x, y), (x + rng.uniform(-2, 2), y + rng.uniform(-2, 2))])
    ordered = ps.order_polylines(polys)
    assert len(ordered) == len(polys)
    assert ps.travel_distance(ordered) <= ps.travel_distance(polys)


# --- 3.x roads, areas -------------------------------------------------------


def test_road_width_scaling():
    assert ps.road_width_mm("road_motorway", 304.8, 406.4) == pytest.approx(1.2 * 25.4 / 72)
    assert ps.road_width_mm("road_motorway", 609.6, 812.8) == pytest.approx(2 * 1.2 * 25.4 / 72)


def test_classify_highway():
    assert ps.classify_highway("motorway_link") == "road_motorway"
    assert ps.classify_highway(["trunk", "primary"]) == "road_primary"
    assert ps.classify_highway("living_street") == "road_residential"
    assert ps.classify_highway("footway") == "road_default"


def test_higher_class_knocks_out_lower():
    pen = 0.3
    primary = LineString([(0, 50), (100, 50)])
    residential = LineString([(50, 0), (50, 100)])
    size = 1000  # large poster so the primary road is several strokes wide
    strokes, _ = ps.render_roads(
        {"road_primary": MultiLineString([primary]), "road_residential": MultiLineString([residential])},
        pen, box(0, 0, 100, 100), Polygon(), size, size,
    )
    w = ps.road_width_mm("road_primary", size, size)
    primary_area = primary.buffer(w / 2 - 1e-6)
    for p in strokes["road_residential"]:
        assert not LineString(p).intersects(primary_area)
    assert len(strokes["road_primary"]) > 1


def test_road_not_hatched_over():
    park = box(0, 0, 50, 50)
    road = LineString([(0, 25), (50, 25)]).buffer(1)
    lines = ps.render_areas(park, 0.3, -45, road, box(0, 0, 100, 100))
    assert lines
    inner = LineString([(0, 25), (50, 25)]).buffer(0.99)
    for p in lines:
        assert not LineString(p).intersects(inner)


@pytest.mark.parametrize("mode, outline", [("hatch", False), ("hatch", True), ("concentric", False)])
def test_fill_strokes_keep_clear_of_roads(mode, outline):
    # The fill's ink (centreline + half the pen) must not touch the road, with a visible gap
    pen = 0.3
    park = box(0, 0, 50, 50)
    road = LineString([(-10, 25), (60, 25)]).buffer(1)
    lines = ps.render_areas(park, 0.6, -45, road, box(0, 0, 100, 100), mode=mode, pen=pen, outline=outline)
    assert lines
    gap = min(LineString(p).distance(road) for p in lines if len(p) >= 2)
    assert gap >= pen / 2 + ps.FILL_CLEARANCE * pen - 1e-6


# --- 4.x typography ---------------------------------------------------------


def test_text_centered():
    _, (x0, x1) = ps.text_polylines("PARIS", "futuram", 60, 150, 300, "center")
    assert (x0 + x1) / 2 == pytest.approx(150, abs=0.01)


def test_text_right_aligned():
    _, (x0, x1) = ps.text_polylines("ABC", "futural", 8, 290, 390, "right")
    assert x1 == pytest.approx(290, abs=0.01)


def test_accents_and_symbols_render(capsys):
    lines, _ = ps.text_polylines("Zürich", "futural", 22, 0, 0, "left")
    assert ps.prepare_text("Zürich", "futural") == ("Zurich", [])
    assert lines
    copyright_lines, _ = ps.text_polylines("©", "futural", 8, 0, 0, "left")
    assert copyright_lines
    assert "⚠" not in capsys.readouterr().out


def test_unsupported_glyphs_warn(capsys):
    lines, _ = ps.text_polylines("東京 Tokyo", "futural", 22, 0, 0, "left")
    assert lines  # Latin part still drawn
    assert "⚠" in capsys.readouterr().out
    ps.text_polylines("東京", "futural", 22, 0, 0, "left")  # nothing drawable, must not raise


def test_layout_knockout_contains_text():
    layout, knockout = ps.layout_text(TEXTS, 300, 400, 0.3)
    assert layout.strokes and not layout.glyphs.is_empty
    for p in layout.strokes:
        assert knockout.contains(LineString(p))
    assert knockout.contains(layout.glyphs)


# --- 5.x SVG ----------------------------------------------------------------


def _parse(path):
    return ET.parse(path).getroot()


def test_write_svg_structure(tmp_path):
    settings = ps.PlotterSettings(300, 400, 0.5, 0.5)
    entries = [
        ("road_tertiary", "#D9A08A", [[(0, 0), (10, 10)]]),
        ("road_default", "#d9a08a", [[(5, 5), (6, 6)]]),
        ("text", "#8B4513", [[(1, 1), (2, 2), (3, 1)]]),
    ]
    out = tmp_path / "t.svg"
    ps.write_svg(out, ps.build_layers(entries), settings)
    root = _parse(out)
    assert root.get("width") == "300mm"
    assert root.get("height") == "400mm"
    assert root.get("viewBox") == "0 0 300 400"
    layers = root.findall(f"{SVG}g")
    assert len(layers) == 2  # shared colour merged
    assert "road_tertiary,road_default" in layers[0].get(f"{INK}label")
    for g in layers:
        assert g.get(f"{INK}groupmode") == "layer"
        assert g.get("stroke-width") == "0.5"
        assert g.get("fill") == "none"

    # Element groups inside the shared layer, each with only its own paths
    groups = layers[0].findall(f"{SVG}g")
    assert [g.get("data-key") for g in groups] == ["road_tertiary", "road_default"]
    assert [g.get(f"{INK}label") for g in groups] == ["road_tertiary", "road_default"]
    assert all(g.get("stroke") is None for g in groups)
    assert [len(g.findall(f"{SVG}path")) for g in groups] == [1, 1]
    # Every path sits in exactly one element group, directly
    assert all(layer.find(f"{SVG}path") is None for layer in layers)
    assert sum(len(g.findall(f"{SVG}path")) for layer in layers for g in layer.findall(f"{SVG}g")) == 3


def test_render_every_path_in_an_element_group(tmp_path):
    roads, water, parks, xlim, ylim = _synthetic_inputs()
    out = tmp_path / "poster.svg"
    ps.render(out, roads, water, parks, xlim, ylim, THEME, TEXTS, ps.PlotterSettings(300, 400, 0.3, 0.3))
    root = _parse(out)
    total = len(list(root.iter(f"{SVG}path")))
    grouped = sum(len(g.findall(f"{SVG}path")) for g in root.iter(f"{SVG}g") if g.get("data-key"))
    assert total == grouped > 0
    keys = {g.get("data-key") for g in root.iter(f"{SVG}g") if g.get("data-key")}
    assert {"water", "parks", "text", "road_motorway"} <= keys


def test_fractional_mm_size_formatting(tmp_path):
    settings = ps.PlotterSettings(304.8, 406.4, 0.3, 0.3)
    out = tmp_path / "t.svg"
    ps.write_svg(out, [], settings)
    root = _parse(out)
    assert root.get("width") == "304.8mm"
    assert root.get("height") == "406.4mm"


def _synthetic_inputs():
    crs = "EPSG:32631"
    x0, y0 = 500000, 5000000
    roads = gpd.GeoDataFrame(
        {
            "highway": ["motorway", "primary", "residential", "residential", "footway"],
            "geometry": [
                LineString([(x0 - 2000, y0), (x0 + 2000, y0)]),
                LineString([(x0, y0 - 2000), (x0, y0 + 2000)]),
                LineString([(x0 - 900, y0 - 900), (x0 + 900, y0 + 900)]),
                LineString([(x0 + 900, y0 - 900), (x0 - 900, y0 + 900)]),
                LineString([(x0 - 500, y0 + 300), (x0 + 500, y0 + 300)]),
            ],
        },
        crs=crs,
    )
    water = gpd.GeoDataFrame(
        {"geometry": [box(x0 - 800, y0 + 200, x0 - 200, y0 + 700), Point(x0, y0)]}, crs=crs
    ).to_crs("EPSG:4326")
    parks = gpd.GeoDataFrame({"geometry": [box(x0 + 200, y0 - 700, x0 + 800, y0 - 200)]}, crs=crs)
    xlim, ylim = (x0 - 750, x0 + 750), (y0 - 1000, y0 + 1000)
    return roads, water, parks, xlim, ylim


def test_render_end_to_end(tmp_path):
    roads, water, parks, xlim, ylim = _synthetic_inputs()
    settings = ps.PlotterSettings(300, 400, 0.3, 0.3)
    out = tmp_path / "poster.svg"
    ps.render(out, roads, water, parks, xlim, ylim, THEME, TEXTS, settings)
    root = _parse(out)

    for tag in ("image", "text", "linearGradient", "radialGradient", "font", "rect", "circle"):
        assert root.find(f".//{SVG}{tag}") is None
    for el in root.iter():
        assert el.get("fill") in (None, "none")

    labels = [g.get(f"{INK}label") for g in root.findall(f"{SVG}g")]
    for key in ("water", "parks", "road_motorway", "road_primary", "road_residential", "text"):
        assert any(key in label for label in labels), key

    coords = []
    for path in root.iter(f"{SVG}path"):
        for token in path.get("d").replace("M", "").replace("L", "").split():
            x, y = map(float, token.split(","))
            coords.append((x, y))
    xs, ys = zip(*coords)
    assert min(xs) >= 0 and max(xs) <= 300
    assert min(ys) >= 0 and max(ys) <= 400


def test_render_text_block_free_of_map(tmp_path):
    roads, water, parks, xlim, ylim = _synthetic_inputs()
    settings = ps.PlotterSettings(300, 400, 0.3, 0.3)
    out = tmp_path / "poster.svg"
    ps.render(out, roads, water, parks, xlim, ylim, THEME, TEXTS, settings)
    _, knockout = ps.layout_text(TEXTS, 300, 400, 0.3)
    inner = knockout.buffer(-0.01)
    root = _parse(out)
    for g in root.findall(f"{SVG}g"):
        if "text" in g.get(f"{INK}label"):
            continue
        for path in g.iter(f"{SVG}path"):
            pts = [tuple(map(float, t.split(","))) for t in path.get("d").replace("M", "").replace("L", "").split()]
            assert not LineString(pts).intersects(inner)


def test_long_text_fits_page():
    texts = dict(TEXTS, city=("  ".join("KAPSTADTWESTKAP"), 60), attribution=("", 8))
    layout, _ = ps.layout_text(texts, 200, 250, 0.3)
    minx, _, maxx, _ = layout.glyphs.bounds
    assert minx >= 200 * 0.05 - 0.5 and maxx <= 200 * 0.95 + 0.5


# --- Fill modes, water outline, edits ----------------------------------------

from map2plotter import edits as poster_edits  # noqa: E402


def test_concentric_rings_closed_inside_and_spaced():
    area = box(0, 0, 20, 10)
    rings = ps.concentric(area, 1.0, 0.3)
    assert len(rings) >= 4
    for ring in rings:
        assert ring[0] == ring[-1]
        assert area.buffer(1e-9).contains(LineString(ring))
    # First ring at half a pen width, next ones one spacing further in
    first, second = LineString(rings[0]), LineString(rings[1])
    assert first.distance(area.exterior) == pytest.approx(0.15, abs=1e-6)
    assert second.distance(first) == pytest.approx(1.0, abs=1e-6)


def test_concentric_follows_holes():
    area = box(0, 0, 20, 20).difference(box(8, 8, 12, 12))
    rings = ps.concentric(area, 1.0, 0.3)
    hole = box(8, 8, 12, 12)
    near_hole = [r for r in rings if LineString(r).distance(hole) == pytest.approx(0.15, abs=1e-2)]
    assert near_hole, "expected a contour around the hole"


def test_fill_area_unchanged_by_refactor():
    area = box(0, 0, 3, 1)
    rings = ps.fill_area(area, 0.3)
    assert rings == ps.concentric(area, 0.3, 0.3)


def test_render_areas_concentric_mode_and_spacing():
    area = box(10, 10, 60, 40)
    lines = ps.render_areas(area, 2.0, 45, Polygon(), box(0, 0, 100, 100), mode="concentric", pen=0.3)
    assert all(ln[0] == ln[-1] for ln in lines)  # closed contours, no straight hatch lines
    assert LineString(lines[1]).distance(LineString(lines[0])) == pytest.approx(2.0, abs=1e-6)


def test_render_areas_concentric_excludes_roads():
    area = box(10, 10, 60, 40)
    road = box(30, 0, 32, 100)
    lines = ps.render_areas(area, 1.0, 45, road, box(0, 0, 100, 100), mode="concentric", pen=0.3)
    inner = road.buffer(-1e-6)
    assert lines and not any(LineString(ln).intersects(inner) for ln in lines if len(ln) >= 2)


def test_per_area_spacing_settings():
    s = ps.PlotterSettings(300, 400, 0.3, 0.5, water_spacing=0.6)
    assert s.spacing("water") == 0.6 and s.spacing("parks") == 0.5
    assert s.fill_mode("water") == "hatch"


def test_water_outline_includes_island():
    lake = box(10, 10, 60, 60).difference(box(30, 30, 40, 40))
    lines = ps.render_areas(lake, 1.0, 45, Polygon(), box(0, 0, 100, 100), pen=0.3, outline=True)
    outer = [ln for ln in lines if LineString(ln).equals(box(10, 10, 60, 60).exterior)]
    island = [ln for ln in lines if LineString(ln).equals(box(30, 30, 40, 40).exterior)]
    assert outer and island
    # Fill keeps one spacing away from the outline
    fill = [ln for ln in lines if ln not in outer + island]
    assert min(LineString(ln).distance(lake.boundary) for ln in fill) >= 1.0 - 1e-2


def test_water_outline_not_through_roads():
    lake = box(10, 10, 60, 60)
    bridge = box(30, 0, 33, 100)
    lines = ps.render_areas(lake, 1.0, 45, bridge, box(0, 0, 100, 100), pen=0.3, outline=True)
    inner = bridge.buffer(-1e-6)
    assert not any(LineString(ln).intersects(inner) for ln in lines)


def test_no_outline_by_default():
    lake = box(10, 10, 60, 60)
    lines = ps.render_areas(lake, 1.0, 45, Polygon(), box(0, 0, 100, 100), pen=0.3)
    assert not any(LineString(ln).equals(lake.exterior) for ln in lines)


def _paths_by_label(root):
    out = {}
    for g in root.findall(f"{SVG}g"):
        pts = []
        for path in g.iter(f"{SVG}path"):
            tokens = path.get("d").replace("M", "").replace("L", "").split()
            pts.append([tuple(map(float, t.split(","))) for t in tokens])
        out[g.get(f"{INK}label")] = pts
    return out


def test_render_erase_region(tmp_path):
    roads, water, parks, xlim, ylim = _synthetic_inputs()
    settings = ps.PlotterSettings(300, 400, 0.3, 0.3)
    region = box(20, 20, 280, 300)
    edits = poster_edits.parse_edits({"erase": [[list(p) for p in region.exterior.coords[:-1]]]})
    out = tmp_path / "poster.svg"
    ps.render(out, roads, water, parks, xlim, ylim, THEME, TEXTS, settings, edits)
    inner = region.buffer(-0.01)
    layers = _paths_by_label(_parse(out))
    text_layer = [paths for label, paths in layers.items() if "text" in label][0]
    assert text_layer, "text must not be erased"
    for label, paths in layers.items():
        if "text" in label:
            continue
        for pts in paths:
            assert not LineString(pts).intersects(inner), label


def _ink_gap(a, b):
    """Smallest centreline distance between two sets of polylines."""
    a = MultiLineString([p for p in a if len(p) >= 2])
    b = MultiLineString([p for p in b if len(p) >= 2])
    return a.distance(b)


@pytest.mark.parametrize("fill", ["hatch", "concentric"])
@pytest.mark.parametrize("outline", [False, True])
def test_parks_keep_clear_of_water(tmp_path, fill, outline):
    # A park overlapping a pond: the pond wins, the park fill stops with a gap
    roads, _, _, xlim, ylim = _synthetic_inputs()
    crs, x0, y0 = roads.crs, 500000, 5000000
    water = gpd.GeoDataFrame({"geometry": [box(x0 - 300, y0 + 200, x0 + 300, y0 + 700)]}, crs=crs)
    parks = gpd.GeoDataFrame({"geometry": [box(x0 - 600, y0 + 100, x0 + 600, y0 + 900)]}, crs=crs)
    pen = 0.3
    settings = ps.PlotterSettings(
        300, 400, pen, 0.6, water_fill=fill, parks_fill=fill, water_outline=outline
    )
    out = tmp_path / "poster.svg"
    ps.render(out, roads, water, parks, xlim, ylim, THEME, TEXTS, settings)
    layers = _paths_by_label(_parse(out))
    water_lines = next(p for label, p in layers.items() if "water" in label)
    park_lines = next(p for label, p in layers.items() if "parks" in label)
    assert water_lines and park_lines
    # 0.02 mm slack: buffers round corners with straight segments, which cut slightly inside
    assert _ink_gap(water_lines, park_lines) >= pen + ps.FILL_CLEARANCE * pen - 0.02


def test_parks_fill_water_area_when_water_hidden(tmp_path):
    roads, _, _, xlim, ylim = _synthetic_inputs()
    crs, x0, y0 = roads.crs, 500000, 5000000
    water = gpd.GeoDataFrame({"geometry": [box(x0 - 300, y0 + 200, x0 + 300, y0 + 700)]}, crs=crs)
    parks = gpd.GeoDataFrame({"geometry": [box(x0 - 600, y0 + 100, x0 + 600, y0 + 900)]}, crs=crs)
    settings = ps.PlotterSettings(300, 400, 0.3, 0.6)
    edits = poster_edits.parse_edits({"hidden_layers": ["water"]})
    shown, hidden = tmp_path / "shown.svg", tmp_path / "hidden.svg"
    ps.render(shown, roads, water, parks, xlim, ylim, THEME, TEXTS, settings)
    ps.render(hidden, roads, water, parks, xlim, ylim, THEME, TEXTS, settings, edits)
    count = lambda path: sum(  # noqa: E731
        len(p) for label, p in _paths_by_label(_parse(path)).items() if "parks" in label
    )
    assert count(hidden) > count(shown)


def test_lower_road_ink_does_not_overlap_higher_road():
    pen = 0.3
    residential = LineString([(0, 50), (100, 50)])
    footway_along = LineString([(20, 50.2), (80, 50.2)])  # sidewalk drawn right next to the road
    footway_cross = LineString([(50, 50), (50, 90)])      # T junction
    strokes, _ = ps.render_roads(
        {
            "road_residential": MultiLineString([residential]),
            "road_default": MultiLineString([footway_along, footway_cross]),
        },
        pen, box(0, 0, 100, 100), Polygon(), 150, 150,
    )
    higher = MultiLineString(strokes["road_residential"])
    lower = [LineString(p) for p in strokes["road_default"]]
    assert lower, "the crossing footway must stay"
    # Ink edges may touch at the junction, never overlap
    assert min(ln.distance(higher) for ln in lower) >= pen - 1e-6
    # ...and the junction stays connected (no visible gap)
    assert min(ln.distance(higher) for ln in lower) <= pen + 0.05
    # The sidewalk on top of the road is dropped
    assert not any(ln.intersects(footway_along.buffer(0.01)) and ln.length > 1 for ln in lower
                   if abs(ln.coords[0][1] - 50.2) < 0.01 and abs(ln.coords[-1][1] - 50.2) < 0.01)


def test_render_hidden_parks_layer(tmp_path):
    roads, water, parks, xlim, ylim = _synthetic_inputs()
    settings = ps.PlotterSettings(300, 400, 0.3, 0.3)
    edits = poster_edits.parse_edits({"hidden_layers": ["parks"]})
    out = tmp_path / "poster.svg"
    ps.render(out, roads, water, parks, xlim, ylim, THEME, TEXTS, settings, edits)
    labels = [g.get(f"{INK}label") for g in _parse(out).findall(f"{SVG}g")]
    assert not any("parks" in label for label in labels)
    assert any("water" in label for label in labels)


def test_text_offset_moves_city():
    edits = poster_edits.parse_edits({"text": {"city": {"dy": -10, "dx": 5}}})
    moved_boxes = ps._layout(TEXTS, 300, 400, 0.3, edits).boxes
    base_boxes = ps._layout(TEXTS, 300, 400, 0.3).boxes
    bx, by = base_boxes["city"].bounds[:2]
    mx, my = moved_boxes["city"].bounds[:2]
    assert mx - bx == pytest.approx(5) and my - by == pytest.approx(-10)
    assert moved_boxes["country"].equals(base_boxes["country"])


def test_hidden_coords_keeps_attribution():
    edits = poster_edits.parse_edits({"text": {"coords": {"hidden": True}}})
    boxes = ps._layout(TEXTS, 300, 400, 0.3, edits).boxes
    assert "coords" not in boxes and "attribution" in boxes
    _, knockout = ps.layout_text(TEXTS, 300, 400, 0.3, edits)
    _, full = ps.layout_text(TEXTS, 300, 400, 0.3)
    assert knockout.area < full.area


def test_hidden_attribution_is_not_drawn():
    edits = poster_edits.parse_edits({"text": {"attribution": {"hidden": True}}})
    layout = ps._layout(TEXTS, 300, 400, 0.3, edits)
    full = ps._layout(TEXTS, 300, 400, 0.3)
    assert "attribution" not in layout.boxes and "coords" in layout.boxes
    assert len(layout.strokes) < len(full.strokes)


def test_text_boxes_default_positions():
    boxes = ps.text_boxes(TEXTS, 300, 400)
    assert set(boxes) >= {"city", "country", "coords", "divider", "attribution"}
    minx, miny, maxx, maxy = boxes["city"]
    assert minx < 150 < maxx and miny < 400 * (1 - ps.CITY_Y) < maxy


# --- Standard (filled) SVG ----------------------------------------------------


def _render_standard(tmp_path, edits=None):
    roads, water, parks, xlim, ylim = _synthetic_inputs()
    out = tmp_path / "standard.svg"
    ps.render_standard(out, roads, water, parks, xlim, ylim, THEME, TEXTS,
                       ps.PlotterSettings(300, 400, 0.3, 0.3), edits)
    return _parse(out)


def _subpaths(d):
    for sub in d.split("M")[1:]:
        tokens = sub.replace("L", " ").replace("Z", " ").split()
        yield [tuple(map(float, t.split(","))) for t in tokens]


def test_standard_svg_fills_areas_and_strokes_roads_at_width(tmp_path):
    root = _render_standard(tmp_path)
    groups = {g.get("data-key"): g for g in root.findall(f"{SVG}g")}
    assert {"water", "parks", "road_motorway", "road_primary", "road_residential", "text"} <= set(groups)
    for key in ("water", "parks"):
        assert groups[key].get("fill") == THEME[key]
        assert groups[key].get("stroke") == "none"
    for key in ("road_motorway", "road_residential"):
        g = groups[key]
        assert g.get("fill") == "none" and g.get("stroke") == THEME[key]
        assert float(g.get("stroke-width")) == pytest.approx(ps.road_width_mm(key, 300, 400), abs=1e-3)
    # No hatching: an area is a handful of rings, not hundreds of fill strokes
    assert len(list(_subpaths(groups["parks"].find(f"{SVG}path").get("d")))) < 5
    # Bigger roads are drawn after (on top of) smaller ones
    order = [g.get("data-key") for g in root.findall(f"{SVG}g")]
    assert order.index("road_residential") < order.index("road_primary") < order.index("road_motorway")


def test_standard_svg_keeps_text_block_and_hidden_layers(tmp_path):
    edits = poster_edits.parse_edits({"hidden_layers": ["parks"]})
    root = _render_standard(tmp_path, edits)
    keys = {g.get("data-key") for g in root.findall(f"{SVG}g")}
    assert "parks" not in keys and "water" in keys
    _, knockout = ps.layout_text(TEXTS, 300, 400, 0.3)
    inner = knockout.buffer(-0.01)
    for g in root.findall(f"{SVG}g"):
        if g.get("data-key") == "text":
            continue
        for pts in _subpaths(g.find(f"{SVG}path").get("d")):
            assert not LineString(pts).intersects(inner), g.get("data-key")


def test_standard_svg_paper_and_parks_under_water(tmp_path):
    root = _render_standard(tmp_path)
    groups = root.findall(f"{SVG}g")
    assert groups[0].get("data-key") == "bg" and groups[0].get("fill") == THEME["bg"]
    order = [g.get("data-key") for g in groups]
    assert order.index("parks") < order.index("water")  # Water painted over parks


def test_standard_pdf_written(tmp_path):
    roads, water, parks, xlim, ylim = _synthetic_inputs()
    out = tmp_path / "poster.pdf"
    ps.render_standard(out, roads, water, parks, xlim, ylim, THEME, TEXTS, ps.PlotterSettings(210, 297, 0.3, 0.3))
    data = out.read_bytes()
    assert data.startswith(b"%PDF-") and b"/Type /Page" in data
    assert b"/MediaBox [ 0 0 595.2756 841.8898 ]" in data  # A4 in points


# --- Fonts: layout per style, plotter title, standard letters -------------------


def _paths(group):
    for path in group.iter(f"{SVG}path"):
        yield from _subpaths(path.get("d"))


def test_plotter_layout_outlines_city_only():
    layout = ps._layout(TEXTS, 300, 400, 0.3)
    city = layout.boxes["city"]
    assert layout.glyphs.within(city.buffer(0.01))  # Only the city is set in the font
    assert all(not city.intersects(LineString(p)) for p in layout.strokes)


def test_standard_layout_sets_every_line_in_the_font():
    layout = ps._layout(TEXTS, 300, 400, 0.3, style="standard")
    assert len(layout.strokes) == 1  # Just the divider
    for key in ("city", "country", "coords", "attribution"):
        assert layout.glyphs.intersects(layout.boxes[key])


def test_line_font_changes_small_text():
    futural = ps._layout(TEXTS, 300, 400, 0.3).strokes
    rowmans = ps._layout(TEXTS, 300, 400, 0.3, line_font="rowmans").strokes
    assert futural != rowmans


def test_wide_font_shrinks_to_fit():
    texts = dict(TEXTS, city=("  ".join("KAPSTADTWESTKAP"), 60))
    layout = ps._layout(texts, 200, 250, 0.3, font="Space Mono")
    minx, _, maxx, _ = layout.glyphs.bounds
    assert maxx - minx <= 200 * ps.MAX_TEXT_WIDTH + 0.5


def test_font_changes_city_box():
    roboto = ps.text_boxes(TEXTS, 300, 400)["city"]
    playfair = ps.text_boxes(TEXTS, 300, 400, font="Playfair Display")["city"]
    assert roboto != playfair


def _title_settings(fill):
    return ps.PlotterSettings(300, 400, 0.3, 1.0, title_fill=fill)


def _o_glyph():
    texts = dict(TEXTS, city=("O", 60))
    return ps._layout(texts, 300, 400, 0.3).glyphs


def test_title_outline_has_outer_and_counter_ring():
    strokes = ps.title_strokes(_o_glyph(), _title_settings("outline"))
    assert len(strokes) == 2
    assert all(p[0] == pytest.approx(p[-1]) for p in strokes)  # Closed rings


def test_title_hatch_inside_letters_only():
    glyph = _o_glyph()
    strokes = ps.title_strokes(glyph, _title_settings("hatch"))
    fill = strokes[2:]
    assert fill
    for p in fill:
        assert glyph.buffer(1e-6).contains(LineString(p))


def test_title_solid_covers_letters():
    glyph = _o_glyph()
    pen = 0.3
    strokes = ps.title_strokes(glyph, _title_settings("solid"))
    ink = unary_union([LineString(p).buffer(pen / 2 + 0.01) for p in strokes])
    assert glyph.difference(ink).area < 0.01 * glyph.area


def test_render_title_fill_in_text_layer(tmp_path):
    roads, water, parks, xlim, ylim = _synthetic_inputs()
    counts = {}
    for fill in ps.TITLE_FILLS:
        out = tmp_path / f"{fill}.svg"
        ps.render(out, roads, water, parks, xlim, ylim, THEME, TEXTS,
                  ps.PlotterSettings(300, 400, 0.3, 0.3, title_fill=fill))
        root = _parse(out)
        text = next(g for g in root.iter(f"{SVG}g") if g.get("data-key") == "text")
        counts[fill] = len(list(_paths(text)))
        for el in root.iter():
            assert el.get("fill") in (None, "none")  # Still stroke-only
    assert counts["outline"] < counts["hatch"] and counts["outline"] < counts["solid"]


def test_standard_svg_letters_filled(tmp_path):
    root = _render_standard(tmp_path)
    text = [g for g in root.findall(f"{SVG}g") if g.get("data-key") == "text"]
    filled = [g for g in text if g.get("fill") not in (None, "none")]
    stroked = [g for g in text if g.get("fill") == "none"]
    assert len(filled) == 1 and filled[0].get("fill") == THEME["text"] and filled[0].get("stroke") == "none"
    assert filled[0].get("fill-rule") == "evenodd"  # Counters stay open
    assert len(stroked) == 1  # The divider
    assert len({g.get("id") for g in root.findall(f"{SVG}g")}) == len(root.findall(f"{SVG}g"))
    for tag in ("text", "font"):
        assert root.find(f".//{SVG}{tag}") is None


def test_standard_svg_counter_open(tmp_path):
    roads, water, parks, xlim, ylim = _synthetic_inputs()
    out = tmp_path / "o.svg"
    texts = dict(TEXTS, city=("O", 60), country=("", 22), coords=("", 14), attribution=("", 8))
    ps.render_standard(out, roads, water, parks, xlim, ylim, THEME, texts, ps.PlotterSettings(300, 400, 0.3, 0.3))
    filled = next(g for g in _parse(out).findall(f"{SVG}g") if g.get("data-key") == "text" and g.get("fill") != "none")
    rings = list(_paths(filled))
    assert len(rings) == 2  # Outer edge and counter, combined even-odd


def _pdf_streams(data):
    import re
    import zlib
    import base64
    out = []
    for m in re.finditer(rb"<<(.*?)>>\s*stream\r?\n(.*?)endstream", data, re.S):
        head, body = m.group(1), m.group(2)
        try:
            if b"ASCII85Decode" in head:
                body = base64.a85decode(body.strip(), adobe=True)
            if b"FlateDecode" in head:
                body = zlib.decompress(body)
        except Exception:
            continue
        out.append(body)
    return out


def test_standard_pdf_text_as_paths(tmp_path):
    roads, water, parks, xlim, ylim = _synthetic_inputs()
    out = tmp_path / "poster.pdf"
    ps.render_standard(out, roads, water, parks, xlim, ylim, THEME, TEXTS,
                       ps.PlotterSettings(300, 400, 0.3, 0.3, font="Lora"))
    data = out.read_bytes()
    assert b"/FontFile" not in data
    content = b"".join(_pdf_streams(data))
    assert b" Tj" not in content and b" TJ" not in content  # No text operators
    assert b"f*" in content


@pytest.mark.parametrize("style", ["plotter", "standard"])
def test_knockout_follows_chosen_font(tmp_path, style):
    roads, water, parks, xlim, ylim = _synthetic_inputs()
    settings = ps.PlotterSettings(300, 400, 0.3, 0.3, style=style, font="Playfair Display")
    out = tmp_path / "poster.svg"
    (ps.render if style == "plotter" else ps.render_standard)(
        out, roads, water, parks, xlim, ylim, THEME, TEXTS, settings)
    layout, knockout = ps.layout_text(TEXTS, 300, 400, 0.3, **ps.text_options(settings))
    for box_ in layout.boxes.values():
        assert knockout.contains(box_)
    inner = knockout.buffer(-0.01)
    for g in _parse(out).iter(f"{SVG}g"):
        if g.get("data-key") in (None, "text", "bg"):
            continue
        for pts in _paths(g):
            if len(pts) >= 2:
                assert not LineString(pts).intersects(inner), g.get("data-key")


# --- Print PDF: CMYK, output intent, safety margin ---------------------------------


class StubCmyk:
    """A CmykConverter stand-in: fills and lines get distinct, recognisable values."""

    description = "Stub Coated (TEST)"
    data = b"ICC-PROFILE-BYTES" * 10

    def fill(self, color):
        return (10, 20, 30, 40)

    def line(self, color):
        return (0, 0, 0, 77)


def _shapes():
    return [
        ps.Shape("bg", "#FFFFFF", [[(-3, -3), (103, -3), (103, 103), (-3, 103), (-3, -3)]]),
        ps.Shape("water", "#4682B4", [[(0, 0), (50, 0), (50, 50), (0, 0)]]),
        ps.Shape("road_residential", "#3A3A3A", [[(0, 0), (100, 100)]], 0.5),
        ps.Shape("text", "#000000", [[(10, 10), (20, 10), (20, 20), (10, 10)]]),
        ps.Shape("text", "#000000", [[(10, 30), (90, 30)]], 0.3),
    ]


def _ops(data):
    content = b"".join(_pdf_streams(data)).decode("latin1")
    return content.split()


def test_cmyk_pdf_has_only_cmyk_colours(tmp_path):
    out = tmp_path / "p.pdf"
    ps.write_standard_pdf(out, _shapes(), 100, 100, 3, cmyk=StubCmyk(), title="Test")
    ops = _ops(out.read_bytes())
    assert "rg" not in ops and "RG" not in ops
    assert "k" in ops and "K" in ops
    joined = " ".join(ops)
    assert ".1 .2 .3 .4 k" in joined  # Areas through fill()
    assert "0 0 0 .77 k" in joined  # Text fill through line()
    assert "0 0 0 .77 K" in joined  # Strokes through line()


def test_cmyk_pdf_output_intent_and_metadata(tmp_path):
    import re
    import zlib
    out = tmp_path / "p.pdf"
    ps.write_standard_pdf(out, _shapes(), 100, 100, 3, cmyk=StubCmyk(), title="Bad Aibling")
    data = out.read_bytes()
    assert data.startswith(b"%PDF-1.6")
    assert data.count(b"/OutputIntents") == 1 and b"/S /GTS_PDFX" in data
    assert rb"/OutputConditionIdentifier (Stub Coated \(TEST\))" in data
    assert b"/GTS_PDFXVersion (PDF/X-4)" in data and b"/Trapped /False" in data
    assert b"/Title (Bad Aibling)" in data and b"/ID" in data
    assert b"<pdfxid:GTS_PDFXVersion>PDF/X-4</pdfxid:GTS_PDFXVersion>" in data
    # The profile stream holds the profile's bytes
    streams = [zlib.decompress(m.group(2)) for m in re.finditer(rb"<<([^>]*?/N 4[^>]*?)>>\s*stream\r?\n(.*?)endstream", data, re.S)
               if b"FlateDecode" in m.group(1) and b"ASCII85" not in m.group(1)]
    assert StubCmyk.data in streams


@pytest.mark.parametrize("cmyk", [None, StubCmyk()])
def test_print_pdf_references_no_font(tmp_path, cmyk):
    out = tmp_path / "p.pdf"
    ps.write_standard_pdf(out, _shapes(), 100, 100, 3, cmyk=cmyk)
    data = out.read_bytes()
    assert b"/Type /Font" not in data and b"/F1" not in data
    assert data.startswith(b"%PDF-1.6")


def test_rgb_pdf_has_no_output_intent(tmp_path):
    out = tmp_path / "p.pdf"
    ps.write_standard_pdf(out, _shapes(), 100, 100, 3)
    data = out.read_bytes()
    assert b"/OutputIntents" not in data and b"GTS_PDFX" not in data
    assert "rg" in _ops(data)


def test_real_profile_black_text(tmp_path, cmyk_profile_path):
    from map2plotter import color_management as cm
    out = tmp_path / "p.pdf"
    conv = cm.CmykConverter(cm.load_profile(cmyk_profile_path))
    ps.write_standard_pdf(out, _shapes(), 100, 100, 3, cmyk=conv)
    joined = " ".join(_ops(out.read_bytes()))
    assert "0 0 0 1 k" in joined and "0 0 0 1 K" in joined  # Black text, K only


@pytest.mark.parametrize("boxes, expected", [
    ({"city": (3, 50, 90, 60)}, []),  # Exactly at the margin
    ({"city": (2.9, 50, 90, 60)}, [("city", 2.9)]),
    ({"country": (10, 10, 99, 20), "city": (-1, 50, 50, 60)}, [("city", -1), ("country", 1)]),
])
def test_safety_violations(boxes, expected):
    found = ps.safety_violations(boxes, 100, 100, 3)
    assert [k for k, _ in found] == [k for k, _ in expected]
    for (_, d), (_, e) in zip(found, expected):
        assert d == pytest.approx(e)


@pytest.mark.parametrize("size", [(210, 297), (297, 420), (420, 594), (594, 841), (841, 1189)])
def test_default_layout_clear_of_safety_margin(size):
    W, H = size
    texts = ps.poster_texts("Bad Aibling", "Germany", 47.86, 12.01, W, H)
    layout, _ = ps.layout_text(texts, W, H, 0.3, style="standard")
    assert ps.safety_violations(layout.boxes, W, H, 3) == []


def test_pdf_export_warns_about_text_in_safety_zone(tmp_path, capsys):
    roads, water, parks, xlim, ylim = _synthetic_inputs()
    texts = ps.poster_texts("Bad Aibling", "Germany", 47.86, 12.01, 210, 297)
    layout, _ = ps.layout_text(texts, 210, 297, 0.3, style="standard")
    bottom = layout.boxes["city"].bounds[3]
    edits = poster_edits.parse_edits({"text": {"city": {"dy": 297 - 1.5 - bottom}}})
    out = tmp_path / "p.pdf"
    settings = ps.PlotterSettings(210, 297, 0.3, 0.3, style="standard", bleed_mm=3)
    ps.render_standard(out, roads, water, parks, xlim, ylim, THEME, texts, settings, edits)
    assert out.exists()
    assert "city name is 1.5 mm from the cut, inside the 3 mm safety margin" in capsys.readouterr().out


# --- Text knockout modes ------------------------------------------------------------


def _knockout(mode, style="plotter", **kwargs):
    return ps.layout_text(TEXTS, 300, 400, 0.3, style=style, knockout=mode, **kwargs)


@pytest.mark.parametrize("style", ["plotter", "standard"])
def test_box_knockout_is_padded_boxes(style):
    layout, knockout = _knockout("box", style)
    expected = unary_union([b.buffer(2.0, join_style="mitre") for b in layout.boxes.values()])
    assert knockout.symmetric_difference(expected).area < 1e-6
    assert ps.text_options(ps.PlotterSettings(300, 400, 0.3, 0.3))["knockout"] == "box"


@pytest.mark.parametrize("style", ["plotter", "standard"])
def test_halo_knockout_follows_letters(style):
    layout, halo = _knockout("halo", style)
    _, full_box = _knockout("box", style)
    assert halo.area < full_box.area
    assert halo.within(full_box.buffer(2.5))  # Round halo stays near the padded boxes
    padding = 2.0
    edge = halo.boundary  # The map starts here: at least the padding from every letter and stroke
    assert layout.glyphs.within(halo)
    assert edge.distance(layout.glyphs) >= padding - 0.05
    strokes = MultiLineString(layout.strokes)
    assert strokes.within(halo)
    assert edge.distance(strokes) >= padding + 0.15 - 0.05
    # No specks of map in letter counters or between crossing strokes
    holes = [Polygon(r).area for g in getattr(halo, "geoms", [halo]) for r in g.interiors]
    assert all(area >= padding ** 2 for area in holes)
    # Inside the city name's box, some of the map stays visible between the letters
    city = layout.boxes["city"]
    assert city.difference(halo).area > 0


def test_none_knockout_is_empty():
    _, knockout = _knockout("none", "standard")
    assert knockout.is_empty


def test_unknown_knockout_rejected():
    with pytest.raises(ValueError):
        _knockout("blur")


def _map_shapes(shapes):
    return [(s.key, s.paths) for s in shapes if s.key not in ("text", "bg")]


def test_standard_none_knockout_draws_map_under_text():
    roads, water, parks, xlim, ylim = _synthetic_inputs()
    settings = ps.PlotterSettings(300, 400, 0.3, 0.3, style="standard", text_knockout="none")
    shapes = ps.standard_shapes(roads, water, parks, xlim, ylim, THEME, TEXTS, settings)
    hide_all = poster_edits.parse_edits({"text": {k: {"hidden": True} for k in poster_edits.TEXT_KEYS}})
    plain = ps.standard_shapes(roads, water, parks, xlim, ylim, THEME, TEXTS,
                               ps.PlotterSettings(300, 400, 0.3, 0.3, style="standard"), hide_all)
    assert _map_shapes(shapes) == _map_shapes(plain)
    assert any(s.key == "text" for s in shapes)


def test_standard_none_knockout_keeps_erase_regions():
    roads, water, parks, xlim, ylim = _synthetic_inputs()
    region = box(100, 150, 200, 250)
    edits = poster_edits.parse_edits({"erase": [[list(p) for p in region.exterior.coords[:-1]]]})
    settings = ps.PlotterSettings(300, 400, 0.3, 0.3, style="standard", text_knockout="none")
    shapes = ps.standard_shapes(roads, water, parks, xlim, ylim, THEME, TEXTS, settings, edits)
    inner = region.buffer(-0.01)
    for shape in shapes:
        if shape.key in ("text", "bg"):
            continue
        for pts in shape.paths:
            geom = LineString(pts) if shape.width is not None else Polygon(pts)
            assert not geom.intersects(inner), shape.key


@pytest.mark.parametrize("style", ["plotter", "standard"])
def test_halo_render_keeps_map_off_text(tmp_path, style):
    roads, water, parks, xlim, ylim = _synthetic_inputs()
    settings = ps.PlotterSettings(300, 400, 0.3, 0.3, style=style, text_knockout="halo")
    out = tmp_path / "poster.svg"
    (ps.render if style == "plotter" else ps.render_standard)(
        out, roads, water, parks, xlim, ylim, THEME, TEXTS, settings)
    _, halo = ps.layout_text(TEXTS, 300, 400, 0.3, **ps.text_options(settings))
    inner = halo.buffer(-0.01)
    for g in _parse(out).iter(f"{SVG}g"):
        if g.get("data-key") in (None, "text", "bg"):
            continue
        for pts in _paths(g):
            if len(pts) >= 2:
                assert not LineString(pts).intersects(inner), g.get("data-key")
