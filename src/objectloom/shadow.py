"""Deterministic contact shadow synthesis and support anchor estimation (M3).

Heuristic contact shadow localized near the product base; not learned or
physically simulated full cast shadow.

Operates deterministically using NumPy and Pillow ImageFilter.
"""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from objectloom.contracts import (
    InvalidInputError,
    InvalidMaskError,
    ShadowParameters,
    SupportAnchor,
)

ANCHOR_MIN_ALPHA: int = 128


def estimate_support_anchor(
    effective_alpha: np.ndarray,
    min_alpha: int = ANCHOR_MIN_ALPHA,
) -> SupportAnchor:
    """Estimate the contact anchor point and width from the product mask.

    Uses a conservative alpha threshold (default >= 128) to ignore low-alpha
    halos, soft fringes or isolated noise outliers at the product boundary.
    Falls back to alpha > 0 if no pixels satisfy the threshold.
    """
    if (
        not isinstance(effective_alpha, np.ndarray)
        or effective_alpha.dtype != np.uint8
        or effective_alpha.ndim != 2
    ):
        raise InvalidMaskError("effective_alpha must be a 2-D uint8 array")

    foreground_mask = effective_alpha >= min_alpha
    if not np.any(foreground_mask):
        foreground_mask = effective_alpha > 0

    if not np.any(foreground_mask):
        raise InvalidMaskError("Cannot estimate support anchor on an empty mask")

    y_coords, x_coords = np.where(foreground_mask)
    y_min, y_max = int(y_coords.min()), int(y_coords.max())
    obj_height = y_max - y_min + 1

    # Take the bottom slice of the product (lowest 3% of height or at least 2px)
    slice_height = max(2, int(obj_height * 0.03))
    y_threshold = max(y_min, y_max - slice_height)

    base_mask = y_coords >= y_threshold
    x_base = x_coords[base_mask]
    if len(x_base) == 0:
        x_base = x_coords

    x_min = int(x_base.min())
    x_max = int(x_base.max())
    x_center = (x_min + x_max) // 2
    contact_width = max(1, x_max - x_min + 1)

    return SupportAnchor(
        y=y_max,
        x=x_center,
        width=contact_width,
        estimated_automatically=True,
    )


def _srgb_to_linear(rgb_uint8: np.ndarray) -> np.ndarray:
    """Decode 8-bit sRGB to linear light float [0.0, 1.0]."""
    c = rgb_uint8.astype(np.float64) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _linear_to_srgb(linear: np.ndarray) -> np.ndarray:
    """Encode linear light float [0.0, 1.0] to quantized 8-bit sRGB."""
    linear_clamped = np.clip(linear, 0.0, 1.0)
    srgb = np.where(
        linear_clamped <= 0.0031308,
        12.92 * linear_clamped,
        1.055 * (linear_clamped ** (1.0 / 2.4)) - 0.055,
    )
    return np.clip(np.round(srgb * 255.0), 0, 255).astype(np.uint8)


def synthesize_contact_shadow(
    background: np.ndarray,
    anchor: SupportAnchor,
    params: ShadowParameters,
) -> tuple[np.ndarray, np.ndarray]:
    """Synthesize a soft contact shadow on the background at the support anchor.

    Performs sRGB decoding -> linear-light blending -> sRGB encoding -> uint8 quantization.

    Returns:
        tuple[np.ndarray, np.ndarray]: (background_shadowed, shadow_mask)
        both matching the spatial dimensions of background.
    """
    if (
        not isinstance(background, np.ndarray)
        or background.dtype != np.uint8
        or background.ndim != 3
        or background.shape[2] != 3
    ):
        raise InvalidInputError("background must be a uint8 RGB array (H, W, 3)")

    height, width = background.shape[:2]
    if height < 1 or width < 1:
        raise InvalidInputError("background dimensions must be at least 1x1")

    # If shadow is disabled or has zero opacity, return unshadowed background
    if not params.enabled or params.opacity <= 0.0:
        empty_mask = np.zeros((height, width), dtype=np.uint8)
        return background.copy(), empty_mask

    cx = float(anchor.x + params.offset_x)
    cy = float(anchor.y + params.offset_y)
    rx = max(4.0, (anchor.width / 2.0) * params.spread)
    ry = max(2.0, rx * 0.25)

    # Render base contact ellipse onto canvas
    shadow_img = Image.new("L", (width, height), color=0)
    draw = ImageDraw.Draw(shadow_img)

    bbox = [cx - rx, cy - ry, cx + rx, cy + ry]
    draw.ellipse(bbox, fill=255)

    if params.softness > 0.0:
        shadow_img = shadow_img.filter(ImageFilter.GaussianBlur(radius=params.softness))

    raw_shadow_arr = np.asarray(shadow_img, dtype=np.float64) / 255.0
    effective_shadow_float = raw_shadow_arr * float(params.opacity)

    # 8-bit shadow mask artifact
    shadow_mask_uint8 = np.clip(
        np.round(effective_shadow_float * 255.0), 0, 255
    ).astype(np.uint8)

    # 1. sRGB decoding to linear light
    bg_linear = _srgb_to_linear(background)
    shadow_color_uint8 = np.array(params.color, dtype=np.uint8)
    shadow_color_linear = _srgb_to_linear(shadow_color_uint8)

    # 2. Linear-light blending
    shadow_weight = effective_shadow_float[..., None]
    shadowed_linear = (
        bg_linear * (1.0 - shadow_weight) + shadow_color_linear * shadow_weight
    )

    # 3. sRGB encoding and uint8 quantization
    shadowed_bg = _linear_to_srgb(shadowed_linear)

    return shadowed_bg, shadow_mask_uint8
