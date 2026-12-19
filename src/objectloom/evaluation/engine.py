"""Evaluation Engine orchestrator (M4).

Executes multidimensional comparative evaluations across Geometry, Color, Texture,
and Human Review schemas with strict artifact integrity and provenance.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from objectloom.contracts import InvalidInputError, InvalidMaskError
from objectloom.evaluation.annotations import (
    load_annotations,
    render_diagnostic_overlay,
    render_polygon_mask,
    validate_annotation_provenance,
)
from objectloom.evaluation.color import compute_color_metrics
from objectloom.evaluation.contracts import (
    EVAL_STATUS_SUCCEEDED,
    EVALUATION_SCHEMA_VERSION,
    EvaluationAnnotation,
    EvaluationRequest,
    EvaluationResult,
    HumanReview,
    MetricResult,
)
from objectloom.evaluation.geometry import compute_geometry_metrics
from objectloom.evaluation.human import load_human_review
from objectloom.evaluation.texture import compute_texture_metrics
from objectloom.imaging import load_normalized_rgb, to_rgb_array
from objectloom.runstore import (
    create_run_dir,
    sha256_file,
    utc_now,
    write_json_atomic,
)


def _load_mask_from_file_or_poly(
    path: Path | None,
    poly: Any | None,
    canvas_size: tuple[int, int],
) -> np.ndarray | None:
    if path is not None and Path(path).is_file():
        with Image.open(path) as m_img:
            if m_img.size != canvas_size:
                raise InvalidMaskError(
                    f"External mask size {m_img.size} does not match canvas {canvas_size}"
                )
            arr = np.array(m_img.convert("L"), dtype=np.uint8)
            return (arr >= 128).astype(np.uint8) * 255

    if poly is not None and isinstance(poly, dict) and "outer" in poly:
        return render_polygon_mask(canvas_size, poly["outer"], poly.get("holes", ()))

    return None


def _generate_markdown_report(
    eval_id: str,
    ref_info: dict[str, Any],
    cand_info: dict[str, Any],
    metrics: dict[str, MetricResult],
    review: HumanReview | None,
    preservation: dict[str, Any] | None = None,
) -> str:
    lines: list[str] = [
        f"# Objectloom Evaluation Report — `{eval_id}`",
        "",
        "## 1. Input & Artifact Provenance",
        "",
        f"- **Reference Image:** `{ref_info.get('file_name', 'reference')}` (SHA-256: `{ref_info.get('sha256', 'unknown')[:16]}...`, Size: {ref_info.get('size', 'unknown')})",
        f"- **Candidate Source:** `{cand_info.get('run_id', 'direct_image')}` (Kind: `{cand_info.get('kind', 'image')}`, SHA-256: `{cand_info.get('sha256', 'unknown')[:16]}...`, Size: {cand_info.get('size', 'unknown')})",
        f"- **Evaluation Timestamp:** `{utc_now().isoformat()}`",
        "",
    ]

    if preservation is not None:
        lines.extend(
            [
                "## 2. Verified Pixel-Preservation Invariant",
                "",
                f"- **Invariant Satisfied:** `{'YES (EXACT BITWISE EQUALITY)' if preservation.get('invariant_satisfied') else 'NO'}`",
                f"- **Opaque Pixels Verified:** `{preservation.get('opaque_pixels', 0)}` (Coverage: `{preservation.get('opaque_coverage', 0.0):.1%}`)",
                f"- **Opaque RGB Mismatch Count:** `{preservation.get('opaque_rgb_mismatch_pixels', 0)}` pixels",
                f"- **Max Channel Error:** `{preservation.get('opaque_max_channel_error', 0)}`",
                "",
            ]
        )

    lines.extend(
        [
            "## 3. Objective Multidimensional Metrics",
            "",
            "| Dimension / Metric | Measured Value | Unit | Method | Status | Limitations / Note |",
            "|---|---|---|---|---|---|",
        ]
    )

    for m in metrics.values():
        val_str = f"{m.value:.4f}" if isinstance(m.value, float) else str(m.value)
        unit_str = m.unit or "—"
        limit_str = m.limitations or "—"
        lines.append(
            f"| `{m.name}` | **{val_str}** | {unit_str} | `{m.method}` | `{m.annotation_status}` | {limit_str} |"
        )

    lines.extend(
        [
            "",
            "## 4. Structured Human Identity Review",
            "",
        ]
    )

    if review is not None:
        unacc_str = (
            "NOT REVIEWED"
            if review.unacceptable_identity_change is None
            else (
                "YES (FAILED)" if review.unacceptable_identity_change else "NO (PASSED)"
            )
        )
        lines.extend(
            [
                f"- **Rater ID:** `{review.rater_id}` (Provenance: `{review.review_type}`)",
                f"- **Review Timestamp:** `{review.timestamp_utc}`",
                f"- **Unacceptable Identity Change:** `{unacc_str}`",
                f"- **Identity Failure Reason:** `{review.identity_failure_reason or 'None'}`",
                "",
                "| Rubric Dimension | Score (1–5) | Description / Evidence |",
                "|---|---|---|",
                f"| **Geometry Fidelity** | `{review.geometry or 'N/A'}` / 5 | Shape, proportions, silhouette, parts |",
                f"| **Color Fidelity** | `{review.color or 'N/A'}` / 5 | Glaze hue, chroma, relative color consistency |",
                f"| **Texture Fidelity** | `{review.texture or 'N/A'}` / 5 | Surface finish, roughness, irregularities |",
                f"| **Detail Fidelity** | `{review.distinctive_details or 'N/A'}` / 5 | Distinctive painted motifs, gold contours |",
                f"| **Creative Adherence** | `{review.creative_adherence or 'N/A'}` / 5 | Fulfilling requested scene & lighting |",
                f"| **Photorealism (Secondary)** | `{review.photorealism or 'N/A'}` / 5 | Lighting coherence, shadows, absence of artifacts |",
                "",
                f"**Reviewer Notes:** {review.notes or 'No additional notes provided.'}",
            ]
        )
    else:
        lines.append("*No human review record provided for this evaluation run.*")

    lines.extend(
        [
            "",
            "---",
            "*Note: Measurements represent transparent mathematical proxies and expert human judgments. No combined automated quality score or automatic identity approval is claimed.*",
            "",
        ]
    )

    return "\n".join(lines)


def evaluate_run(request: EvaluationRequest) -> EvaluationResult:
    """Execute a multidimensional evaluation of a candidate run or image."""
    started_at = utc_now()
    eval_id, eval_dir = create_run_dir(
        request.output_dir, started_at, label="evaluation"
    )

    # Step 1: Load and normalize reference image
    norm_ref = load_normalized_rgb(
        request.reference, role="reference", max_pixels=request.max_pixels
    )
    ref_arr = to_rgb_array(norm_ref.image)
    ref_w, ref_h = norm_ref.size

    ref_info: dict[str, Any] = {
        "file_name": Path(request.reference).name,
        "sha256": sha256_file(request.reference),
        "size": list(norm_ref.size),
        "original_mode": norm_ref.original_mode,
        "color_policy": norm_ref.color_policy,
    }

    # Step 2: Resolve candidate run / candidate image & verify integrity
    cand_manifest_data: dict[str, Any] | None = None
    cand_image_path: Path
    cand_run_id: str = "direct_image"
    cand_kind: str = "image"
    cand_saved_mask_path: Path | None = None
    ref_saved_mask_path: Path | None = None

    if request.candidate_run and Path(request.candidate_run).is_dir():
        c_dir = Path(request.candidate_run)
        cand_manifest_file = c_dir / "manifest.json"
        if not cand_manifest_file.is_file():
            raise InvalidInputError(
                f"Candidate run directory '{c_dir.name}' missing manifest.json"
            )

        cand_manifest_data = json.loads(cand_manifest_file.read_text(encoding="utf-8"))
        cand_status = cand_manifest_data.get("technical_status", "unknown")
        if cand_status != "succeeded":
            raise InvalidInputError(
                f"Candidate run '{c_dir.name}' has technical status '{cand_status}'; cannot evaluate incomplete or failed run"
            )

        cand_run_id = cand_manifest_data.get("run_id", c_dir.name)
        cand_kind = cand_manifest_data.get("kind", "unknown")

        # Verify reference provenance against candidate inputs
        cand_inputs = cand_manifest_data.get("inputs", {})
        cand_ref_entry = cand_inputs.get("reference") or (
            cand_inputs.get("references", [{}])[0]
            if cand_inputs.get("references")
            else {}
        )
        cand_ref_sha = cand_ref_entry.get("sha256")
        cand_ref_art_sha = (
            cand_manifest_data.get("artifacts", {}).get("reference", {}).get("sha256")
        )

        if (
            cand_ref_sha
            and ref_info["sha256"] != cand_ref_sha
            and ref_info["sha256"] != cand_ref_art_sha
        ):
            raise InvalidInputError(
                f"Evaluation reference '{ref_info['file_name']}' (SHA-256: {ref_info['sha256']}) does not match candidate run input reference (SHA-256: {cand_ref_sha})"
            )

        # Verify recorded artifact hashes & safe paths
        artifacts_sec = cand_manifest_data.get("artifacts", {})
        for art_name, art_info in artifacts_sec.items():
            if (
                isinstance(art_info, dict)
                and "path" in art_info
                and "sha256" in art_info
            ):
                rel_path = art_info["path"]
                if ".." in rel_path or Path(rel_path).is_absolute():
                    raise InvalidInputError(
                        f"Unsafe artifact path '{rel_path}' in candidate run manifest"
                    )
                target_file = c_dir / rel_path
                if not target_file.is_file():
                    raise InvalidInputError(
                        f"Missing required manifest artifact '{art_name}' at '{rel_path}' in candidate run '{c_dir.name}'"
                    )
                actual_hash = sha256_file(target_file)
                if actual_hash != art_info["sha256"]:
                    raise InvalidInputError(
                        f"Artifact hash mismatch in candidate run for '{art_name}': "
                        f"recorded {art_info['sha256']} != actual {actual_hash}"
                    )

        # Locate output image
        if (c_dir / "output.png").is_file():
            cand_image_path = c_dir / "output.png"
        elif (c_dir / "image.png").is_file():
            cand_image_path = c_dir / "image.png"
        elif request.candidate_image and Path(request.candidate_image).is_file():
            cand_image_path = Path(request.candidate_image)
        else:
            raise InvalidInputError(
                f"No candidate output image found in '{c_dir.name}'"
            )

        # Locate saved masks if present
        if (c_dir / "mask_effective.png").is_file():
            cand_saved_mask_path = c_dir / "mask_effective.png"
            ref_saved_mask_path = c_dir / "mask_effective.png"
        elif (c_dir / "mask.png").is_file():
            cand_saved_mask_path = c_dir / "mask.png"
            ref_saved_mask_path = c_dir / "mask.png"
    elif request.candidate_image and Path(request.candidate_image).is_file():
        cand_image_path = Path(request.candidate_image)
    else:
        raise InvalidInputError(
            "Invalid candidate run directory or candidate image path"
        )

    norm_cand = load_normalized_rgb(
        cand_image_path, role="candidate", max_pixels=request.max_pixels
    )
    cand_arr = to_rgb_array(norm_cand.image)
    cand_w, cand_h = norm_cand.size

    cand_info: dict[str, Any] = {
        "run_id": cand_run_id,
        "kind": cand_kind,
        "file_name": cand_image_path.name,
        "sha256": sha256_file(cand_image_path),
        "size": list(norm_cand.size),
        "original_mode": norm_cand.original_mode,
        "color_policy": norm_cand.color_policy,
    }

    # Step 3: Load annotations & human review
    if isinstance(request.annotations, EvaluationAnnotation):
        annotations = request.annotations
    else:
        annotations = load_annotations(request.annotations)

    if isinstance(request.human_review, HumanReview):
        human_review = request.human_review
    else:
        human_review = load_human_review(request.human_review)

    # Resolve Reference and Candidate Masks
    mask_ref_arr: np.ndarray | None = None
    mask_cand_arr: np.ndarray | None = None
    resolved_mask_status = annotations.mask_status

    # Validate annotation and human review provenance
    validate_annotation_provenance(
        annotations,
        ref_sha256=ref_info["sha256"],
        ref_size=tuple(ref_info["size"]),
        cand_sha256=cand_info["sha256"],
        cand_size=tuple(cand_info["size"]),
        cand_run_id=cand_run_id,
    )

    if human_review is not None:
        if (
            human_review.candidate_sha256
            and human_review.candidate_sha256 != cand_info["sha256"]
        ):
            raise InvalidInputError(
                f"Human review candidate SHA-256 mismatch: recorded '{human_review.candidate_sha256}' != actual '{cand_info['sha256']}'"
            )
        if (
            human_review.candidate_run_id
            and cand_run_id != "direct_image"
            and human_review.candidate_run_id != cand_run_id
        ):
            raise InvalidInputError(
                f"Human review candidate run ID mismatch: recorded '{human_review.candidate_run_id}' != actual '{cand_run_id}'"
            )

    # Resolve Reference and Candidate Masks & Alpha Array for Invariant Verification
    mask_ref_arr: np.ndarray | None = None
    mask_cand_arr: np.ndarray | None = None
    raw_alpha_arr: np.ndarray | None = None
    resolved_mask_status = annotations.mask_status

    # Priority 1: Verified engine artifact mask
    if (
        cand_kind in ("fidelity", "hybrid")
        and ref_saved_mask_path
        and cand_saved_mask_path
    ):
        with Image.open(ref_saved_mask_path) as m_img:
            raw_alpha_arr = np.array(m_img.convert("L"), dtype=np.uint8)
            mask_ref_arr = (raw_alpha_arr >= 128).astype(np.uint8) * 255
        with Image.open(cand_saved_mask_path) as m_img:
            cand_alpha = np.array(m_img.convert("L"), dtype=np.uint8)
            mask_cand_arr = (cand_alpha >= 128).astype(np.uint8) * 255
        # Explicitly label shared engine mask as consistency control, not independent measurement
        resolved_mask_status = "shared_mask_control"
    else:
        # Priority 2: External mask path or polygon from annotations
        mask_ref_arr = _load_mask_from_file_or_poly(
            annotations.reference_mask_path,
            annotations.reference_polygon,
            (ref_w, ref_h),
        )
        mask_cand_arr = _load_mask_from_file_or_poly(
            annotations.candidate_mask_path,
            annotations.candidate_polygon,
            (cand_w, cand_h),
        )
        raw_alpha_arr = mask_ref_arr

    # Step 4: Recompute exact preservation invariants for Fidelity / Hybrid
    verified_preservation: dict[str, Any] | None = None
    metrics: dict[str, MetricResult] = {}

    if cand_kind in ("fidelity", "hybrid") and raw_alpha_arr is not None:
        opaque_mask = (
            (raw_alpha_arr == 255)
            if raw_alpha_arr.shape == ref_arr.shape[:2]
            else np.zeros(ref_arr.shape[:2], dtype=bool)
        )
        opaque_count = int(np.sum(opaque_mask))
        if opaque_count > 0 and ref_arr.shape == cand_arr.shape:
            ref_opaque = ref_arr[opaque_mask]
            cand_opaque = cand_arr[opaque_mask]
            mismatches = int(np.sum(np.any(ref_opaque != cand_opaque, axis=-1)))
            max_err = int(
                np.max(np.abs(ref_opaque.astype(int) - cand_opaque.astype(int)))
            )
            coverage = float(opaque_count / mask_ref_arr.size)
            inv_sat = mismatches == 0
            verified_preservation = {
                "opaque_pixels": opaque_count,
                "opaque_coverage": coverage,
                "opaque_rgb_mismatch_pixels": mismatches,
                "opaque_max_channel_error": max_err,
                "invariant_satisfied": inv_sat,
            }
            metrics["pixel_preservation_invariant"] = MetricResult(
                name="pixel_preservation_invariant",
                value=1.0 if inv_sat else 0.0,
                unit=None,
                definition="Exact bitwise RGB equality across all opaque foreground pixels (alpha == 255)",
                method="opaque_pixel_bitwise_equality",
                applicability="Pixel-preserving composition pipelines (Fidelity, Hybrid)",
                annotation_status="verified_invariant",
                limitations="Mathematical invariant verified by re-reading saved reference, output and alpha mask",
                details=verified_preservation,
            )

    # Geometry
    geo_metrics = compute_geometry_metrics(
        mask_ref=mask_ref_arr,
        mask_cand=mask_cand_arr,
        same_viewpoint=annotations.same_viewpoint,
        annotation_status=resolved_mask_status,
    )
    metrics.update(geo_metrics)

    # Color
    color_metrics = compute_color_metrics(
        ref_rgb=ref_arr,
        cand_rgb=cand_arr,
        patches=dict(annotations.patches) if annotations.patches else None,
        annotation_status=annotations.patches_status,
        ref_mask=mask_ref_arr,
        cand_mask=mask_cand_arr,
    )
    metrics.update(color_metrics)

    # Texture
    texture_metrics = compute_texture_metrics(
        ref_rgb=ref_arr,
        cand_rgb=cand_arr,
        patches=dict(annotations.patches) if annotations.patches else None,
        annotation_status=annotations.patches_status,
        ref_mask=mask_ref_arr,
        cand_mask=mask_cand_arr,
    )
    metrics.update(texture_metrics)

    # Step 5: Build and persist evaluation manifest & Markdown report
    manifest: dict[str, Any] = {
        "schema_version": EVALUATION_SCHEMA_VERSION,
        "kind": "evaluation",
        "evaluation_id": eval_id,
        "technical_status": EVAL_STATUS_SUCCEEDED,
        "timestamps": {
            "started_at_utc": started_at.isoformat(),
            "finished_at_utc": utc_now().isoformat(),
        },
        "reference": ref_info,
        "candidate": cand_info,
        "annotations": annotations.as_dict(),
        "metrics": {k: v.as_dict() for k, v in metrics.items()},
        "human_review": human_review.as_dict() if human_review is not None else None,
    }

    # Step 5: Generate & save diagnostic visual overlays
    ref_overlay = render_diagnostic_overlay(
        ref_arr,
        polygon=annotations.reference_polygon,
        patches={k: v[0] for k, v in annotations.patches.items()}
        if annotations.patches
        else None,
    )
    ref_overlay.save(eval_dir / "diagnostic_overlay_reference.png")

    cand_overlay = render_diagnostic_overlay(
        cand_arr,
        polygon=annotations.candidate_polygon,
        patches={k: v[1] for k, v in annotations.patches.items()}
        if annotations.patches
        else None,
    )
    cand_overlay.save(eval_dir / "diagnostic_overlay_candidate.png")

    # Step 6: Build and persist evaluation manifest & Markdown report
    if verified_preservation is not None:
        manifest["verified_preservation"] = verified_preservation

    manifest_path = eval_dir / "manifest.json"
    write_json_atomic(manifest_path, manifest)

    report_content = _generate_markdown_report(
        eval_id,
        ref_info,
        cand_info,
        metrics,
        human_review,
        preservation=verified_preservation,
    )
    report_path = eval_dir / "report.md"
    report_path.write_text(report_content, encoding="utf-8")

    return EvaluationResult(
        evaluation_id=eval_id,
        run_dir=eval_dir,
        status=EVAL_STATUS_SUCCEEDED,
        reference_info=ref_info,
        candidate_info=cand_info,
        metrics=metrics,
        human_review=human_review,
        manifest_path=manifest_path,
        report_path=report_path,
        manifest=manifest,
    )
