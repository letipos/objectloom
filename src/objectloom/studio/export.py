"""Approved-only, reproducible collection export (M6 final workflow).

This module only reads persisted collection/run/evaluation records and immutable
candidate output bytes. It never invokes inference, provider clients or the job
queue. Export artifacts are byte-identical copies of approved candidate outputs;
no re-encoding, resizing, cropping or metadata modification is performed.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import struct
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from objectloom.runstore import sha256_file

from . import catalog
from .errors import StudioError
from .models import (
    CollectionExportPlan,
    ExportCandidateSummary,
    ExportExclusion,
)

EXPORT_SCHEMA_VERSION = "objectloom.export.v1"
EXPORT_PLAN_SCHEMA_VERSION = "objectloom.export.plan.v1"
EXPORT_EVIDENCE_SCHEMA_VERSION = "objectloom.export.evidence.v1"
MAX_EXPORT_CANDIDATES = 12
MAX_EXPORT_IMAGE_BYTES = 64 * 1024 * 1024
MAX_EXPORT_TOTAL_IMAGE_BYTES = 200 * 1024 * 1024
MAX_EXPORT_ARCHIVE_ENTRIES = 1 + MAX_EXPORT_CANDIDATES * 2 + 8
SAFE_CANDIDATE_ID = re.compile(r"c[0-9]{2,4}")
DIGEST = re.compile(r"[a-f0-9]{64}")

EXPORT_DISCLAIMER = (
    "Approved identity-review export only. Approval records a hash-bound human "
    "identity review scoped to this collection; it does not authorize commercial "
    "publication, trademark clearance, rights clearance or any claim that exact "
    "pixel preservation proves complete semantic product identity."
)
SCENE_MODE_SEMANTICS = {
    "style_consistent": (
        "Shared versioned scene art direction. Generative backends may produce "
        "different scene geometry; identical backgrounds are not promised."
    ),
    "scene_guided": (
        "Compatible clean scene/style reference conditioning; not available in "
        "this preview."
    ),
    "scene_locked": (
        "Exact supplied or archived background artifact reused for deterministic "
        "composition with documented fitting/cropping. Background pixels are not "
        "modified by stretch; the source artifact is never overwritten."
    ),
}
EVIDENCE_NOTES = [
    (
        "Exact opaque-pixel preservation is a deterministic invariant only for "
        "Fidelity/Hybrid compositions with an effective engine mask. It does not "
        "prove complete semantic product identity, segmentation correctness, "
        "absence of additional objects outside the protected region, or commercial "
        "publication readiness."
    ),
    (
        "Geometry, color and texture proxies are exploratory and require explicit "
        "annotations/applicability. Shared-mask geometry values are pipeline "
        "consistency controls, not independent geometry measurements."
    ),
    (
        "Unavailable metrics are marked missing/unavailable with reasons and are "
        "never displayed or exported as zero."
    ),
    "No calibrated aggregate/combined identity score exists.",
]


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _canonical_json(payload: Any) -> str:
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )


def collection_snapshot_hash(record: dict[str, Any]) -> str:
    """Stable hash of the collection state relevant to an approved export."""
    payload = {
        "id": record.get("id"),
        "name": record.get("name"),
        "status": record.get("status"),
        "plan": record.get("plan"),
        "decisions": record.get("decisions") or [],
        "candidates": [
            {
                key: candidate.get(key)
                for key in (
                    "id",
                    "position",
                    "status",
                    "method_id",
                    "backend",
                    "model",
                    "seed",
                    "steps",
                    "run_id",
                    "output_sha256",
                    "output_width",
                    "output_height",
                    "origin",
                    "regenerated_from",
                )
            }
            for candidate in (record.get("candidates") or [])
        ],
    }
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


def _latest_decision(
    decisions: list[dict[str, Any]], candidate_id: str
) -> dict[str, Any] | None:
    matching = [
        item
        for item in decisions
        if isinstance(item, dict) and item.get("candidate_id") == candidate_id
    ]
    return matching[-1] if matching else None


def _png_inspection(data: bytes) -> dict[str, Any]:
    chunks: list[str] = []
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return {
            "recognized": False,
            "chunk_types": [],
            "structural_chunk_present": False,
            "inspection_level": "structural_png_chunk_presence_only",
            "cryptographic_validation_performed": False,
        }
    pos = 8
    while pos + 8 <= len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        chunk_type = data[pos + 4 : pos + 8].decode("latin-1", "replace")
        chunks.append(chunk_type)
        pos += 12 + length
        if chunk_type == "IEND":
            break
    marker = any(c.lower() in {"cabx", "c2pa"} for c in chunks)
    return {
        "recognized": True,
        "chunk_types": chunks,
        "structural_chunk_present": marker,
        "inspection_level": "structural_png_chunk_presence_only",
        "cryptographic_validation_performed": False,
    }


def _safe_run_output(
    runs_root: Path, run_id: str
) -> tuple[Path, dict[str, Any], Path, int, int]:
    """Resolve and verify one immutable run output without following symlinks."""
    if not isinstance(run_id, str) or not catalog.SAFE_ID.fullmatch(run_id):
        raise ValueError("invalid run identifier")
    run_dir = catalog.directory(runs_root, run_id)
    manifest_data = catalog.manifest(run_dir)
    if not manifest_data:
        raise ValueError("run manifest missing")
    kind = manifest_data.get("kind")
    if kind not in catalog.GENERATION:
        raise ValueError("not a generation run")
    if manifest_data.get("technical_status") != "succeeded":
        raise ValueError("run did not succeed")
    artifacts = manifest_data.get("artifacts")
    if not isinstance(artifacts, dict):
        raise TypeError("run artifacts missing")
    output_meta = artifacts.get("output")
    if not isinstance(output_meta, dict):
        raise TypeError("run output artifact missing")
    if output_meta.get("path") != "output.png":
        raise ValueError("run output path is not the canonical output")
    recorded_sha = output_meta.get("sha256")
    if not isinstance(recorded_sha, str) or not DIGEST.fullmatch(recorded_sha):
        raise ValueError("run output hash missing")
    output_path = catalog.local_file(run_dir, "output.png")
    if output_path is None:
        raise ValueError("run output file missing or unsafe")
    actual_sha = sha256_file(output_path)
    if actual_sha != recorded_sha:
        raise ValueError("run output hash does not match manifest")
    width, height = catalog.image_size(output_path)
    if width <= 0 or height <= 0 or width * height > 50_000_000:
        raise ValueError("run output dimensions are invalid")
    return run_dir, manifest_data, output_path, width, height


def _evaluation_records(
    runs_root: Path, candidate_run_id: str, candidate_dir: Path, source: dict[str, Any]
) -> list[dict[str, Any]]:
    if not runs_root.is_dir():
        return []
    records: list[dict[str, Any]] = []
    for d in sorted(runs_root.iterdir()):
        if d.is_symlink() or not d.is_dir() or not catalog.SAFE_ID.fullmatch(d.name):
            continue
        try:
            m = catalog.manifest(d)
        except catalog.BAD_RECORD:
            continue
        if (
            m.get("kind") != "evaluation"
            or (m.get("candidate") or {}).get("run_id") != candidate_run_id
        ):
            continue
        try:
            projected = catalog.evidence(d, candidate_dir, source)
        except catalog.BAD_RECORD:
            continue
        raw_metrics = m.get("metrics") if isinstance(m.get("metrics"), dict) else {}
        metrics: list[dict[str, Any]] = []
        for name, metric in raw_metrics.items():
            if not isinstance(metric, dict) or name == "pixel_preservation_invariant":
                continue
            metrics.append(
                {
                    "name": name,
                    "value": metric.get("value"),
                    "unit": metric.get("unit"),
                    "status": metric.get("annotation_status", "unknown"),
                    "method": metric.get("method"),
                    "applicability": metric.get("applicability"),
                    "limitation": metric.get("limitations"),
                    "definition": metric.get("definition"),
                }
            )
        records.append(
            {
                "evaluation_id": d.name,
                "status": m.get("technical_status"),
                "binding": projected.binding,
                "annotations_binding": projected.annotations,
                "patches_status": projected.patches,
                "preservation": {
                    "status": projected.preservation,
                    "opaque_pixels": projected.opaque_pixels,
                    "mismatches": projected.mismatches,
                    "definition": projected.definition,
                },
                "metrics": metrics,
                "evaluation_human_review": {
                    "review": projected.review,
                    "reviewer": projected.reviewer,
                    "reason": projected.reason,
                },
            }
        )
    return records


def _sanitize_requested_params(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    keys = (
        "backend",
        "model",
        "width",
        "height",
        "seed",
        "steps",
        "quantization",
        "reference_count",
    )
    return {key: raw.get(key) for key in keys if key in raw}


def _sanitize_effective_params(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    keys = (
        "backend",
        "model",
        "width",
        "height",
        "mode",
        "output_format",
        "grounding",
        "images_count",
        "reference_count",
        "seed",
        "steps",
        "seed_sent",
        "steps_sent",
        "guidance_sent",
        "effective_seed",
        "effective_steps",
    )
    result: dict[str, Any] = {}
    for key in keys:
        if key in raw:
            result[key] = raw.get(key)
    return result


def _scene_prompt_lineage(scene: dict[str, Any]) -> dict[str, Any]:
    def entry(effective: Any, original: Any, modified: Any) -> dict[str, Any]:
        effective_text = effective if isinstance(effective, str) else ""
        original_text = original if isinstance(original, str) else effective_text
        return {
            "effective_prompt": effective_text,
            "original_prompt": original_text,
            "modified": bool(modified),
            "sha256": hashlib.sha256(effective_text.encode("utf-8")).hexdigest(),
        }

    creative_effective = scene.get("compiled_prompt") or ""
    scene_only_effective = scene.get("scene_only_compiled_prompt") or ""
    return {
        "contract": "objectloom.prompt_lineage.v1",
        "original_preset_id": scene.get("id"),
        "original_preset_version": scene.get("version"),
        "prompt_source": scene.get("prompt_source") or "preset_default",
        "creative_prompt": entry(
            creative_effective,
            scene.get("original_compiled_prompt") or creative_effective,
            scene.get("creative_prompt_modified") is True,
        ),
        "scene_only_prompt": entry(
            scene_only_effective,
            scene.get("original_scene_only_compiled_prompt") or scene_only_effective,
            scene.get("scene_only_prompt_modified") is True,
        ),
    }


def _exclusion(
    candidate: dict[str, Any], reason_code: str, reason: str
) -> ExportExclusion:
    return ExportExclusion(
        candidate_id=str(candidate.get("id") or ""),
        label=str(candidate.get("label") or candidate.get("id") or ""),
        status=str(candidate.get("status") or "unknown"),
        reason_code=reason_code,
        reason=reason,
    )


def build_export_plan(record: dict[str, Any], runs_root: Path) -> CollectionExportPlan:
    """Compute approved-only export eligibility from one collection snapshot."""
    candidates = [
        item
        for item in (record.get("candidates") or [])
        if isinstance(item, dict) and SAFE_CANDIDATE_ID.fullmatch(str(item.get("id")))
    ]
    candidates.sort(key=lambda item: int(item.get("position") or 0))
    decisions = [
        item for item in (record.get("decisions") or []) if isinstance(item, dict)
    ]
    eligible: list[ExportCandidateSummary] = []
    exclusions: list[ExportExclusion] = []
    total_bytes = 0
    for candidate in candidates:
        candidate_id = str(candidate["id"])
        status = candidate.get("status")
        decision = _latest_decision(decisions, candidate_id)
        if status != "succeeded" or not candidate.get("run_id"):
            reason = (
                f"Candidate is {status}; only successful terminal generations "
                "with immutable outputs are exportable."
            )
            exclusions.append(_exclusion(candidate, "not_succeeded", reason))
            continue
        if decision is None:
            exclusions.append(
                _exclusion(
                    candidate,
                    "unreviewed",
                    "Candidate has no explicit human review decision.",
                )
            )
            continue
        if decision.get("decision") == "rejected":
            exclusions.append(
                _exclusion(
                    candidate,
                    "rejected",
                    "Latest effective human decision is rejected.",
                )
            )
            continue
        if decision.get("decision") != "approved":
            exclusions.append(
                _exclusion(
                    candidate,
                    "not_approved",
                    "Latest effective decision is not an approval.",
                )
            )
            continue
        run_id = str(candidate.get("run_id"))
        try:
            _run_dir, _manifest, output_path, width, height = _safe_run_output(
                runs_root, run_id
            )
        except catalog.BAD_RECORD:
            raise StudioError(
                "export_integrity_failed",
                f"Approved candidate '{candidate_id}' failed output artifact integrity "
                "verification. Export aborted rather than omitting an approved item.",
                409,
            ) from None
        actual_sha = sha256_file(output_path)
        candidate_sha = candidate.get("output_sha256")
        if not isinstance(candidate_sha, str) or candidate_sha != actual_sha:
            raise StudioError(
                "export_integrity_failed",
                f"Approved candidate '{candidate_id}' output hash no longer matches "
                "its immutable candidate binding. Export aborted.",
                409,
            )
        if (
            decision.get("candidate_sha256") != actual_sha
            or decision.get("candidate_run_id") != run_id
        ):
            exclusions.append(
                _exclusion(
                    candidate,
                    "stale_approval_binding",
                    "Latest approval is not bound to the current candidate output hash/run.",
                )
            )
            continue
        size = output_path.stat().st_size
        if size > MAX_EXPORT_IMAGE_BYTES:
            raise StudioError(
                "export_too_large",
                f"Candidate output {candidate_id} exceeds the export image limit.",
                413,
            )
        total_bytes += size
        if total_bytes > MAX_EXPORT_TOTAL_IMAGE_BYTES:
            raise StudioError(
                "export_too_large",
                "Eligible approved image payload exceeds the export archive limit.",
                413,
            )
        index = len(eligible) + 1
        if len(eligible) + 1 > MAX_EXPORT_CANDIDATES:
            raise StudioError(
                "export_too_large",
                "Eligible approved candidate count exceeds the export limit.",
                413,
            )
        eligible.append(
            ExportCandidateSummary(
                candidate_id=candidate_id,
                label=str(candidate.get("label") or candidate_id),
                export_file=f"objectloom-export/images/candidate-{index:03d}.png",
                method_id=str(candidate.get("method_id") or ""),
                method_label=str(candidate.get("method_label") or ""),
                mode=str(candidate.get("mode") or "creative"),
                backend=str(candidate.get("backend") or ""),
                model=candidate.get("model"),
                output_width=width,
                output_height=height,
                output_bytes=size,
                output_sha256=actual_sha,
                decision_id=str(decision.get("id") or ""),
                reviewer=str(decision.get("reviewer") or ""),
                approved_at=str(decision.get("created_at") or ""),
            )
        )
    snapshot_hash = collection_snapshot_hash(record)
    can_export = bool(eligible)
    if not candidates:
        state = "Collection has no candidates."
    elif can_export:
        state = (
            f"{len(eligible)} approved candidate"
            f"{'s' if len(eligible) != 1 else ''} eligible for export"
            + (
                f"; {len(exclusions)} excluded."
                if exclusions
                else "; all candidates eligible."
            )
        )
    else:
        state = (
            "No approved candidates are eligible for export. "
            "Approve a successful candidate with a current hash-bound decision first."
        )
    return CollectionExportPlan(
        schema_version=EXPORT_PLAN_SCHEMA_VERSION,
        collection_id=str(record.get("id") or ""),
        collection_name=str(record.get("name") or "Untitled collection"),
        snapshot_hash=snapshot_hash,
        eligible_count=len(eligible),
        excluded_count=len(exclusions),
        estimated_image_payload_bytes=total_bytes,
        max_image_payload_bytes=MAX_EXPORT_TOTAL_IMAGE_BYTES,
        can_export=can_export,
        eligible=eligible,
        exclusions=exclusions,
        state=state,
        disclaimer=EXPORT_DISCLAIMER,
        generated_at=_utc_now(),
    )


def _sanitized_decision(decision: dict[str, Any], *, latest: bool) -> dict[str, Any]:
    checklist = decision.get("review_checklist")
    if not isinstance(checklist, dict):
        checklist = {}
    return {
        "decision_id": decision.get("id"),
        "decision": decision.get("decision"),
        "candidate_sha256": decision.get("candidate_sha256"),
        "reviewer": decision.get("reviewer"),
        "reason": decision.get("reason") or "",
        "review_checklist": {
            key: checklist.get(key)
            for key in (
                "shape_and_proportions",
                "color_and_material_appearance",
                "distinctive_surface_details",
                "missing_or_additional_components",
            )
            if key in checklist
        },
        "created_at": decision.get("created_at"),
        "scope": decision.get("scope"),
        "commercial_publication_approval": False,
        "latest_effective": latest,
    }


def _verify_zip(
    temp_path: Path,
    expected_image_hashes: dict[str, str],
    expected_entries: set[str],
) -> None:
    with zipfile.ZipFile(temp_path, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise ValueError(f"corrupt zip entry {bad}")
        names = zf.namelist()
        if len(names) != len(set(names)) or len(names) > MAX_EXPORT_ARCHIVE_ENTRIES:
            raise ValueError("unexpected archive entries")
        for name in names:
            if (
                name.startswith("/")
                or "\\" in name
                or ".." in Path(name).parts
                or not name.startswith("objectloom-export/")
            ):
                raise ValueError("unsafe archive entry")
        if set(names) != expected_entries:
            raise ValueError("archive entries do not match manifest snapshot")
        for name, expected_sha in expected_image_hashes.items():
            actual = hashlib.sha256(zf.read(name)).hexdigest()
            if actual != expected_sha:
                raise ValueError("exported image bytes are not byte-identical")
        if "objectloom-export/SHA256SUMS" not in names:
            raise ValueError("SHA256SUMS missing")
        checksum_lines = (
            zf.read("objectloom-export/SHA256SUMS").decode("utf-8").splitlines()
        )
        seen: set[str] = set()
        for line in checksum_lines:
            if not line.strip():
                continue
            parts = line.split("  ", 1)
            if len(parts) != 2 or not DIGEST.fullmatch(parts[0]):
                raise ValueError("malformed SHA256SUMS line")
            digest, relative = parts
            full = "objectloom-export/" + relative
            if full in seen or full not in names:
                raise ValueError("SHA256SUMS references an unknown entry")
            seen.add(full)
            if hashlib.sha256(zf.read(full)).hexdigest() != digest:
                raise ValueError("SHA256SUMS digest mismatch")
        expected_checksum_targets = set(names) - {"objectloom-export/SHA256SUMS"}
        if seen != expected_checksum_targets:
            raise ValueError("SHA256SUMS does not cover every archive entry")


def build_export_package(
    record: dict[str, Any],
    runs_root: Path,
    state_root: Path,
    *,
    expected_snapshot_hash: str | None = None,
) -> tuple[Path, dict[str, Any]]:
    """Build and verify an approved-only ZIP; returns temp path + metadata."""
    runs_root = Path(runs_root).resolve()
    state_root = Path(state_root).resolve()
    if expected_snapshot_hash is not None and (
        not DIGEST.fullmatch(expected_snapshot_hash)
        or expected_snapshot_hash != collection_snapshot_hash(record)
    ):
        raise StudioError(
            "export_snapshot_changed",
            "The collection review or candidate state changed since the export "
            "plan was prepared. Refresh the export plan before exporting.",
            409,
        )
    plan = build_export_plan(record, runs_root)
    if not plan.can_export:
        raise StudioError(
            "no_approved_candidates",
            "No approved candidates are eligible for export. Approve successful "
            "candidates with current hash-bound decisions first.",
            409,
        )
    decisions = [
        item for item in (record.get("decisions") or []) if isinstance(item, dict)
    ]
    candidates_by_id = {
        item.get("id"): item
        for item in (record.get("candidates") or [])
        if isinstance(item, dict)
    }
    reference = (record.get("plan") or {}).get("reference") or {}
    reference_sha = reference.get("normalized_sha256") or reference.get("sha256")
    scene = (record.get("plan") or {}).get("scene") or {}
    export_timestamp = _utc_now()
    manifest_candidates: list[dict[str, Any]] = []
    review_candidates: list[dict[str, Any]] = []
    evidence_payloads: dict[str, bytes] = {}
    image_payloads: dict[str, bytes] = {}
    checksum_lines: list[str] = []
    source_hashes: dict[str, str] = {}

    for summary in plan.eligible:
        candidate = candidates_by_id.get(summary.candidate_id)
        if not isinstance(candidate, dict):
            raise StudioError(
                "export_integrity_failed",
                "Approved candidate record disappeared during export.",
                409,
            )
        try:
            run_dir, run_manifest, output_path, width, height = _safe_run_output(
                runs_root, str(candidate.get("run_id"))
            )
        except catalog.BAD_RECORD:
            raise StudioError(
                "export_integrity_failed",
                f"Approved candidate '{summary.candidate_id}' failed output integrity "
                "verification. Export aborted.",
                409,
            ) from None
        image_bytes = output_path.read_bytes()
        actual_sha = hashlib.sha256(image_bytes).hexdigest()
        decision = _latest_decision(decisions, summary.candidate_id)
        if (
            actual_sha != summary.output_sha256
            or actual_sha != candidate.get("output_sha256")
            or decision is None
            or decision.get("candidate_sha256") != actual_sha
            or decision.get("candidate_run_id") != candidate.get("run_id")
            or len(image_bytes) != summary.output_bytes
            or (width, height) != (summary.output_width, summary.output_height)
        ):
            raise StudioError(
                "export_integrity_failed",
                f"Approved candidate '{summary.candidate_id}' changed during export "
                "preparation. Export aborted.",
                409,
            )
        image_payloads[summary.export_file] = image_bytes
        source_hashes[summary.export_file] = actual_sha
        checksum_lines.append(
            f"{actual_sha}  {summary.export_file.removeprefix('objectloom-export/')}"
        )

        candidate_history = [
            (index, item)
            for index, item in enumerate(
                [
                    entry
                    for entry in decisions
                    if entry.get("candidate_id") == summary.candidate_id
                ]
            )
        ]
        history = [
            _sanitized_decision(item, latest=index == len(candidate_history) - 1)
            for index, item in candidate_history
        ]
        review_candidates.append(
            {
                "candidate_id": summary.candidate_id,
                "candidate_sha256": actual_sha,
                "latest_effective_decision_id": summary.decision_id,
                "history": history,
            }
        )

        evaluations = _evaluation_records(
            runs_root,
            str(candidate.get("run_id")),
            run_dir,
            run_manifest,
        )
        evidence_file = summary.export_file.replace(
            "images/candidate-", "evidence/candidate-"
        ).replace(".png", ".json")
        evidence_document = {
            "schema_version": EXPORT_EVIDENCE_SCHEMA_VERSION,
            "candidate_id": summary.candidate_id,
            "candidate_sha256": actual_sha,
            "reference_sha256": reference_sha,
            "evaluation_count": len(evaluations),
            "evaluations": evaluations,
            "aggregate_identity_score_available": False,
            "notes": EVIDENCE_NOTES,
        }
        evidence_payloads[evidence_file] = (
            json.dumps(evidence_document, indent=2, ensure_ascii=False) + "\n"
        ).encode("utf-8")

        artifact_meta = (run_manifest.get("artifacts") or {}).get("output") or {}
        backend = (
            run_manifest.get("backend")
            if isinstance(run_manifest.get("backend"), dict)
            else {}
        )
        manifest_candidates.append(
            {
                "candidate_id": summary.candidate_id,
                "label": summary.label,
                "file": summary.export_file,
                "evidence_file": evidence_file,
                "method_id": summary.method_id,
                "method_label": summary.method_label,
                "mode": summary.mode,
                "backend": summary.backend,
                "model": summary.model,
                "quantization": (
                    backend.get("quantization")
                    if isinstance(backend.get("quantization"), str)
                    else candidate.get("quantization")
                ),
                "requested_parameters": _sanitize_requested_params(
                    run_manifest.get("requested_parameters")
                ),
                "effective_parameters": _sanitize_effective_params(
                    run_manifest.get("effective_parameters")
                ),
                "output": {
                    "media_type": "image/png",
                    "width": width,
                    "height": height,
                    "size_bytes": len(image_bytes),
                    "sha256": actual_sha,
                    "original_output_preserved": True,
                    "provider_original_bytes_preserved": bool(
                        artifact_meta.get("provider_original_bytes_preserved")
                    ),
                },
                "reference_sha256": reference_sha,
                "human_review_binding": _sanitized_decision(
                    decision or {}, latest=True
                ),
                "evaluation": {
                    "evidence_file": evidence_file,
                    "evaluation_count": len(evaluations),
                    "preservation_statuses": [
                        (item.get("preservation") or {}).get("status")
                        for item in evaluations
                    ],
                    "aggregate_identity_score_available": False,
                },
                "content_credentials": _png_inspection(image_bytes),
            }
        )

    export_manifest = {
        "schema_version": EXPORT_SCHEMA_VERSION,
        "export_timestamp": export_timestamp,
        "collection": {
            "id": plan.collection_id,
            "name": plan.collection_name,
            "plan_hash": (record.get("plan") or {}).get("plan_hash"),
        },
        "scene": {
            "id": scene.get("id"),
            "version": scene.get("version"),
            "name": scene.get("name"),
            "mode": scene.get("mode"),
            "mode_semantics": SCENE_MODE_SEMANTICS.get(
                str(scene.get("mode")), "Unknown scene mode semantics."
            ),
            "prompt_lineage": _scene_prompt_lineage(scene),
        },
        "reference_sha256": reference_sha,
        "selection": {
            "approved_eligible_count": len(plan.eligible),
            "excluded_count": len(plan.exclusions),
            "excluded": [
                {
                    "candidate_id": item.candidate_id,
                    "status": item.status,
                    "reason_code": item.reason_code,
                    "reason": item.reason,
                }
                for item in plan.exclusions
            ],
        },
        "candidates": manifest_candidates,
        "review_scope_disclaimer": EXPORT_DISCLAIMER,
        "privacy_and_scope": {
            "original_reference_images_exported": False,
            "normalized_reference_images_exported": False,
            "api_keys_or_signed_urls_exported": False,
            "provider_operational_state_exported": False,
            "raw_worker_logs_or_private_paths_exported": False,
            "confidential_provider_request_identifiers_exported": False,
            "unapproved_or_rejected_images_exported": False,
            "approved_only": True,
        },
        "evidence_notes": EVIDENCE_NOTES,
    }
    decisions_document = {
        "schema_version": "objectloom.export.review_decisions.v1",
        "collection_id": plan.collection_id,
        "scope": "collection_identity_review",
        "commercial_publication_approval": False,
        "disclaimer": EXPORT_DISCLAIMER,
        "candidates": review_candidates,
    }
    readme = (
        "Objectloom approved-only export\n"
        "================================\n\n"
        f"Collection: {plan.collection_name}\n"
        f"Collection ID: {plan.collection_id}\n"
        f"Exported: {export_timestamp}\n"
        f"Approved candidates: {len(plan.eligible)}\n\n"
        "Images are byte-identical copies of immutable run outputs; PNG files were "
        "not re-encoded, resized, cropped or stripped of metadata/Content Credentials. "
        "Only approved, successful, hash-verified candidates are included. "
        "Unreviewed, rejected, failed, cancelled and stale-binding candidates are "
        "excluded.\n\n"
        "This package is an identity-review export, not commercial publication "
        "approval and not legal/trademark/rights clearance. Human identity review "
        "does not establish that exact opaque-pixel preservation proves complete "
        "semantic product identity. No calibrated aggregate identity score exists.\n\n"
        "The archive intentionally excludes reference photographs, normalized "
        "references, credentials, signed URLs, provider operational state, private "
        "filesystem paths, raw worker logs and confidential provider request "
        "identifiers. Reference hashes and sanitized lineage are included.\n\n"
        "Verify contents with: shasum -a 256 -c SHA256SUMS\n"
    )

    extra_files: dict[str, bytes] = {
        "objectloom-export/export-manifest.json": (
            json.dumps(export_manifest, indent=2, ensure_ascii=False) + "\n"
        ).encode("utf-8"),
        "objectloom-export/review-decisions.json": (
            json.dumps(decisions_document, indent=2, ensure_ascii=False) + "\n"
        ).encode("utf-8"),
        "objectloom-export/README.txt": readme.encode("utf-8"),
    }
    for path, data in {**extra_files, **evidence_payloads}.items():
        checksum_lines.append(
            f"{hashlib.sha256(data).hexdigest()}  {path.removeprefix('objectloom-export/')}"
        )
    checksum_lines.sort(key=lambda line: line.split("  ", 1)[1])
    checksum_file = (
        "objectloom-export/SHA256SUMS",
        ("\n".join(checksum_lines) + "\n").encode("utf-8"),
    )

    expected_entries = (
        set(image_payloads)
        | set(evidence_payloads)
        | set(extra_files)
        | {checksum_file[0]}
    )
    if len(expected_entries) > MAX_EXPORT_ARCHIVE_ENTRIES:
        raise StudioError(
            "export_too_large", "Export archive exceeds entry limit.", 413
        )
    state_root.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=".objectloom-export-", suffix=".zip", dir=state_root
    )
    os.close(fd)
    temp_path = Path(temp_name)
    try:
        os.chmod(temp_path, 0o600)
        with zipfile.ZipFile(temp_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for name in sorted(image_payloads):
                info = zipfile.ZipInfo(name)
                info.compress_type = zipfile.ZIP_STORED
                info.external_attr = 0o600 << 16
                zf.writestr(info, image_payloads[name])
            for name in sorted(evidence_payloads):
                zf.writestr(name, evidence_payloads[name])
            for name in sorted(extra_files):
                zf.writestr(name, extra_files[name])
            zf.writestr(checksum_file[0], checksum_file[1])
        _verify_zip(temp_path, source_hashes, expected_entries)
        zip_sha = sha256_file(temp_path)
        size = temp_path.stat().st_size
        metadata = {
            "collection_id": plan.collection_id,
            "collection_name": plan.collection_name,
            "snapshot_hash": plan.snapshot_hash,
            "filename": f"objectloom-export-{plan.collection_id[:8]}.zip",
            "schema_version": EXPORT_SCHEMA_VERSION,
            "eligible_count": len(plan.eligible),
            "excluded_count": len(plan.exclusions),
            "archive_size_bytes": size,
            "archive_sha256": zip_sha,
            "image_payload_bytes": sum(len(b) for b in image_payloads.values()),
        }
        return temp_path, metadata
    except StudioError:
        temp_path.unlink(missing_ok=True)
        raise
    except Exception:  # noqa: BLE001 - any packaging failure must clean up safely
        temp_path.unlink(missing_ok=True)
        raise StudioError(
            "export_integrity_failed",
            "Export package failed integrity verification and was discarded.",
            409,
        ) from None
