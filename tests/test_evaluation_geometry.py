from __future__ import annotations

import numpy as np

from objectloom.evaluation.geometry import (
    compute_bbox_aspect_ratio,
    compute_geometry_metrics,
    compute_mask_iou,
    compute_normalized_silhouette_mask,
)


def test_mask_iou_identical_masks():
    m1 = np.zeros((100, 100), dtype=np.uint8)
    m1[20:80, 20:80] = 255
    m2 = m1.copy()

    iou = compute_mask_iou(m1, m2)
    assert iou == 1.0


def test_mask_iou_disjoint_masks():
    m1 = np.zeros((100, 100), dtype=np.uint8)
    m1[10:30, 10:30] = 255
    m2 = np.zeros((100, 100), dtype=np.uint8)
    m2[50:80, 50:80] = 255

    iou = compute_mask_iou(m1, m2)
    assert iou == 0.0


def test_compute_bbox_aspect_ratio():
    m = np.zeros((100, 100), dtype=np.uint8)
    # Width = 60, Height = 30 -> AR = 2.0
    m[10:40, 20:80] = 255
    ar = compute_bbox_aspect_ratio(m)
    assert np.isclose(ar, 2.0, atol=0.05)


def test_normalized_silhouette_mask_translation_invariance():
    m1 = np.zeros((100, 100), dtype=np.uint8)
    m1[10:50, 10:50] = 255

    m2 = np.zeros((100, 100), dtype=np.uint8)
    m2[40:80, 50:90] = 255  # Same square shape, translated

    norm1 = compute_normalized_silhouette_mask(m1, canvas_size=128)
    norm2 = compute_normalized_silhouette_mask(m2, canvas_size=128)

    iou = compute_mask_iou(norm1, norm2)
    assert iou == 1.0


def test_compute_geometry_metrics():
    m_ref = np.zeros((100, 100), dtype=np.uint8)
    m_ref[20:80, 20:80] = 255
    m_cand = m_ref.copy()

    metrics = compute_geometry_metrics(
        m_ref, m_cand, same_viewpoint=True, annotation_status="verified"
    )
    assert metrics["frame_iou"].value == 1.0
    assert metrics["bbox_normalized_iou"].value == 1.0
    assert metrics["relative_aspect_error"].value == 0.0
