"""Texture Fidelity metrics for the Objectloom Evaluation Engine (M4).

Implements resolution-normalized local luminance gradient RMS proxies for
comparing surface roughness, sharpness and material texture without heavy ML dependencies.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from PIL import Image

from objectloom.evaluation.color import extract_normalized_patch, srgb_to_lab
from objectloom.evaluation.contracts import MetricResult


def compute_patch_gradient_rms(
    rgb_patch: np.ndarray,
    resample_size: tuple[int, int] = (48, 48),
) -> float:
    """Calculate contrast-sensitive standard-scale local gradient RMS proxy.

    Resamples patch to standard 48x48 grid to eliminate raw pixel-count grid bias,
    computes CIELAB L* luminance channel, and measures root-mean-square spatial gradient.
    Note: Resampling eliminates grid size bias but does not recover optical resolution or focus differences.
    """
    img = Image.fromarray(rgb_patch, mode="RGB")
    resampled = img.resize(resample_size, Image.Resampling.BILINEAR)
    arr = np.array(resampled, dtype=np.uint8)
    l_chan = srgb_to_lab(arr)[..., 0]

    dy = np.diff(l_chan, axis=0)
    dx = np.diff(l_chan, axis=1)
    grad_sq_mean = float((dy**2).mean() + (dx**2).mean())
    return float(np.sqrt(max(0.0, grad_sq_mean)))


def compute_texture_metrics(
    ref_rgb: np.ndarray,
    cand_rgb: np.ndarray,
    patches: dict[
        str, tuple[tuple[float, float, float, float], tuple[float, float, float, float]]
    ]
    | None,
    annotation_status: str = "draft",
    ref_mask: np.ndarray | None = None,
    cand_mask: np.ndarray | None = None,
) -> dict[str, MetricResult]:
    """Compute local texture gradient RMS descriptors for annotated material regions."""
    metrics: dict[str, MetricResult] = {}

    if not patches:
        metrics["mean_texture_gradient_error"] = MetricResult(
            name="mean_texture_gradient_error",
            value=None,
            unit=None,
            definition="Mean relative gradient RMS error across annotated corresponding material patches",
            method="resampled_48x48_luminance_gradient_rms",
            applicability="Annotated corresponding material patches",
            annotation_status="missing",
            limitations="No region patches annotated for texture fidelity evaluation",
        )
        return metrics

    region_errors: list[float] = []
    patch_details: dict[str, Any] = {}

    for region_name, (box_ref, box_cand) in patches.items():
        patch_ref = extract_normalized_patch(ref_rgb, box_ref)
        patch_cand = extract_normalized_patch(cand_rgb, box_cand)

        total_ref_px = patch_ref.shape[0] * patch_ref.shape[1]
        total_cand_px = patch_cand.shape[0] * patch_cand.shape[1]

        if total_ref_px < 16 or total_cand_px < 16:
            metrics[f"texture_grad_rms_{region_name}"] = MetricResult(
                name=f"texture_grad_rms_{region_name}",
                value=None,
                unit="RMS",
                definition=f"Standard-scale local luminance gradient RMS for '{region_name}' patch",
                method="resampled_48x48_luminance_gradient_rms",
                applicability=f"Corresponding '{region_name}' material patch",
                annotation_status="rejected",
                limitations=f"Region '{region_name}' rejected: patch area too small ({total_ref_px} ref / {total_cand_px} cand px < 16 px minimum)",
                details={"ref_box": list(box_ref), "cand_box": list(box_cand)},
            )
            continue

        if ref_mask is not None:
            p_mask_ref = extract_normalized_patch(ref_mask, box_ref)
            fg_ratio = float(np.mean(p_mask_ref >= 128))
            if fg_ratio < 0.80:
                metrics[f"texture_grad_rms_{region_name}"] = MetricResult(
                    name=f"texture_grad_rms_{region_name}",
                    value=None,
                    unit="RMS",
                    definition=f"Standard-scale local luminance gradient RMS for '{region_name}' patch",
                    method="resampled_48x48_luminance_gradient_rms",
                    applicability=f"Corresponding '{region_name}' material patch",
                    annotation_status="rejected",
                    limitations=f"Region '{region_name}' rejected: reference patch is not a pure interior region (foreground coverage {fg_ratio:.1%} < 80%)",
                    details={"ref_box": list(box_ref), "cand_box": list(box_cand)},
                )
                continue

        if cand_mask is not None:
            p_mask_cand = extract_normalized_patch(cand_mask, box_cand)
            fg_ratio = float(np.mean(p_mask_cand >= 128))
            if fg_ratio < 0.80:
                metrics[f"texture_grad_rms_{region_name}"] = MetricResult(
                    name=f"texture_grad_rms_{region_name}",
                    value=None,
                    unit="RMS",
                    definition=f"Standard-scale local luminance gradient RMS for '{region_name}' patch",
                    method="resampled_48x48_luminance_gradient_rms",
                    applicability=f"Corresponding '{region_name}' material patch",
                    annotation_status="rejected",
                    limitations=f"Region '{region_name}' rejected: candidate patch is not a pure interior region (foreground coverage {fg_ratio:.1%} < 80%)",
                    details={"ref_box": list(box_ref), "cand_box": list(box_cand)},
                )
                continue

        grad_ref = compute_patch_gradient_rms(patch_ref)
        grad_cand = compute_patch_gradient_rms(patch_cand)

        rel_error = abs(grad_cand - grad_ref) / max(1e-3, grad_ref)
        region_errors.append(rel_error)

        patch_details[region_name] = {
            "ref_box": list(box_ref),
            "cand_box": list(box_cand),
            "reference_gradient_rms": grad_ref,
            "candidate_gradient_rms": grad_cand,
            "gradient_rms_difference": float(grad_cand - grad_ref),
            "relative_gradient_error": rel_error,
            "ref_total_pixels": total_ref_px,
            "cand_total_pixels": total_cand_px,
        }

        metrics[f"texture_grad_rms_{region_name}"] = MetricResult(
            name=f"texture_grad_rms_{region_name}",
            value=grad_cand,
            unit="RMS",
            definition=f"Standard-scale local luminance gradient RMS for '{region_name}' patch",
            method="resampled_48x48_luminance_gradient_rms",
            applicability=f"Corresponding '{region_name}' material patch",
            annotation_status=annotation_status,
            limitations=(
                "Contrast and local gradient proxy; sensitive to camera focus, lighting, scale and compression. "
                "Resampling standardizes pixel grid size but does not provide optical resolution invariance. Not a standalone texture identity proof."
            ),
            details=patch_details[region_name],
        )

    mean_err = float(np.mean(region_errors)) if region_errors else None
    metrics["mean_texture_gradient_error"] = MetricResult(
        name="mean_texture_gradient_error",
        value=mean_err,
        unit=None,
        definition="Mean relative gradient RMS error across annotated corresponding material patches",
        method="resampled_48x48_luminance_gradient_rms",
        applicability="Annotated corresponding material patches",
        annotation_status=annotation_status if region_errors else "missing",
        limitations=(
            "Measures relative change in local contrast/sharpness across validated interior regions; does not classify microscopic material structure"
        ),
        details={"regions_evaluated": list(patch_details.keys())},
    )

    return metrics
