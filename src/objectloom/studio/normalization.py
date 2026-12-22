"""Safe reference/background ingestion normalization for Studio uploads.

The original uploaded bytes are preserved separately by ``UploadStore``. This
module decodes the uploaded image once under explicit pixel/format safety
limits, applies EXIF orientation and ICC -> sRGB conversion using the same
policy as the engine imaging contract, and aspect-preserving LANCZOS
downsampling only when the working copy would exceed the normalized working
pixel or maximum-dimension limits. No upscaling is performed.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, ImageCms, ImageOps, UnidentifiedImageError

from .errors import StudioError

_ORIENTATION_TAG = 0x0112
_ACCEPTED_MODES = frozenset({"RGB", "L", "P"})
_RESAMPLING_NAME = "LANCZOS"


@dataclass(frozen=True)
class NormalizedUpload:
    image: Image.Image
    normalized_width: int
    normalized_height: int
    working_png_bytes: bytes | None
    normalized_media_type: str
    normalized_display_name: str
    normalization: dict[str, Any]


def _invalid(message: str) -> StudioError:
    return StudioError("invalid_upload", message, 400)


def _convert_icc_to_srgb(rgb: Image.Image, profile_bytes: bytes) -> Image.Image:
    try:
        profile = ImageCms.ImageCmsProfile(BytesIO(profile_bytes))
        color_space = str(profile.profile.xcolor_space).strip()
    except (ImageCms.PyCMSError, OSError, ValueError, TypeError, AttributeError):
        raise _invalid("Uploaded image has an invalid ICC profile.") from None
    if color_space != "RGB":
        raise _invalid(
            f"Uploaded image ICC color space '{color_space}' is not supported."
        )
    try:
        converted = ImageCms.profileToProfile(
            rgb, profile, ImageCms.createProfile("sRGB"), outputMode="RGB"
        )
    except (ImageCms.PyCMSError, OSError, ValueError):
        raise _invalid("Uploaded image ICC color conversion failed.") from None
    if converted is None or converted.mode != "RGB" or converted.size != rgb.size:
        raise _invalid("Uploaded image ICC color conversion failed.")
    return converted


def _normalized_display_name(display_name: str) -> str:
    path = Path(display_name)
    stem = path.stem.strip() or "reference"
    return f"{stem}_normalized.png"


def normalize_upload_image(
    path: Path,
    *,
    role: str,
    display_name: str,
    media_type: str,
    max_source_pixels: int,
    max_working_pixels: int,
    max_dimension: int,
) -> NormalizedUpload:
    path = Path(path)
    try:
        with Image.open(path) as raw:
            width, height = raw.size
            if width < 1 or height < 1:
                raise _invalid(
                    "Uploaded image dimensions are outside the allowed range."
                )
            if width * height > max_source_pixels:
                raise _invalid(
                    "Uploaded image exceeds the "
                    f"{max_source_pixels // 1_000_000} MP decoded-pixel safety limit."
                )
            if bool(getattr(raw, "is_animated", False)):
                raise _invalid("Animated images are not supported.")
            raw.load()
            if raw.mode not in _ACCEPTED_MODES or "transparency" in raw.info:
                raise _invalid(f"Uploaded image mode '{raw.mode}' is not supported.")
            original_width, original_height = raw.size
            source_mode = raw.mode
            orientation_value = raw.getexif().get(_ORIENTATION_TAG)
            orientation = (
                int(orientation_value)
                if isinstance(orientation_value, (int, float))
                and not isinstance(orientation_value, bool)
                else None
            )
            profile_bytes = raw.info.get("icc_profile")
            exif_transposed = orientation not in (None, 1)
            oriented = ImageOps.exif_transpose(raw) if exif_transposed else raw
            rgb = oriented.convert("RGB")
            if profile_bytes:
                rgb = _convert_icc_to_srgb(rgb, profile_bytes)
                color_policy = "embedded_icc_converted_to_srgb"
            else:
                color_policy = "no_icc_assumed_srgb"
    except StudioError:
        raise
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
    ):
        raise _invalid(
            "Uploaded image cannot be decoded or is not supported."
        ) from None

    source_width, source_height = rgb.size
    scale = 1.0
    if source_width * source_height > max_working_pixels:
        scale = min(
            scale,
            math.sqrt(max_working_pixels / float(source_width * source_height)),
        )
    if max(source_width, source_height) > max_dimension:
        scale = min(scale, max_dimension / float(max(source_width, source_height)))

    resized = scale < 1.0
    if resized:
        target_width = max(1, int(source_width * scale))
        target_height = max(1, int(source_height * scale))
        while target_width * target_height > max_working_pixels:
            if target_width >= target_height and target_width > 1:
                target_width -= 1
            elif target_height > 1:
                target_height -= 1
            else:
                break
        while max(target_width, target_height) > max_dimension:
            if target_width >= target_height and target_width > 1:
                target_width -= 1
            elif target_height > 1:
                target_height -= 1
            else:
                break
        if target_width != source_width or target_height != source_height:
            rgb = rgb.resize((target_width, target_height), Image.Resampling.LANCZOS)
        else:
            resized = False
            target_width, target_height = source_width, source_height
    else:
        target_width, target_height = source_width, source_height

    needs_working_copy = bool(
        resized
        or exif_transposed
        or color_policy != "no_icc_assumed_srgb"
        or source_mode != "RGB"
    )
    working_png_bytes: bytes | None = None
    if needs_working_copy:
        # The normalized working copy is deliberately metadata-free: the
        # original upload remains the archival copy with its own EXIF/ICC.
        rgb.info.clear()
        buf = BytesIO()
        rgb.save(buf, format="PNG", optimize=False)
        working_png_bytes = buf.getvalue()
        normalized_media_type = "image/png"
        normalized_display_name = _normalized_display_name(display_name)
    else:
        normalized_media_type = media_type
        normalized_display_name = display_name

    applied_scale = (
        round(target_width / float(source_width), 6)
        if source_width and target_width != source_width
        else 1.0
    )
    normalization: dict[str, Any] = {
        "applied": needs_working_copy,
        "resized": resized,
        "exif_transposed": exif_transposed,
        "original_width": int(original_width),
        "original_height": int(original_height),
        "oriented_width": int(source_width),
        "oriented_height": int(source_height),
        "normalized_width": int(target_width),
        "normalized_height": int(target_height),
        "scale": applied_scale,
        "resampling": _RESAMPLING_NAME if resized else None,
        "exif_orientation": orientation,
        "source_mode": source_mode,
        "color_policy": color_policy,
        "output_media_type": normalized_media_type,
        "max_source_pixels": int(max_source_pixels),
        "max_working_pixels": int(max_working_pixels),
        "max_dimension": int(max_dimension),
    }
    return NormalizedUpload(
        image=rgb,
        normalized_width=target_width,
        normalized_height=target_height,
        working_png_bytes=working_png_bytes,
        normalized_media_type=normalized_media_type,
        normalized_display_name=normalized_display_name,
        normalization=normalization,
    )
