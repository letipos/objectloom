from __future__ import annotations

import numpy as np
from PIL import Image, ImageFilter

from objectloom.evaluation.color import compute_color_metrics, delta_e00, srgb_to_lab
from objectloom.evaluation.geometry import compute_geometry_metrics
from objectloom.evaluation.texture import (
    compute_patch_gradient_rms,
    compute_texture_metrics,
)


def test_control_identical_images_and_masks():
    rng = np.random.default_rng(123)
    ref_rgb = rng.integers(50, 200, (100, 100, 3), dtype=np.uint8)
    cand_rgb = ref_rgb.copy()

    mask = np.zeros((100, 100), dtype=np.uint8)
    mask[20:80, 25:75] = 255

    patches = {
        "center": ((0.3, 0.3, 0.7, 0.7), (0.3, 0.3, 0.7, 0.7)),
    }

    geo = compute_geometry_metrics(mask, mask, same_viewpoint=True)
    assert geo["frame_iou"].value == 1.0
    assert geo["bbox_normalized_iou"].value == 1.0
    assert geo["relative_aspect_error"].value == 0.0

    color = compute_color_metrics(
        ref_rgb, cand_rgb, patches, ref_mask=mask, cand_mask=mask
    )
    assert np.isclose(color["mean_delta_e00"].value, 0.0, atol=1e-5)

    texture = compute_texture_metrics(
        ref_rgb, cand_rgb, patches, ref_mask=mask, cand_mask=mask
    )
    assert np.isclose(texture["mean_texture_gradient_error"].value, 0.0, atol=1e-5)


def test_control_controlled_translation():
    mask_ref = np.zeros((100, 100), dtype=np.uint8)
    mask_ref[10:50, 10:50] = 255

    mask_cand = np.zeros((100, 100), dtype=np.uint8)
    mask_cand[40:80, 40:80] = 255  # Shifted diagonally

    geo = compute_geometry_metrics(mask_ref, mask_cand, same_viewpoint=True)
    assert geo["frame_iou"].value < 0.5  # Frame IoU drops due to shift
    assert (
        geo["bbox_normalized_iou"].value == 1.0
    )  # Normalized IoU is translation-invariant
    assert geo["relative_aspect_error"].value == 0.0


def test_control_aspect_ratio_distortion():
    mask_ref = np.zeros((100, 100), dtype=np.uint8)
    mask_ref[20:60, 20:60] = 255  # 40x40 -> AR = 1.0

    mask_cand = np.zeros((100, 100), dtype=np.uint8)
    mask_cand[20:60, 20:80] = 255  # 60w x 40h -> AR = 1.5

    geo = compute_geometry_metrics(mask_ref, mask_cand, same_viewpoint=True)
    assert np.isclose(geo["reference_bbox_aspect_ratio"].value, 1.0, atol=0.05)
    assert np.isclose(geo["candidate_bbox_aspect_ratio"].value, 1.5, atol=0.05)
    assert np.isclose(geo["relative_aspect_error"].value, 0.5, atol=0.05)


def test_control_local_color_perturbation():
    base_rgb = np.full((50, 50, 3), [100, 150, 200], dtype=np.uint8)
    lab_base = srgb_to_lab(base_rgb)[0, 0]

    de_prev = 0.0
    for shift in [5, 15, 30, 60]:
        perturbed_rgb = np.clip(
            base_rgb.astype(int) + [shift, -shift // 2, shift // 3], 0, 255
        ).astype(np.uint8)
        lab_pert = srgb_to_lab(perturbed_rgb)[0, 0]
        de = delta_e00(lab_base, lab_pert)
        assert de > de_prev  # Monotonically increasing Delta E00
        de_prev = de


def test_control_texture_smoothing():
    rng = np.random.default_rng(99)
    noisy_patch = rng.integers(40, 220, (64, 64, 3), dtype=np.uint8)
    blurred_img = Image.fromarray(noisy_patch).filter(
        ImageFilter.GaussianBlur(radius=3.0)
    )
    blurred_patch = np.array(blurred_img)

    rms_sharp = compute_patch_gradient_rms(noisy_patch)
    rms_blurred = compute_patch_gradient_rms(blurred_patch)

    assert rms_blurred < rms_sharp * 0.5  # Significant gradient drop on smoothing


def test_control_missing_annotations_produces_explicit_nulls():
    ref = np.zeros((50, 50, 3), dtype=np.uint8)
    cand = np.zeros((50, 50, 3), dtype=np.uint8)

    geo = compute_geometry_metrics(None, None)
    assert geo["frame_iou"].value is None
    assert geo["frame_iou"].limitations is not None

    color = compute_color_metrics(ref, cand, patches=None)
    assert color["mean_delta_e00"].value is None
    assert color["mean_delta_e00"].annotation_status == "missing"

    texture = compute_texture_metrics(ref, cand, patches=None)
    assert texture["mean_texture_gradient_error"].value is None
