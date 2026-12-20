"""Interactive evaluation domain for Studio M5.4.

Reuses the M4 evaluation engine contracts and entry point. No numerical
metrics are reimplemented here; this module only resolves safe candidate /
reference artifacts, validates and persists annotation bindings, validates
human review payloads, and projects saved evaluation manifests.
"""

from __future__ import annotations

import json
import math
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from objectloom.contracts import (
    DEFAULT_MAX_PIXELS,
    InvalidInputError,
    InvalidMaskError,
)
from objectloom.evaluation.annotations import render_polygon_mask
from objectloom.evaluation.contracts import (
    EvaluationAnnotation,
    HumanReview,
)
from objectloom.runstore import sha256_file, utc_now, write_json_atomic

from .catalog import (
    BAD_RECORD,
    SAFE_ID,
    directory,
    evidence,
    image_files,
    image_size,
    local_file,
    manifest,
    read_run,
    verified_file,
)
from .errors import StudioError
from .models import (
    AnnotationDraftRequest,
    AnnotationRecord,
    CandidateOutput,
    EvaluationAnnotationSnapshot,
    EvaluationContext,
    EvaluationDetail,
    EvaluationImageInfo,
    EvaluationJobRequest,
    HumanReviewInput,
    HumanReviewRecord,
    JobSummary,
    Metric,
    ReferenceOption,
)

ANNOTATION_ID = re.compile(r"[a-f0-9]{32}")
REFERENCE_KEY = re.compile(r"reference(?:_([0-9]+))?")
REGION_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,39}")
MAX_POLYGON_POINTS = 128
MAX_HOLES = 8
MAX_HOLE_POINTS = 64
MAX_PATCHES = 12
FEATURE_STATUSES = {"unreviewed", "observed", "missing", "changed", "uncertain"}
FEATURE_RATINGS_DEFAULT = tuple(EvaluationAnnotation().feature_checklist)


@dataclass(frozen=True)
class CandidateSnapshot:
    context: EvaluationContext
    run_dir: Path
    manifest: dict[str, Any]
    output_path: Path
    reference_paths: dict[str, Path]


def _safe_relative(path_value: Any, run_dir: Path) -> Path:
    if not isinstance(path_value, str) or not path_value:
        raise StudioError(
            "candidate_unavailable", "Candidate artifact path is invalid.", 400
        )
    p = Path(path_value)
    if p.is_absolute() or ".." in p.parts:
        raise StudioError(
            "candidate_unavailable", "Candidate artifact path is unsafe.", 400
        )
    path = local_file(run_dir, p.as_posix())
    if path is None:
        raise StudioError(
            "candidate_unavailable",
            "Candidate artifact is missing or inaccessible.",
            400,
        )
    return path


def _verify_candidate_artifacts(run_dir: Path, manifest_data: dict[str, Any]) -> None:
    artifacts = manifest_data.get("artifacts")
    if not isinstance(artifacts, dict):
        raise StudioError(
            "candidate_unavailable", "Candidate manifest has no artifacts.", 400
        )
    for name, info in artifacts.items():
        if not isinstance(info, dict) or "path" not in info or "sha256" not in info:
            continue
        if not isinstance(name, str):
            continue
        target = _safe_relative(info["path"], run_dir)
        recorded = info["sha256"]
        if not isinstance(recorded, str) or sha256_file(target) != recorded:
            raise StudioError(
                "candidate_unavailable",
                f"Candidate artifact '{name}' failed hash integrity verification.",
                409,
            )


def _reference_options(
    run_dir: Path,
    manifest_data: dict[str, Any],
    files: dict[str, Path],
) -> list[ReferenceOption]:
    artifacts = manifest_data.get("artifacts") or {}
    inputs = manifest_data.get("inputs") or {}
    ref_inputs = inputs.get("references") or []
    primary_input = inputs.get("reference") or (
        ref_inputs[0] if ref_inputs and isinstance(ref_inputs[0], dict) else {}
    )
    primary_sha = primary_input.get("sha256")
    normalized_primary_sha = (artifacts.get("reference") or {}).get("sha256")

    def sort_key(key: str) -> tuple[int, int]:
        match = REFERENCE_KEY.fullmatch(key)
        if not match:
            return (99, 0)
        if match.group(1) is None:
            return (0, 0)
        return (1, int(match.group(1)))

    options: list[ReferenceOption] = []
    for key in sorted(files, key=sort_key):
        if not REFERENCE_KEY.fullmatch(key):
            continue
        path = files[key]
        try:
            width, height = image_size(path)
        except (ValueError, OSError):
            continue
        actual_sha = sha256_file(path)
        recorded_sha = (artifacts.get(key) or {}).get("sha256")
        if recorded_sha and actual_sha != recorded_sha:
            raise StudioError(
                "candidate_unavailable",
                "Reference artifact hash does not match candidate manifest.",
                409,
            )
        match = REFERENCE_KEY.fullmatch(key)
        if key == "reference":
            input_entry = primary_input
        else:
            index = int(match.group(1)) if match and match.group(1) else 0
            input_entry = (
                ref_inputs[index]
                if index < len(ref_inputs) and isinstance(ref_inputs[index], dict)
                else {}
            )
        supported = (
            not primary_sha
            or actual_sha == primary_sha
            or actual_sha == normalized_primary_sha
        )
        reason = None
        if not supported:
            reason = (
                "The M4 evaluation contract only accepts the primary reference "
                "artifact recorded for this candidate; this additional reference "
                "cannot be bound without changing the engine contract."
            )
        original_size = input_entry.get("original_size")
        options.append(
            ReferenceOption(
                artifact_key=key,
                artifact_file_name=path.name,
                artifact_sha256=actual_sha,
                width=width,
                height=height,
                source="normalized_artifact",
                original_input_file_name=input_entry.get("file_name"),
                original_input_sha256=input_entry.get("sha256"),
                original_size=list(original_size)
                if isinstance(original_size, list) and len(original_size) == 2
                else None,
                original_mode=input_entry.get("original_mode"),
                supported=supported,
                unsupported_reason=reason,
            )
        )
    return options


def _run_evaluations(
    runs_root: Path, run_dir: Path, source: dict[str, Any]
) -> list[Any]:
    if not runs_root.is_dir():
        return []
    items = []
    for d in sorted(runs_root.iterdir(), reverse=True):
        if d.is_symlink() or not d.is_dir() or not SAFE_ID.fullmatch(d.name):
            continue
        try:
            m = manifest(d)
            if (
                m.get("kind") == "evaluation"
                and m.get("candidate", {}).get("run_id") == run_dir.name
            ):
                items.append(evidence(d, run_dir, source))
        except BAD_RECORD:
            continue
    return items


def resolve_candidate_snapshot(
    runs_root: Path, state_root: Path, run_id: str
) -> CandidateSnapshot:
    runs_root = Path(runs_root).resolve()
    state_root = Path(state_root).resolve()
    try:
        run_dir = directory(runs_root, run_id)
        m = manifest(run_dir)
    except BAD_RECORD:
        raise StudioError("not_found", "Candidate run unavailable.", 404) from None
    kind = m.get("kind")
    if kind not in ("creative", "fidelity", "hybrid"):
        raise StudioError(
            "unsupported_candidate",
            "Only successful generation runs can be evaluated as candidates.",
            400,
        )
    if m.get("technical_status") != "succeeded":
        raise StudioError(
            "unsupported_candidate",
            "Only runs with technical status 'succeeded' can be evaluated.",
            400,
        )
    _verify_candidate_artifacts(run_dir, m)
    files = image_files(run_dir, m)
    if "output" not in files:
        raise StudioError(
            "candidate_unavailable",
            "Candidate run has no viewable output artifact.",
            400,
        )
    output_path = files["output"]
    try:
        out_w, out_h = image_size(output_path)
    except (ValueError, OSError):
        raise StudioError(
            "candidate_unavailable", "Candidate output image is invalid.", 400
        ) from None
    out_sha = sha256_file(output_path)
    recorded_out = ((m.get("artifacts") or {}).get("output") or {}).get("sha256")
    if recorded_out and recorded_out != out_sha:
        raise StudioError(
            "candidate_unavailable",
            "Candidate output hash does not match the recorded manifest.",
            409,
        )
    references = _reference_options(run_dir, m, files)
    annotations = AnnotationStore(state_root).list_for_run(run_id)
    evaluations = _run_evaluations(runs_root, run_dir, m)
    effective_mask = (
        kind in ("fidelity", "hybrid")
        and local_file(run_dir, "mask_effective.png") is not None
    )
    has_reference = bool(references)
    ref_note = None
    if not has_reference:
        ref_note = (
            "This text-only generation has no recorded reference artifact; "
            "no reference is inferred for evaluation."
        )
    try:
        title = read_run(run_dir).title
    except BAD_RECORD:
        title = "Unsupported record"
    context = EvaluationContext(
        run_id=run_dir.name,
        kind=kind,
        title=title,
        status=str(m.get("technical_status")),
        output=CandidateOutput(
            artifact_key="output",
            file_name=output_path.name,
            sha256=out_sha,
            width=out_w,
            height=out_h,
        ),
        references=references,
        evaluations=evaluations,
        annotations=annotations,
        feature_checklist=list(FEATURE_RATINGS_DEFAULT),
        effective_mask_available=effective_mask,
        mask_control_note=(
            "Effective engine mask available: geometry uses it as a shared-mask "
            "consistency control, not an independent geometry measurement."
            if effective_mask
            else "No shared engine mask recorded for this candidate; geometry "
            "requires annotated silhouettes on both images."
        ),
        has_reference=has_reference,
        reference_note=ref_note,
    )
    return CandidateSnapshot(
        context=context,
        run_dir=run_dir,
        manifest=m,
        output_path=output_path,
        reference_paths={
            opt.artifact_key: files[opt.artifact_key] for opt in references
        },
    )


def _validate_point(point: Any, label: str) -> None:
    if (
        not isinstance(point, (list, tuple))
        or len(point) != 2
        or any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in point)
        or not all(math.isfinite(float(v)) for v in point)
        or not all(0.0 <= float(v) <= 1.0 for v in point)
    ):
        raise StudioError(
            "invalid_annotation",
            f"{label} coordinates must be normalized numbers in [0.0, 1.0].",
            400,
        )


def _validate_polygon(polygon: Any, canvas_size: tuple[int, int], label: str) -> None:
    if polygon is None:
        return
    outer = polygon.outer
    if not isinstance(outer, list) or not 3 <= len(outer) <= MAX_POLYGON_POINTS:
        raise StudioError(
            "invalid_annotation",
            f"{label} silhouette requires 3-{MAX_POLYGON_POINTS} normalized vertices.",
            400,
        )
    for point in outer:
        _validate_point(point, label)
    holes = polygon.holes or []
    if len(holes) > MAX_HOLES:
        raise StudioError(
            "invalid_annotation",
            f"{label} silhouette supports at most {MAX_HOLES} holes.",
            400,
        )
    for hole in holes:
        if not isinstance(hole, list) or not 3 <= len(hole) <= MAX_HOLE_POINTS:
            raise StudioError(
                "invalid_annotation",
                f"{label} holes require 3-{MAX_HOLE_POINTS} normalized vertices.",
                400,
            )
        for point in hole:
            _validate_point(point, label)
    try:
        render_polygon_mask(canvas_size, outer, holes)
    except (InvalidInputError, InvalidMaskError) as exc:
        raise StudioError("invalid_annotation", str(exc), 400) from None


def _validate_box(box: Any, label: str) -> None:
    if not isinstance(box, list) or len(box) != 4:
        raise StudioError(
            "invalid_annotation",
            f"{label} box must contain four normalized coordinates [x0, y0, x1, y1].",
            400,
        )
    if any(
        isinstance(v, bool)
        or not isinstance(v, (int, float))
        or not math.isfinite(float(v))
        for v in box
    ):
        raise StudioError(
            "invalid_annotation",
            f"{label} box coordinates must be finite numbers.",
            400,
        )
    x0, y0, x1, y1 = (float(v) for v in box)
    if not (0.0 <= x0 < x1 <= 1.0 and 0.0 <= y0 < y1 <= 1.0):
        raise StudioError(
            "invalid_annotation",
            f"{label} box must satisfy 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1.",
            400,
        )


def _validate_request_against_snapshot(
    request: AnnotationDraftRequest,
    snapshot: CandidateSnapshot,
) -> ReferenceOption:
    context = snapshot.context
    if request.candidate_run_id != context.run_id:
        raise StudioError(
            "binding_mismatch", "Annotation candidate run does not match context.", 409
        )
    if request.candidate_sha256 != context.output.sha256:
        raise StudioError(
            "binding_mismatch",
            "Candidate image SHA-256 does not match the recorded output artifact.",
            409,
        )
    if list(request.candidate_size) != [context.output.width, context.output.height]:
        raise StudioError(
            "binding_mismatch",
            "Candidate image dimensions do not match the recorded output artifact.",
            409,
        )
    option = next(
        (
            o
            for o in context.references
            if o.artifact_key == request.reference_artifact_key
        ),
        None,
    )
    if option is None:
        raise StudioError(
            "binding_mismatch",
            "Reference artifact is not recorded for this candidate.",
            400,
        )
    if not option.supported:
        raise StudioError(
            "unsupported_reference",
            option.unsupported_reason
            or "Reference is not supported by the evaluation contract.",
            400,
        )
    if request.reference_sha256 != option.artifact_sha256:
        raise StudioError(
            "binding_mismatch",
            "Reference image SHA-256 does not match the normalized reference artifact.",
            409,
        )
    if list(request.reference_size) != [option.width, option.height]:
        raise StudioError(
            "binding_mismatch",
            "Reference image dimensions do not match the normalized reference artifact.",
            409,
        )
    _validate_polygon(
        request.reference_polygon, (option.width, option.height), "Reference"
    )
    _validate_polygon(
        request.candidate_polygon,
        (context.output.width, context.output.height),
        "Candidate",
    )
    patches = request.patches or {}
    if len(patches) > MAX_PATCHES:
        raise StudioError(
            "invalid_annotation",
            f"At most {MAX_PATCHES} material regions are supported.",
            400,
        )
    for name, pair in patches.items():
        if not REGION_NAME.fullmatch(name):
            raise StudioError(
                "invalid_annotation",
                "Material region names must be 1-40 characters of letters, digits, spaces, '_' or '-'.",
                400,
            )
        _validate_box(pair.reference, f"Region '{name}' reference")
        _validate_box(pair.candidate, f"Region '{name}' candidate")
    return option


class AnnotationStore:
    def __init__(self, state_root: Path) -> None:
        self.state_root = Path(state_root)
        self.root = self.state_root / "annotations"

    def _path(self, annotation_id: str) -> Path:
        if not ANNOTATION_ID.fullmatch(annotation_id):
            raise StudioError("not_found", "Annotation unavailable.", 404)
        path = self.root / f"{annotation_id}.json"
        if path.is_symlink() or not path.is_file():
            raise StudioError("not_found", "Annotation unavailable.", 404)
        try:
            path.resolve().relative_to(self.root.resolve())
        except (OSError, ValueError):
            raise StudioError("not_found", "Annotation unavailable.", 404) from None
        return path

    def get(self, annotation_id: str) -> AnnotationRecord:
        path = self._path(annotation_id)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return AnnotationRecord.model_validate(data)
        except (OSError, ValueError, TypeError, ValidationError):
            raise StudioError("not_found", "Annotation unavailable.", 404) from None

    def list_for_run(self, run_id: str) -> list[AnnotationRecord]:
        if not self.root.is_dir():
            return []
        records: list[AnnotationRecord] = []
        for path in self.root.iterdir():
            if (
                path.suffix != ".json"
                or path.is_symlink()
                or not path.is_file()
                or not ANNOTATION_ID.fullmatch(path.stem)
            ):
                continue
            try:
                record = AnnotationRecord.model_validate(
                    json.loads(path.read_text(encoding="utf-8"))
                )
            except (OSError, ValueError, TypeError, ValidationError):
                continue
            if record.candidate_run_id == run_id:
                records.append(record)
        return sorted(records, key=lambda r: r.updated_at, reverse=True)

    def create(
        self, request: AnnotationDraftRequest, runs_root: Path
    ) -> AnnotationRecord:
        snapshot = resolve_candidate_snapshot(
            runs_root, self.state_root, request.candidate_run_id
        )
        _validate_request_against_snapshot(request, snapshot)
        now = utc_now().isoformat()
        record = AnnotationRecord(
            id=uuid.uuid4().hex,
            created_at=now,
            updated_at=now,
            feature_checklist=list(FEATURE_RATINGS_DEFAULT),
            **request.model_dump(),
        )
        self.root.mkdir(parents=True, exist_ok=True)
        write_json_atomic(
            self.root / f"{record.id}.json", record.model_dump(mode="json")
        )
        return record

    def update(
        self, annotation_id: str, request: AnnotationDraftRequest, runs_root: Path
    ) -> AnnotationRecord:
        existing = self.get(annotation_id)
        binding_fields = (
            "candidate_run_id",
            "reference_artifact_key",
            "reference_sha256",
            "reference_size",
            "candidate_sha256",
            "candidate_size",
        )
        for field in binding_fields:
            current = getattr(existing, field)
            incoming = getattr(request, field)
            if isinstance(current, list):
                current = list(current)
                incoming = list(incoming)
            if current != incoming:
                raise StudioError(
                    "annotation_binding_immutable",
                    "Annotation image bindings cannot be changed; create a new annotation for different images.",
                    409,
                )
        snapshot = resolve_candidate_snapshot(
            runs_root, self.state_root, request.candidate_run_id
        )
        _validate_request_against_snapshot(request, snapshot)
        record = AnnotationRecord(
            id=existing.id,
            created_at=existing.created_at,
            updated_at=utc_now().isoformat(),
            feature_checklist=existing.feature_checklist
            or list(FEATURE_RATINGS_DEFAULT),
            **request.model_dump(),
        )
        write_json_atomic(
            self.root / f"{record.id}.json", record.model_dump(mode="json")
        )
        return record

    def delete(self, annotation_id: str) -> None:
        path = self._path(annotation_id)
        try:
            path.unlink()
        except OSError:
            raise StudioError("not_found", "Annotation unavailable.", 404) from None


def _annotation_dict(record: AnnotationRecord) -> dict[str, Any]:
    return {
        "annotation_id": record.id,
        "mask_status": record.status,
        "patches_status": record.status,
        "same_viewpoint": record.same_viewpoint,
        "reference_polygon": record.reference_polygon.model_dump()
        if record.reference_polygon
        else None,
        "candidate_polygon": record.candidate_polygon.model_dump()
        if record.candidate_polygon
        else None,
        "patches": {
            name: [list(pair.reference), list(pair.candidate)]
            for name, pair in record.patches.items()
        },
        "feature_checklist": list(record.feature_checklist or FEATURE_RATINGS_DEFAULT),
        "reference_sha256": record.reference_sha256,
        "reference_size": list(record.reference_size),
        "candidate_sha256": record.candidate_sha256,
        "candidate_size": list(record.candidate_size),
        "candidate_run_id": record.candidate_run_id,
    }


def _build_human_review(
    payload: HumanReviewInput, candidate_sha: str, candidate_run_id: str
) -> dict[str, Any]:
    rater = payload.rater_id.strip()
    if not rater or rater.lower() == "unassigned":
        raise StudioError(
            "invalid_input",
            "Reviewer identity is required for an explicit human review.",
            400,
        )
    checklist = list(FEATURE_RATINGS_DEFAULT)
    unknown = sorted(set(payload.feature_ratings) - set(checklist))
    if unknown:
        raise StudioError(
            "invalid_input",
            "Unknown product feature checklist item(s): " + ", ".join(unknown),
            400,
        )
    feature_ratings: dict[str, dict[str, str]] = {}
    for name in checklist:
        rating = payload.feature_ratings.get(name)
        if rating is None:
            feature_ratings[name] = {"status": "unreviewed", "evidence": ""}
        else:
            status = rating.status
            if status not in FEATURE_STATUSES:
                raise StudioError(
                    "invalid_input", "Invalid product feature rating status.", 400
                )
            feature_ratings[name] = {
                "status": status,
                "evidence": "" if status == "unreviewed" else rating.evidence.strip(),
            }
    try:
        review = HumanReview(
            rater_id=rater,
            timestamp_utc=utc_now().isoformat(),
            review_type="human_expert",
            candidate_sha256=candidate_sha,
            candidate_run_id=candidate_run_id,
            geometry=payload.geometry,
            color=payload.color,
            texture=payload.texture,
            distinctive_details=payload.distinctive_details,
            creative_adherence=payload.creative_adherence,
            photorealism=payload.photorealism,
            unacceptable_identity_change=payload.unacceptable_identity_change,
            identity_failure_reason=payload.identity_failure_reason.strip(),
            feature_ratings=feature_ratings,
            notes=payload.notes.strip(),
        )
    except InvalidInputError as exc:
        raise StudioError("invalid_input", str(exc), 400) from None
    return review.as_dict()


def build_evaluation_spec(
    request: EvaluationJobRequest,
    runs_root: Path,
    state_root: Path,
    work_dir: Path,
    job_id: str,
) -> tuple[dict[str, Any], JobSummary]:
    runs_root = Path(runs_root).resolve()
    state_root = Path(state_root).resolve()
    snapshot = resolve_candidate_snapshot(
        runs_root, state_root, request.candidate_run_id
    )
    context = snapshot.context
    option = next(
        (
            o
            for o in context.references
            if o.artifact_key == request.reference_artifact_key
        ),
        None,
    )
    if option is None:
        raise StudioError(
            "binding_mismatch",
            "Reference artifact is not recorded for this candidate.",
            400,
        )
    if not option.supported:
        raise StudioError(
            "unsupported_reference",
            option.unsupported_reason
            or "Reference is not supported by the evaluation contract.",
            400,
        )
    if request.reference_sha256 != option.artifact_sha256:
        raise StudioError(
            "binding_mismatch",
            "Reference image SHA-256 does not match the normalized reference artifact.",
            409,
        )
    if request.candidate_sha256 != context.output.sha256:
        raise StudioError(
            "binding_mismatch",
            "Candidate image SHA-256 does not match the recorded output artifact.",
            409,
        )
    annotation_payload: dict[str, Any] | None = None
    if request.annotation_id is not None:
        record = AnnotationStore(state_root).get(request.annotation_id)
        if (
            record.candidate_run_id != context.run_id
            or record.reference_artifact_key != option.artifact_key
            or record.reference_sha256 != option.artifact_sha256
            or record.candidate_sha256 != context.output.sha256
            or list(record.reference_size) != [option.width, option.height]
            or list(record.candidate_size)
            != [context.output.width, context.output.height]
        ):
            raise StudioError(
                "binding_mismatch",
                "Annotation does not match the selected candidate and reference images.",
                409,
            )
        annotation_payload = _annotation_dict(record)
    review_payload: dict[str, Any] | None = None
    if request.human_review is not None:
        review_payload = _build_human_review(
            request.human_review, context.output.sha256, context.run_id
        )
    spec = {
        "job_id": job_id,
        "mode": "evaluation",
        "runs_root": str(runs_root),
        "candidate_run": str(snapshot.run_dir),
        "reference": str(snapshot.reference_paths[option.artifact_key]),
        "output_dir": str(runs_root),
        "annotation": annotation_payload,
        "human_review": review_payload,
        "max_pixels": DEFAULT_MAX_PIXELS,
    }
    summary = JobSummary(
        mode="evaluation",
        candidate_run_id=context.run_id,
        reference_names=[option.original_input_file_name or option.artifact_file_name],
    )
    return spec, summary


def _metric_list(metrics_raw: Any) -> list[Metric]:
    items: list[Metric] = []
    if not isinstance(metrics_raw, dict):
        return items
    for name, raw in metrics_raw.items():
        if not isinstance(raw, dict):
            continue
        value = raw.get("value")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            value = None
        items.append(
            Metric(
                name=str(name),
                value=float(value) if value is not None else None,
                unit=raw.get("unit"),
                method=str(raw.get("method", "unknown")),
                status=str(raw.get("annotation_status", "unknown")),
                limitation=raw.get("limitations"),
                definition=raw.get("definition"),
                applicability=raw.get("applicability"),
                details=raw.get("details")
                if isinstance(raw.get("details"), dict)
                else None,
            )
        )
    return items


def _annotation_snapshot(raw: Any) -> EvaluationAnnotationSnapshot | None:
    if not isinstance(raw, dict):
        return None

    def _size(value: Any) -> list[int] | None:
        if (
            isinstance(value, list)
            and len(value) == 2
            and all(isinstance(v, int) for v in value)
        ):
            return list(value)
        return None

    return EvaluationAnnotationSnapshot(
        annotation_id=raw.get("annotation_id")
        if isinstance(raw.get("annotation_id"), str)
        else None,
        mask_status=raw.get("mask_status")
        if isinstance(raw.get("mask_status"), str)
        else None,
        patches_status=raw.get("patches_status")
        if isinstance(raw.get("patches_status"), str)
        else None,
        same_viewpoint=raw.get("same_viewpoint")
        if isinstance(raw.get("same_viewpoint"), bool)
        else None,
        reference_sha256=raw.get("reference_sha256")
        if isinstance(raw.get("reference_sha256"), str)
        else None,
        reference_size=_size(raw.get("reference_size")),
        candidate_sha256=raw.get("candidate_sha256")
        if isinstance(raw.get("candidate_sha256"), str)
        else None,
        candidate_size=_size(raw.get("candidate_size")),
        candidate_run_id=raw.get("candidate_run_id")
        if isinstance(raw.get("candidate_run_id"), str)
        else None,
        reference_polygon=raw.get("reference_polygon")
        if isinstance(raw.get("reference_polygon"), dict)
        else None,
        candidate_polygon=raw.get("candidate_polygon")
        if isinstance(raw.get("candidate_polygon"), dict)
        else None,
        patches=raw.get("patches") if isinstance(raw.get("patches"), dict) else {},
        feature_checklist=[str(item) for item in raw.get("feature_checklist", [])]
        if isinstance(raw.get("feature_checklist"), list)
        else [],
    )


def _human_review_record(raw: Any) -> HumanReviewRecord | None:
    if not isinstance(raw, dict) or not raw:
        return None

    def _score(value: Any) -> int | None:
        return value if isinstance(value, int) and not isinstance(value, bool) else None

    feature_ratings: dict[str, dict[str, str]] = {}
    if isinstance(raw.get("feature_ratings"), dict):
        for name, rating in raw["feature_ratings"].items():
            if isinstance(rating, dict):
                feature_ratings[str(name)] = {str(k): str(v) for k, v in rating.items()}
    return HumanReviewRecord(
        rater_id=raw.get("rater_id") if isinstance(raw.get("rater_id"), str) else None,
        timestamp_utc=raw.get("timestamp_utc")
        if isinstance(raw.get("timestamp_utc"), str)
        else None,
        review_type=raw.get("review_type")
        if isinstance(raw.get("review_type"), str)
        else None,
        candidate_sha256=raw.get("candidate_sha256")
        if isinstance(raw.get("candidate_sha256"), str)
        else None,
        candidate_run_id=raw.get("candidate_run_id")
        if isinstance(raw.get("candidate_run_id"), str)
        else None,
        geometry=_score(raw.get("geometry")),
        color=_score(raw.get("color")),
        texture=_score(raw.get("texture")),
        distinctive_details=_score(raw.get("distinctive_details")),
        creative_adherence=_score(raw.get("creative_adherence")),
        photorealism=_score(raw.get("photorealism")),
        unacceptable_identity_change=raw.get("unacceptable_identity_change")
        if isinstance(raw.get("unacceptable_identity_change"), bool)
        else None,
        identity_failure_reason=raw.get("identity_failure_reason")
        if isinstance(raw.get("identity_failure_reason"), str)
        else None,
        feature_ratings=feature_ratings,
        notes=raw.get("notes") if isinstance(raw.get("notes"), str) else None,
    )


def evaluation_detail(runs_root: Path, evaluation_id: str) -> EvaluationDetail:
    runs_root = Path(runs_root).resolve()
    try:
        eval_dir = directory(runs_root, evaluation_id)
        m = manifest(eval_dir)
    except BAD_RECORD:
        raise KeyError(evaluation_id) from None
    if m.get("kind") != "evaluation":
        raise KeyError(evaluation_id)
    candidate_raw = m.get("candidate") if isinstance(m.get("candidate"), dict) else {}
    reference_raw = m.get("reference") if isinstance(m.get("reference"), dict) else {}
    annotations_raw = (
        m.get("annotations") if isinstance(m.get("annotations"), dict) else {}
    )
    candidate_run_id = (
        candidate_raw.get("run_id")
        if isinstance(candidate_raw.get("run_id"), str)
        else None
    )
    candidate = EvaluationImageInfo(
        run_id=candidate_run_id,
        kind=candidate_raw.get("kind")
        if isinstance(candidate_raw.get("kind"), str)
        else None,
        file_name=candidate_raw.get("file_name")
        if isinstance(candidate_raw.get("file_name"), str)
        else None,
        sha256=candidate_raw.get("sha256")
        if isinstance(candidate_raw.get("sha256"), str)
        else None,
        size=candidate_raw.get("size")
        if isinstance(candidate_raw.get("size"), list)
        else None,
        original_mode=candidate_raw.get("original_mode")
        if isinstance(candidate_raw.get("original_mode"), str)
        else None,
        color_policy=candidate_raw.get("color_policy")
        if isinstance(candidate_raw.get("color_policy"), str)
        else None,
    )
    reference = EvaluationImageInfo(
        file_name=reference_raw.get("file_name")
        if isinstance(reference_raw.get("file_name"), str)
        else None,
        sha256=reference_raw.get("sha256")
        if isinstance(reference_raw.get("sha256"), str)
        else None,
        size=reference_raw.get("size")
        if isinstance(reference_raw.get("size"), list)
        else None,
        original_mode=reference_raw.get("original_mode")
        if isinstance(reference_raw.get("original_mode"), str)
        else None,
        color_policy=reference_raw.get("color_policy")
        if isinstance(reference_raw.get("color_policy"), str)
        else None,
    )

    c_hash = candidate_raw.get("sha256")
    r_hash = reference_raw.get("sha256")
    binding = "unavailable"
    annotations_binding = "missing"
    candidate_files: dict[str, Path] = {}
    candidate_arts: dict[str, Any] = {}
    actual_candidate_hash: str | None = None
    candidate_run_dir: Path | None = None
    if candidate_run_id and SAFE_ID.fullmatch(candidate_run_id):
        try:
            candidate_run_dir = directory(runs_root, candidate_run_id)
            source = manifest(candidate_run_dir)
            candidate_files = image_files(candidate_run_dir, source)
            candidate_arts = source.get("artifacts", {})
            ref_key = "reference" if "reference" in candidate_files else "reference_0"
            ref_input = source.get("inputs", {}).get("reference") or next(
                iter(source.get("inputs", {}).get("references", [])), {}
            )
            actual_candidate_hash = candidate_arts.get("output", {}).get("sha256")
            ref_art_hash = candidate_arts.get(ref_key, {}).get("sha256")
            if c_hash and r_hash and actual_candidate_hash and ref_art_hash:
                matches = (
                    c_hash == actual_candidate_hash
                    and r_hash in (ref_input.get("sha256"), ref_art_hash)
                    and verified_file(
                        candidate_files.get("output"), actual_candidate_hash
                    )
                    and verified_file(candidate_files.get(ref_key), ref_art_hash)
                )
                binding = "matched" if matches else "mismatch"
            a = annotations_raw
            pairs = [
                (a.get("candidate_sha256"), c_hash),
                (a.get("reference_sha256"), r_hash),
                (a.get("candidate_size"), candidate_raw.get("size")),
                (a.get("reference_size"), reference_raw.get("size")),
            ]
            checks = [x == y for x, y in pairs if x is not None]
            annotations_binding = (
                "bound" if len(checks) == 4 else "partial" if checks else "missing"
            )
            if False in checks or a.get("candidate_run_id") not in (
                None,
                candidate_run_id,
            ):
                annotations_binding = "mismatch"
        except BAD_RECORD:
            pass

    raw_review = m.get("human_review")
    human_record = _human_review_record(raw_review)
    verdict = (
        raw_review.get("unacceptable_identity_change")
        if isinstance(raw_review, dict)
        else None
    )
    human_valid = bool(
        binding == "matched"
        and m.get("technical_status") == "succeeded"
        and isinstance(raw_review, dict)
        and raw_review.get("review_type") == "human_expert"
        and raw_review.get("candidate_run_id") == candidate_run_id
        and raw_review.get("candidate_sha256") == actual_candidate_hash
        and raw_review.get("rater_id") not in (None, "", "unassigned")
        and isinstance(verdict, bool)
        and (not verdict or bool(raw_review.get("identity_failure_reason")))
    )
    timestamps = m.get("timestamps") if isinstance(m.get("timestamps"), dict) else {}
    verified_preservation = (
        m.get("verified_preservation")
        if isinstance(m.get("verified_preservation"), dict)
        else None
    )
    return EvaluationDetail(
        id=eval_dir.name,
        status=str(m.get("technical_status", "unrecorded")),
        started_at=timestamps.get("started_at_utc")
        if isinstance(timestamps.get("started_at_utc"), str)
        else None,
        finished_at=timestamps.get("finished_at_utc")
        if isinstance(timestamps.get("finished_at_utc"), str)
        else None,
        candidate=candidate,
        reference=reference,
        annotations=_annotation_snapshot(annotations_raw),
        metrics=_metric_list(m.get("metrics")),
        human_review=human_record,
        human_review_valid=human_valid,
        verified_preservation=verified_preservation,
        binding=binding,  # type: ignore[arg-type]
        annotations_binding=annotations_binding,  # type: ignore[arg-type]
        overlays=list(image_files(eval_dir, m)),
    )
