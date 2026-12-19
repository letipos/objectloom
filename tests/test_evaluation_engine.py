from __future__ import annotations

import json

import numpy as np
import pytest
from helpers import noise_rgb
from PIL import Image

from objectloom.contracts import InvalidInputError
from objectloom.evaluation.contracts import (
    EvaluationAnnotation,
    EvaluationRequest,
    HumanReview,
)
from objectloom.evaluation.engine import evaluate_run
from objectloom.runstore import sha256_file


def test_evaluate_engine_run_with_verified_artifacts(tmp_path):
    # Setup reference
    ref_img = Image.fromarray(noise_rgb(1), mode="RGB")
    ref_path = tmp_path / "reference.png"
    ref_img.save(ref_path)

    # Setup candidate run dir mimicking a Fidelity/Hybrid run
    cand_dir = tmp_path / "candidate_run"
    cand_dir.mkdir()

    out_img = Image.fromarray(noise_rgb(1), mode="RGB")
    out_path = cand_dir / "output.png"
    out_img.save(out_path)

    mask_arr = np.zeros((48, 64), dtype=np.uint8)
    mask_arr[8:40, 8:56] = 255
    mask_img = Image.fromarray(mask_arr, mode="L")
    mask_img.save(cand_dir / "mask_effective.png")

    cand_manifest = {
        "schema_version": 1,
        "kind": "hybrid",
        "run_id": "test-hybrid-run",
        "technical_status": "succeeded",
        "inputs": {"reference": {"sha256": sha256_file(ref_path)}},
        "artifacts": {
            "output": {
                "path": "output.png",
                "sha256": sha256_file(out_path),
            }
        },
    }
    (cand_dir / "manifest.json").write_text(json.dumps(cand_manifest))

    # Setup annotations with material patches
    annot = EvaluationAnnotation(
        mask_status="verified_engine_artifact",
        same_viewpoint=True,
        patches={
            "body": ((0.3, 0.3, 0.7, 0.7), (0.3, 0.3, 0.7, 0.7)),
        },
        patches_status="approved",
    )

    review = HumanReview(
        rater_id="test_owner",
        timestamp_utc="2026-12-19T18:00:00Z",
        geometry=5,
        color=5,
        texture=5,
        distinctive_details=5,
        creative_adherence=5,
        photorealism=5,
        unacceptable_identity_change=False,
    )

    req = EvaluationRequest(
        reference=ref_path,
        candidate_run=cand_dir,
        annotations=annot,
        human_review=review,
        output_dir=tmp_path / "eval_runs",
    )

    res = evaluate_run(req)

    assert res.status == "succeeded"
    assert res.manifest_path.is_file()
    assert res.report_path.is_file()

    # Verify metrics
    assert res.metrics["frame_iou"].value == 1.0
    assert res.metrics["bbox_normalized_iou"].value == 1.0
    assert np.isclose(res.metrics["mean_delta_e00"].value, 0.0, atol=1e-5)

    # Verify manifest structure
    manifest = json.loads(res.manifest_path.read_text())
    assert manifest["schema_version"] == 1
    assert manifest["kind"] == "evaluation"
    assert manifest["candidate"]["run_id"] == "test-hybrid-run"
    assert manifest["human_review"]["geometry"] == 5

    # Verify Markdown report
    report_text = res.report_path.read_text()
    assert "# Objectloom Evaluation Report" in report_text
    assert "frame_iou" in report_text
    assert "test_owner" in report_text
    assert "diagnostic_overlay_reference.png" in [p.name for p in res.run_dir.iterdir()]
    assert "diagnostic_overlay_candidate.png" in [p.name for p in res.run_dir.iterdir()]


def test_evaluate_engine_rejects_mismatched_annotation_provenance(tmp_path):
    ref_img = Image.fromarray(noise_rgb(1), mode="RGB")
    ref_path = tmp_path / "reference.png"
    ref_img.save(ref_path)

    cand_dir = tmp_path / "cand_run"
    cand_dir.mkdir()
    out_img = Image.fromarray(noise_rgb(1), mode="RGB")
    out_path = cand_dir / "output.png"
    out_img.save(out_path)

    cand_manifest = {
        "schema_version": 1,
        "kind": "creative",
        "run_id": "test-creative-run",
        "technical_status": "succeeded",
        "inputs": {"reference": {"sha256": sha256_file(ref_path)}},
        "artifacts": {
            "output": {"path": "output.png", "sha256": sha256_file(out_path)},
        },
    }
    (cand_dir / "manifest.json").write_text(json.dumps(cand_manifest))

    # Annotation with wrong candidate SHA-256
    mismatched_annot = EvaluationAnnotation(
        candidate_sha256="0000000000000000000000000000000000000000000000000000000000000000",
    )

    req = EvaluationRequest(
        reference=ref_path,
        candidate_run=cand_dir,
        annotations=mismatched_annot,
        output_dir=tmp_path / "eval_runs",
    )

    with pytest.raises(InvalidInputError, match="candidate image SHA-256 mismatch"):
        evaluate_run(req)


def test_evaluate_engine_rejects_corrupted_artifact_hash(tmp_path):
    ref_img = Image.fromarray(noise_rgb(1), mode="RGB")
    ref_path = tmp_path / "reference.png"
    ref_img.save(ref_path)

    cand_dir = tmp_path / "cand_corrupt"
    cand_dir.mkdir()
    out_img = Image.fromarray(noise_rgb(1), mode="RGB")
    out_path = cand_dir / "output.png"
    out_img.save(out_path)

    cand_manifest = {
        "schema_version": 1,
        "kind": "creative",
        "run_id": "test-corrupt-run",
        "technical_status": "succeeded",
        "inputs": {"reference": {"sha256": sha256_file(ref_path)}},
        "artifacts": {
            "output": {
                "path": "output.png",
                "sha256": "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff",
            },
        },
    }
    (cand_dir / "manifest.json").write_text(json.dumps(cand_manifest))

    req = EvaluationRequest(
        reference=ref_path,
        candidate_run=cand_dir,
        output_dir=tmp_path / "eval_runs",
    )

    with pytest.raises(
        InvalidInputError, match="Artifact hash mismatch in candidate run"
    ):
        evaluate_run(req)


def test_evaluate_engine_rejects_incomplete_candidate_run(tmp_path):
    ref_img = Image.fromarray(noise_rgb(1), mode="RGB")
    ref_path = tmp_path / "reference.png"
    ref_img.save(ref_path)

    cand_dir = tmp_path / "cand_failed"
    cand_dir.mkdir()
    out_img = Image.fromarray(noise_rgb(1), mode="RGB")
    out_path = cand_dir / "output.png"
    out_img.save(out_path)

    cand_manifest = {
        "schema_version": 1,
        "kind": "creative",
        "run_id": "test-failed-run",
        "technical_status": "failed",
        "artifacts": {
            "output": {"path": "output.png", "sha256": sha256_file(out_path)},
        },
    }
    (cand_dir / "manifest.json").write_text(json.dumps(cand_manifest))

    req = EvaluationRequest(
        reference=ref_path,
        candidate_run=cand_dir,
        output_dir=tmp_path / "eval_runs",
    )

    with pytest.raises(InvalidInputError, match="technical status 'failed'"):
        evaluate_run(req)


def test_evaluate_engine_renders_null_human_review_as_not_reviewed(tmp_path):
    ref_img = Image.fromarray(noise_rgb(1), mode="RGB")
    ref_path = tmp_path / "reference.png"
    ref_img.save(ref_path)

    cand_dir = tmp_path / "cand_run"
    cand_dir.mkdir()
    out_img = Image.fromarray(noise_rgb(1), mode="RGB")
    out_path = cand_dir / "output.png"
    out_img.save(out_path)

    cand_manifest = {
        "schema_version": 1,
        "kind": "creative",
        "run_id": "test-creative-run",
        "technical_status": "succeeded",
        "inputs": {"reference": {"sha256": sha256_file(ref_path)}},
        "artifacts": {
            "output": {"path": "output.png", "sha256": sha256_file(out_path)},
        },
    }
    (cand_dir / "manifest.json").write_text(json.dumps(cand_manifest))

    review = HumanReview(
        rater_id="unassigned",
        timestamp_utc="2026-12-19T18:00:00Z",
        unacceptable_identity_change=None,
    )

    req = EvaluationRequest(
        reference=ref_path,
        candidate_run=cand_dir,
        human_review=review,
        output_dir=tmp_path / "eval_runs",
    )

    res = evaluate_run(req)
    report_text = res.report_path.read_text()
    assert "Unacceptable Identity Change:** `NOT REVIEWED`" in report_text
