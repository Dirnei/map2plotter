"""Tests for the bundled fonts and glyph geometry."""

import pytest

from map2plotter import fonts

FAMILIES = [
    "Bebas Neue", "Cormorant Garamond", "Josefin Sans", "Lora", "Montserrat",
    "Playfair Display", "Raleway", "Roboto", "Space Mono",
]


def test_bundled_families():
    assert fonts.font_families() == FAMILIES
    for family in FAMILIES:
        assert (fonts.FONTS_DIR / family / "OFL.txt").is_file()


@pytest.mark.parametrize("family", FAMILIES)
@pytest.mark.parametrize("weight", fonts.WEIGHTS)
def test_every_family_loads(family, weight):
    face = fonts.load(family, weight)
    assert face.cap_height > 0 and face.descent > 0


def test_bold_falls_back_to_regular():
    assert fonts.load("Bebas Neue", "Bold").font is not None


def test_resolve_family_case_insensitive():
    assert fonts.resolve_family("playfair  display") == "Playfair Display"
    with pytest.raises(fonts.FontError, match="Roboto"):
        fonts.resolve_family("Comic")


@pytest.mark.parametrize("family", FAMILIES)
def test_o_has_one_hole(family):
    shape = fonts.text_shape("O", family, "Bold", 60, 0, 0)
    assert len(shape.geom.geoms) == 1 and len(shape.geom.geoms[0].interiors) == 1


@pytest.mark.parametrize("family", FAMILIES)
def test_cap_height_matches_size(family):
    shape = fonts.text_shape("H", family, "Regular", 72, 0, 100)
    minx, miny, maxx, maxy = shape.geom.bounds
    assert 100 - miny == pytest.approx(72 * fonts.MM_PER_PT * fonts.CAP_HEIGHT_PER_EM, rel=0.03)
    assert maxy == pytest.approx(100, abs=0.1)  # Baseline at y = 100 (y down)


def test_umlaut_drawn_and_box_extends_up():
    plain = fonts.text_shape("MUNCHEN", "Roboto", "Bold", 60, 0, 100)
    umlaut = fonts.text_shape("MÜNCHEN", "Roboto", "Bold", 60, 0, 100)
    assert not umlaut.missing
    assert umlaut.box.bounds[1] < plain.box.bounds[1]  # Dots above the cap line


def test_accent_reduced_when_missing():
    face = fonts.load("Roboto")
    names, missing = fonts.drawable("Ạ", face)  # Latin Extended Additional, not in the subset
    assert names == [face.cmap[ord("A")]] and not missing


def test_unsupported_characters_reported():
    shape = fonts.text_shape("東京 X", "Roboto", "Regular", 20, 0, 0)
    assert shape.missing == ["東", "京"]
    assert not shape.geom.is_empty


def test_alignment():
    left = fonts.text_shape("ABC", "Roboto", "Regular", 20, 50, 0, "left")
    right = fonts.text_shape("ABC", "Roboto", "Regular", 20, 50, 0, "right")
    center = fonts.text_shape("ABC", "Roboto", "Regular", 20, 50, 0)
    assert left.extent[0] == pytest.approx(50) and right.extent[1] == pytest.approx(50)
    assert sum(center.extent) / 2 == pytest.approx(50)
