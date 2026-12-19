"""Geometry Fidelity metrics for the Objectloom Evaluation Engine (M4).

Implements silhouette IoU, bounding-box aspect ratio and normalized silhouette
comparisons without ungrounded deformable alignment or perspective stretching.
"""

from __future__ import annotations

import numpy as np
from PIL import Image

from objectloom.contracts import InvalidMaskError
from objectloom.evaluation.contracts import MetricResult


def compute_mask_iou(mask_a: np.ndarray, mask_b: np.ndarray) -> float | None:
    """Compute Intersection over Union between two binary masks."""
    if mask_a.shape != mask_b.shape:
        raise InvalidMaskError(
            f"Mask dimensions do not match for IoU: {mask_a.shape} vs {mask_b.shape}"
        )
    bin_a = mask_a > 0
    bin_b = mask_b > 0
    union = np.logical_or(bin_a, bin_b).sum()
    if union == 0:
        return None
    intersection = np.logical_and(bin_a, bin_b).sum()
    return float(intersection / union)


def compute_bbox_aspect_ratio(mask: np.ndarray) -> float:
    """Calculate width / height aspect ratio of bounding box enclosing mask."""
    ys, xs = np.where(mask > 0)
    if len(ys) == 0:
        raise InvalidMaskError("Cannot compute aspect ratio on empty mask")
    y0, y1 = int(ys.min()), int(ys.max())
    x0, x1 = int(xs.min()), int(xs.max())
    w = max(1, x1 - x0 + 1)
    h = max(1, y1 - y0 + 1)
    return float(w / h)


def compute_anisotropic_normalized_silhouette_mask(
    mask: np.ndarray, canvas_size: int = 256
) -> np.ndarray:
    """Crop mask to its tight bounding box and resample anisotropically to a square (256x256), removing aspect ratio."""
    ys, xs = np.where(mask > 0)
    if len(ys) == 0:
        raise InvalidMaskError("Cannot normalize empty mask")
    y0, y1 = int(ys.min()), int(ys.max())
    x0, x1 = int(xs.min()), int(xs.max())
    cropped = mask[y0 : y1 + 1, x0 : x1 + 1]
    img = Image.fromarray(cropped, mode="L")
    resampled = img.resize((canvas_size, canvas_size), Image.Resampling.NEAREST)
    return (np.array(resampled, dtype=np.uint8) >= 128).astype(np.uint8) * 255


def compute_isotropic_normalized_silhouette_mask(
    mask: np.ndarray, canvas_size: int = 256
) -> np.ndarray:
    """Crop mask to tight bounding box and resample isotropically (preserving aspect ratio) with centered padding."""
    ys, xs = np.where(mask > 0)
    if len(ys) == 0:
        raise InvalidMaskError("Cannot normalize empty mask")
    y0, y1 = int(ys.min()), int(ys.max())
    x0, x1 = int(xs.min()), int(xs.max())
    w = max(1, x1 - x0 + 1)
    h = max(1, y1 - y0 + 1)
    cropped = mask[y0 : y1 + 1, x0 : x1 + 1]
    img = Image.fromarray(cropped, mode="L")
    if w >= h:
        new_w = canvas_size
        new_h = max(1, round(canvas_size * h / w))
    else:
        new_h = canvas_size
        new_w = max(1, round(canvas_size * w / h))
    resampled = img.resize((new_w, new_h), Image.Resampling.NEAREST)
    canvas = Image.new("L", (canvas_size, canvas_size), 0)
    paste_x = (canvas_size - new_w) // 2
    paste_y = (canvas_size - new_h) // 2
    canvas.paste(resampled, (paste_x, paste_y))
    return (np.array(canvas, dtype=np.uint8) >= 128).astype(np.uint8) * 255


def compute_normalized_silhouette_mask(
    mask: np.ndarray, canvas_size: int = 256
) -> np.ndarray:
    """Default normalized silhouette mask computation (isotropic, aspect-preserving)."""
    return compute_isotropic_normalized_silhouette_mask(mask, canvas_size=canvas_size)


def compute_geometry_metrics(
    mask_ref: np.ndarray | None,
    mask_cand: np.ndarray | None,
    same_viewpoint: bool = True,
    annotation_status: str = "draft",
    canvas_size: int = 256,
) -> dict[str, MetricResult]:
    """Calculate all standard geometry fidelity metrics."""
    metrics: dict[str, MetricResult] = {}

    if mask_ref is None or mask_cand is None:
        explanation = "Mask missing or unavailable for reference and/or candidate"
        for name, unit, definition in [
            (
                "frame_iou",
                None,
                "Silhouette Intersection over Union in canvas coordinate space",
            ),
            (
                "bbox_normalized_iou",
                None,
                "Silhouette IoU after tight bounding-box cropping, isotropic scale normalization and centered padding",
            ),
            (
                "bbox_isotropic_normalized_iou",
                None,
                "Silhouette IoU after tight bounding-box cropping, isotropic scale normalization and centered padding",
            ),
            (
                "bbox_anisotropic_normalized_iou",
                None,
                "Silhouette IoU after tight bounding-box cropping and anisotropic square resampling (aspect ratio removed)",
            ),
            (
                "reference_bbox_aspect_ratio",
                None,
                "Width / height aspect ratio of reference bounding box",
            ),
            (
                "candidate_bbox_aspect_ratio",
                None,
                "Width / height aspect ratio of candidate bounding box",
            ),
            (
                "relative_aspect_error",
                None,
                "Absolute relative difference between candidate and reference aspect ratios",
            ),
        ]:
            metrics[name] = MetricResult(
                name=name,
                value=None,
                unit=unit,
                definition=definition,
                method="binary_mask_geometry",
                applicability="Comparable masked silhouettes",
                annotation_status="missing",
                limitations=explanation,
            )
        return metrics

    # Aspect ratio calculations
    ref_aspect = compute_bbox_aspect_ratio(mask_ref)
    cand_aspect = compute_bbox_aspect_ratio(mask_cand)
    rel_aspect_error = (
        abs(cand_aspect / ref_aspect - 1.0)
        if (same_viewpoint and ref_aspect > 0)
        else None
    )

    metrics["reference_bbox_aspect_ratio"] = MetricResult(
        name="reference_bbox_aspect_ratio",
        value=ref_aspect,
        unit=None,
        definition="Width / height aspect ratio of reference bounding box",
        method="tight_bbox_extent",
        applicability="Segmented object masks",
        annotation_status=annotation_status,
        limitations="Sensitive to segmentation contour accuracy and peripheral features (spout, handle)",
    )

    metrics["candidate_bbox_aspect_ratio"] = MetricResult(
        name="candidate_bbox_aspect_ratio",
        value=cand_aspect,
        unit=None,
        definition="Width / height aspect ratio of candidate bounding box",
        method="tight_bbox_extent",
        applicability="Segmented object masks",
        annotation_status=annotation_status,
        limitations="Sensitive to segmentation contour accuracy and peripheral features (spout, handle)",
    )

    metrics["relative_aspect_error"] = MetricResult(
        name="relative_aspect_error",
        value=rel_aspect_error,
        unit=None,
        definition="Absolute relative difference |AR_candidate / AR_reference - 1|",
        method="ratio_difference",
        applicability="Segmented object masks from comparable viewpoints",
        annotation_status=annotation_status,
        limitations=(
            "Meaningful only when 3D camera pose and viewpoint are preserved; "
            "unavailable when camera viewpoint differs"
            if same_viewpoint
            else "Unavailable: camera viewpoint differs between reference and candidate"
        ),
    )

    # Isotropic Normalized Bbox IoU (aspect-preserving, translation- and scale-normalized)
    iso_ref = compute_isotropic_normalized_silhouette_mask(
        mask_ref, canvas_size=canvas_size
    )
    iso_cand = compute_isotropic_normalized_silhouette_mask(
        mask_cand, canvas_size=canvas_size
    )
    iso_iou = compute_mask_iou(iso_ref, iso_cand) if same_viewpoint else None

    # Anisotropic Normalized Bbox IoU (square-stretched, removing aspect ratio differences)
    aniso_ref = compute_anisotropic_normalized_silhouette_mask(
        mask_ref, canvas_size=canvas_size
    )
    aniso_cand = compute_anisotropic_normalized_silhouette_mask(
        mask_cand, canvas_size=canvas_size
    )
    aniso_iou = compute_mask_iou(aniso_ref, aniso_cand) if same_viewpoint else None

    metrics["bbox_isotropic_normalized_iou"] = MetricResult(
        name="bbox_isotropic_normalized_iou",
        value=iso_iou,
        unit=None,
        definition="Silhouette IoU after tight bounding-box cropping, aspect-preserving isotropic scale normalization, and centered padding (256x256)",
        method="isotropic_resampled_silhouette_iou",
        applicability="Segmented object silhouettes with aligned 3D camera pose / viewpoint",
        annotation_status=annotation_status,
        limitations=(
            "Normalizes out scale and translation while preserving 2D aspect ratio. "
            "Requires comparable 3D camera viewpoint; sensitive to out-of-plane rotation"
            if same_viewpoint
            else "Unavailable: differing 3D camera viewpoints invalidate 2D silhouette comparison"
        ),
    )

    metrics["bbox_anisotropic_normalized_iou"] = MetricResult(
        name="bbox_anisotropic_normalized_iou",
        value=aniso_iou,
        unit=None,
        definition="Silhouette IoU after tight bounding-box cropping and anisotropic square resampling (256x256), removing aspect ratio distortion",
        method="anisotropic_square_resampled_silhouette_iou",
        applicability="Segmented object silhouettes with aligned 3D camera pose / viewpoint",
        annotation_status=annotation_status,
        limitations=(
            "Normalizes out scale, translation AND aspect ratio by independent stretching. "
            "Masks aspect-ratio deformities; use relative_aspect_error or isotropic IoU instead"
            if same_viewpoint
            else "Unavailable: differing 3D camera viewpoints invalidate 2D silhouette comparison"
        ),
    )

    # Standard bbox_normalized_iou points to isotropic IoU
    metrics["bbox_normalized_iou"] = MetricResult(
        name="bbox_normalized_iou",
        value=iso_iou,
        unit=None,
        definition="Silhouette IoU after tight bounding-box cropping and isotropic aspect-preserving scale normalization (256x256)",
        method="isotropic_resampled_silhouette_iou",
        applicability="Segmented object silhouettes with aligned 3D camera pose / viewpoint",
        annotation_status=annotation_status,
        limitations=(
            "Normalizes out scale and translation while preserving 2D aspect ratio. "
            "Requires comparable 3D camera viewpoint"
            if same_viewpoint
            else "Unavailable: differing 3D camera viewpoints invalidate 2D silhouette comparison"
        ),
    )

    # Frame IoU (requires matching spatial dimensions and same viewpoint)
    if same_viewpoint and mask_ref.shape == mask_cand.shape:
        frame_iou = compute_mask_iou(mask_ref, mask_cand)
        metrics["frame_iou"] = MetricResult(
            name="frame_iou",
            value=frame_iou,
            unit=None,
            definition="Silhouette Intersection over Union in uncropped canvas coordinate space",
            method="frame_space_intersection_over_union",
            applicability="Identically framed and positioned candidate runs (Fidelity, Hybrid)",
            annotation_status=annotation_status,
            limitations=(
                "Conflates object shape fidelity with spatial translation and scaling; "
                "meaningful only when product placement is intended to be preserved"
            ),
        )
    else:
        reason = (
            "Frame IoU not applicable: differing canvas dimensions or different camera viewpoint/framing"
            if mask_ref.shape != mask_cand.shape
            else "Frame IoU not applicable: camera viewpoint flagged as differing (same_viewpoint=False)"
        )
        metrics["frame_iou"] = MetricResult(
            name="frame_iou",
            value=None,
            unit=None,
            definition="Silhouette Intersection over Union in uncropped canvas coordinate space",
            method="frame_space_intersection_over_union",
            applicability="Identically framed and positioned candidate runs (Fidelity, Hybrid)",
            annotation_status=annotation_status,
            limitations=reason,
        )

    return metrics
