from __future__ import annotations

import numpy as np
import pytest
from helpers import make_alpha, noise_rgb

from objectloom.compose import (
    apply_alpha_policy,
    composite_rgb_alpha,
    mask_statistics,
    require_usable_mask,
)
from objectloom.contracts import AlphaPolicy, InvalidInputError, InvalidMaskError


def test_opaque_alpha_preserves_foreground_exactly():
    fg, bg = noise_rgb(1), noise_rgb(2)
    out = composite_rgb_alpha(fg, bg, np.full(fg.shape[:2], 255, np.uint8))
    assert np.array_equal(out, fg)


def test_transparent_alpha_preserves_background_exactly():
    fg, bg = noise_rgb(1), noise_rgb(2)
    out = composite_rgb_alpha(fg, bg, np.zeros(fg.shape[:2], np.uint8))
    assert np.array_equal(out, bg)


def test_partial_alpha_blends_with_documented_rounding():
    fg = np.full((1, 1, 3), (200, 0, 255), np.uint8)
    bg = np.full((1, 1, 3), (100, 255, 0), np.uint8)
    out = composite_rgb_alpha(fg, bg, np.array([[128]], np.uint8))
    # (200*128 + 100*127 + 127)//255 = 150 ; (0 + 255*127 + 127)//255 = 127 ; (255*128 + 127)//255 = 128
    assert out[0, 0].tolist() == [150, 127, 128]


def test_blend_matches_exact_rational_rounding_for_all_value_pairs():
    fg_values, bg_values = np.meshgrid(np.arange(256), np.arange(256), indexing="ij")
    for a in (0, 1, 2, 64, 127, 128, 129, 253, 254, 255):
        fg = np.repeat(fg_values.astype(np.uint8)[..., None], 3, axis=2)
        bg = np.repeat(bg_values.astype(np.uint8)[..., None], 3, axis=2)
        out = composite_rgb_alpha(fg, bg, np.full((256, 256), a, np.uint8))
        exact = (
            2 * (fg_values * a + bg_values * (255 - a)) + 255
        ) // 510  # round(x/255)
        assert np.array_equal(out[..., 0], exact.astype(np.uint8))


def test_no_integer_overflow_at_extremes():
    fg = np.full((2, 2, 3), 255, np.uint8)
    bg = np.full((2, 2, 3), 255, np.uint8)
    out = composite_rgb_alpha(fg, bg, np.array([[1, 128], [254, 255]], np.uint8))
    assert (out == 255).all()
    out = composite_rgb_alpha(
        np.zeros_like(fg), np.zeros_like(bg), np.full((2, 2), 254, np.uint8)
    )
    assert (out == 0).all()


def test_composite_does_not_modify_inputs():
    fg, bg, alpha = noise_rgb(1), noise_rgb(2), make_alpha()
    copies = fg.copy(), bg.copy(), alpha.copy()
    composite_rgb_alpha(fg, bg, alpha)
    assert np.array_equal(fg, copies[0])
    assert np.array_equal(bg, copies[1])
    assert np.array_equal(alpha, copies[2])


@pytest.mark.parametrize(
    ("fg", "bg", "alpha", "error"),
    [
        (
            noise_rgb(1),
            noise_rgb(2, (10, 10)),
            make_alpha(),
            InvalidInputError,
        ),  # size mismatch
        (
            noise_rgb(1),
            noise_rgb(2),
            make_alpha((10, 10)),
            InvalidMaskError,
        ),  # alpha size
        (noise_rgb(1)[..., :2], noise_rgb(2)[..., :2], make_alpha(), InvalidInputError),
        (
            noise_rgb(1).astype(np.float32),
            noise_rgb(2),
            make_alpha(),
            InvalidInputError,
        ),
        (noise_rgb(1), noise_rgb(2), make_alpha().astype(np.float32), InvalidMaskError),
        (noise_rgb(1), noise_rgb(2), make_alpha()[..., None], InvalidMaskError),
        (noise_rgb(1), noise_rgb(2), make_alpha().astype(np.int16), InvalidMaskError),
    ],
)
def test_invalid_shapes_and_dtypes_are_rejected(fg, bg, alpha, error):
    with pytest.raises(error):
        composite_rgb_alpha(fg, bg, alpha)


@pytest.mark.parametrize(
    ("value", "expected"), [(248, 248), (249, 249), (250, 255), (254, 255), (255, 255)]
)
def test_default_alpha_threshold_boundaries(value, expected):
    raw = np.array([[value]], np.uint8)
    assert apply_alpha_policy(raw, AlphaPolicy()).effective[0, 0] == expected


def test_disabled_snapping_keeps_all_values():
    raw = np.array([[0, 1, 249, 250, 254, 255]], np.uint8)
    result = apply_alpha_policy(raw, AlphaPolicy(opaque_threshold=255))
    assert np.array_equal(result.effective, raw)
    assert result.changed_pixels == 0


def test_intermediate_alpha_values_are_preserved_by_default():
    raw = np.arange(0, 250, dtype=np.uint8).reshape(1, -1)
    result = apply_alpha_policy(raw, AlphaPolicy())
    assert np.array_equal(result.effective, raw)


def test_transparent_threshold_snaps_low_values_only_when_configured():
    raw = np.array([[0, 1, 5, 6]], np.uint8)
    assert np.array_equal(apply_alpha_policy(raw, AlphaPolicy()).effective, raw)
    result = apply_alpha_policy(raw, AlphaPolicy(transparent_threshold=5))
    assert result.effective.tolist() == [[0, 0, 0, 6]]
    assert result.snapped_to_transparent == 2


def test_policy_counts_changed_pixels_and_keeps_raw_mask_immutable():
    raw = make_alpha()
    raw.setflags(write=False)  # a write attempt would raise
    before = raw.copy()
    result = apply_alpha_policy(raw, AlphaPolicy())
    assert np.array_equal(raw, before)
    assert result.effective is not raw
    expected = int(((raw >= 250) & (raw != 255)).sum())
    assert result.snapped_to_opaque == expected > 0
    assert result.changed_pixels == expected


@pytest.mark.parametrize(
    ("opaque", "transparent"),
    [(0, 0), (256, 0), (250, -1), (250, 255), (10, 10), (10, 20)],
)
def test_alpha_policy_validation(opaque, transparent):
    with pytest.raises(InvalidInputError):
        AlphaPolicy(opaque_threshold=opaque, transparent_threshold=transparent)


def test_alpha_policy_rejects_non_integers():
    with pytest.raises(InvalidInputError):
        AlphaPolicy(opaque_threshold=250.0)  # type: ignore[arg-type]
    with pytest.raises(InvalidInputError):
        AlphaPolicy(opaque_threshold=True)  # type: ignore[arg-type]


def test_mask_statistics():
    alpha = np.array([[0, 0, 100], [255, 255, 255]], np.uint8)
    stats = mask_statistics(alpha)
    assert stats["pixels"] == 6
    assert stats["transparent_pixels"] == 2
    assert stats["opaque_pixels"] == 3
    assert stats["partial_pixels"] == 1
    assert stats["nonzero_pixels"] == 4
    assert stats["opaque_coverage"] == 0.5  # legacy key
    assert stats["opaque_coverage_of_image"] == 0.5
    assert (
        stats["opaque_coverage_of_nontransparent_mask"] == 0.75
    )  # 3 / 4 non-zero pixels
    assert (stats["min"], stats["max"]) == (0, 255)


def test_nontransparent_coverage_is_none_without_nonzero_pixels():
    stats = mask_statistics(np.zeros((3, 3), np.uint8))
    assert stats["opaque_coverage_of_nontransparent_mask"] is None
    assert stats["opaque_coverage_of_image"] == 0.0
    assert stats["opaque_coverage"] == 0.0


@pytest.mark.parametrize(
    "alpha",
    [
        np.zeros((4, 4), np.uint8),  # empty
        np.full((4, 4), 255, np.uint8),  # fully opaque
        np.full((4, 4), 100, np.uint8),  # no opaque pixel
    ],
)
def test_degenerate_pipeline_masks_are_rejected(alpha):
    with pytest.raises(InvalidMaskError):
        require_usable_mask(alpha)


def test_usable_mask_is_accepted():
    require_usable_mask(make_alpha())
