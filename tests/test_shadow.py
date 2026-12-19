from __future__ import annotations

import numpy as np
import pytest

from objectloom.contracts import (
    InvalidInputError,
    InvalidMaskError,
    ShadowParameters,
    SupportAnchor,
)
from objectloom.shadow import estimate_support_anchor, synthesize_contact_shadow


def test_estimate_support_anchor_calculates_correct_baseline():
    mask = np.zeros((100, 100), dtype=np.uint8)
    # Product occupies y=20..80, x=30..70
    mask[20:81, 30:71] = 255

    anchor = estimate_support_anchor(mask)
    assert anchor.y == 80
    assert anchor.x == 50
    assert anchor.width == 41
    assert anchor.estimated_automatically is True


def test_estimate_support_anchor_ignores_low_alpha_outliers():
    mask = np.zeros((100, 100), dtype=np.uint8)
    # Main product body: y=20..80, x=30..70 with alpha=255
    mask[20:81, 30:71] = 255
    # Low-alpha noise / stray outlier at y=95, x=10 with alpha=30
    mask[95, 10] = 30

    anchor = estimate_support_anchor(mask)
    # The outlier at y=95 must be ignored by the conservative threshold (min_alpha=128)
    assert anchor.y == 80
    assert anchor.x == 50
    assert anchor.width == 41


def test_estimate_support_anchor_fallback_when_all_alpha_low():
    mask = np.zeros((100, 100), dtype=np.uint8)
    # Object with only soft low alpha (< 128)
    mask[30:60, 40:60] = 80

    anchor = estimate_support_anchor(mask)
    assert anchor.y == 59
    assert anchor.x == 49
    assert anchor.width == 20


def test_estimate_support_anchor_rejects_empty_mask():
    empty_mask = np.zeros((50, 50), dtype=np.uint8)
    with pytest.raises(InvalidMaskError, match="empty mask"):
        estimate_support_anchor(empty_mask)


def test_synthesize_contact_shadow_disabled_returns_original_background():
    bg = np.full((100, 100, 3), 200, dtype=np.uint8)
    anchor = SupportAnchor(y=50, x=50, width=30)
    params = ShadowParameters(enabled=False)

    shadowed, mask = synthesize_contact_shadow(bg, anchor, params)
    assert np.array_equal(shadowed, bg)
    assert np.all(mask == 0)


def test_synthesize_contact_shadow_zero_opacity_returns_original_background():
    bg = np.full((100, 100, 3), 200, dtype=np.uint8)
    anchor = SupportAnchor(y=50, x=50, width=30)
    params = ShadowParameters(enabled=True, opacity=0.0)

    shadowed, mask = synthesize_contact_shadow(bg, anchor, params)
    assert np.array_equal(shadowed, bg)
    assert np.all(mask == 0)


def test_synthesize_contact_shadow_modifies_background_under_anchor():
    bg = np.full((100, 100, 3), 240, dtype=np.uint8)
    anchor = SupportAnchor(y=70, x=50, width=40)
    params = ShadowParameters(
        enabled=True, opacity=0.6, offset_x=0, offset_y=4, spread=0.8, softness=10.0
    )

    shadowed, mask = synthesize_contact_shadow(bg, anchor, params)
    assert shadowed.shape == bg.shape
    assert mask.shape == (100, 100)

    # Shadow should be darkest near contact point (x=50, y=74)
    contact_pixel = shadowed[74, 50]
    far_pixel = shadowed[10, 10]

    assert np.all(contact_pixel < bg[74, 50])
    assert np.all(far_pixel == bg[10, 10])
    assert mask[74, 50] > 0
    assert mask[10, 10] == 0


def test_synthesize_contact_shadow_clipped_to_canvas_boundaries():
    bg = np.full((50, 50, 3), 200, dtype=np.uint8)
    # Anchor near corner
    anchor = SupportAnchor(y=48, x=48, width=20)
    params = ShadowParameters(enabled=True, opacity=0.5, spread=1.0, softness=15.0)

    shadowed, mask = synthesize_contact_shadow(bg, anchor, params)
    assert shadowed.shape == (50, 50, 3)
    assert mask.shape == (50, 50)
    assert not np.isnan(shadowed).any()
    assert shadowed.dtype == np.uint8


def test_synthesize_contact_shadow_is_deterministic():
    bg = np.full((80, 80, 3), 180, dtype=np.uint8)
    anchor = SupportAnchor(y=60, x=40, width=30)
    params = ShadowParameters(enabled=True, opacity=0.5, softness=12.0)

    shadowed1, mask1 = synthesize_contact_shadow(bg, anchor, params)
    shadowed2, mask2 = synthesize_contact_shadow(bg, anchor, params)

    assert np.array_equal(shadowed1, shadowed2)
    assert np.array_equal(mask1, mask2)


def test_synthesize_contact_shadow_parameter_validation():
    anchor = SupportAnchor(y=25, x=25, width=20)

    with pytest.raises(InvalidInputError, match="uint8 RGB array"):
        synthesize_contact_shadow(
            np.zeros((50, 50), dtype=np.uint8), anchor, ShadowParameters()
        )
