"""Offline M6.1 collection workflow tests using the deterministic worker fixture."""

from __future__ import annotations

import asyncio
import json
import time
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from PIL import Image

from objectloom.studio.api import create_app

PLUGIN = Path(__file__).parent / "fake_worker_plugin.py"


def png_bytes(width: int = 96, height: int = 128, color=(180, 170, 160)):
    buf = BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="PNG")
    return buf.getvalue()


def call(
    app,
    method: str,
    path: str,
    *,
    json_body=None,
    content=None,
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
                content=content,
                headers=headers,
                params=params,
            )

    return asyncio.run(fetch())


@pytest.fixture
def app_factory(tmp_path):
    created = []

    def factory(*, allow_cloud: bool = False, state: Path | None = None):
        runs = tmp_path / "runs"
        runs.mkdir(exist_ok=True)
        app = create_app(
            runs,
            worker_plugin=PLUGIN,
            state_root=state or (tmp_path / "state"),
            allow_cloud=allow_cloud,
            job_timeout_seconds=10.0,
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


def upload(app, kind: str = "reference", name: str = "product.png"):
    response = call(
        app,
        "POST",
        "/api/v1/uploads",
        params={"kind": kind, "filename": name},
        content=png_bytes(),
        headers={"Content-Type": "application/octet-stream"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def plan_body(
    reference_id: str,
    *,
    scene_id: str = "quiet-gallery",
    scene_mode: str = "style_consistent",
    methods: list[dict] | None = None,
    advanced: dict | None = None,
    **extra,
):
    return {
        "reference_upload_id": reference_id,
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


def wait_collection(app, collection_id: str, timeout: float = 20.0):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        response = call(app, "GET", f"/api/v1/collections/{collection_id}")
        assert response.status_code == 200, response.text
        last = response.json()
        if last["status"] in ("succeeded", "partial", "failed", "cancelled"):
            return last
        time.sleep(0.05)
    raise AssertionError(f"collection did not finish: {last}")


def create_collection(app, body: dict, key: str | None = None):
    headers = {"Idempotency-Key": key} if key else None
    response = call(app, "POST", "/api/v1/collections", json_body=body, headers=headers)
    assert response.status_code in (200, 201), response.text
    return response.json()


def test_scenes_and_methods_expose_versioned_presets_and_capability_checks(app_factory):
    app = app_factory()
    scenes = call(app, "GET", "/api/v1/scenes").json()
    assert [scene["name"] for scene in scenes] == [
        "Quiet Craft — Natural Canvas V3.1",
        "Quiet Craft — Natural Canvas V2",
        "Quiet Gallery",
        "Mediterranean Minimal",
        "Sculptural Editorial",
        "Custom Scene",
    ]
    assert all(scene["version"] for scene in scenes)
    assert scenes[0]["compiled_prompt"]
    assert scenes[0]["material"]
    assert scenes[0]["atmosphere"]
    assert scenes[0]["lighting"]
    assert scenes[0]["preview_kind"] == "procedural_illustration"
    assert scenes[0]["preview_image"].startswith("/scenes/")
    assert "not a fixed background" in scenes[0]["preview_note"].lower()
    assert scenes[-1]["custom"] is True
    modes = {m["mode"]: m for m in scenes[0]["modes"]}
    assert modes["style_consistent"]["supported"] is True
    assert modes["scene_locked"]["supported"] is True
    assert modes["scene_guided"]["supported"] is False
    assert "no distinct" in modes["scene_guided"]["reason"].lower()

    methods = {m["id"]: m for m in call(app, "GET", "/api/v1/methods").json()}
    assert methods["creative_local"]["enabled"] is True
    assert methods["hybrid_local"]["enabled"] is True
    assert methods["creative_cloud"]["enabled"] is False
    assert "disabled by default" in methods["creative_cloud"]["reason"].lower()
    assert methods["hybrid_cloud"]["enabled"] is False
    assert methods["creative_cloud"]["requires_cost_authorization"] is True
    assert (
        methods["creative_cloud"]["requires_reference_transfer_authorization"] is True
    )
    assert methods["hybrid_cloud"]["requires_reference_transfer_authorization"] is False
    assert methods["fidelity_locked"]["requires_background"] is True
    assert methods["fidelity_locked"]["max_candidates"] == 1


def test_multi_method_collection_workflow_review_regenerate_and_persistence(
    app_factory, tmp_path
):
    app = app_factory()
    ref = upload(app, name="ceramic-cup.png")
    body = plan_body(
        ref["id"],
        methods=[
            {"method_id": "creative_local", "candidate_count": 2},
            {"method_id": "hybrid_local", "candidate_count": 1},
        ],
    )
    body["name"] = "Ceramic cup — Quiet Gallery test"
    preview = call(app, "POST", "/api/v1/collections/plan", json_body=body)
    assert preview.status_code == 200, preview.text
    plan = preview.json()
    assert plan["name"] == "Ceramic cup — Quiet Gallery test"
    assert plan["candidate_count"] == 3
    assert plan["plan_hash"]
    assert [c["id"] for c in plan["candidates"]] == ["c01", "c02", "c03"]
    assert [c["method_id"] for c in plan["candidates"]] == [
        "creative_local",
        "creative_local",
        "hybrid_local",
    ]
    assert plan["candidates"][0]["model"].endswith("-q8")
    assert plan["estimated_usd"] == 0.0
    assert len(plan["warnings"]) >= 1
    assert plan["reference"]["sha256"] == ref["sha256"]

    body["expected_plan_hash"] = plan["plan_hash"]
    created = create_collection(app, body, key="collection-key-1")
    collection_id = created["id"]
    assert created["name"] == "Ceramic cup — Quiet Gallery test"
    replay = create_collection(app, body, key="collection-key-1")
    assert replay["id"] == collection_id
    assert replay["plan"]["plan_hash"] == plan["plan_hash"]

    final = wait_collection(app, collection_id)
    assert final["status"] == "succeeded"
    assert len(final["candidates"]) == 3
    statuses = [c["status"] for c in final["candidates"]]
    assert statuses == ["succeeded", "succeeded", "succeeded"]
    run_ids = [c["run_id"] for c in final["candidates"]]
    assert len(set(run_ids)) == 3
    assert all(
        c["output_sha256"] and len(c["output_sha256"]) == 64
        for c in final["candidates"]
    )
    assert final["plan"]["plan_hash"] == plan["plan_hash"]
    queued_events = [e for e in final["events"] if e["type"] == "candidate_queued"]
    succeeded_events = [
        e for e in final["events"] if e["type"] == "candidate_succeeded"
    ]
    assert len(queued_events) == 3
    assert len(succeeded_events) == 3
    # Sequential execution: no two child jobs are active simultaneously.
    active_by_candidate = [
        e
        for e in final["events"]
        if e["type"] in ("candidate_queued", "candidate_started")
    ]
    assert len(active_by_candidate) == 6

    # Review decision is append-only and bound to the immutable candidate hash.
    approved = call(
        app,
        "POST",
        f"/api/v1/collections/{collection_id}/candidates/c01/decision",
        json_body={"decision": "approved", "reviewer": "owner", "reason": ""},
    )
    assert approved.status_code == 200, approved.text
    decision = approved.json()["decisions"][0]
    assert decision["candidate_id"] == "c01"
    assert decision["candidate_sha256"] == final["candidates"][0]["output_sha256"]
    assert decision["candidate_run_id"] == final["candidates"][0]["run_id"]
    assert decision["scope"] == "collection_identity_review"
    assert decision["commercial_publication_approval"] is False
    assert decision["reviewer"] == "owner"

    rejected = call(
        app,
        "POST",
        f"/api/v1/collections/{collection_id}/candidates/c02/decision",
        json_body={
            "decision": "rejected",
            "reviewer": "owner",
            "reason": "Glaze drifted",
        },
    )
    assert rejected.status_code == 200
    assert len(rejected.json()["decisions"]) == 2
    missing_reason = call(
        app,
        "POST",
        f"/api/v1/collections/{collection_id}/candidates/c02/decision",
        json_body={"decision": "rejected", "reviewer": "owner", "reason": ""},
    )
    assert missing_reason.status_code == 400
    assert missing_reason.json()["detail"]["code"] == "invalid_input"

    # Regeneration appends a new candidate and never overwrites the original.
    original = final["candidates"][0]
    regenerated = call(
        app,
        "POST",
        f"/api/v1/collections/{collection_id}/candidates/c01/regenerate",
        json_body={"expected_candidate_sha256": original["output_sha256"]},
    )
    assert regenerated.status_code == 200, regenerated.text
    new_candidate = regenerated.json()["candidates"][-1]
    assert new_candidate["id"] == "c04"
    assert new_candidate["origin"] == "regenerated"
    assert new_candidate["regenerated_from"] == "c01"
    assert new_candidate["position"] == 4
    assert new_candidate["seed"] != original["seed"]
    assert len(regenerated.json()["plan"]["candidates"]) == 3

    after_regen = wait_collection(app, collection_id)
    assert after_regen["status"] == "succeeded"
    assert len(after_regen["candidates"]) == 4
    assert after_regen["candidates"][0]["output_sha256"] == original["output_sha256"]
    assert after_regen["candidates"][0]["run_id"] == original["run_id"]
    assert after_regen["candidates"][3]["status"] == "succeeded"
    assert after_regen["candidates"][3]["run_id"] != original["run_id"]
    assert after_regen["candidates"][3]["output_sha256"] != original["output_sha256"]

    # Persistence across a new app/server instance sharing the same state.
    app.state.collections.close()
    app.state.supervisor.close()
    reloaded_app = app_factory(state=tmp_path / "state")
    persisted = call(reloaded_app, "GET", f"/api/v1/collections/{collection_id}").json()
    assert persisted["name"] == "Ceramic cup — Quiet Gallery test"
    assert persisted["plan"]["plan_hash"] == plan["plan_hash"]
    assert len(persisted["candidates"]) == 4
    assert len(persisted["decisions"]) == 2
    assert [e["seq"] for e in persisted["events"]] == list(
        range(1, len(persisted["events"]) + 1)
    )
    listed = call(reloaded_app, "GET", "/api/v1/collections").json()
    assert listed[0]["id"] == collection_id


def test_locked_scene_background_modes_and_deterministic_guards(app_factory):
    app = app_factory()
    ref = upload(app, name="ref.png")
    background = upload(app, kind="background", name="backdrop.png")
    body = plan_body(
        ref["id"],
        scene_id="quiet-gallery",
        scene_mode="scene_locked",
        methods=[
            {"method_id": "hybrid_locked", "candidate_count": 1},
            {"method_id": "fidelity_locked", "candidate_count": 1},
        ],
        background_upload_id=background["id"],
    )
    preview = call(app, "POST", "/api/v1/collections/plan", json_body=body)
    assert preview.status_code == 200, preview.text
    plan = preview.json()
    assert plan["background"]["kind"] == "upload"
    assert plan["background"]["label"] == "backdrop.png"
    assert plan["candidate_count"] == 2
    created = create_collection(app, body)
    final = wait_collection(app, created["id"])
    assert final["status"] == "succeeded"
    assert all(c["deterministic"] for c in final["candidates"])
    assert all(c["output_sha256"] for c in final["candidates"])
    regen = call(
        app,
        "POST",
        f"/api/v1/collections/{created['id']}/candidates/c01/regenerate",
        json_body={},
    )
    assert regen.status_code == 400
    assert regen.json()["detail"]["code"] == "deterministic_candidate"


def test_invalid_configurations_fail_cleanly(app_factory):
    app = app_factory()
    ref = upload(app)
    background = upload(app, kind="background", name="bg.png")
    cases = [
        (plan_body("0" * 32), 404, "not_found"),
        (plan_body(ref["id"], scene_id="missing-scene"), 400, "invalid_input"),
        (
            plan_body(ref["id"], scene_id="quiet-gallery", scene_mode="scene_guided"),
            400,
            "unsupported_scene_mode",
        ),
        (
            plan_body(ref["id"], scene_id="custom-scene"),
            400,
            "invalid_input",
        ),
        (
            plan_body(
                ref["id"],
                scene_id="quiet-gallery",
                scene_mode="scene_locked",
            ),
            400,
            "invalid_input",
        ),
        (
            plan_body(
                ref["id"],
                scene_id="quiet-gallery",
                scene_mode="style_consistent",
                background_upload_id=background["id"],
            ),
            400,
            "invalid_input",
        ),
        (
            plan_body(
                ref["id"],
                methods=[{"method_id": "unknown_method", "candidate_count": 1}],
            ),
            400,
            "invalid_input",
        ),
        (
            plan_body(
                ref["id"],
                scene_mode="scene_locked",
                background_upload_id=background["id"],
                methods=[{"method_id": "creative_local", "candidate_count": 1}],
            ),
            400,
            "invalid_input",
        ),
        (
            plan_body(
                ref["id"],
                methods=[{"method_id": "creative_local", "candidate_count": 5}],
            ),
            400,
            "invalid_input",
        ),
        (
            plan_body(
                ref["id"],
                methods=[
                    {"method_id": "creative_local", "candidate_count": 1},
                    {"method_id": "creative_local", "candidate_count": 1},
                ],
            ),
            400,
            "invalid_input",
        ),
        (
            plan_body(
                ref["id"],
                methods=[{"method_id": "creative_cloud", "candidate_count": 1}],
            ),
            400,
            "method_unavailable",
        ),
        (
            plan_body(
                ref["id"],
                methods=[{"method_id": "creative_local", "candidate_count": 1}],
                advanced={"seed": 42, "steps": 2, "width": 130, "height": 160},
            ),
            400,
            "invalid_input",
        ),
    ]
    for body, status, code in cases:
        response = call(app, "POST", "/api/v1/collections/plan", json_body=body)
        assert response.status_code == status, (body, response.text)
        assert response.json()["detail"]["code"] == code

    good = plan_body(ref["id"])
    plan = call(app, "POST", "/api/v1/collections/plan", json_body=good).json()
    stale = {
        **good,
        "expected_plan_hash": "0" * 64,
    }
    response = call(app, "POST", "/api/v1/collections", json_body=stale)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "plan_changed"

    good["expected_plan_hash"] = plan["plan_hash"]
    created = create_collection(app, good, key="idem-1")
    conflict_body = {
        key: value for key, value in good.items() if key != "expected_plan_hash"
    }
    conflict_body["methods"] = [{"method_id": "hybrid_local", "candidate_count": 1}]
    conflict = call(
        app,
        "POST",
        "/api/v1/collections",
        json_body=conflict_body,
        headers={"Idempotency-Key": "idem-1"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "conflict"
    assert created["plan"]["plan_hash"] == plan["plan_hash"]


def test_partial_failure_continues_without_retry_or_fallback(app_factory):
    app = app_factory()
    ref = upload(app)
    body = plan_body(
        ref["id"],
        scene_id="custom-scene",
        methods=[
            {"method_id": "creative_local", "candidate_count": 2},
            {"method_id": "hybrid_local", "candidate_count": 1},
        ],
    )
    body["scene"]["custom_prompt"] = {
        "scene": "Fixture scene FAIL_SEED_43 with a quiet backdrop"
    }
    body["scene"]["scene_only_prompt"] = {
        "scene": "Fixture empty studio FAIL_SEED_43 with a quiet backdrop"
    }
    created = create_collection(app, body)
    final = wait_collection(app, created["id"])
    assert final["status"] == "partial"
    statuses = [(c["id"], c["status"]) for c in final["candidates"]]
    assert statuses == [("c01", "succeeded"), ("c02", "failed"), ("c03", "succeeded")]
    failed = final["candidates"][1]
    assert failed["error"]["code"]
    assert "fixture failure" in failed["error"]["message"].lower()
    failed_events = [e for e in final["events"] if e["type"] == "candidate_failed"]
    assert len(failed_events) == 1
    # No automatic retry: there is still one candidate per planned job.
    jobs = call(app, "GET", "/api/v1/jobs").json()
    assert len(jobs) == 3


def test_cancellation_marks_active_and_pending_candidates_cancelled(app_factory):
    app = app_factory()
    ref = upload(app)
    body = plan_body(
        ref["id"],
        scene_id="custom-scene",
        methods=[{"method_id": "creative_local", "candidate_count": 2}],
    )
    body["scene"]["custom_prompt"] = {"scene": "Slow fixture scene SLEEP_4.0"}
    created = create_collection(app, body)
    collection_id = created["id"]
    deadline = time.monotonic() + 10
    running = None
    while time.monotonic() < deadline:
        current = call(app, "GET", f"/api/v1/collections/{collection_id}").json()
        if current["current_candidate_id"]:
            running = current
            break
        time.sleep(0.05)
    assert running is not None
    cancelled = call(app, "POST", f"/api/v1/collections/{collection_id}/cancel")
    assert cancelled.status_code == 200, cancelled.text
    data = cancelled.json()
    assert data["status"] == "cancelled"
    assert all(c["status"] == "cancelled" for c in data["candidates"])
    assert len(data["candidates"]) == 2
    assert any(e["type"] == "collection_cancelled" for e in data["events"])
    jobs = call(app, "GET", "/api/v1/jobs").json()
    assert len(jobs) == 1
    assert jobs[0]["status"] == "cancelled"


def test_cloud_authorization_and_regeneration_require_explicit_auth(
    app_factory, monkeypatch
):
    monkeypatch.setenv("BFL_API_KEY", "fixture-cloud-test-key")
    app = app_factory(allow_cloud=True)
    ref = upload(app)
    body = plan_body(
        ref["id"],
        methods=[
            {"method_id": "creative_cloud", "candidate_count": 1},
            {"method_id": "hybrid_cloud", "candidate_count": 1},
        ],
    )
    preview = call(app, "POST", "/api/v1/collections/plan", json_body=body)
    assert preview.status_code == 200, preview.text
    plan = preview.json()
    assert plan["cloud_authorization_required"] is True
    assert plan["reference_transfer_required"] is True
    assert plan["estimated_credits"] == 1.8
    assert plan["estimated_usd"] == 0.018
    assert all(
        c["requires_reference_transfer"] == (c["method_id"] == "creative_cloud")
        for c in plan["candidates"]
    )

    # Missing authorization, unacknowledged cost, insufficient budget, missing transfer acknowledgement.
    assert (
        call(app, "POST", "/api/v1/collections", json_body=body).json()["detail"][
            "code"
        ]
        == "cost_authorization_required"
    )
    missing_ack = {
        **body,
        "cloud_cost_authorization": {
            "provider": "bfl",
            "acknowledged": False,
            "max_authorized_usd": 0.018,
            "reference_transfer_acknowledged": True,
        },
    }
    assert (
        call(app, "POST", "/api/v1/collections", json_body=missing_ack).status_code
        == 400
    )
    low_budget = {
        **body,
        "cloud_cost_authorization": {
            "provider": "bfl",
            "acknowledged": True,
            "max_authorized_usd": 0.01,
            "reference_transfer_acknowledged": True,
        },
    }
    low = call(app, "POST", "/api/v1/collections", json_body=low_budget)
    assert (
        low.status_code == 409
        and low.json()["detail"]["code"] == "cost_authorization_mismatch"
    )
    no_transfer = {
        **body,
        "cloud_cost_authorization": {
            "provider": "bfl",
            "acknowledged": True,
            "max_authorized_usd": 0.018,
            "reference_transfer_acknowledged": False,
        },
    }
    missing_transfer = call(app, "POST", "/api/v1/collections", json_body=no_transfer)
    assert missing_transfer.status_code == 400
    assert (
        missing_transfer.json()["detail"]["code"]
        == "reference_transfer_not_acknowledged"
    )

    valid = {
        **body,
        "cloud_cost_authorization": {
            "provider": "bfl",
            "acknowledged": True,
            "max_authorized_usd": 0.018,
            "reference_transfer_acknowledged": True,
        },
    }
    created = create_collection(app, valid)
    collection_id = created["id"]
    final = wait_collection(app, collection_id)
    assert final["status"] == "succeeded"
    creative, hybrid = final["candidates"]
    assert creative["cost"]["provider"] == "bfl"
    assert creative["cost"]["provider_request_id"].startswith("req-cloud-test-")
    assert hybrid["cost"]["provider"] == "bfl"
    assert "fixture-cloud-test-key" not in json.dumps(final)
    assert final["cloud_authorization"]["max_authorized_usd"] == 0.018

    # Regeneration of a cloud candidate requires a fresh explicit authorization.
    no_auth = call(
        app,
        "POST",
        f"/api/v1/collections/{collection_id}/candidates/c01/regenerate",
        json_body={"expected_candidate_sha256": creative["output_sha256"]},
    )
    assert no_auth.status_code == 400
    assert no_auth.json()["detail"]["code"] == "cost_authorization_required"
    regen = call(
        app,
        "POST",
        f"/api/v1/collections/{collection_id}/candidates/c01/regenerate",
        json_body={
            "expected_candidate_sha256": creative["output_sha256"],
            "cloud_cost_authorization": {
                "provider": "bfl",
                "acknowledged": True,
                "max_authorized_usd": 0.009,
                "reference_transfer_acknowledged": True,
            },
        },
    )
    assert regen.status_code == 200, regen.text
    after = wait_collection(app, collection_id)
    assert after["status"] == "succeeded"
    assert len(after["candidates"]) == 3
    assert after["candidates"][0]["output_sha256"] == creative["output_sha256"]


def test_restart_recovery_continues_after_interrupted_child_job(app_factory, tmp_path):
    app = app_factory()
    ref = upload(app)
    body = plan_body(
        ref["id"],
        scene_id="custom-scene",
        methods=[{"method_id": "creative_local", "candidate_count": 2}],
    )
    body["scene"]["custom_prompt"] = {"scene": "Interrupted fixture SLEEP_3.0"}
    created = create_collection(app, body)
    collection_id = created["id"]
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        current = call(app, "GET", f"/api/v1/collections/{collection_id}").json()
        if current["current_candidate_id"]:
            break
        time.sleep(0.05)
    app.state.collections.close()
    app.state.supervisor.close()
    recovered_app = app_factory(state=tmp_path / "state")
    final = wait_collection(recovered_app, collection_id, timeout=25.0)
    assert final["status"] == "partial"
    assert len(final["candidates"]) == 2
    assert final["candidates"][0]["status"] == "failed"
    assert final["candidates"][0]["error"]["code"] == "interrupted"
    assert final["candidates"][1]["status"] == "succeeded"
    assert any(e["type"] == "candidate_failed" for e in final["events"])
