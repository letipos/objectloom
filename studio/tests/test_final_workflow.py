"""M6 final workflow tests: runtime readiness, review checklist, approved-only export."""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import time
import zipfile
from pathlib import Path

import httpx
import pytest
from PIL import Image

from objectloom.studio import export as export_module
from objectloom.studio import worker as worker_module
from objectloom.studio.api import create_app
from objectloom.studio.capabilities import LocalRuntimeStatus

PLUGIN = Path(__file__).parent / "fake_worker_plugin.py"


def png_bytes(width: int = 64, height: int = 64, color=(180, 170, 160)):
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="PNG")
    return buf.getvalue()


def call(app, method, path, *, json_body=None, headers=None, params=None, content=None):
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
                content=content,
            )

    return asyncio.run(fetch())


@pytest.fixture
def isolated_env(monkeypatch):
    monkeypatch.delenv("OBJECTLOOM_STUDIO_ALLOW_CLOUD", raising=False)
    monkeypatch.delenv("BFL_API_KEY", raising=False)
    return monkeypatch


@pytest.fixture
def app_factory(tmp_path, isolated_env):
    created = []

    def factory(*, allow_cloud: bool = False, plugin: bool = True, state=None):
        runs = tmp_path / "runs"
        runs.mkdir(exist_ok=True)
        app = create_app(
            runs,
            worker_plugin=PLUGIN if plugin else None,
            state_root=state or (tmp_path / "state"),
            allow_cloud=allow_cloud,
            job_timeout_seconds=15.0,
            max_queue=4,
        )
        created.append(app)
        return app

    yield factory
    for app in created:
        try:
            app.state.collections.close()
        finally:
            app.state.supervisor.close()


def upload(app, kind="reference", name="product.png"):
    response = call(
        app,
        "POST",
        "/api/v1/uploads",
        params={"kind": kind, "filename": name},
        content=png_bytes(96, 128),
        headers={"Content-Type": "application/octet-stream"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def plan_body(
    ref_id,
    *,
    methods=None,
    scene_id="quiet-gallery",
    scene_mode="style_consistent",
    advanced=None,
    **extra,
):
    return {
        "reference_upload_id": ref_id,
        "scene": {"scene_id": scene_id, "mode": scene_mode},
        "methods": methods or [{"method_id": "creative_local", "candidate_count": 1}],
        "advanced": advanced
        or {
            "seed": 42,
            "steps": 2,
            "width": 128,
            "height": 160,
            "quantization": "q8",
        },
        **extra,
    }


def create_collection(app, body, key=None):
    headers = {"Idempotency-Key": key} if key else None
    response = call(app, "POST", "/api/v1/collections", json_body=body, headers=headers)
    assert response.status_code in (200, 201), response.text
    return response.json()


def wait_collection(app, collection_id, timeout=20.0):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = call(app, "GET", f"/api/v1/collections/{collection_id}").json()
        if last["status"] in ("succeeded", "partial", "failed", "cancelled"):
            return last
        time.sleep(0.05)
    raise AssertionError(f"collection did not finish: {last}")


def wait_job(app, job_id, timeout=20.0):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = call(app, "GET", f"/api/v1/jobs/{job_id}").json()
        if last["status"] in ("succeeded", "failed", "cancelled"):
            return last
        time.sleep(0.05)
    raise AssertionError(f"job did not finish: {last}")


def decide(
    app,
    cid,
    candidate_id,
    decision,
    reviewer="fixture-owner",
    reason="",
    checklist=None,
):
    body = {"decision": decision, "reviewer": reviewer, "reason": reason}
    if checklist is not None:
        body["review_checklist"] = checklist
    return call(
        app,
        "POST",
        f"/api/v1/collections/{cid}/candidates/{candidate_id}/decision",
        json_body=body,
    )


def make_failed_local_status() -> LocalRuntimeStatus:
    return LocalRuntimeStatus(
        fixture_mode=False,
        environment="virtualenv",
        python_version="3.13",
        mflux_edit_cli=False,
        mflux_scene_cli=False,
        mflux_q8_cached=False,
        vision_dependencies=False,
        vision_model_cached=False,
    )


def make_ready_local_status() -> LocalRuntimeStatus:
    return LocalRuntimeStatus(
        fixture_mode=False,
        environment="virtualenv",
        python_version="3.13",
        mflux_edit_cli=True,
        mflux_scene_cli=True,
        mflux_q8_cached=True,
        vision_dependencies=True,
        vision_model_cached=True,
    )


def patch_local_status(monkeypatch, status):
    from objectloom.studio import capabilities, jobs, scenes

    def fn(*, fixture_mode=False):
        return status

    monkeypatch.setattr(capabilities, "local_runtime_status", fn)
    monkeypatch.setattr(jobs, "local_runtime_status", fn)
    monkeypatch.setattr(scenes, "local_runtime_status", fn)


def test_runtime_status_combinations_are_authoritative(
    isolated_env, tmp_path, monkeypatch
):
    patch_local_status(monkeypatch, make_ready_local_status())
    runs = tmp_path / "runs"
    runs.mkdir()

    # 1. Default: cloud disabled and local unavailable only if real runtime lacks it.
    app = create_app(runs, state_root=tmp_path / "s1", allow_cloud=False)
    caps = call(app, "GET", "/api/v1/capabilities").json()
    runtime = caps["runtime_status"]
    assert runtime["cloud_status"] == "disabled_by_default"
    assert runtime["cloud_enabled"] is False
    assert runtime["cloud_opt_in"] is False
    assert runtime["local_available"] is True
    assert runtime["local_components"]["mflux_edit_cli"] is True
    methods = {m["id"]: m for m in call(app, "GET", "/api/v1/methods").json()}
    assert methods["creative_local"]["enabled"] is True
    assert methods["creative_cloud"]["enabled"] is False
    # Availability never implies authorization.
    assert methods["creative_cloud"]["requires_cost_authorization"] is True
    app.state.collections.close()
    app.state.supervisor.close()

    # 2. Server opt-in but missing credential.
    isolated_env.setenv("OBJECTLOOM_STUDIO_ALLOW_CLOUD", "1")
    app2 = create_app(runs, state_root=tmp_path / "s2")
    caps2 = call(app2, "GET", "/api/v1/capabilities").json()
    rt2 = caps2["runtime_status"]
    assert rt2["cloud_status"] == "missing_credentials"
    assert rt2["cloud_opt_in"] is True
    assert rt2["cloud_credentials_available"] is False
    assert rt2["cloud_enabled"] is False
    assert "BFL_API_KEY" in rt2["cloud_reason"]
    app2.state.collections.close()
    app2.state.supervisor.close()

    # 3. Server opt-in + credential: cloud enabled, authorization still required.
    isolated_env.setenv("BFL_API_KEY", "fixture-final-workflow-key")
    app3 = create_app(runs, state_root=tmp_path / "s3")
    caps3 = call(app3, "GET", "/api/v1/capabilities").json()
    rt3 = caps3["runtime_status"]
    assert rt3["cloud_status"] == "enabled"
    assert rt3["cloud_enabled"] is True
    assert rt3["cloud_credentials_available"] is True
    methods3 = {m["id"]: m for m in call(app3, "GET", "/api/v1/methods").json()}
    assert methods3["creative_cloud"]["enabled"] is True
    assert methods3["creative_cloud_flux31"]["enabled"] is True
    assert methods3["creative_cloud"]["requires_cost_authorization"] is True
    assert (
        methods3["creative_cloud_flux31"]["requires_reference_transfer_authorization"]
        is True
    )
    app3.state.collections.close()
    app3.state.supervisor.close()


def test_missing_local_runtime_disables_methods_and_rejects_preflight(
    isolated_env, tmp_path, monkeypatch
):
    patch_local_status(monkeypatch, make_failed_local_status())
    runs = tmp_path / "runs"
    runs.mkdir()
    app = create_app(runs, state_root=tmp_path / "state", allow_cloud=False)
    caps = call(app, "GET", "/api/v1/capabilities").json()
    rt = caps["runtime_status"]
    assert rt["local_available"] is False
    assert "mflux-generate-flux3-edit" in rt["local_reason"]
    assert "QUICKSTART" in rt["local_reason"]
    local = next(b for b in caps["backends"] if b["id"] == "local")
    assert local["enabled"] is False
    assert "QUICKSTART" in local["reason"]
    assert all(v is False for v in rt["local_components"].values())
    methods = {m["id"]: m for m in call(app, "GET", "/api/v1/methods").json()}
    for mid in ("creative_local", "hybrid_local", "fidelity_locked", "hybrid_locked"):
        assert methods[mid]["enabled"] is False, mid
        assert "QUICKSTART" in methods[mid]["reason"], mid

    ref = upload(app)
    preview = call(
        app,
        "POST",
        "/api/v1/collections/plan",
        json_body=plan_body(
            ref["id"], methods=[{"method_id": "creative_local", "candidate_count": 1}]
        ),
    )
    assert preview.status_code == 400
    assert preview.json()["detail"]["code"] == "method_unavailable"
    gen = call(
        app,
        "POST",
        "/api/v1/generations",
        json_body={
            "mode": "creative",
            "reference_upload_ids": [ref["id"]],
            "brief": {"scene": "Local unavailable fixture"},
            "backend": "local",
            "seed": 1,
            "steps": 2,
            "width": 64,
            "height": 64,
        },
    )
    assert gen.status_code == 503
    assert gen.json()["detail"]["code"] == "local_unavailable"
    assert "QUICKSTART" in gen.json()["detail"]["message"]
    app.state.collections.close()
    app.state.supervisor.close()


def test_worker_rechecks_local_runtime_before_execution(tmp_path, monkeypatch):
    from objectloom.studio import capabilities

    monkeypatch.setattr(
        capabilities,
        "local_runtime_status",
        lambda *, fixture_mode=False: make_failed_local_status(),
    )
    monkeypatch.delenv("OBJECTLOOM_STUDIO_TEST_WORKER", raising=False)
    monkeypatch.setattr(worker_module.os, "chdir", lambda _path: None)
    job_id = "a" * 32
    state = tmp_path / "state"
    work = state / "work" / job_id
    work.mkdir(parents=True)
    (work / "request.json").write_text(
        json.dumps(
            {
                "job_id": job_id,
                "mode": "creative",
                "runs_root": str(tmp_path / "runs"),
                "references": [],
                "brief": {"scene": "fixture"},
                "backend": "local",
                "model": "mflux-community/flux-3-image-klein-mflux-q8",
                "quantization": "q8",
                "seed": 1,
                "steps": 2,
                "width": 64,
                "height": 64,
                "max_pixels": 12_000_000,
            }
        )
    )
    result = worker_module.execute(job_id, state)
    assert result["status"] == "failed"
    assert result["error"]["code"] == "missing_dependency"
    assert "Local execution prerequisites are unavailable" in result["error"]["message"]


def test_review_checklist_superseding_append_only_and_failed_rejection(
    app_factory,
):
    app = app_factory()
    ref = upload(app)
    body = plan_body(
        ref["id"],
        scene_id="custom-scene",
        methods=[{"method_id": "creative_local", "candidate_count": 2}],
    )
    body["scene"]["custom_prompt"] = {"scene": "Fixture scene FAIL_SEED_42"}
    created = create_collection(app, body)
    final = wait_collection(app, created["id"])
    cid = created["id"]
    assert final["status"] == "partial"
    failed, succeeded = final["candidates"]
    assert failed["status"] == "failed"
    assert succeeded["status"] == "succeeded"

    # Failed candidate cannot be approved.
    refused = decide(app, cid, failed["id"], "approved")
    assert refused.status_code == 400
    assert refused.json()["detail"]["code"] == "candidate_unavailable"

    # Rejecting requires a meaningful reason; short reason is refused.
    short = decide(app, cid, succeeded["id"], "rejected", reason="x")
    assert short.status_code == 400
    assert "meaningful" in short.json()["detail"]["message"].lower()

    # Optional qualitative checklist persists; invalid value is rejected.
    checklist = {
        "shape_and_proportions": "consistent",
        "color_and_material_appearance": "concern",
        "distinctive_surface_details": None,
        "missing_or_additional_components": "consistent",
    }
    rejected = decide(
        app,
        cid,
        succeeded["id"],
        "rejected",
        reason="Glaze drift observed",
        checklist=checklist,
    )
    assert rejected.status_code == 200, rejected.text
    rec = rejected.json()["decisions"][0]
    assert rec["review_checklist"] == checklist
    assert rec["scope"] == "collection_identity_review"
    assert rec["commercial_publication_approval"] is False
    assert rec["candidate_sha256"] == succeeded["output_sha256"]

    # Later explicit decision supersedes without erasing history.
    approved = decide(
        app,
        cid,
        succeeded["id"],
        "approved",
        checklist={"shape_and_proportions": "consistent"},
    )
    assert approved.status_code == 200
    decisions = approved.json()["decisions"]
    assert [d["decision"] for d in decisions] == ["rejected", "approved"]
    assert decisions[0]["reason"] == "Glaze drift observed"
    assert decisions[1]["review_checklist"]["shape_and_proportions"] == "consistent"
    assert decisions[1]["review_checklist"]["color_and_material_appearance"] is None
    bad_checklist = decide(
        app,
        cid,
        succeeded["id"],
        "approved",
        checklist={"shape_and_proportions": "score-5"},
    )
    assert bad_checklist.status_code == 422

    # Failed candidate can be retried/regenerated as an appended immutable candidate.
    retry = call(
        app,
        "POST",
        f"/api/v1/collections/{cid}/candidates/{failed['id']}/regenerate",
        json_body={},
    )
    assert retry.status_code == 200, retry.text
    appended = retry.json()["candidates"][-1]
    assert appended["id"] == "c03"
    assert appended["origin"] == "regenerated"
    assert appended["regenerated_from"] == failed["id"]
    assert appended["status"] == "pending"
    assert len(retry.json()["plan"]["candidates"]) == 2
    after = wait_collection(app, cid)
    assert after["status"] == "partial"
    assert after["candidates"][0]["status"] == "failed"
    assert after["candidates"][0]["id"] == failed["id"]
    assert after["candidates"][2]["status"] == "succeeded"
    assert len([d for d in after["decisions"] if d["candidate_id"] == "c03"]) == 0

    # Approving after artifact modification is refused as stale output binding.
    run_id = succeeded["run_id"]
    out_path = Path(app.state.supervisor.runs_root) / run_id / "output.png"
    original = out_path.read_bytes()
    out_path.write_bytes(original + b"tampered")
    changed = decide(app, cid, succeeded["id"], "approved")
    assert changed.status_code == 409
    assert changed.json()["detail"]["code"] in (
        "candidate_changed",
        "candidate_unavailable",
    )
    assert "hash" in changed.json()["detail"]["message"].lower()
    out_path.write_bytes(original)


def _create_three_success_batch(app):
    ref = upload(app)
    body = plan_body(
        ref["id"],
        methods=[{"method_id": "creative_local", "candidate_count": 3}],
    )
    body["name"] = "../../unsafe collection name\nwith newline"
    created = create_collection(app, body)
    final = wait_collection(app, created["id"])
    assert final["status"] == "succeeded"
    assert len(final["candidates"]) == 3
    return created["id"], final


def _download_export(app, cid, snapshot_hash):
    return call(
        app,
        "POST",
        f"/api/v1/collections/{cid}/export",
        json_body={"expected_snapshot_hash": snapshot_hash},
    )


def _verify_export_zip(response, collection, expected_candidates, eval_candidate=None):
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["content-disposition"].startswith("attachment;")
    assert "objectloom-export-" in response.headers["content-disposition"]
    assert "unsafe" not in response.headers["content-disposition"]
    zf = zipfile.ZipFile(io.BytesIO(response.content))
    names = zf.namelist()
    assert len(names) == len(set(names))
    for name in names:
        assert name.startswith("objectloom-export/")
        assert "/" not in name.replace("objectloom-export/", "").replace("/", "")
        assert ".." not in Path(name).parts
    manifest = json.loads(zf.read("objectloom-export/export-manifest.json"))
    decisions_doc = json.loads(zf.read("objectloom-export/review-decisions.json"))
    assert manifest["schema_version"] == "objectloom.export.v1"
    assert manifest["collection"]["id"] == collection["id"]
    assert manifest["collection"]["name"] == collection["name"]
    assert manifest["scene"]["id"] == collection["plan"]["scene"]["id"]
    assert manifest["scene"]["version"] == collection["plan"]["scene"]["version"]
    assert manifest["scene"]["mode_semantics"]
    assert manifest["review_scope_disclaimer"]
    assert manifest["privacy_and_scope"]["approved_only"] is True
    assert manifest["privacy_and_scope"]["original_reference_images_exported"] is False
    assert (
        manifest["privacy_and_scope"]["normalized_reference_images_exported"] is False
    )
    assert (
        manifest["privacy_and_scope"][
            "confidential_provider_request_identifiers_exported"
        ]
        is False
    )
    assert manifest["selection"]["approved_eligible_count"] == len(expected_candidates)
    assert [c["candidate_id"] for c in manifest["candidates"]] == expected_candidates
    assert [
        c["candidate_id"] for c in decisions_doc["candidates"]
    ] == expected_candidates
    assert decisions_doc["commercial_publication_approval"] is False
    for index, candidate in enumerate(manifest["candidates"], start=1):
        image_name = f"objectloom-export/images/candidate-{index:03d}.png"
        evidence_name = f"objectloom-export/evidence/candidate-{index:03d}.json"
        assert candidate["file"] == image_name
        assert candidate["evidence_file"] == evidence_name
        assert candidate["output"]["original_output_preserved"] is True
        assert candidate["human_review_binding"]["decision"] == "approved"
        assert (
            candidate["human_review_binding"]["commercial_publication_approval"]
            is False
        )
        assert (
            candidate["reference_sha256"] == collection["plan"]["reference"]["sha256"]
        )
        assert candidate["evaluation"]["aggregate_identity_score_available"] is False
        evidence = json.loads(zf.read(evidence_name))
        assert evidence["schema_version"] == "objectloom.export.evidence.v1"
        assert evidence["aggregate_identity_score_available"] is False
        assert evidence["notes"]
        if candidate["candidate_id"] == eval_candidate:
            assert evidence["evaluation_count"] == 1
            assert evidence["evaluations"][0]["binding"] == "matched"
            metric_names = {m["name"] for m in evidence["evaluations"][0]["metrics"]}
            assert "frame_iou" in metric_names
            assert "mean_delta_e00" in metric_names
            missing = {
                m["name"]: m
                for m in evidence["evaluations"][0]["metrics"]
                if m["status"] == "missing"
            }
            assert "frame_iou" in missing
            assert missing["frame_iou"]["limitation"]
        candidate_record = next(
            c for c in collection["candidates"] if c["id"] == candidate["candidate_id"]
        )
        run_output = (
            Path(collection["_runs_root"]) / candidate_record["run_id"] / "output.png"
        ).read_bytes()
        exported = zf.read(image_name)
        assert exported == run_output
        assert hashlib.sha256(exported).hexdigest() == candidate["output"]["sha256"]
        assert candidate["output"]["size_bytes"] == len(exported)
        assert candidate["output"]["width"] == candidate_record["output_width"]
        assert candidate["output"]["height"] == candidate_record["output_height"]
    # SHA256SUMS verifies every non-checksum entry.
    lines = zf.read("objectloom-export/SHA256SUMS").decode().splitlines()
    verified = set()
    for line in lines:
        digest, relative = line.split("  ", 1)
        full = "objectloom-export/" + relative
        assert hashlib.sha256(zf.read(full)).hexdigest() == digest
        verified.add(full)
    assert verified == set(names) - {"objectloom-export/SHA256SUMS"}
    # Sanitized provenance: no reference images, credentials, URLs or provider IDs.
    joined = "\n".join(
        zf.read(n).decode("utf-8", "ignore") for n in names if not n.endswith(".png")
    )
    for forbidden in (
        "fixture-cloud-test-key",
        "https://",
        "http://",
        "/Users/",
        "provider_submission.json",
        "req-cloud31-test",
        "req-cloud-test",
        "reference.png",
    ):
        assert forbidden not in joined, forbidden
    assert (
        zf.read("objectloom-export/README.txt")
        .decode()
        .startswith("Objectloom approved-only export")
    )
    return manifest


def test_approved_only_export_filters_verifies_and_cleans_up(app_factory):
    app = app_factory()
    cid, final = _create_three_success_batch(app)
    c01, c02, _c03 = final["candidates"]
    # c01 approved, c02 rejected, c03 unreviewed.
    assert decide(app, cid, c01["id"], "approved").status_code == 200
    assert (
        decide(
            app, cid, c02["id"], "rejected", reason="Fixture glaze drift"
        ).status_code
        == 200
    )
    eval_submit = call(
        app,
        "POST",
        "/api/v1/evaluations",
        json_body={
            "candidate_run_id": c01["run_id"],
            "reference_artifact_key": "reference",
            "reference_sha256": final["plan"]["reference"]["sha256"],
            "candidate_sha256": c01["output_sha256"],
        },
    )
    assert eval_submit.status_code == 201, eval_submit.text
    assert wait_job(app, eval_submit.json()["id"])["status"] == "succeeded"
    plan = call(app, "GET", f"/api/v1/collections/{cid}/export/plan").json()
    assert plan["can_export"] is True
    assert plan["eligible_count"] == 1
    assert plan["excluded_count"] == 2
    reasons = {item["candidate_id"]: item["reason_code"] for item in plan["exclusions"]}
    assert reasons == {"c02": "rejected", "c03": "unreviewed"}
    assert plan["estimated_image_payload_bytes"] > 0
    assert plan["disclaimer"]
    assert "does not authorize commercial publication" in plan["disclaimer"]

    response = _download_export(app, cid, plan["snapshot_hash"])
    collection = dict(final)
    collection["_runs_root"] = str(app.state.supervisor.runs_root)
    manifest = _verify_export_zip(response, collection, ["c01"], eval_candidate="c01")
    assert manifest["selection"]["excluded_count"] == 2
    # No temporary export files remain after response completion.
    leftovers = list(Path(app.state.supervisor.state_root).glob(".objectloom-export-*"))
    assert leftovers == []

    # Empty/eligible-none state returns clear state and no ZIP.
    cid2, _final2 = _create_three_success_batch(app)
    plan2 = call(app, "GET", f"/api/v1/collections/{cid2}/export/plan").json()
    assert plan2["can_export"] is False
    assert plan2["eligible_count"] == 0
    assert "No approved candidates" in plan2["state"]
    empty = _download_export(app, cid2, plan2["snapshot_hash"])
    assert empty.status_code == 409
    assert empty.json()["detail"]["code"] == "no_approved_candidates"
    assert not list(Path(app.state.supervisor.state_root).glob(".objectloom-export-*"))


def test_export_concurrent_decision_and_snapshot_change_is_rejected(app_factory):
    app = app_factory()
    cid, final = _create_three_success_batch(app)
    c01, _c02, c03 = final["candidates"]
    assert decide(app, cid, c01["id"], "approved").status_code == 200
    plan = call(app, "GET", f"/api/v1/collections/{cid}/export/plan").json()
    assert plan["eligible_count"] == 1
    assert decide(app, cid, c03["id"], "approved").status_code == 200
    stale = _download_export(app, cid, plan["snapshot_hash"])
    assert stale.status_code == 409
    assert stale.json()["detail"]["code"] == "export_snapshot_changed"
    new_plan = call(app, "GET", f"/api/v1/collections/{cid}/export/plan").json()
    assert new_plan["snapshot_hash"] != plan["snapshot_hash"]
    assert new_plan["eligible_count"] == 2
    collection = dict(final)
    collection["_runs_root"] = str(app.state.supervisor.runs_root)
    response = _download_export(app, cid, new_plan["snapshot_hash"])
    _verify_export_zip(response, collection, ["c01", "c03"])
    # Collection/decisions remained immutable through export.
    after = call(app, "GET", f"/api/v1/collections/{cid}").json()
    assert len(after["decisions"]) == 2
    assert after["status"] == "succeeded"


def test_export_integrity_failure_symlinks_limits_and_stale_binding(
    app_factory, monkeypatch
):
    app = app_factory()
    cid, final = _create_three_success_batch(app)
    c01, _c02, _c03 = final["candidates"]
    assert decide(app, cid, c01["id"], "approved").status_code == 200
    runs_root = Path(app.state.supervisor.runs_root)
    output = runs_root / c01["run_id"] / "output.png"
    original = output.read_bytes()
    # Modified approved artifact aborts with explicit integrity error (not silent omission).
    output.write_bytes(original + b"tamper")
    bad_plan = call(app, "GET", f"/api/v1/collections/{cid}/export/plan")
    assert bad_plan.status_code == 409
    assert bad_plan.json()["detail"]["code"] == "export_integrity_failed"
    bad_export = _download_export(app, cid, "0" * 64)
    assert bad_export.status_code == 409
    assert bad_export.json()["detail"]["code"] in (
        "export_integrity_failed",
        "export_snapshot_changed",
    )
    output.write_bytes(original)

    # Symlink output escape is rejected for approved candidate.
    target = runs_root / c01["run_id"] / "manifest.json"
    backup = output.read_bytes()
    output.unlink()
    output.symlink_to(target)
    symlink_plan = call(app, "GET", f"/api/v1/collections/{cid}/export/plan")
    assert symlink_plan.status_code == 409
    assert symlink_plan.json()["detail"]["code"] == "export_integrity_failed"
    output.unlink()
    output.write_bytes(backup)

    # Stale approval binding is excluded explicitly, never exported.
    record_path = Path(app.state.collections._record_path(cid))
    record = json.loads(record_path.read_text())
    for decision in record["decisions"]:
        if decision["candidate_id"] == "c01":
            decision["candidate_sha256"] = "0" * 64
    record_path.write_text(json.dumps(record))
    stale_plan = call(app, "GET", f"/api/v1/collections/{cid}/export/plan").json()
    assert stale_plan["eligible_count"] == 0
    stale_reason = next(
        item for item in stale_plan["exclusions"] if item["candidate_id"] == "c01"
    )
    assert stale_reason["reason_code"] == "stale_approval_binding"
    stale_export = _download_export(app, cid, stale_plan["snapshot_hash"])
    assert stale_export.status_code == 409
    assert stale_export.json()["detail"]["code"] == "no_approved_candidates"
    # Restore valid binding for limit/cleanup checks.
    record = json.loads(record_path.read_text())
    for decision in record["decisions"]:
        if decision["candidate_id"] == "c01":
            decision["candidate_sha256"] = c01["output_sha256"]
    record_path.write_text(json.dumps(record))

    # Archive-size/resource limit.
    monkeypatch.setattr(export_module, "MAX_EXPORT_TOTAL_IMAGE_BYTES", 16)
    huge = call(app, "GET", f"/api/v1/collections/{cid}/export/plan")
    assert huge.status_code == 413
    assert huge.json()["detail"]["code"] == "export_too_large"
    monkeypatch.setattr(
        export_module, "MAX_EXPORT_TOTAL_IMAGE_BYTES", 200 * 1024 * 1024
    )

    # Packaging/verification failure cleans up temp file.
    def fail_verify(*_args, **_kwargs):
        raise ValueError("forced verification failure")

    monkeypatch.setattr(export_module, "_verify_zip", fail_verify)
    plan = call(app, "GET", f"/api/v1/collections/{cid}/export/plan").json()
    failed = _download_export(app, cid, plan["snapshot_hash"])
    assert failed.status_code == 409
    assert failed.json()["detail"]["code"] == "export_integrity_failed"
    assert (
        list(Path(app.state.supervisor.state_root).glob(".objectloom-export-*")) == []
    )


def test_cloud_enabled_plan_preview_and_authorization_without_execution(
    app_factory, isolated_env, monkeypatch
):
    isolated_env.setenv("OBJECTLOOM_STUDIO_ALLOW_CLOUD", "1")
    isolated_env.setenv("BFL_API_KEY", "fixture-cloud-test-key")
    app = app_factory(allow_cloud=True)
    caps = call(app, "GET", "/api/v1/capabilities").json()
    runtime = caps["runtime_status"]
    assert runtime["cloud_status"] == "enabled"
    assert runtime["cloud_enabled"] is True
    assert runtime["cloud_credentials_available"] is True
    methods = {m["id"]: m for m in call(app, "GET", "/api/v1/methods").json()}
    assert methods["creative_cloud"]["enabled"] is True
    assert methods["creative_cloud_flux31"]["enabled"] is True
    assert methods["creative_cloud_flux31"]["supports_seed"] is False
    assert methods["creative_cloud_flux31"]["supports_steps"] is False
    assert (
        methods["creative_cloud_flux31"]["pricing"]["estimated_usd_per_image"] == 0.03
    )

    def forbidden(*_args, **_kwargs):
        raise AssertionError(
            "plan preview must never execute inference or provider calls"
        )

    monkeypatch.setattr(
        "objectloom.backends.bfl_flux31.BFLFlux31QualityBackend.generate", forbidden
    )
    monkeypatch.setattr("objectloom.backends.bfl.BFLCloudBackend.generate", forbidden)
    ref = upload(app)
    body = plan_body(
        ref["id"],
        methods=[
            {"method_id": "creative_local", "candidate_count": 1},
            {"method_id": "creative_cloud_flux31", "candidate_count": 1},
        ],
        advanced={
            "seed": 42,
            "steps": 16,
            "width": 768,
            "height": 1024,
            "quantization": "q8",
        },
    )
    preview = call(app, "POST", "/api/v1/collections/plan", json_body=body)
    assert preview.status_code == 200, preview.text
    plan = preview.json()
    assert plan["cloud_authorization_required"] is True
    assert plan["reference_transfer_required"] is True
    assert plan["estimated_credits"] == 3.0
    assert plan["estimated_usd"] == 0.03
    flux_candidate = plan["candidates"][1]
    assert flux_candidate["model"] == "flux-3.1-image"
    assert flux_candidate["seed"] is None
    assert flux_candidate["steps"] is None
    assert call(app, "GET", "/api/v1/jobs").json() == []

    # Cost authorization is required before accepting a collection.
    no_auth = call(app, "POST", "/api/v1/collections", json_body=body)
    assert no_auth.status_code == 400
    assert no_auth.json()["detail"]["code"] == "cost_authorization_required"
    no_transfer = {
        **body,
        "cloud_cost_authorization": {
            "provider": "bfl",
            "acknowledged": True,
            "max_authorized_usd": 0.03,
            "reference_transfer_acknowledged": False,
        },
    }
    missing_transfer = call(app, "POST", "/api/v1/collections", json_body=no_transfer)
    assert missing_transfer.status_code == 400
    assert (
        missing_transfer.json()["detail"]["code"]
        == "reference_transfer_not_acknowledged"
    )
    assert call(app, "GET", "/api/v1/jobs").json() == []


def test_export_excludes_failed_and_cancelled_candidates(app_factory):
    app = app_factory()
    ref = upload(app)
    failed_body = plan_body(
        ref["id"],
        scene_id="custom-scene",
        methods=[{"method_id": "creative_local", "candidate_count": 2}],
    )
    failed_body["scene"]["custom_prompt"] = {
        "scene": "Fixture FAIL_SEED_42 export exclusion"
    }
    failed_collection = create_collection(app, failed_body)
    failed_final = wait_collection(app, failed_collection["id"])
    assert failed_final["status"] == "partial"
    assert failed_final["candidates"][0]["status"] == "failed"
    assert (
        decide(
            app,
            failed_collection["id"],
            failed_final["candidates"][1]["id"],
            "rejected",
            reason="Fixture rejected",
        ).status_code
        == 200
    )
    plan = call(
        app, "GET", f"/api/v1/collections/{failed_collection['id']}/export/plan"
    ).json()
    reasons = {item["candidate_id"]: item["reason_code"] for item in plan["exclusions"]}
    assert reasons["c01"] == "not_succeeded"
    assert reasons["c02"] == "rejected"
    assert plan["can_export"] is False

    cancelled_body = plan_body(
        ref["id"],
        scene_id="custom-scene",
        methods=[{"method_id": "creative_local", "candidate_count": 2}],
    )
    cancelled_body["scene"]["custom_prompt"] = {"scene": "Fixture slow SLEEP_4.0"}
    cancelled_collection = create_collection(app, cancelled_body)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        current = call(
            app, "GET", f"/api/v1/collections/{cancelled_collection['id']}"
        ).json()
        if current["current_candidate_id"]:
            break
        time.sleep(0.05)
    assert (
        call(
            app, "POST", f"/api/v1/collections/{cancelled_collection['id']}/cancel"
        ).status_code
        == 200
    )
    cancelled = call(
        app, "GET", f"/api/v1/collections/{cancelled_collection['id']}"
    ).json()
    assert cancelled["status"] == "cancelled"
    cancelled_plan = call(
        app, "GET", f"/api/v1/collections/{cancelled_collection['id']}/export/plan"
    ).json()
    assert cancelled_plan["can_export"] is False
    assert all(
        item["reason_code"] == "not_succeeded" for item in cancelled_plan["exclusions"]
    )


def test_export_no_backend_or_network_execution_and_content_credentials(
    app_factory, isolated_env, tmp_path, monkeypatch
):
    isolated_env.setenv("OBJECTLOOM_STUDIO_ALLOW_CLOUD", "1")
    isolated_env.setenv("BFL_API_KEY", "fixture-cloud-test-key")
    runs = tmp_path / "runs"
    runs.mkdir()
    app = create_app(
        runs,
        worker_plugin=PLUGIN,
        state_root=tmp_path / "state",
        allow_cloud=True,
        job_timeout_seconds=20.0,
    )
    try:
        ref = upload(app)
        body = {
            "reference_upload_id": ref["id"],
            "scene": {
                "scene_id": "custom-scene",
                "mode": "style_consistent",
                "custom_prompt": {"raw_prompt": "Fixture CABX_TEST cloud scene"},
            },
            "methods": [{"method_id": "creative_cloud_flux31", "candidate_count": 1}],
            "advanced": {
                "seed": 42,
                "steps": 16,
                "width": 512,
                "height": 512,
                "quantization": "q8",
            },
            "cloud_cost_authorization": {
                "provider": "bfl",
                "acknowledged": True,
                "max_authorized_usd": 0.03,
                "reference_transfer_acknowledged": True,
            },
        }
        created = create_collection(app, body)
        final = wait_collection(app, created["id"])
        assert final["status"] == "succeeded", final
        candidate = final["candidates"][0]
        assert decide(app, created["id"], "c01", "approved").status_code == 200
        jobs_before = len(call(app, "GET", "/api/v1/jobs").json())

        def forbidden(*_args, **_kwargs):
            raise AssertionError("export must not submit jobs or call provider clients")

        monkeypatch.setattr(app.state.supervisor, "submit", forbidden)
        monkeypatch.setattr(app.state.supervisor, "submit_evaluation", forbidden)
        monkeypatch.setattr(
            "objectloom.backends.bfl_flux31.BFLFlux31QualityBackend.generate",
            forbidden,
        )
        plan = call(
            app, "GET", f"/api/v1/collections/{created['id']}/export/plan"
        ).json()
        response = _download_export(app, created["id"], plan["snapshot_hash"])
        assert response.status_code == 200, response.text
        assert len(call(app, "GET", "/api/v1/jobs").json()) == jobs_before
        zf = zipfile.ZipFile(io.BytesIO(response.content))
        image = zf.read("objectloom-export/images/candidate-001.png")
        run_output = runs / candidate["run_id"] / "output.png"
        assert image == run_output.read_bytes()
        assert b"caBX" in image
        manifest = json.loads(zf.read("objectloom-export/export-manifest.json"))
        cc = manifest["candidates"][0]["content_credentials"]
        assert cc["structural_chunk_present"] is True
        assert cc["cryptographic_validation_performed"] is False
        assert "caBX" in cc["chunk_types"]
        assert (
            manifest["candidates"][0]["output"]["provider_original_bytes_preserved"]
            is True
        )
        text = "\n".join(
            zf.read(n).decode("utf-8", "ignore")
            for n in zf.namelist()
            if not n.endswith(".png")
        )
        assert "fixture-cloud-test-key" not in text
        assert "req-cloud31-test" not in text
    finally:
        app.state.collections.close()
        app.state.supervisor.close()
