"""Annotation schema, polygon rendering and loader for comparative evaluation (M4)."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

from objectloom.contracts import InvalidInputError, InvalidMaskError
from objectloom.evaluation.contracts import EvaluationAnnotation


def render_polygon_mask(
    size: tuple[int, int],
    outer: list[list[float]] | list[tuple[float, float]],
    holes: list[list[list[float]]] | list[list[tuple[float, float]]] = (),
) -> np.ndarray:
    """Render normalized [0.0, 1.0] polygon vertices to an 8-bit binary mask."""
    w, h = size
    if w < 1 or h < 1:
        raise InvalidMaskError("Mask canvas dimensions must be at least 1x1")

    def _to_pixel_coords(poly: Any) -> list[tuple[int, int]]:
        arr = np.asarray(poly, dtype=np.float64)
        if (
            arr.ndim != 2
            or arr.shape[1] != 2
            or len(arr) < 3
            or not np.isfinite(arr).all()
            or (arr < 0.0).any()
            or (arr > 1.0).any()
        ):
            raise InvalidInputError(
                "Polygon requires at least 3 normalized (x,y) vertices in [0.0, 1.0]"
            )
        return [
            (
                round(float(p[0]) * (w - 1)),
                round(float(p[1]) * (h - 1)),
            )
            for p in arr
        ]

    mask_img = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask_img)
    draw.polygon(_to_pixel_coords(outer), fill=255)
    for hole in holes:
        draw.polygon(_to_pixel_coords(hole), fill=0)

    mask_arr = np.array(mask_img, dtype=np.uint8)
    if not np.any(mask_arr > 0):
        raise InvalidMaskError("Polygon produced an empty mask")
    return mask_arr


def validate_annotation_provenance(
    annotation: EvaluationAnnotation,
    ref_sha256: str,
    ref_size: tuple[int, int],
    cand_sha256: str,
    cand_size: tuple[int, int],
    cand_run_id: str | None = None,
) -> None:
    """Validate that annotations match the target evaluated image hashes and dimensions."""
    if (
        annotation.reference_sha256 is not None
        and annotation.reference_sha256 != ref_sha256
    ):
        raise InvalidInputError(
            f"Annotation reference image SHA-256 mismatch: recorded '{annotation.reference_sha256}' != actual '{ref_sha256}'"
        )
    if annotation.reference_size is not None and tuple(
        annotation.reference_size
    ) != tuple(ref_size):
        raise InvalidInputError(
            f"Annotation reference image size mismatch: recorded {annotation.reference_size} != actual {ref_size}"
        )
    if (
        annotation.candidate_sha256 is not None
        and annotation.candidate_sha256 != cand_sha256
    ):
        raise InvalidInputError(
            f"Annotation candidate image SHA-256 mismatch: recorded '{annotation.candidate_sha256}' != actual '{cand_sha256}'"
        )
    if annotation.candidate_size is not None and tuple(
        annotation.candidate_size
    ) != tuple(cand_size):
        raise InvalidInputError(
            f"Annotation candidate image size mismatch: recorded {annotation.candidate_size} != actual {cand_size}"
        )
    if (
        annotation.candidate_run_id is not None
        and cand_run_id is not None
        and annotation.candidate_run_id != cand_run_id
    ):
        raise InvalidInputError(
            f"Annotation candidate run ID mismatch: recorded '{annotation.candidate_run_id}' != actual '{cand_run_id}'"
        )


def render_diagnostic_overlay(
    image: Image.Image | np.ndarray,
    polygon: Any | None = None,
    patches: Mapping[str, tuple[float, float, float, float] | list[float]]
    | None = None,
) -> Image.Image:
    """Render diagnostic visual overlay showing polygon boundaries, holes and material ROIs."""
    if isinstance(image, np.ndarray):
        img = Image.fromarray(image, mode="RGB").copy()
    else:
        img = image.convert("RGB").copy()

    draw = ImageDraw.Draw(img)
    w, h = img.size

    # Draw Polygon boundaries
    if polygon is not None and isinstance(polygon, dict):
        outer = polygon.get("outer", [])
        if outer and len(outer) >= 3:
            pts_outer = [
                (round(float(p[0]) * (w - 1)), round(float(p[1]) * (h - 1)))
                for p in outer
            ]
            pts_outer.append(pts_outer[0])
            draw.line(pts_outer, fill=(0, 255, 128), width=3)

        holes = polygon.get("holes", [])
        for hole in holes:
            if hole and len(hole) >= 3:
                pts_hole = [
                    (round(float(p[0]) * (w - 1)), round(float(p[1]) * (h - 1)))
                    for p in hole
                ]
                pts_hole.append(pts_hole[0])
                draw.line(pts_hole, fill=(255, 64, 64), width=2)

    # Draw Patch Bounding Boxes
    if patches:
        for name, box in patches.items():
            if len(box) == 4:
                x0, y0, x1, y1 = (float(v) for v in box)
                px0 = round(x0 * (w - 1))
                py0 = round(y0 * (h - 1))
                px1 = round(x1 * (w - 1))
                py1 = round(y1 * (h - 1))
                draw.rectangle([px0, py0, px1, py1], outline=(255, 230, 0), width=2)
                draw.text((px0 + 2, max(0, py0 - 12)), name, fill=(255, 255, 255))

    return img


def load_annotations(path: Path | str | None) -> EvaluationAnnotation:
    """Load and validate an annotation configuration from JSON file or dictionary."""
    if path is None:
        return EvaluationAnnotation(mask_status="missing", patches_status="missing")

    p = Path(path).resolve()
    if not p.is_file():
        raise InvalidInputError(f"Annotation file '{p.name}' does not exist")

    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        raise InvalidInputError(f"Malformed annotation JSON in '{p.name}'") from exc

    annotations_dict = data.get("annotations", {})
    ref_poly = annotations_dict.get("reference")
    cand_poly = annotations_dict.get("candidate") or annotations_dict.get(
        "candidate_edit"
    )

    # Load patches
    patches_raw = data.get("patches", {})
    patches_parsed: dict[
        str, tuple[tuple[float, float, float, float], tuple[float, float, float, float]]
    ] = {}

    for region_name, boxes in patches_raw.items():
        if isinstance(boxes, (list, tuple)) and len(boxes) == 2:
            b_ref = tuple(float(v) for v in boxes[0])
            b_cand = tuple(float(v) for v in boxes[1])
            if len(b_ref) == 4 and len(b_cand) == 4:
                patches_parsed[region_name] = (b_ref, b_cand)  # type: ignore[assignment]

    mask_status = "approved" if data.get("mask_approved") else "draft"
    patches_status = "approved" if data.get("patches_approved") else "draft"
    same_viewpoint = data.get("same_viewpoint", True)

    ext_masks = data.get("external_masks", {})
    ref_mask_path = Path(ext_masks["reference"]) if "reference" in ext_masks else None
    cand_mask_path = Path(ext_masks["candidate"]) if "candidate" in ext_masks else None

    ref_sha256 = data.get("reference_sha256")
    ref_size = (
        tuple(data["reference_size"])
        if "reference_size" in data and len(data["reference_size"]) == 2
        else None
    )
    cand_sha256 = data.get("candidate_sha256")
    cand_size = (
        tuple(data["candidate_size"])
        if "candidate_size" in data and len(data["candidate_size"]) == 2
        else None
    )
    cand_run_id = data.get("candidate_run_id")
    annotation_id = data.get("annotation_id", p.stem)

    checklist = tuple(
        data.get(
            "feature_checklist",
            [
                "lid and knob",
                "handle",
                "spout",
                "coral band",
                "gold line",
                "painted motifs",
                "blue glaze",
            ],
        )
    )

    return EvaluationAnnotation(
        mask_status=mask_status,
        same_viewpoint=same_viewpoint,
        reference_mask_path=ref_mask_path,
        candidate_mask_path=cand_mask_path,
        reference_polygon=ref_poly,
        candidate_polygon=cand_poly,
        patches=patches_parsed,
        patches_status=patches_status,
        feature_checklist=checklist,
        reference_sha256=ref_sha256,
        reference_size=ref_size,
        candidate_sha256=cand_sha256,
        candidate_size=cand_size,
        candidate_run_id=cand_run_id,
        annotation_id=annotation_id,
    )


def export_default_annotation_template() -> dict[str, Any]:
    """Generate a clean annotation template structure for manual annotation."""
    return {
        "annotation_id": "draft_template",
        "mask_approved": False,
        "patches_approved": False,
        "same_viewpoint": True,
        "reference_sha256": None,
        "reference_size": None,
        "candidate_sha256": None,
        "candidate_size": None,
        "candidate_run_id": None,
        "annotations": {
            "reference": {
                "outer": [[0.1, 0.4], [0.9, 0.4], [0.8, 0.8], [0.2, 0.8]],
                "holes": [],
            },
            "candidate": {
                "outer": [[0.1, 0.4], [0.9, 0.4], [0.8, 0.8], [0.2, 0.8]],
                "holes": [],
            },
        },
        "patches": {
            "turquoise": [[0.39, 0.47, 0.46, 0.49], [0.40, 0.46, 0.47, 0.48]],
            "blue": [[0.42, 0.655, 0.48, 0.675], [0.44, 0.64, 0.50, 0.66]],
            "coral": [[0.79, 0.477, 0.84, 0.49], [0.80, 0.46, 0.85, 0.475]],
        },
        "external_masks": {},
        "feature_checklist": [
            "lid and knob",
            "handle",
            "spout",
            "coral band",
            "gold line",
            "painted motifs",
            "blue glaze",
        ],
    }
