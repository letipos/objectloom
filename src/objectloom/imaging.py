"""Input loading and normalization.

Adapted from ``notebooks/_objectloom_fidelity.py::load_rgb`` (EXIF transpose,
ICC -> sRGB) and ``notebooks/09_pixel_preserving_composition.ipynb`` cell 7
(``ImageOps.fit`` cover-crop of the background).

Normalization policy (documented in ``docs/M1_FIDELITY.md``):

* EXIF orientation is applied exactly once, here, via ``ImageOps.exif_transpose``.
  Downstream stages (segmentation, saved PNGs) receive an image without an
  orientation tag.
* Accepted modes: ``RGB``, ``L``, ``P`` without transparency. Anything with an
  alpha channel, CMYK, 16-bit etc. is rejected instead of silently flattened.
* ICC: an embedded RGB profile is converted to sRGB (Pillow/LittleCMS, default
  rendering intent). An unreadable profile or a non-RGB profile is an error.
  Without a profile the pixel values are *assumed* to be sRGB and unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageCms, ImageOps, UnidentifiedImageError

from objectloom.contracts import InvalidInputError

_ORIENTATION_TAG = 0x0112
_ACCEPTED_MODES = frozenset({"RGB", "L", "P"})
BACKGROUND_INTERPOLATION = "LANCZOS"
BACKGROUND_ALIGNMENT = "centered cover-crop (ImageOps.fit, centering=(0.5, 0.5))"


@dataclass(frozen=True)
class NormalizedImage:
    image: Image.Image  # mode "RGB", no EXIF orientation pending
    original_size: tuple[int, int]
    original_mode: str
    exif_orientation: int | None
    color_policy: str

    @property
    def size(self) -> tuple[int, int]:
        return self.image.size


@dataclass(frozen=True)
class BackgroundFit:
    policy: str
    source_size: tuple[int, int]
    effective_size: tuple[int, int]
    interpolation: str | None
    alignment: str | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "policy": self.policy,
            "source_size": list(self.source_size),
            "effective_size": list(self.effective_size),
            "interpolation": self.interpolation,
            "alignment": self.alignment,
        }


def load_normalized_rgb(path: Path, *, role: str, max_pixels: int) -> NormalizedImage:
    """Decode ``path`` to an sRGB-interpreted 8-bit RGB image.

    ``role`` ("reference" / "background") is used in error messages instead of
    the filesystem path.
    """
    path = Path(path)
    if not path.is_file():
        raise InvalidInputError(f"{role} image does not exist or is not a file")
    try:
        with Image.open(path) as raw:
            width, height = raw.size
            if width < 1 or height < 1 or width * height > max_pixels:
                raise InvalidInputError(
                    f"{role} image dimensions are outside the allowed range"
                )
            raw.load()  # surface truncated/corrupt data here
            if raw.mode not in _ACCEPTED_MODES or "transparency" in raw.info:
                raise InvalidInputError(
                    f"{role} image mode '{raw.mode}' is not supported"
                )
            original_size = raw.size
            original_mode = raw.mode
            orientation = raw.getexif().get(_ORIENTATION_TAG)
            profile_bytes = raw.info.get("icc_profile")
            oriented = ImageOps.exif_transpose(raw)
            rgb = oriented.convert("RGB")
    except InvalidInputError:
        raise
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
    ):
        raise InvalidInputError(f"{role} image cannot be decoded") from None

    if profile_bytes:
        rgb = _convert_icc_to_srgb(rgb, profile_bytes, role)
        policy = "embedded_icc_converted_to_srgb"
    else:
        policy = "no_icc_assumed_srgb"
    return NormalizedImage(
        image=rgb,
        original_size=original_size,
        original_mode=original_mode,
        exif_orientation=int(orientation) if orientation is not None else None,
        color_policy=policy,
    )


def _convert_icc_to_srgb(
    rgb: Image.Image, profile_bytes: bytes, role: str
) -> Image.Image:
    try:
        profile = ImageCms.ImageCmsProfile(BytesIO(profile_bytes))
        color_space = str(profile.profile.xcolor_space).strip()
    except (ImageCms.PyCMSError, OSError, ValueError, TypeError, AttributeError):
        raise InvalidInputError(f"{role} image has an invalid ICC profile") from None
    if color_space != "RGB":
        raise InvalidInputError(
            f"{role} image ICC color space '{color_space}' is not supported"
        )
    try:
        converted = ImageCms.profileToProfile(
            rgb, profile, ImageCms.createProfile("sRGB"), outputMode="RGB"
        )
    except (ImageCms.PyCMSError, OSError, ValueError):
        raise InvalidInputError(f"{role} image ICC conversion failed") from None
    if converted is None or converted.mode != "RGB" or converted.size != rgb.size:
        raise InvalidInputError(f"{role} image ICC conversion failed")
    return converted


def fit_background(
    background: Image.Image, size: tuple[int, int]
) -> tuple[Image.Image, BackgroundFit]:
    """Return a background with exactly ``size``.

    Matching dimensions: pixels are returned unchanged. Otherwise a centered
    cover-crop with LANCZOS is applied (aspect ratio preserved, never
    stretched). The foreground is never touched.
    """
    if background.mode != "RGB":
        raise InvalidInputError("background must be an RGB image")
    if background.size == size:
        return background, BackgroundFit(
            "unchanged_matching_dimensions", size, size, None, None
        )
    fitted = ImageOps.fit(
        background, size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5)
    )
    if fitted.size != size or fitted.mode != "RGB":
        raise InvalidInputError("background fitting failed")
    return fitted, BackgroundFit(
        "cover_crop",
        background.size,
        fitted.size,
        BACKGROUND_INTERPOLATION,
        BACKGROUND_ALIGNMENT,
    )


def to_rgb_array(image: Image.Image) -> np.ndarray:
    """(H, W, 3) uint8 copy of an RGB image."""
    if image.mode != "RGB":
        raise InvalidInputError("expected an RGB image")
    return np.array(image, dtype=np.uint8)
