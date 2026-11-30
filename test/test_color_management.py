"""Tests for ICC profile handling and CMYK conversion."""

import shutil

import pytest

from map2plotter import color_management as cm


@pytest.mark.parametrize("color, neutral", [
    ("#000000", True), ("#3a3a3a", True), ("#808586", True), ("#FFF", True),
    ("#808087", False), ("#4682B4", False),
])
def test_is_neutral(color, neutral):
    assert cm.is_neutral(color) is neutral


@pytest.mark.parametrize("name, ok", [
    ("ISOcoated_v2_300_eci.icc", True), ("shop.ICM", True), ("notes.txt", False),
    ("../evil.icc", False), ("a/b.icc", False), ("a\\b.icc", False), ("", False), (".icc", False),
])
def test_is_profile_name(name, ok):
    assert cm.is_profile_name(name) is ok


def test_missing_profile(tmp_path):
    with pytest.raises(cm.ProfileError, match="not found"):
        cm.load_profile(tmp_path / "nope.icc")


def test_not_an_icc_file(tmp_path):
    path = tmp_path / "fake.icc"
    path.write_bytes(b"not a profile")
    with pytest.raises(cm.ProfileError, match="not a readable ICC profile"):
        cm.load_profile(path)


def test_rgb_profile_rejected(tmp_path, rgb_profile_bytes):
    path = tmp_path / "srgb.icc"
    path.write_bytes(rgb_profile_bytes)
    with pytest.raises(cm.ProfileError, match="RGB profile"):
        cm.load_profile(path)
    with pytest.raises(cm.ProfileError, match="RGB profile"):
        cm.check_profile_bytes(rgb_profile_bytes, "srgb.icc")


def test_oversize_bytes_rejected():
    with pytest.raises(cm.ProfileError, match="larger than"):
        cm.check_profile_bytes(b"0" * (cm.MAX_PROFILE_BYTES + 1))


def test_listing_skips_rgb_and_other_files(tmp_path, rgb_profile_bytes):
    (tmp_path / "srgb.icc").write_bytes(rgb_profile_bytes)
    (tmp_path / "notes.txt").write_text("x")
    assert cm.list_profiles(tmp_path) == []
    assert cm.list_profiles(tmp_path / "missing") == []


def test_listing_and_bare_name(tmp_path, cmyk_profile_path, rgb_profile_bytes, monkeypatch):
    shutil.copy(cmyk_profile_path, tmp_path / "shop.icc")
    (tmp_path / "srgb.icc").write_bytes(rgb_profile_bytes)
    listed = cm.list_profiles(tmp_path)
    assert [p.path.name for p in listed] == ["shop.icc"] and listed[0].description
    monkeypatch.chdir(tmp_path.parent)
    assert cm.resolve_profile("shop.icc", tmp_path).path == tmp_path / "shop.icc"


def test_fill_conversion(cmyk_profile_path):
    conv = cm.CmykConverter(cm.load_profile(cmyk_profile_path))
    assert conv.fill("#FFFFFF") == (0, 0, 0, 0)
    black = conv.fill("#000000")
    assert sum(v > 0 for v in black) > 1  # Rich black for areas
    assert conv.fill("#4682B4")[0] > conv.fill("#4682B4")[1] > conv.fill("#4682B4")[2]


def test_line_black_only(cmyk_profile_path):
    conv = cm.CmykConverter(cm.load_profile(cmyk_profile_path))
    assert conv.line("#000000") == (0, 0, 0, 100)
    c, m, y, k = conv.line("#3A3A3A")
    assert (c, m, y) == (0, 0, 0) and 50 < k < 100
    assert conv.line("#808080")[3] < k  # Lighter grey, less ink
    assert conv.line("#C0392B") == conv.fill("#C0392B")  # Colours convert normally


def test_ink_limit_300(cmyk_profile_path):
    """ISO Coated v2 300% keeps rich black within its ink limit."""
    if "300" not in cmyk_profile_path.name:
        pytest.skip("Needs a 300% profile (MAP2PLOTTER_TEST_ICC=ISOcoated_v2_300_eci.icc)")
    conv = cm.CmykConverter(cm.load_profile(cmyk_profile_path))
    assert sum(conv.fill("#000000")) <= 300
