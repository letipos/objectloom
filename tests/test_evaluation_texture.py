from __future__ import annotations

import numpy as np

from objectloom.evaluation.texture import (
    compute_patch_gradient_rms,
    compute_texture_metrics,
)


def test_compute_patch_gradient_rms_flat_image_is_zero():
    flat_patch = np.full((64, 64, 3), 120, dtype=np.uint8)
    rms = compute_patch_gradient_rms(flat_patch)
    assert np.isclose(rms, 0.0, atol=1e-5)


def test_compute_patch_gradient_rms_textured_image_positive():
    rng = np.random.default_rng(42)
    textured_patch = rng.integers(0, 256, (64, 64, 3), dtype=np.uint8)
    rms = compute_patch_gradient_rms(textured_patch)
    assert rms > 5.0


def test_compute_texture_metrics_with_patches():
    ref_rgb = np.zeros((100, 100, 3), dtype=np.uint8)
    # Add high-frequency checkerboard pattern to ref
    ref_rgb[::2, ::2] = 255

    cand_rgb = ref_rgb.copy()

    patches = {
        "glaze_patch": ((0.2, 0.2, 0.6, 0.6), (0.2, 0.2, 0.6, 0.6)),
    }

    metrics = compute_texture_metrics(
        ref_rgb, cand_rgb, patches, annotation_status="approved"
    )
    assert "texture_grad_rms_glaze_patch" in metrics
    assert metrics["texture_grad_rms_glaze_patch"].value > 0.0
    assert np.isclose(metrics["mean_texture_gradient_error"].value, 0.0, atol=1e-5)
