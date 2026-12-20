"""Offline Studio M5.4 evaluation/annotation/review regression tests."""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
from pathlib import Path

import httpx
import numpy as np
import pytest
from PIL import Image

from objectloom.studio.api import create_app


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_rgb(path: Path, width: int, height: int, seed: int) -> None:
    rng = np.random.default_rng(seed)
    arr = rng.integers(20, 230, (height, width, 3), dtype=np.uint8)
    Image.fromarray(arr, mode="RGB").save(path)


def call(
    app,
    method: str,
    path: str,
    *,
    json_body=None,
    headers=None,
    params=None,
):
    async def fetch():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as client:
            return await client.request(
                method,
                path,
                json=json_body,
                headers=headers,
                params=params,
            )

    return asyncio.run(fetch())


def wait_job(app, job_id: str, timeout: float = 20.0):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        response = call(app, "GET", f"/api/v1/jobs/{job_id}")
        assert response.status_code == 200
        last = response.json()
        if last["status"] in ("succeeded", "failed", "cancelled"):
            return last
        time.sleep(0.05)
    raise AssertionError(f"job did not finish: {last}")


def write_run(
    root: Path,
    run_id: str,
    *,
    kind: str,
    references: int = 1,
    same_size: bool = True,
    with_mask: bool = False,
    technical_status: str = "succeeded",
) -> dict:
    run = root / run_id
    run.mkdir(parents=True, exist_ok=True)
    ref_w, ref_h = (48, 64) if not same_size else (64, 48)
    out_w, out_h = (64, 48)
    artifacts: dict[str, dict] = {}
    inputs: dict = {}

    ref_entries = []
    for idx in range(references):
        key = "reference" if references == 1 else f"reference_{idx}"
        filename = f"{key}.png"
        ref_path = run / filename
        make_rgb(ref_path, ref_w, ref_h, seed=100 + idx)
        artifacts[key] = {"path": filename, "sha256": sha(ref_path)}
        original_bytes = f"original-upload-{idx}".encode()
        ref_entries.append(
            {
                "file_name": f"upload-{idx}.jpg",
                "sha256": hashlib.sha256(original_bytes).hexdigest(),
                "size_bytes": len(original_bytes),
                "original_size": [ref_w, ref_h],
                "original_mode": "RGB",
                "normalized_size": [ref_w, ref_h],
                "color_policy": "no_icc_assumed_srgb",
            }
        )
    if references == 1:
        inputs["reference"] = ref_entries[0]
    elif references > 1:
        inputs["references"] = ref_entries

    out_path = run / "output.png"
    if kind in ("fidelity", "hybrid") and with_mask:
        mask = np.zeros((ref_h, ref_w), dtype=np.uint8)
        mask[8 : ref_h - 8, 8 : ref_w - 8] = 255
        mask_path = run / "mask_effective.png"
        Image.fromarray(mask, mode="L").save(mask_path)
        artifacts["mask_effective"] = {
            "path": "mask_effective.png",
            "sha256": sha(mask_path),
        }
        ref_arr = np.array(Image.open(run / "reference.png").convert("RGB"))
        out_arr = np.full_like(ref_arr, 180)
        out_arr[mask == 255] = ref_arr[mask == 255]
        Image.fromarray(out_arr, mode="RGB").save(out_path)
    else:
        make_rgb(out_path, out_w, out_h, seed=500)
    artifacts["output"] = {"path": "output.png", "sha256": sha(out_path)}
    manifest = {
        "schema_version": 1,
        "kind": kind,
        "run_id": run_id,
        "technical_status": technical_status,
        "identity_review_status": "not_reviewed",
        "timestamps": {"started_at_utc": "2026-01-01T00:00:00+00:00"},
        "inputs": inputs,
        "artifacts": artifacts,
        "failure": None,
    }
    (run / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


@pytest.fixture
def app(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    app = create_app(
        runs,
        state_root=tmp_path / "state",
        job_timeout_seconds=30.0,
    )
    return app


def context_for(app, run_id):
    response = call(app, "GET", f"/api/v1/runs/{run_id}/evaluation-context")
    assert response.status_code == 200, response.text
    return response.json()


def valid_annotation_body(ctx):
    ref = next(r for r in ctx["references"] if r["supported"])
    return {
        "candidate_run_id": ctx["run_id"],
        "reference_artifact_key": ref["artifact_key"],
        "reference_sha256": ref["artifact_sha256"],
        "reference_size": [ref["width"], ref["height"]],
        "candidate_sha256": ctx["output"]["sha256"],
        "candidate_size": [ctx["output"]["width"], ctx["output"]["height"]],
        "status": "draft",
        "same_viewpoint": True,
        "reference_polygon": {
            "outer": [[0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.8]],
            "holes": [[[0.3, 0.3], [0.45, 0.3], [0.45, 0.45], [0.3, 0.45]]],
        },
        "candidate_polygon": {
            "outer": [[0.25, 0.2], [0.75, 0.2], [0.75, 0.8], [0.25, 0.8]],
            "holes": [],
        },
        "patches": {
            "body glaze": {
                "reference": [0.5, 0.5, 0.72, 0.72],
                "candidate": [0.5, 0.5, 0.72, 0.72],
            }
        },
    }


def submit_evaluation(app, body, key=None):
    headers = {"Idempotency-Key": key} if key else None
    return call(app, "POST", "/api/v1/evaluations", json_body=body, headers=headers)


def base_eval_body(ctx, annotation_id=None, human_review=None):
    ref = next(r for r in ctx["references"] if r["supported"])
    body = {
        "candidate_run_id": ctx["run_id"],
        "reference_artifact_key": ref["artifact_key"],
        "reference_sha256": ref["artifact_sha256"],
        "candidate_sha256": ctx["output"]["sha256"],
        "annotation_id": annotation_id,
    }
    if human_review is not None:
        body["human_review"] = human_review
    return body


def test_context_provenance_and_reference_support(app, tmp_path):
    runs = tmp_path / "runs"
    write_run(
        runs, "20260101T000001Z-aaaaaaaa-fidelity", kind="fidelity", with_mask=True
    )
    write_run(
        runs, "20260101T000002Z-bbbbbbbb-creative", kind="creative", same_size=False
    )
    write_run(
        runs,
        "20260101T000003Z-cccccccc-creative",
        kind="creative",
        references=2,
        same_size=False,
    )
    write_run(
        runs,
        "20260101T000004Z-dddddddd-creative",
        kind="creative",
        references=0,
        same_size=False,
    )
    write_run(
        runs,
        "20260101T000005Z-eeeeeeee-fidelity",
        kind="fidelity",
        with_mask=True,
        technical_status="failed",
    )
    fid = context_for(app, "20260101T000001Z-aaaaaaaa-fidelity")
    assert fid["effective_mask_available"] is True
    assert "shared-mask consistency control" in fid["mask_control_note"]
    ref = fid["references"][0]
    assert ref["artifact_key"] == "reference"
    assert ref["source"] == "normalized_artifact"
    assert ref["artifact_sha256"] != ref["original_input_sha256"]
    assert ref["original_input_file_name"] == "upload-0.jpg"
    assert ref["supported"] is True
    assert fid["output"]["artifact_key"] == "output"
    assert len(fid["feature_checklist"]) == 7

    creative = context_for(app, "20260101T000002Z-bbbbbbbb-creative")
    assert creative["effective_mask_available"] is False

    multi = context_for(app, "20260101T000003Z-cccccccc-creative")
    assert len(multi["references"]) == 2
    assert all(r["supported"] is False for r in multi["references"])
    assert "primary reference" in multi["references"][0]["unsupported_reason"]
    multi_ref = multi["references"][0]
    multi_body = {
        "candidate_run_id": multi["run_id"],
        "reference_artifact_key": multi_ref["artifact_key"],
        "reference_sha256": multi_ref["artifact_sha256"],
        "candidate_sha256": multi["output"]["sha256"],
    }
    unsupported = submit_evaluation(app, multi_body)
    assert unsupported.status_code == 400
    assert unsupported.json()["detail"]["code"] == "unsupported_reference"

    text_only = context_for(app, "20260101T000004Z-dddddddd-creative")
    assert text_only["has_reference"] is False
    assert text_only["references"] == []
    assert "no reference is inferred" in text_only["reference_note"]
    no_ref = submit_evaluation(
        app,
        {
            "candidate_run_id": text_only["run_id"],
            "reference_artifact_key": "reference",
            "reference_sha256": "0" * 64,
            "candidate_sha256": text_only["output"]["sha256"],
        },
    )
    assert no_ref.status_code == 400

    failed_context = call(
        app, "GET", "/api/v1/runs/20260101T000005Z-eeeeeeee-fidelity/evaluation-context"
    )
    assert failed_context.status_code == 400
    assert failed_context.json()["detail"]["code"] == "unsupported_candidate"


def test_annotation_binding_geometry_draft_approve_and_immutability(app, tmp_path):
    runs = tmp_path / "runs"
    write_run(
        runs, "20260101T000010Z-11111111-creative", kind="creative", same_size=False
    )
    ctx = context_for(app, "20260101T000010Z-11111111-creative")
    body = valid_annotation_body(ctx)
    created = call(app, "POST", "/api/v1/annotations", json_body=body)
    assert created.status_code == 201, created.text
    record = created.json()
    assert record["status"] == "draft"
    assert record["reference_sha256"] == body["reference_sha256"]
    assert record["candidate_sha256"] == body["candidate_sha256"]
    assert record["reference_size"] == body["reference_size"]
    assert len(record["feature_checklist"]) == 7

    listed = call(
        app, "GET", "/api/v1/runs/20260101T000010Z-11111111-creative/annotations"
    )
    assert [item["id"] for item in listed.json()] == [record["id"]]

    approved_body = {**body, "status": "approved"}
    updated = call(
        app, "PUT", f"/api/v1/annotations/{record['id']}", json_body=approved_body
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "approved"

    # Binding fields cannot be changed on an existing annotation.
    bad_binding = {**approved_body, "candidate_sha256": "f" * 64}
    immutable = call(
        app, "PUT", f"/api/v1/annotations/{record['id']}", json_body=bad_binding
    )
    assert immutable.status_code == 409
    assert immutable.json()["detail"]["code"] == "annotation_binding_immutable"

    # Invalid geometry and payload fields are rejected server-side.
    out_of_bounds = {
        **body,
        "candidate_polygon": {
            "outer": [[0.2, 0.2], [1.2, 0.2], [0.5, 0.5]],
            "holes": [],
        },
    }
    assert (
        call(app, "POST", "/api/v1/annotations", json_body=out_of_bounds).status_code
        == 400
    )
    too_few = {
        **body,
        "reference_polygon": {"outer": [[0.2, 0.2], [0.8, 0.2]], "holes": []},
    }
    assert (
        call(app, "POST", "/api/v1/annotations", json_body=too_few).status_code == 400
    )
    bad_box = {
        **body,
        "patches": {
            "body": {
                "reference": [0.5, 0.2, 0.4, 0.8],
                "candidate": [0.3, 0.3, 0.6, 0.6],
            }
        },
    }
    assert (
        call(app, "POST", "/api/v1/annotations", json_body=bad_box).status_code == 400
    )
    bad_name = {
        **body,
        "patches": {
            "../evil": {
                "reference": [0.3, 0.3, 0.6, 0.6],
                "candidate": [0.3, 0.3, 0.6, 0.6],
            }
        },
    }
    assert (
        call(app, "POST", "/api/v1/annotations", json_body=bad_name).status_code == 400
    )
    too_many_regions = {
        **body,
        "patches": {
            f"region{i}": {
                "reference": [0.3, 0.3, 0.4, 0.4],
                "candidate": [0.3, 0.3, 0.4, 0.4],
            }
            for i in range(13)
        },
    }
    assert (
        call(app, "POST", "/api/v1/annotations", json_body=too_many_regions).status_code
        == 400
    )
    wrong_sha = {**body, "candidate_sha256": "0" * 64}
    mismatch = call(app, "POST", "/api/v1/annotations", json_body=wrong_sha)
    assert mismatch.status_code == 409
    assert mismatch.json()["detail"]["code"] == "binding_mismatch"
    wrong_size = {**body, "reference_size": [1, 1]}
    assert (
        call(app, "POST", "/api/v1/annotations", json_body=wrong_size).status_code
        == 409
    )
    extra = call(
        app,
        "POST",
        "/api/v1/annotations",
        json_body={**body, "arbitrary_path": "/etc/passwd"},
    )
    assert extra.status_code == 422

    # Different images get a new annotation; the existing record cannot be reused.
    write_run(
        runs, "20260101T000011Z-22222222-creative", kind="creative", same_size=False
    )
    other_ctx = context_for(app, "20260101T000011Z-22222222-creative")
    other_body = valid_annotation_body(other_ctx)
    reuse = call(
        app, "PUT", f"/api/v1/annotations/{record['id']}", json_body=other_body
    )
    assert reuse.status_code == 409
    new_record = call(app, "POST", "/api/v1/annotations", json_body=other_body)
    assert new_record.status_code == 201
    assert new_record.json()["id"] != record["id"]

    deleted = call(app, "DELETE", f"/api/v1/annotations/{record['id']}")
    assert deleted.status_code == 204
    assert call(app, "DELETE", f"/api/v1/annotations/{record['id']}").status_code == 404
    assert (
        call(app, "POST", "/api/v1/annotations", json_body=wrong_sha).status_code == 409
    )


def test_evaluation_without_annotations_uses_verified_invariants(app, tmp_path):
    runs = tmp_path / "runs"
    write_run(
        runs, "20260101T000020Z-33333333-fidelity", kind="fidelity", with_mask=True
    )
    candidate_dir = runs / "20260101T000020Z-33333333-fidelity"
    before = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in candidate_dir.iterdir()
        if path.is_file()
    }
    ctx = context_for(app, "20260101T000020Z-33333333-fidelity")
    response = submit_evaluation(app, base_eval_body(ctx), key="eval-fid-1")
    assert response.status_code == 201, response.text
    job = wait_job(app, response.json()["id"])
    assert job["status"] == "succeeded", job
    assert job["mode"] == "evaluation"
    assert job["evaluation_id"]
    assert job["run_id"] is None
    eval_id = job["evaluation_id"]
    detail = call(app, "GET", f"/api/v1/evaluations/{eval_id}").json()
    assert detail["binding"] == "matched"
    assert detail["human_review"] is None
    assert detail["human_review_valid"] is False
    assert detail["verified_preservation"]["invariant_satisfied"] is True
    assert detail["verified_preservation"]["opaque_rgb_mismatch_pixels"] == 0
    metrics = {m["name"]: m for m in detail["metrics"]}
    assert metrics["pixel_preservation_invariant"]["status"] == "verified_invariant"
    assert metrics["frame_iou"]["status"] == "shared_mask_control"
    assert metrics["frame_iou"]["value"] == 1.0
    assert metrics["mean_delta_e00"]["value"] is None
    assert metrics["mean_delta_e00"]["status"] == "missing"
    assert "No region patches" in metrics["mean_delta_e00"]["limitation"]
    assert "No region patches" in metrics["mean_texture_gradient_error"]["limitation"]
    assert len(detail["overlays"]) == 2
    assert (
        call(app, "GET", f"/api/v1/runs/{ctx['run_id']}/evaluations").json()[0][
            "review"
        ]
        == "unreviewed"
    )
    after = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in candidate_dir.iterdir()
        if path.is_file()
    }
    assert after == before

    # Append-only history: second evaluation creates a new record and leaves the first intact.
    first_manifest = (runs / eval_id / "manifest.json").read_bytes()
    second = submit_evaluation(app, base_eval_body(ctx), key="eval-fid-2")
    assert second.status_code == 201
    second_job = wait_job(app, second.json()["id"])
    assert second_job["status"] == "succeeded"
    assert second_job["evaluation_id"] != eval_id
    assert (runs / eval_id / "manifest.json").read_bytes() == first_manifest
    context = context_for(app, ctx["run_id"])
    assert len(context["evaluations"]) == 2


def test_creative_draft_annotations_evaluate_and_bind_hashes(app, tmp_path):
    runs = tmp_path / "runs"
    write_run(
        runs, "20260101T000030Z-44444444-creative", kind="creative", same_size=False
    )
    ctx = context_for(app, "20260101T000030Z-44444444-creative")
    body = valid_annotation_body(ctx)
    draft = call(app, "POST", "/api/v1/annotations", json_body=body).json()
    response = submit_evaluation(app, base_eval_body(ctx, draft["id"]))
    assert response.status_code == 201, response.text
    job = wait_job(app, response.json()["id"])
    assert job["status"] == "succeeded", job
    eval_id = job["evaluation_id"]
    detail = call(app, "GET", f"/api/v1/evaluations/{eval_id}").json()
    assert detail["binding"] == "matched"
    assert detail["annotations_binding"] == "bound"
    assert detail["annotations"]["mask_status"] == "draft"
    assert detail["annotations"]["patches_status"] == "draft"
    assert detail["annotations"]["candidate_sha256"] == ctx["output"]["sha256"]
    assert detail["annotations"]["reference_sha256"] == body["reference_sha256"]
    assert detail["annotations"]["candidate_run_id"] == ctx["run_id"]
    metrics = {m["name"]: m for m in detail["metrics"]}
    assert metrics["frame_iou"]["status"] == "draft"
    assert metrics["bbox_normalized_iou"]["value"] is not None
    assert metrics["delta_e00_body glaze"]["status"] == "draft"
    assert metrics["delta_e00_body glaze"]["value"] is not None
    assert metrics["mean_texture_gradient_error"]["status"] == "draft"
    manifest = json.loads((runs / eval_id / "manifest.json").read_text())
    assert manifest["annotations"]["candidate_run_id"] == ctx["run_id"]
    assert manifest["annotations"]["candidate_sha256"] == ctx["output"]["sha256"]
    assert manifest["annotations"]["reference_sha256"] == body["reference_sha256"]
    assert detail["human_review"] is None
    assert detail["human_review_valid"] is False

    # Approved annotations are recorded explicitly and remain distinct from drafts.
    approved = {**body, "status": "approved"}
    approved_record = call(
        app, "PUT", f"/api/v1/annotations/{draft['id']}", json_body=approved
    ).json()
    assert approved_record["status"] == "approved"
    response2 = submit_evaluation(app, base_eval_body(ctx, draft["id"]))
    job2 = wait_job(app, response2.json()["id"])
    detail2 = call(app, "GET", f"/api/v1/evaluations/{job2['evaluation_id']}").json()
    assert detail2["annotations"]["mask_status"] == "approved"
    assert {m["name"]: m for m in detail2["metrics"]}["frame_iou"][
        "status"
    ] == "approved"

    # Annotation from another image is rejected at evaluation time.
    write_run(
        runs, "20260101T000031Z-55555555-creative", kind="creative", same_size=False
    )
    other_ctx = context_for(app, "20260101T000031Z-55555555-creative")
    other_draft = call(
        app, "POST", "/api/v1/annotations", json_body=valid_annotation_body(other_ctx)
    ).json()
    mismatch = submit_evaluation(app, base_eval_body(ctx, other_draft["id"]))
    assert mismatch.status_code == 409
    assert mismatch.json()["detail"]["code"] == "binding_mismatch"


def test_creative_without_annotations_returns_explicit_unavailable_metrics(
    app, tmp_path
):
    runs = tmp_path / "runs"
    write_run(
        runs, "20260101T000035Z-66666666-creative", kind="creative", same_size=False
    )
    ctx = context_for(app, "20260101T000035Z-66666666-creative")
    response = submit_evaluation(app, base_eval_body(ctx))
    assert response.status_code == 201
    job = wait_job(app, response.json()["id"])
    assert job["status"] == "succeeded", job
    detail = call(app, "GET", f"/api/v1/evaluations/{job['evaluation_id']}").json()
    metrics = {m["name"]: m for m in detail["metrics"]}
    assert detail["verified_preservation"] is None
    assert metrics["frame_iou"]["value"] is None
    assert metrics["frame_iou"]["status"] == "missing"
    assert metrics["mean_delta_e00"]["value"] is None
    assert "limitation" in metrics["mean_delta_e00"]
    assert detail["human_review_valid"] is False


def test_human_review_persistence_binding_and_validation(app, tmp_path):
    runs = tmp_path / "runs"
    write_run(
        runs, "20260101T000040Z-77777777-fidelity", kind="fidelity", with_mask=True
    )
    ctx = context_for(app, "20260101T000040Z-77777777-fidelity")
    first = submit_evaluation(app, base_eval_body(ctx))
    first_job = wait_job(app, first.json()["id"])
    first_detail_path = runs / first_job["evaluation_id"] / "manifest.json"
    first_bytes = first_detail_path.read_bytes()

    review_payload = {
        "rater_id": "fixture-reviewer",
        "geometry": 4,
        "color": 4,
        "texture": 3,
        "distinctive_details": 4,
        "creative_adherence": 5,
        "photorealism": None,
        "unacceptable_identity_change": False,
        "identity_failure_reason": "",
        "feature_ratings": {
            "handle": {"status": "observed", "evidence": "Handle contour visible"}
        },
        "notes": "Fixture review only.",
    }
    saved = submit_evaluation(
        app, base_eval_body(ctx, human_review=review_payload), key="review-fid-1"
    )
    assert saved.status_code == 201, saved.text
    job = wait_job(app, saved.json()["id"])
    assert job["status"] == "succeeded", job
    assert job["evaluation_id"] != first_job["evaluation_id"]
    assert first_detail_path.read_bytes() == first_bytes
    detail = call(app, "GET", f"/api/v1/evaluations/{job['evaluation_id']}").json()
    assert detail["human_review_valid"] is True
    assert detail["human_review"]["review_type"] == "human_expert"
    assert detail["human_review"]["rater_id"] == "fixture-reviewer"
    assert detail["human_review"]["candidate_sha256"] == ctx["output"]["sha256"]
    assert detail["human_review"]["candidate_run_id"] == ctx["run_id"]
    assert detail["human_review"]["unacceptable_identity_change"] is False
    assert detail["human_review"]["photorealism"] is None
    assert detail["human_review"]["feature_ratings"]["handle"]["status"] == "observed"
    assert detail["human_review"]["feature_ratings"]["spout"] == {
        "status": "unreviewed",
        "evidence": "",
    }
    evidence = call(app, "GET", f"/api/v1/runs/{ctx['run_id']}/evaluations").json()
    rejected_or_accepted = next(e for e in evidence if e["id"] == job["evaluation_id"])
    assert rejected_or_accepted["review"] == "accepted"
    assert rejected_or_accepted["reviewer"] == "fixture-reviewer"

    # Failure decision requires a reason and is stored as a rejected human review.
    failed_no_reason = {
        **review_payload,
        "unacceptable_identity_change": True,
        "identity_failure_reason": "",
    }
    rejected = submit_evaluation(
        app, base_eval_body(ctx, human_review=failed_no_reason)
    )
    assert rejected.status_code == 400
    rejected_with_reason = {
        **failed_no_reason,
        "identity_failure_reason": "Spout geometry changed in fixture review.",
    }
    saved_reject = submit_evaluation(
        app, base_eval_body(ctx, human_review=rejected_with_reason)
    )
    reject_job = wait_job(app, saved_reject.json()["id"])
    assert reject_job["status"] == "succeeded"
    reject_detail = call(
        app, "GET", f"/api/v1/evaluations/{reject_job['evaluation_id']}"
    ).json()
    assert reject_detail["human_review_valid"] is True
    assert reject_detail["human_review"]["unacceptable_identity_change"] is True
    evidence = call(app, "GET", f"/api/v1/runs/{ctx['run_id']}/evaluations").json()
    assert (
        next(e for e in evidence if e["id"] == reject_job["evaluation_id"])["review"]
        == "rejected"
    )

    # Nullable decision stays honestly unreviewed.
    null_review = {
        **review_payload,
        "rater_id": "partial-reviewer",
        "geometry": None,
        "color": None,
        "texture": None,
        "distinctive_details": None,
        "creative_adherence": None,
        "unacceptable_identity_change": None,
        "notes": "Partial fixture review.",
    }
    saved_null = submit_evaluation(app, base_eval_body(ctx, human_review=null_review))
    null_job = wait_job(app, saved_null.json()["id"])
    null_detail = call(
        app, "GET", f"/api/v1/evaluations/{null_job['evaluation_id']}"
    ).json()
    assert null_detail["human_review_valid"] is False
    assert null_detail["human_review"]["unacceptable_identity_change"] is None
    evidence = call(app, "GET", f"/api/v1/runs/{ctx['run_id']}/evaluations").json()
    assert (
        next(e for e in evidence if e["id"] == null_job["evaluation_id"])["review"]
        == "unreviewed"
    )

    bad_rater = {**review_payload, "rater_id": "unassigned"}
    assert (
        submit_evaluation(app, base_eval_body(ctx, human_review=bad_rater)).status_code
        == 400
    )
    bad_feature = {
        **review_payload,
        "feature_ratings": {"unknown feature": {"status": "observed", "evidence": ""}},
    }
    assert (
        submit_evaluation(
            app, base_eval_body(ctx, human_review=bad_feature)
        ).status_code
        == 400
    )
    bad_score = {**review_payload, "geometry": 6}
    assert (
        submit_evaluation(app, base_eval_body(ctx, human_review=bad_score)).status_code
        == 422
    )
    spoof = {
        **review_payload,
        "review_type": "human_expert",
        "candidate_sha256": "0" * 64,
    }
    assert (
        submit_evaluation(app, base_eval_body(ctx, human_review=spoof)).status_code
        == 422
    )


def test_ai_observation_history_is_not_a_human_review_claim(app, tmp_path):
    runs = tmp_path / "runs"
    write_run(
        runs, "20260101T000050Z-88888888-fidelity", kind="fidelity", with_mask=True
    )
    ctx = context_for(app, "20260101T000050Z-88888888-fidelity")
    response = submit_evaluation(app, base_eval_body(ctx))
    job = wait_job(app, response.json()["id"])
    eval_id = job["evaluation_id"]
    manifest_path = runs / eval_id / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["human_review"] = {
        "review_type": "ai_observation",
        "rater_id": "fixture-bot",
        "candidate_sha256": manifest["candidate"]["sha256"],
        "candidate_run_id": ctx["run_id"],
        "unacceptable_identity_change": False,
    }
    manifest_path.write_text(json.dumps(manifest))
    detail = call(app, "GET", f"/api/v1/evaluations/{eval_id}").json()
    assert detail["human_review_valid"] is False
    assert detail["human_review"]["review_type"] == "ai_observation"
    evidence = call(app, "GET", f"/api/v1/runs/{ctx['run_id']}/evaluations").json()
    assert evidence[0]["review"] == "unreviewed"


def test_evaluation_safety_mismatch_and_unknown_inputs(app, tmp_path):
    runs = tmp_path / "runs"
    write_run(
        runs, "20260101T000060Z-99999999-creative", kind="creative", same_size=False
    )
    ctx = context_for(app, "20260101T000060Z-99999999-creative")
    body = base_eval_body(ctx)
    wrong_ref = {**body, "reference_sha256": "0" * 64}
    assert submit_evaluation(app, wrong_ref).status_code == 409
    wrong_cand = {**body, "candidate_sha256": "0" * 64}
    assert submit_evaluation(app, wrong_cand).status_code == 409
    assert submit_evaluation(
        app, {**body, "candidate_run_id": "../escape"}
    ).status_code in (400, 404)
    extra_path = {**body, "reference_path": "/etc/passwd"}
    assert submit_evaluation(app, extra_path).status_code == 422
    assert call(app, "GET", "/api/v1/evaluations/..%2F..%2Fetc").status_code in (
        404,
        422,
    )
    assert call(app, "GET", "/api/v1/evaluations/not-an-evaluation").status_code == 404
    assert (
        call(
            app,
            "GET",
            "/api/v1/runs/20260101T000060Z-99999999-creative/evaluation-context",
        ).status_code
        == 200
    )

    # Corrupt candidate artifact fails candidate resolution before evaluation.
    run = runs / "20260101T000060Z-99999999-creative"
    (run / "output.png").write_bytes(b"corrupted")
    broken = call(
        app,
        "GET",
        "/api/v1/runs/20260101T000060Z-99999999-creative/evaluation-context",
    )
    assert broken.status_code in (400, 409)
