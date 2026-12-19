"""Color Fidelity metrics for the Objectloom Evaluation Engine (M4).

Implements sRGB-to-CIELAB conversion (D65) and CIEDE2000 color difference metrics
for corresponding annotated product material regions.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from PIL import Image

from objectloom.contracts import InvalidInputError
from objectloom.evaluation.contracts import MetricResult


def srgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """Convert sRGB array [0..255] to CIELAB (D65 white point).

    Accepts shape (..., 3) with uint8 or float in 0..255.
    Returns float array of matching spatial shape with (L*, a*, b*).
    """
    x = np.asarray(rgb, dtype=np.float64) / 255.0
    lin = np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)

    # sRGB D65 to XYZ matrix
    m = np.array(
        [
            [0.4124564, 0.3575761, 0.1804375],
            [0.2126729, 0.7151522, 0.0721750],
            [0.0193339, 0.1191920, 0.9503041],
        ],
        dtype=np.float64,
    )
    xyz = lin @ m.T

    # D65 standard reference white
    white_d65 = np.array([0.95047, 1.00000, 1.08883], dtype=np.float64)
    v = xyz / white_d65
    d = 6.0 / 29.0
    d3 = d**3
    d2_3 = 3.0 * d * d

    f = np.where(v > d3, np.cbrt(v), (v / d2_3) + (4.0 / 29.0))

    l_star = 116.0 * f[..., 1] - 16.0
    a_star = 500.0 * (f[..., 0] - f[..., 1])
    b_star = 200.0 * (f[..., 1] - f[..., 2])

    return np.stack([l_star, a_star, b_star], axis=-1)


def delta_e00(
    lab1: tuple[float, float, float] | np.ndarray,
    lab2: tuple[float, float, float] | np.ndarray,
) -> float:
    """Calculate CIEDE2000 color difference between two Lab color triples.

    Standard parameter weighting kL=1, kC=1, kH=1.
    """
    l1, a1, b1 = float(lab1[0]), float(lab1[1]), float(lab1[2])
    l2, a2, b2 = float(lab2[0]), float(lab2[1]), float(lab2[2])

    c1 = np.hypot(a1, b1)
    c2 = np.hypot(a2, b2)
    c_bar = (c1 + c2) / 2.0
    c_bar7 = c_bar**7
    g = 0.5 * (1.0 - np.sqrt(c_bar7 / (c_bar7 + 25.0**7)))

    a_prime1 = (1.0 + g) * a1
    a_prime2 = (1.0 + g) * a2
    c_prime1 = np.hypot(a_prime1, b1)
    c_prime2 = np.hypot(a_prime2, b2)

    h_prime1 = np.degrees(np.arctan2(b1, a_prime1)) % 360.0
    h_prime2 = np.degrees(np.arctan2(b2, a_prime2)) % 360.0

    dl_prime = l2 - l1
    dc_prime = c_prime2 - c_prime1

    if c_prime1 * c_prime2 == 0:
        dh_prime = 0.0
    else:
        diff_h = h_prime2 - h_prime1
        if diff_h > 180.0:
            dh_prime = diff_h - 360.0
        elif diff_h < -180.0:
            dh_prime = diff_h + 360.0
        else:
            dh_prime = diff_h

    dh_capital = 2.0 * np.sqrt(c_prime1 * c_prime2) * np.sin(np.radians(dh_prime / 2.0))

    l_prime_bar = (l1 + l2) / 2.0
    c_prime_bar = (c_prime1 + c_prime2) / 2.0

    if c_prime1 * c_prime2 == 0:
        h_prime_bar = h_prime1 + h_prime2
    else:
        abs_dh = abs(h_prime1 - h_prime2)
        if abs_dh <= 180.0:
            h_prime_bar = (h_prime1 + h_prime2) / 2.0
        elif (h_prime1 + h_prime2) < 360.0:
            h_prime_bar = (h_prime1 + h_prime2 + 360.0) / 2.0
        else:
            h_prime_bar = (h_prime1 + h_prime2 - 360.0) / 2.0

    t = (
        1.0
        - 0.17 * np.cos(np.radians(h_prime_bar - 30.0))
        + 0.24 * np.cos(np.radians(2.0 * h_prime_bar))
        + 0.32 * np.cos(np.radians(3.0 * h_prime_bar + 6.0))
        - 0.20 * np.cos(np.radians(4.0 * h_prime_bar - 63.0))
    )

    sl = 1.0 + (0.015 * (l_prime_bar - 50.0) ** 2) / np.sqrt(
        20.0 + (l_prime_bar - 50.0) ** 2
    )
    sc = 1.0 + 0.045 * c_prime_bar
    sh = 1.0 + 0.015 * c_prime_bar * t

    c_p_bar7 = c_prime_bar**7
    rc = 2.0 * np.sqrt(c_p_bar7 / (c_p_bar7 + 25.0**7))
    d_theta = 30.0 * np.exp(-(((h_prime_bar - 275.0) / 25.0) ** 2))
    rt = -rc * np.sin(np.radians(2.0 * d_theta))

    kl, kc, kh = 1.0, 1.0, 1.0
    term_l = dl_prime / (kl * sl)
    term_c = dc_prime / (kc * sc)
    term_h = dh_capital / (kh * sh)

    de_sq = term_l**2 + term_c**2 + term_h**2 + rt * term_c * term_h
    return float(np.sqrt(max(0.0, de_sq)))


def extract_normalized_patch(
    image_arr: np.ndarray,
    box: tuple[float, float, float, float] | list[float],
) -> np.ndarray:
    """Crop normalized bounding box (x0, y0, x1, y1) in [0.0, 1.0] from image array."""
    x0, y0, x1, y1 = (float(v) for v in box)
    if not (0.0 <= x0 < x1 <= 1.0 and 0.0 <= y0 < y1 <= 1.0):
        raise InvalidInputError(
            f"Normalized patch box coordinates must be 0 <= x0 < x1 <= 1 (got {box})"
        )

    h, w = image_arr.shape[:2]
    px0, py0 = round(x0 * w), round(y0 * h)
    px1, py1 = max(px0 + 1, round(x1 * w)), max(py0 + 1, round(y1 * h))
    return image_arr[py0:py1, px0:px1]


def compute_color_metrics(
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
    """Compute region-specific CIELAB median colors, Delta E00 and mean color fidelity."""
    metrics: dict[str, MetricResult] = {}

    if not patches:
        metrics["mean_delta_e00"] = MetricResult(
            name="mean_delta_e00",
            value=None,
            unit="ΔE00",
            definition="Mean CIEDE2000 color difference across annotated corresponding material regions",
            method="median_CIELAB_ciede2000",
            applicability="Annotated corresponding material patches",
            annotation_status="missing",
            limitations="No region patches annotated for color fidelity evaluation",
        )
        return metrics

    region_de00: list[float] = []
    patch_details: dict[str, Any] = {}

    for region_name, (box_ref, box_cand) in patches.items():
        patch_ref = extract_normalized_patch(ref_rgb, box_ref)
        patch_cand = extract_normalized_patch(cand_rgb, box_cand)

        total_ref_px = patch_ref.shape[0] * patch_ref.shape[1]
        total_cand_px = patch_cand.shape[0] * patch_cand.shape[1]

        if total_ref_px < 16 or total_cand_px < 16:
            metrics[f"delta_e00_{region_name}"] = MetricResult(
                name=f"delta_e00_{region_name}",
                value=None,
                unit="ΔE00",
                definition=f"CIEDE2000 color difference for annotated '{region_name}' material patch",
                method="median_CIELAB_ciede2000",
                applicability=f"Corresponding '{region_name}' material patch",
                annotation_status="rejected",
                limitations=f"Region '{region_name}' rejected: patch area too small ({total_ref_px} ref / {total_cand_px} cand px < 16 px minimum)",
                details={"ref_box": list(box_ref), "cand_box": list(box_cand)},
            )
            continue

        # Verify foreground coverage and sample foreground pixels only
        if ref_mask is not None:
            p_mask_ref = extract_normalized_patch(ref_mask, box_ref)
            if p_mask_ref.shape != patch_ref.shape[:2]:
                p_mask_ref = np.array(
                    Image.fromarray(p_mask_ref).resize(
                        (patch_ref.shape[1], patch_ref.shape[0]),
                        Image.Resampling.NEAREST,
                    )
                )
            fg_ref_mask = p_mask_ref >= 128
        else:
            fg_ref_mask = np.ones(patch_ref.shape[:2], dtype=bool)

        if cand_mask is not None:
            p_mask_cand = extract_normalized_patch(cand_mask, box_cand)
            if p_mask_cand.shape != patch_cand.shape[:2]:
                p_mask_cand = np.array(
                    Image.fromarray(p_mask_cand).resize(
                        (patch_cand.shape[1], patch_cand.shape[0]),
                        Image.Resampling.NEAREST,
                    )
                )
            fg_cand_mask = p_mask_cand >= 128
        else:
            fg_cand_mask = np.ones(patch_cand.shape[:2], dtype=bool)

        fg_ref_count = int(np.sum(fg_ref_mask))
        fg_cand_count = int(np.sum(fg_cand_mask))

        if fg_ref_count < 16 or (fg_ref_count / total_ref_px) < 0.50:
            metrics[f"delta_e00_{region_name}"] = MetricResult(
                name=f"delta_e00_{region_name}",
                value=None,
                unit="ΔE00",
                definition=f"CIEDE2000 color difference for annotated '{region_name}' material patch",
                method="median_CIELAB_ciede2000",
                applicability=f"Corresponding '{region_name}' material patch",
                annotation_status="rejected",
                limitations=f"Region '{region_name}' rejected: reference patch contains insufficient foreground ({fg_ref_count}/{total_ref_px} px, {fg_ref_count / total_ref_px:.1%})",
                details={"ref_box": list(box_ref), "cand_box": list(box_cand)},
            )
            continue

        if fg_cand_count < 16 or (fg_cand_count / total_cand_px) < 0.50:
            metrics[f"delta_e00_{region_name}"] = MetricResult(
                name=f"delta_e00_{region_name}",
                value=None,
                unit="ΔE00",
                definition=f"CIEDE2000 color difference for annotated '{region_name}' material patch",
                method="median_CIELAB_ciede2000",
                applicability=f"Corresponding '{region_name}' material patch",
                annotation_status="rejected",
                limitations=f"Region '{region_name}' rejected: candidate patch contains insufficient foreground ({fg_cand_count}/{total_cand_px} px, {fg_cand_count / total_cand_px:.1%})",
                details={"ref_box": list(box_ref), "cand_box": list(box_cand)},
            )
            continue

        lab_ref = srgb_to_lab(patch_ref)[fg_ref_mask]
        lab_cand = srgb_to_lab(patch_cand)[fg_cand_mask]

        med_ref = np.median(lab_ref, axis=0)
        med_cand = np.median(lab_cand, axis=0)

        de = delta_e00(med_ref, med_cand)
        region_de00.append(de)

        ref_chroma = float(np.hypot(med_ref[1], med_ref[2]))
        cand_chroma = float(np.hypot(med_cand[1], med_cand[2]))

        patch_details[region_name] = {
            "delta_e00": de,
            "ref_box": list(box_ref),
            "cand_box": list(box_cand),
            "reference_L": float(med_ref[0]),
            "reference_a": float(med_ref[1]),
            "reference_b": float(med_ref[2]),
            "candidate_L": float(med_cand[0]),
            "candidate_a": float(med_cand[1]),
            "candidate_b": float(med_cand[2]),
            "reference_chroma": ref_chroma,
            "candidate_chroma": cand_chroma,
            "chroma_change": float(cand_chroma - ref_chroma),
            "ref_total_pixels": total_ref_px,
            "ref_fg_pixels": fg_ref_count,
            "cand_total_pixels": total_cand_px,
            "cand_fg_pixels": fg_cand_count,
        }

        metrics[f"delta_e00_{region_name}"] = MetricResult(
            name=f"delta_e00_{region_name}",
            value=de,
            unit="ΔE00",
            definition=f"CIEDE2000 color difference for annotated '{region_name}' material patch",
            method="median_CIELAB_ciede2000",
            applicability=f"Corresponding '{region_name}' material patch",
            annotation_status=annotation_status,
            limitations="Measures apparent image color difference without illumination or shading normalization",
            details=patch_details[region_name],
        )

    mean_de = float(np.mean(region_de00)) if region_de00 else None
    metrics["mean_delta_e00"] = MetricResult(
        name="mean_delta_e00",
        value=mean_de,
        unit="ΔE00",
        definition="Mean CIEDE2000 color difference across annotated corresponding material regions",
        method="median_CIELAB_ciede2000",
        applicability="Annotated corresponding material patches",
        annotation_status=annotation_status if region_de00 else "missing",
        limitations="Measures apparent image color difference without illumination or shading normalization",
        details={"regions_evaluated": list(patch_details.keys())},
    )

    return metrics
