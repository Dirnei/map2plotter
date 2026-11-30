"""
Colour management for print PDFs

Converts the poster's hex colours (read as sRGB) into CMYK through an ICC output
profile the user supplies, e.g. the print shop's ISO Coated v2 300% (FOGRA39).
Neutral greys on lines and text are printed with the black ink only, so hairline
roads and small type stay sharp when the printing plates are slightly misaligned.
"""

import io
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageCms

from . import paths

PROFILE_SUFFIXES = (".icc", ".icm")
MAX_PROFILE_BYTES = 10 * 1024 * 1024
NEUTRAL_TOLERANCE = 6  # Max difference between R, G and B (of 255) for a neutral grey


class ProfileError(ValueError):
    """A profile file that is missing, unreadable or not a CMYK output profile."""


@dataclass(frozen=True)
class Profile:
    """A CMYK ICC output profile."""

    path: Path
    description: str
    data: bytes = field(repr=False)


def _parse(data, name):
    """The ImageCms profile for raw bytes, or raise ProfileError."""
    try:
        profile = ImageCms.ImageCmsProfile(io.BytesIO(data))
    except (OSError, ImageCms.PyCMSError, TypeError, ValueError) as e:
        raise ProfileError(f"{name} is not a readable ICC profile ({e})") from e
    space = profile.profile.xcolor_space.strip()
    if space != "CMYK":
        raise ProfileError(f"{name} is a {space} profile, but a CMYK output profile is needed")
    return profile


def check_profile_bytes(data, name="The file"):
    """Validate profile bytes (for uploads); return the profile's description."""
    if len(data) > MAX_PROFILE_BYTES:
        raise ProfileError(f"{name} is larger than {MAX_PROFILE_BYTES // (1024 * 1024)} MB")
    return _description(_parse(data, name), name)


def _description(profile, fallback):
    try:
        return ImageCms.getProfileDescription(profile).strip() or fallback
    except ImageCms.PyCMSError:
        return fallback


def load_profile(path):
    """Read and validate a CMYK ICC profile file."""
    path = Path(path)
    if not path.is_file():
        raise ProfileError(f"ICC profile {path} not found")
    data = path.read_bytes()
    if len(data) > MAX_PROFILE_BYTES:
        raise ProfileError(f"{path.name} is larger than {MAX_PROFILE_BYTES // (1024 * 1024)} MB")
    return Profile(path, _description(_parse(data, path.name), path.stem), data)


def resolve_profile(arg, profiles_dir=None):
    """The profile at arg, or a bare file name looked up in the profiles directory."""
    path = Path(arg)
    if not path.exists() and path.name == str(arg):
        candidate = Path(profiles_dir or paths.PROFILES_DIR) / path.name
        if candidate.is_file():
            path = candidate
    return load_profile(path)


def is_profile_name(name):
    """A plain file name with a profile extension (no directories)."""
    return (
        isinstance(name, str)
        and name == Path(name).name
        and name not in ("", ".", "..")
        and "/" not in name and "\\" not in name
        and Path(name).suffix.lower() in PROFILE_SUFFIXES
    )


def list_profiles(profiles_dir=None):
    """The valid CMYK profiles in the profiles directory, sorted by name."""
    folder = Path(profiles_dir or paths.PROFILES_DIR)
    if not folder.is_dir():
        return []
    found = []
    for path in sorted(folder.iterdir(), key=lambda p: p.name.casefold()):
        if not path.is_file() or path.suffix.lower() not in PROFILE_SUFFIXES:
            continue
        try:
            found.append(load_profile(path))
        except ProfileError:
            continue
    return found


def hex_rgb(color):
    """'#RRGGBB' (or '#RGB') to an (r, g, b) tuple of 0..255."""
    h = color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def is_neutral(color):
    """Whether a colour is a neutral grey (R, G and B within NEUTRAL_TOLERANCE)."""
    rgb = hex_rgb(color)
    return max(rgb) - min(rgb) <= NEUTRAL_TOLERANCE


def _percent(values):
    return tuple(round(v * 100 / 255) for v in values)


class CmykConverter:
    """
    Convert sRGB hex colours to CMYK percentages through an output profile.

    fill() uses the profile (relative colorimetric with black point compensation),
    so its total ink limit applies and black becomes the profile's rich black.
    line() prints neutral greys with the black ink only: the grey's lightness,
    scaled between paper white and 100% K like black point compensation does, is
    matched on the profile's K-only tone scale.
    """

    def __init__(self, profile):
        self.profile = profile
        self.description = profile.description
        self.data = profile.data
        cmyk = _parse(profile.data, profile.path.name)
        srgb = ImageCms.createProfile("sRGB")
        lab = ImageCms.createProfile("LAB")
        relative = ImageCms.Intent.RELATIVE_COLORIMETRIC
        self._to_cmyk = ImageCms.buildTransform(
            srgb, cmyk, "RGB", "CMYK", renderingIntent=relative,
            flags=ImageCms.Flags.BLACKPOINTCOMPENSATION,
        )
        self._to_lab = ImageCms.buildTransform(srgb, lab, "RGB", "LAB", renderingIntent=relative)
        # L* of K = 0..100 % printed alone
        k_only = Image.new("CMYK", (101, 1))
        k_only.putdata([(0, 0, 0, round(k * 255 / 100)) for k in range(101)])
        lab_k = ImageCms.applyTransform(
            k_only, ImageCms.buildTransform(cmyk, lab, "CMYK", "LAB", renderingIntent=relative)
        )
        self._k_lightness = [lab_k.getpixel((k, 0))[0] * 100 / 255 for k in range(101)]
        self._fills, self._lines = {}, {}

    def fill(self, color):
        """CMYK percentages (c, m, y, k) for a filled area."""
        key = color.lower()
        if key not in self._fills:
            pixel = Image.new("RGB", (1, 1), hex_rgb(color))
            self._fills[key] = _percent(ImageCms.applyTransform(pixel, self._to_cmyk).getpixel((0, 0)))
        return self._fills[key]

    def line(self, color):
        """CMYK percentages for a line or text: black ink only for neutral greys."""
        key = color.lower()
        if key not in self._lines:
            self._lines[key] = self._k_only(color) if is_neutral(color) else self.fill(color)
        return self._lines[key]

    def _k_only(self, color):
        pixel = Image.new("RGB", (1, 1), hex_rgb(color))
        lightness = ImageCms.applyTransform(pixel, self._to_lab).getpixel((0, 0))[0] * 100 / 255
        paper, darkest = self._k_lightness[0], self._k_lightness[100]
        target = darkest + (paper - darkest) * lightness / 100
        k = min(range(101), key=lambda k: abs(self._k_lightness[k] - target))
        return (0, 0, 0, k)
