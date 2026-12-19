from __future__ import annotations

import numpy as np

from objectloom.evaluation.color import (
    compute_color_metrics,
    delta_e00,
    extract_normalized_patch,
    srgb_to_lab,
)


def test_srgb_to_lab_pure_colors():
    # Pure White RGB (255, 255, 255) -> L* ≈ 100, a* ≈ 0, b* ≈ 0
    white_rgb = np.array([[[255, 255, 255]]], dtype=np.uint8)
    white_lab = srgb_to_lab(white_rgb)[0, 0]
    assert np.isclose(white_lab[0], 100.0, atol=0.5)
    assert np.isclose(white_lab[1], 0.0, atol=0.5)
    assert np.isclose(white_lab[2], 0.0, atol=0.5)

    # Pure Black RGB (0, 0, 0) -> L* ≈ 0, a* ≈ 0, b* ≈ 0
    black_rgb = np.array([[[0, 0, 0]]], dtype=np.uint8)
    black_lab = srgb_to_lab(black_rgb)[0, 0]
    assert np.isclose(black_lab[0], 0.0, atol=0.1)


def test_delta_e00_identical_colors_is_zero():
    lab1 = (50.0, 10.0, -20.0)
    lab2 = (50.0, 10.0, -20.0)
    de = delta_e00(lab1, lab2)
    assert np.isclose(de, 0.0, atol=1e-7)


def test_delta_e00_known_values():
    # Pair 1: Moderate lightness difference
    lab_a = (50.0, 2.6772, -79.7751)
    lab_b = (50.0, 0.0000, -82.7485)
    de = delta_e00(lab_a, lab_b)
    assert de > 0.0
    assert np.isclose(de, 2.0425, atol=0.01)

    # Pair 2: Hue difference
    lab_c = (50.0, 2.4900, -13.8000)
    lab_d = (50.0, -2.4900, 13.8000)
    de2 = delta_e00(lab_c, lab_d)
    assert de2 > 10.0


def test_extract_normalized_patch():
    img = np.zeros((100, 200, 3), dtype=np.uint8)
    img[20:60, 40:100] = 128
    box = (0.2, 0.2, 0.5, 0.6)  # x0=40, y0=20, x1=100, y1=60
    p = extract_normalized_patch(img, box)
    assert p.shape == (40, 60, 3)
    assert np.all(p == 128)


def test_compute_color_metrics_with_patches():
    ref_rgb = np.full((100, 100, 3), 200, dtype=np.uint8)
    cand_rgb = np.full((100, 100, 3), 200, dtype=np.uint8)
    # Slightly alter candidate in one patch
    cand_rgb[10:30, 10:30] = [210, 200, 190]

    patches = {
        "identical_patch": ((0.5, 0.5, 0.8, 0.8), (0.5, 0.5, 0.8, 0.8)),
        "shifted_patch": ((0.1, 0.1, 0.3, 0.3), (0.1, 0.1, 0.3, 0.3)),
    }

    metrics = compute_color_metrics(
        ref_rgb, cand_rgb, patches, annotation_status="approved"
    )
    assert "delta_e00_identical_patch" in metrics
    assert np.isclose(metrics["delta_e00_identical_patch"].value, 0.0, atol=1e-5)
    assert "delta_e00_shifted_patch" in metrics
    assert metrics["delta_e00_shifted_patch"].value > 0.0
    assert metrics["mean_delta_e00"].value is not None
