"""Shared fixtures."""

import io
import os
from pathlib import Path

import pytest
from PIL import ImageCms

# No ICC output profile can be shipped with the project (they are copyrighted), so tests
# that need a real CMYK profile use MAP2PLOTTER_TEST_ICC, or Windows' own RSWOP.icm
_CMYK_CANDIDATES = [
    os.environ.get("MAP2PLOTTER_TEST_ICC", ""),
    r"C:\Windows\System32\spool\drivers\color\RSWOP.icm",
]


@pytest.fixture(scope="session")
def cmyk_profile_path():
    """Path to a real CMYK ICC profile, or skip."""
    for candidate in _CMYK_CANDIDATES:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    pytest.skip("No CMYK ICC profile available (set MAP2PLOTTER_TEST_ICC)")


@pytest.fixture(scope="session")
def rgb_profile_bytes():
    """An sRGB ICC profile (valid ICC, but not CMYK)."""
    buf = io.BytesIO()
    buf.write(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
    return buf.getvalue()
