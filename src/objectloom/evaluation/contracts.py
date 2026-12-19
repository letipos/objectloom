"""Typed contracts for the Objectloom Evaluation Engine (M4).

Encapsulates multidimensional evaluation requests, metric results,
annotation schemas and human review records.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from objectloom.contracts import DEFAULT_MAX_PIXELS, InvalidInputError

EVALUATION_SCHEMA_VERSION = 1
EVAL_STATUS_SUCCEEDED = "succeeded"
EVAL_STATUS_FAILED = "failed"


@dataclass(frozen=True)
class MetricResult:
    """Individual metric measurement with explicit definition and provenance."""

    name: str
    value: float | None
    unit: str | None
    definition: str
    method: str
    applicability: str
    annotation_status: str
    limitations: str | None = None
    details: Mapping[str, Any] | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "value": self.value,
            "unit": self.unit,
            "definition": self.definition,
            "method": self.method,
            "applicability": self.applicability,
            "annotation_status": self.annotation_status,
            "limitations": self.limitations,
            "details": dict(self.details) if self.details is not None else None,
        }


@dataclass(frozen=True)
class EvaluationAnnotation:
    """Annotations and region of interest definitions for comparative evaluation."""

    mask_status: str = "draft"
    same_viewpoint: bool = True
    reference_mask_path: Path | None = None
    candidate_mask_path: Path | None = None
    reference_polygon: Mapping[str, Any] | None = None
    candidate_polygon: Mapping[str, Any] | None = None
    patches: Mapping[
        str, tuple[tuple[float, float, float, float], tuple[float, float, float, float]]
    ] = field(default_factory=dict)
    patches_status: str = "draft"
    feature_checklist: tuple[str, ...] = (
        "lid and knob",
        "handle",
        "spout",
        "coral band",
        "gold line",
        "painted motifs",
        "blue glaze",
    )
    reference_sha256: str | None = None
    reference_size: tuple[int, int] | None = None
    candidate_sha256: str | None = None
    candidate_size: tuple[int, int] | None = None
    candidate_run_id: str | None = None
    annotation_id: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "annotation_id": self.annotation_id,
            "mask_status": self.mask_status,
            "same_viewpoint": self.same_viewpoint,
            "reference_sha256": self.reference_sha256,
            "reference_size": list(self.reference_size)
            if self.reference_size
            else None,
            "candidate_sha256": self.candidate_sha256,
            "candidate_size": list(self.candidate_size)
            if self.candidate_size
            else None,
            "candidate_run_id": self.candidate_run_id,
            "reference_mask_path": str(self.reference_mask_path)
            if self.reference_mask_path
            else None,
            "candidate_mask_path": str(self.candidate_mask_path)
            if self.candidate_mask_path
            else None,
            "reference_polygon": dict(self.reference_polygon)
            if self.reference_polygon
            else None,
            "candidate_polygon": dict(self.candidate_polygon)
            if self.candidate_polygon
            else None,
            "patches": {k: [list(v[0]), list(v[1])] for k, v in self.patches.items()},
            "patches_status": self.patches_status,
            "feature_checklist": list(self.feature_checklist),
        }


@dataclass(frozen=True)
class HumanReview:
    """Structured human review covering identity, adherence and photorealism."""

    rater_id: str
    timestamp_utc: str
    geometry: int | None = None  # 1..5
    color: int | None = None  # 1..5
    texture: int | None = None  # 1..5
    distinctive_details: int | None = None  # 1..5
    creative_adherence: int | None = None  # 1..5
    photorealism: int | None = None  # 1..5 (secondary dimension)
    unacceptable_identity_change: bool | None = (
        None  # None: not reviewed, False: passed, True: failed
    )
    identity_failure_reason: str = ""
    feature_ratings: Mapping[str, Mapping[str, str]] = field(default_factory=dict)
    notes: str = ""
    review_type: str = "unreviewed"  # "human_expert", "ai_observation", "unreviewed"
    candidate_sha256: str | None = None
    candidate_run_id: str | None = None

    def __post_init__(self) -> None:
        for name, score in [
            ("geometry", self.geometry),
            ("color", self.color),
            ("texture", self.texture),
            ("distinctive_details", self.distinctive_details),
            ("creative_adherence", self.creative_adherence),
            ("photorealism", self.photorealism),
        ]:
            if score is not None and (
                not isinstance(score, int) or score < 1 or score > 5
            ):
                raise InvalidInputError(
                    f"Human review score for {name} must be 1..5 or None (got {score})"
                )
        if self.unacceptable_identity_change is not None and not isinstance(
            self.unacceptable_identity_change, bool
        ):
            raise InvalidInputError(
                "unacceptable_identity_change must be boolean or None"
            )
        if (
            self.unacceptable_identity_change is True
            and not str(self.identity_failure_reason).strip()
        ):
            raise InvalidInputError(
                "identity_failure_reason is required when unacceptable_identity_change is True"
            )

    def as_dict(self) -> dict[str, Any]:
        return {
            "rater_id": self.rater_id,
            "timestamp_utc": self.timestamp_utc,
            "review_type": self.review_type,
            "candidate_sha256": self.candidate_sha256,
            "candidate_run_id": self.candidate_run_id,
            "geometry": self.geometry,
            "color": self.color,
            "texture": self.texture,
            "distinctive_details": self.distinctive_details,
            "creative_adherence": self.creative_adherence,
            "photorealism": self.photorealism,
            "unacceptable_identity_change": self.unacceptable_identity_change,
            "identity_failure_reason": self.identity_failure_reason,
            "feature_ratings": {k: dict(v) for k, v in self.feature_ratings.items()},
            "notes": self.notes,
        }


@dataclass(frozen=True)
class EvaluationRequest:
    """Request to evaluate a candidate run or image against a reference."""

    reference: Path
    candidate_run: Path
    output_dir: Path
    annotations: Path | EvaluationAnnotation | None = None
    human_review: Path | HumanReview | None = None
    candidate_image: Path | None = None
    max_pixels: int = DEFAULT_MAX_PIXELS

    def __post_init__(self) -> None:
        if (
            not self.reference
            or not str(self.reference).strip()
            or self.reference == Path("")
        ):
            raise InvalidInputError("EvaluationRequest must specify a reference path")
        has_cand_run = (
            self.candidate_run is not None
            and bool(str(self.candidate_run).strip())
            and self.candidate_run != Path("")
        )
        has_cand_img = (
            self.candidate_image is not None
            and bool(str(self.candidate_image).strip())
            and self.candidate_image != Path("")
        )
        if not has_cand_run and not has_cand_img:
            raise InvalidInputError(
                "EvaluationRequest must specify a candidate run or candidate image path"
            )


@dataclass(frozen=True)
class EvaluationResult:
    """Result of an evaluation run including all metrics, reports and manifests."""

    evaluation_id: str
    run_dir: Path
    status: str
    reference_info: Mapping[str, Any]
    candidate_info: Mapping[str, Any]
    metrics: Mapping[str, MetricResult]
    human_review: HumanReview | None
    manifest_path: Path
    report_path: Path
    manifest: Mapping[str, Any]
