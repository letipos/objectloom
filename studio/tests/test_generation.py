"""Offline Studio M5.2 tests using the injected deterministic worker fixture."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from PIL import Image

from objectloom.runstore import write_json_atomic
from objectloom.studio import uploads as uploads_module
from objectloom.studio.api import create_app
from objectloom.studio.jobs import JobSupervisor, build_job_spec, worker_environment
from objectloom.studio.models import GenerationRequest
from objectloom.studio.uploads import UploadStore

PLUGIN = Path(__file__).parent / "fake_worker_plugin.py"


def png_bytes(width: int = 64, height: int = 64, color=(220, 220, 220), mode="RGB"):
    buf = BytesIO()
    Image.new(mode, (width, height), color).save(buf, format="PNG")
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
    client=("127.0.0.1", 123),
):
    async def fetch():
        transport = httpx.ASGITransport(app=app, client=client)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as c:
            return await c.request(
                method,
                path,
                json=json_body,
                content=content,
                headers=headers,
                params=params,
            )

    return asyncio.run(fetch())


@pytest.fixture
def app(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    return create_app(
        runs,
        worker_plugin=PLUGIN,
        state_root=tmp_path / "state",
        job_timeout_seconds=10.0,
        max_queue=4,
    )


def upload(app, kind: str, filename: str, data: bytes | None = None):
    response = call(
        app,
        "POST",
        "/api/v1/uploads",
        params={"kind": kind, "filename": filename},
        content=data if data is not None else png_bytes(),
        headers={"Content-Type": "application/octet-stream"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def wait_job(app, job_id: str, timeout: float = 15.0):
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


def submit(app, body: dict, key: str | None = None):
    headers = {"Idempotency-Key": key} if key else None
    return call(app, "POST", "/api/v1/generations", json_body=body, headers=headers)


def creative_body(refs: list[str], prompt: str = "Test studio scene"):
    return {
        "mode": "creative",
        "reference_upload_ids": refs,
        "brief": {"scene": prompt},
        "backend": "local",
        "seed": 7,
        "steps": 4,
        "width": 64,
        "height": 64,
    }


# ----- catalog labels, historical backgrounds, security ---------------------


def _write_generation_run(root: Path, name: str, manifest: dict, images: list[str]):
    run = root / name
    run.mkdir()
    artifacts = {}
    for key in images:
        path = run / f"{key}.png"
        if key.startswith("mask") or key == "shadow_mask":
            Image.new("L", (8, 8), 255).save(path)
        else:
            digest = hashlib.sha256(f"{name}:{key}".encode()).digest()
            Image.new("RGB", (8, 8), tuple(digest[:3])).save(path)
        artifacts[key] = {
            "path": path.name,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
    manifest = {"artifacts": artifacts, **manifest}
    (run / "manifest.json").write_text(json.dumps(manifest))
    return run


def test_historical_labels_and_eligible_backgrounds(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    _write_generation_run(
        runs,
        "20261219T000001Z-aaaa1111-creative",
        {
            "kind": "creative",
            "technical_status": "succeeded",
            "backend": {"name": "local"},
            "inputs": {"reference": {"file_name": "cup.jpg"}},
        },
        ["reference", "output"],
    )
    _write_generation_run(
        runs,
        "20261219T000002Z-bbbb2222-creative",
        {
            "kind": "creative",
            "technical_status": "succeeded",
            "backend": {"name": "cloud"},
            "inputs": {"reference": {"file_name": "cup.jpg"}},
        },
        ["reference", "output"],
    )
    _write_generation_run(
        runs,
        "20261219T000003Z-cccc3333-creative",
        {
            "kind": "creative",
            "technical_status": "succeeded",
            "backend": {"name": "cloud"},
            "inputs": {},
        },
        ["output"],
    )
    _write_generation_run(
        runs,
        "20261219T000004Z-dddd4444-hybrid",
        {
            "kind": "hybrid",
            "technical_status": "succeeded",
            "background_source": {"kind": "supplied"},
            "shadow": {"enabled": True},
        },
        ["reference", "background", "output"],
    )
    _write_generation_run(
        runs,
        "20261219T000005Z-eeee5555-hybrid",
        {
            "kind": "hybrid",
            "technical_status": "succeeded",
            "background_source": {
                "kind": "generated",
                "backend": "local",
                "creative_run_id": "20261219T000003Z-cccc3333-creative",
            },
            "shadow": {"enabled": False},
        },
        ["reference", "background", "output"],
    )
    _write_generation_run(
        runs,
        "20261219T000006Z-ffff6666-fidelity",
        {"kind": "fidelity", "technical_status": "succeeded"},
        ["reference", "background", "output"],
    )
    app = create_app(runs, state_root=tmp_path / "state")
    runs_data = {r["id"]: r for r in call(app, "GET", "/api/v1/runs").json()}
    assert (
        runs_data["20261219T000001Z-aaaa1111-creative"]["title"]
        == "Reference edit · MFLUX Local"
    )
    assert (
        runs_data["20261219T000002Z-bbbb2222-creative"]["title"]
        == "Reference edit · BFL Cloud"
    )
    assert (
        runs_data["20261219T000003Z-cccc3333-creative"]["title"]
        == "Empty scene · BFL Cloud"
    )
    assert (
        runs_data["20261219T000004Z-dddd4444-hybrid"]["title"]
        == "Contact shadow · Supplied background · Composition: Local CPU"
    )
    generated = runs_data["20261219T000005Z-eeee5555-hybrid"]
    assert (
        generated["title"]
        == "Shadow-free composite · Scene: MFLUX Local · Composition: Local CPU"
    )
    assert generated["background_run_id"] == "20261219T000003Z-cccc3333-creative"
    assert (
        runs_data["20261219T000006Z-ffff6666-fidelity"]["title"]
        == "Pixel-preserving composite · Supplied background"
    )
    options = call(app, "GET", "/api/v1/backgrounds").json()
    keys = {(o["run_id"], o["artifact_key"]) for o in options}
    assert ("20261219T000003Z-cccc3333-creative", "output") in keys
    assert ("20261219T000001Z-aaaa1111-creative", "output") not in keys
    assert ("20261219T000004Z-dddd4444-hybrid", "background") in keys
    assert ("20261219T000006Z-ffff6666-fidelity", "background") in keys


def test_capabilities_describe_contracts_and_disabled_cloud(app):
    caps = call(app, "GET", "/api/v1/capabilities").json()
    assert caps["modes"] == ["fidelity", "creative", "hybrid"]
    backends = {b["id"]: b for b in caps["backends"]}
    assert backends["local"]["enabled"] is True
    assert "q8" in backends["local"]["supported_quantizations"]
    assert backends["local"]["requires_dimensions_multiple_of"] == 16
    assert backends["cloud"]["enabled"] is False
    assert "disabled" in backends["cloud"]["reason"].lower()
    assert caps["max_upload_bytes"] == uploads_module.MAX_UPLOAD_BYTES


def test_upload_limits_containment_and_safe_serving(app, monkeypatch):
    good = upload(app, "reference", "../../my product.png")
    assert good["display_name"] == "my product.png"
    assert good["width"] == 64 and good["height"] == 64
    image = call(app, "GET", f"/api/v1/uploads/{good['id']}")
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"
    assert call(app, "GET", "/api/v1/uploads/not-an-id").status_code == 404
    assert (
        call(
            app,
            "POST",
            "/api/v1/uploads",
            params={"kind": "reference"},
            content=b"nope",
        ).status_code
        == 400
    )
    bad_image = call(
        app,
        "POST",
        "/api/v1/uploads",
        params={"kind": "reference", "filename": "x.png"},
        content=png_bytes(mode="RGBA", color=(1, 2, 3, 255)),
    )
    assert bad_image.status_code == 400
    monkeypatch.setattr(uploads_module, "MAX_UPLOAD_BYTES", 40)
    too_big = call(
        app,
        "POST",
        "/api/v1/uploads",
        params={"kind": "reference"},
        content=png_bytes(128, 128),
    )
    assert too_big.status_code == 413
    # Symlinked upload data is never served.
    state_file = next((Path(app.state.supervisor.state_root) / "uploads").glob("*.png"))
    state_file.unlink()
    state_file.symlink_to(Path(app.state.supervisor.runs_root) / "nothing")
    assert call(app, "GET", f"/api/v1/uploads/{good['id']}").status_code == 404


def test_loopback_and_origin_restrictions(app):
    denied = call(
        app,
        "GET",
        "/api/v1/runs",
        client=("10.0.0.5", 5000),
    )
    assert denied.status_code == 403
    assert denied.json()["detail"]["code"] == "loopback_required"
    cross = call(
        app,
        "POST",
        "/api/v1/generations",
        json_body={"mode": "creative"},
        headers={"Origin": "http://evil.example"},
    )
    assert cross.status_code == 403
    assert cross.json()["detail"]["code"] == "origin_rejected"
    assert call(
        app, "GET", "/api/v1/runs/..%2F..%2Fetc/artifacts/output"
    ).status_code in (
        404,
        422,
    )
    assert call(app, "GET", "/api/v1/runs/abc/artifacts/..%2Fmanifest").status_code in (
        404,
        422,
    )


def test_worker_environment_is_isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("BFL_API_KEY", "top-secret-test-key")
    monkeypatch.setenv("UNRELATED_SECRET_TOKEN", "also-secret")
    env = worker_environment(state_root=tmp_path, worker_plugin=PLUGIN)
    assert "BFL_API_KEY" not in env
    assert "UNRELATED_SECRET_TOKEN" not in env
    assert env["HF_HUB_OFFLINE"] == "1"
    assert env["TRANSFORMERS_OFFLINE"] == "1"
    assert env["OBJECTLOOM_STUDIO_WORKER_PLUGIN"] == str(PLUGIN.resolve())


# ----- generation modes ----------------------------------------------------


def test_creative_generation_end_to_end_with_env_isolation(app, monkeypatch):
    monkeypatch.setenv("BFL_API_KEY", "top-secret-test-key")
    ref = upload(app, "reference", "cup.png")
    response = submit(
        app,
        creative_body([ref["id"]], "Minimalist studio podium"),
        key="creative-success-1",
    )
    assert response.status_code == 201
    job = wait_job(app, response.json()["id"])
    assert job["status"] == "succeeded", job
    assert job["elapsed_seconds"] is not None and job["elapsed_seconds"] >= 0
    assert job["summary"]["prompt"] == "Minimalist studio podium."
    assert job["background_run_id"] is None
    run = next(
        r for r in call(app, "GET", "/api/v1/runs").json() if r["id"] == job["run_id"]
    )
    assert run["status"] == "succeeded"
    assert run["kind"] == "creative"
    assert run["title"] == "Reference edit · MFLUX Local"
    assert run["artifacts"]
    output = call(app, "GET", f"/api/v1/runs/{job['run_id']}/artifacts/output")
    assert output.status_code == 200 and output.content[:8] == b"\x89PNG\r\n\x1a\n"
    manifest = json.loads(
        (
            Path(app.state.supervisor.runs_root) / job["run_id"] / "manifest.json"
        ).read_text()
    )
    metadata = manifest["backend"]["metadata"]
    assert metadata["test_fixture"] is True
    assert metadata["bfl_key_present"] is False
    assert metadata["hf_offline"] == "1"
    assert metadata["reference_count"] == 1
    assert "top-secret-test-key" not in json.dumps(manifest)


def test_fidelity_generation_preserves_history_and_opaque_pixels(app, tmp_path):
    runs_root = Path(app.state.supervisor.runs_root)
    historical = _write_generation_run(
        runs_root,
        "20261219T000010Z-11112222-fidelity",
        {"kind": "fidelity", "technical_status": "succeeded"},
        ["reference", "background", "output"],
    )
    historical_hashes = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in historical.iterdir()
        if p.is_file()
    }
    ref = upload(app, "reference", "cup.png", png_bytes(64, 64, (200, 30, 40)))
    bg = upload(app, "background", "wall.png", png_bytes(64, 64, (10, 200, 30)))
    response = submit(
        app,
        {
            "mode": "fidelity",
            "reference_upload_ids": [ref["id"]],
            "background_upload_id": bg["id"],
        },
    )
    assert response.status_code == 201, response.text
    job = wait_job(app, response.json()["id"])
    assert job["status"] == "succeeded", job
    manifest = json.loads((runs_root / job["run_id"] / "manifest.json").read_text())
    assert manifest["kind"] == "fidelity"
    assert manifest["preservation"]["invariant_satisfied"] is True
    assert manifest["preservation"]["opaque_rgb_mismatch_pixels"] == 0
    assert manifest["preservation"]["opaque_pixels"] > 0
    after = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in historical.iterdir()
        if p.is_file()
    }
    assert after == historical_hashes


def test_hybrid_supplied_background_and_shadow_controls(app):
    ref = upload(app, "reference", "cup.png")
    bg = upload(app, "background", "marble.png")
    response = submit(
        app,
        {
            "mode": "hybrid",
            "reference_upload_ids": [ref["id"]],
            "background_upload_id": bg["id"],
            "shadow": {
                "enabled": True,
                "opacity": 0.35,
                "offset_x": 2,
                "offset_y": 6,
                "spread": 0.8,
                "softness": 12.0,
            },
        },
    )
    assert response.status_code == 201, response.text
    job = wait_job(app, response.json()["id"])
    assert job["status"] == "succeeded", job
    assert job["background_run_id"] is None
    assert job["summary"]["shadow_enabled"] is True
    manifest_path = (
        Path(app.state.supervisor.runs_root) / job["run_id"] / "manifest.json"
    )
    manifest = json.loads(manifest_path.read_text())
    assert manifest["kind"] == "hybrid"
    assert manifest["background_source"]["kind"] == "supplied"
    assert manifest["shadow"]["enabled"] is True
    assert manifest["shadow"]["opacity"] == 0.35
    assert manifest["preservation"]["opaque_rgb_mismatch_pixels"] == 0
    assert manifest["preservation"]["opaque_pixels"] > 0
    run = next(
        r for r in call(app, "GET", "/api/v1/runs").json() if r["id"] == job["run_id"]
    )
    assert (
        run["title"] == "Contact shadow · Supplied background · Composition: Local CPU"
    )


def test_hybrid_historical_background_does_not_modify_source(app, tmp_path):
    runs_root = Path(app.state.supervisor.runs_root)
    source = _write_generation_run(
        runs_root,
        "20261219T000020Z-33334444-hybrid",
        {
            "kind": "hybrid",
            "technical_status": "succeeded",
            "background_source": {"kind": "supplied"},
        },
        ["reference", "background", "output"],
    )
    before = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in source.iterdir()
        if p.is_file()
    }
    ref = upload(app, "reference", "cup.png")
    response = submit(
        app,
        {
            "mode": "hybrid",
            "reference_upload_ids": [ref["id"]],
            "historical_background": {
                "run_id": source.name,
                "artifact_key": "background",
            },
            "shadow": {"enabled": False},
        },
    )
    assert response.status_code == 201, response.text
    job = wait_job(app, response.json()["id"])
    assert job["status"] == "succeeded", job
    assert job["summary"]["background"].startswith("Archive · ")
    manifest = json.loads((runs_root / job["run_id"] / "manifest.json").read_text())
    assert manifest["background_source"]["kind"] == "supplied"
    assert manifest["background_source"]["file_name"] == "background.png"
    after = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in source.iterdir()
        if p.is_file()
    }
    assert after == before
    bad = submit(
        app,
        {
            "mode": "hybrid",
            "reference_upload_ids": [ref["id"]],
            "historical_background": {
                "run_id": source.name,
                "artifact_key": "output",
            },
        },
    )
    assert bad.status_code == 400


def test_hybrid_generated_scene_records_parent_and_child_provenance(app):
    ref = upload(app, "reference", "cup.png")
    response = submit(
        app,
        {
            "mode": "hybrid",
            "reference_upload_ids": [ref["id"]],
            "scene_only_brief": {
                "scene": "Marble countertop",
                "lighting": "morning sun",
            },
            "backend": "local",
            "seed": 11,
            "steps": 4,
        },
    )
    assert response.status_code == 201, response.text
    job = wait_job(app, response.json()["id"])
    assert job["status"] == "succeeded", job
    assert job["run_id"] and job["background_run_id"]
    runs_root = Path(app.state.supervisor.runs_root)
    parent = json.loads((runs_root / job["run_id"] / "manifest.json").read_text())
    child = json.loads(
        (runs_root / job["background_run_id"] / "manifest.json").read_text()
    )
    assert parent["kind"] == "hybrid"
    assert parent["background_source"]["kind"] == "generated"
    assert parent["background_source"]["creative_run_id"] == job["background_run_id"]
    assert child["kind"] == "creative"
    assert child["inputs"] == {}
    catalog = {r["id"]: r for r in call(app, "GET", "/api/v1/runs").json()}
    assert catalog[job["run_id"]]["background_run_id"] == job["background_run_id"]
    assert catalog[job["background_run_id"]]["title"] == "Empty scene · MFLUX Local"
    assert (
        catalog[job["run_id"]]["title"]
        == "Contact shadow · Scene: MFLUX Local · Composition: Local CPU"
    )
    assert child["backend"]["metadata"]["bfl_key_present"] is False


# ----- job lifecycle and rejection paths -----------------------------------


def test_idempotent_submissions_and_parameter_conflicts(app):
    ref = upload(app, "reference", "cup.png")
    body = creative_body([ref["id"]], "Idempotent scene")
    first = submit(app, body, key="idem-key-1")
    assert first.status_code == 201
    second = submit(app, body, key="idem-key-1")
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    conflict = submit(
        app, creative_body([ref["id"]], "Different scene"), key="idem-key-1"
    )
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "conflict"
    job = wait_job(app, first.json()["id"])
    assert job["status"] == "succeeded"
    duplicate_after_done = submit(app, body, key="idem-key-1")
    assert duplicate_after_done.status_code == 200
    assert duplicate_after_done.json()["id"] == job["id"]
    assert (
        len(
            [
                r
                for r in call(app, "GET", "/api/v1/runs").json()
                if r["kind"] == "creative"
            ]
        )
        == 1
    )


def test_cloud_disabled_server_side_including_nested_hybrid(app):
    ref = upload(app, "reference", "cup.png")
    creative = submit(app, {**creative_body([ref["id"]]), "backend": "cloud"})
    assert creative.status_code == 403
    assert creative.json()["detail"]["code"] == "cloud_disabled"
    hybrid = submit(
        app,
        {
            "mode": "hybrid",
            "reference_upload_ids": [ref["id"]],
            "brief": {"scene": "Cloud scene"},
            "backend": "cloud",
        },
    )
    assert hybrid.status_code == 403
    assert hybrid.json()["detail"]["code"] == "cloud_disabled"
    # Historical cloud runs stay visible, browsable and servable.
    runs_root = Path(app.state.supervisor.runs_root)
    _write_generation_run(
        runs_root,
        "20261219T000030Z-55556666-creative",
        {
            "kind": "creative",
            "technical_status": "succeeded",
            "backend": {"name": "cloud", "actual_model": "flux-3-image-klein"},
            "inputs": {"reference": {"file_name": "cup.png"}},
        },
        ["reference", "output"],
    )
    cloud_runs = {r["id"]: r for r in call(app, "GET", "/api/v1/runs").json()}
    assert (
        cloud_runs["20261219T000030Z-55556666-creative"]["title"]
        == "Reference edit · BFL Cloud"
    )
    assert (
        call(
            app,
            "GET",
            "/api/v1/runs/20261219T000030Z-55556666-creative/artifacts/output",
        ).status_code
        == 200
    )


def test_invalid_parameters_are_rejected_cleanly(app):
    ref = upload(app, "reference", "cup.png")
    assert (
        submit(
            app, {"mode": "fidelity", "reference_upload_ids": [ref["id"]]}
        ).status_code
        == 400
    )
    assert submit(app, {**creative_body([ref["id"]]), "width": 70}).status_code == 400
    assert submit(app, {**creative_body([ref["id"]]), "steps": 0}).status_code == 422
    assert (
        submit(
            app,
            {
                **creative_body([ref["id"]]),
                "model": "mflux-community/flux-3-image-klein-mflux-q4",
                "quantization": "q8",
            },
        ).status_code
        == 400
    )
    assert (
        submit(
            app,
            {
                "mode": "hybrid",
                "reference_upload_ids": [ref["id"]],
                "brief": {"scene": "x"},
                "background_upload_id": upload(app, "background", "b.png")["id"],
            },
        ).status_code
        == 400
    )
    assert (
        submit(
            app,
            {
                "mode": "hybrid",
                "reference_upload_ids": [ref["id"]],
                "scene_only_brief": {"scene": "x"},
                "shadow": {"enabled": True, "opacity": 2.0},
            },
        ).status_code
        == 422
    )
    too_many = upload(app, "reference", "b.png")
    assert (
        submit(
            app,
            {
                "mode": "fidelity",
                "reference_upload_ids": [ref["id"], too_many["id"]],
                "background_upload_id": upload(app, "background", "c.png")["id"],
            },
        ).status_code
        == 400
    )
    # Background kind cannot be used as a reference.
    wrong_kind = submit(
        app,
        creative_body([upload(app, "background", "wrong.png")["id"]]),
    )
    assert wrong_kind.status_code == 400


def test_bounded_queue_one_active_job_and_cancellation(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    app = create_app(
        runs,
        worker_plugin=PLUGIN,
        state_root=tmp_path / "state",
        max_queue=1,
        job_timeout_seconds=20.0,
    )
    ref = upload(app, "reference", "cup.png")
    first = submit(app, creative_body([ref["id"]], "SLOW SLEEP_3.0 one"))
    assert first.status_code == 201
    first_id = first.json()["id"]
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if call(app, "GET", f"/api/v1/jobs/{first_id}").json()["status"] == "running":
            break
        time.sleep(0.05)
    second = submit(app, creative_body([ref["id"]], "SLOW SLEEP_3.0 two"))
    assert second.status_code == 201
    second_id = second.json()["id"]
    queued = call(app, "GET", f"/api/v1/jobs/{second_id}").json()
    assert queued["status"] == "queued"
    assert queued["queue_position"] == 1
    assert queued["elapsed_seconds"] is None
    third = submit(app, creative_body([ref["id"]], "third"))
    assert third.status_code == 429
    assert third.json()["detail"]["code"] == "queue_full"
    # Cancel queued before active cancellation.
    cancelled_queued = call(app, "POST", f"/api/v1/jobs/{second_id}/cancel").json()
    assert cancelled_queued["status"] == "cancelled"
    assert cancelled_queued["error"]["code"] == "cancelled"
    cancelled_running = call(app, "POST", f"/api/v1/jobs/{first_id}/cancel").json()
    assert cancelled_running["status"] == "cancelled"
    assert cancelled_running["elapsed_seconds"] is not None
    assert "progress" not in cancelled_running
    final = wait_job(app, first_id, timeout=3)
    assert final["status"] == "cancelled"
    assert (
        call(app, "POST", f"/api/v1/jobs/{first_id}/cancel").json()["status"]
        == "cancelled"
    )


def test_failed_worker_engine_failure_and_crash(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    app = create_app(
        runs,
        worker_plugin=PLUGIN,
        state_root=tmp_path / "state",
        job_timeout_seconds=10.0,
    )
    ref = upload(app, "reference", "cup.png")
    failed = submit(app, creative_body([ref["id"]], "FAIL_TEST scene"))
    assert failed.status_code == 201
    job = wait_job(app, failed.json()["id"])
    assert job["status"] == "failed"
    assert job["error"]["code"] == "backend_error"
    assert job["error"]["message"] == "Test backend fixture failure."
    assert job["run_id"]
    manifest = json.loads((runs / job["run_id"] / "manifest.json").read_text())
    assert manifest["technical_status"] == "failed"
    crash = submit(app, creative_body([ref["id"]], "CRASH_TEST scene"))
    assert crash.status_code == 201
    crashed = wait_job(app, crash.json()["id"])
    assert crashed["status"] == "failed"
    assert crashed["error"]["code"] == "worker_failed"
    assert "exit code 3" in crashed["error"]["message"]
    assert str(tmp_path) not in crashed["error"]["message"]
    # Queue remains usable after a failed worker and logs are not served.
    ok = submit(app, creative_body([ref["id"]], "Recovered scene"))
    assert ok.status_code == 201
    assert wait_job(app, ok.json()["id"])["status"] == "succeeded"
    assert call(app, "GET", f"/api/v1/jobs/{crash.json()['id']}/log").status_code == 404


def test_timeout_handling(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    app = create_app(
        runs,
        worker_plugin=PLUGIN,
        state_root=tmp_path / "state",
        job_timeout_seconds=0.3,
    )
    ref = upload(app, "reference", "cup.png")
    response = submit(app, creative_body([ref["id"]], "SLOW SLEEP_4.0 timeout"))
    assert response.status_code == 201
    job = wait_job(app, response.json()["id"], timeout=8)
    assert job["status"] == "failed"
    assert job["error"]["code"] == "timeout"
    assert "time limit" in job["error"]["message"]
    assert str(tmp_path) not in job["error"]["message"]


def test_recovery_after_process_interruption(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    state = tmp_path / "state"
    jobs = state / "jobs"
    jobs.mkdir(parents=True)
    stale_id = "a" * 32
    record = {
        "id": stale_id,
        "status": "running",
        "mode": "creative",
        "created_at": "2026-01-01T00:00:00+00:00",
        "started_at": "2026-01-01T00:00:01+00:00",
        "finished_at": None,
        "run_id": None,
        "background_run_id": None,
        "error": None,
        "pid": 999999,
        "cancel_requested": False,
        "summary": {
            "mode": "creative",
            "reference_names": [],
        },
    }
    (jobs / f"{stale_id}.json").write_text(json.dumps(record))
    app = create_app(
        runs,
        worker_plugin=PLUGIN,
        state_root=state,
        job_timeout_seconds=5.0,
    )
    recovered = call(app, "GET", f"/api/v1/jobs/{stale_id}").json()
    assert recovered["status"] == "failed"
    assert recovered["error"]["code"] == "interrupted"
    assert recovered["elapsed_seconds"] is not None


def test_supervisor_can_be_closed_cleanly(tmp_path):
    supervisor = JobSupervisor(tmp_path / "runs", tmp_path / "state")
    try:
        assert not (tmp_path / "state").exists()
        assert supervisor.list_jobs() == []
        assert supervisor.state_root.exists()
    finally:
        supervisor.close()


def test_queued_job_resumes_after_process_restart(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    state = tmp_path / "state"
    store = UploadStore(state)
    info = store.save("reference", "cup.png", png_bytes())
    request = GenerationRequest(
        mode="creative",
        reference_upload_ids=[info.id],
        brief={"scene": "Recovered queued scene"},
        backend="local",
        seed=3,
        steps=2,
        width=64,
        height=64,
    )
    job_id = "b" * 32
    work_dir = state / "work" / job_id
    work_dir.mkdir(parents=True)
    spec, summary = build_job_spec(
        request, store, runs.resolve(), work_dir, job_id, fixture_mode=True
    )
    write_json_atomic(work_dir / "request.json", spec)
    jobs = state / "jobs"
    jobs.mkdir(parents=True, exist_ok=True)
    write_json_atomic(
        jobs / f"{job_id}.json",
        {
            "id": job_id,
            "status": "queued",
            "mode": "creative",
            "created_at": "2026-01-01T00:00:00+00:00",
            "started_at": None,
            "finished_at": None,
            "run_id": None,
            "background_run_id": None,
            "error": None,
            "pid": None,
            "cancel_requested": False,
            "summary": summary.model_dump(mode="json"),
        },
    )
    app = create_app(
        runs,
        worker_plugin=PLUGIN,
        state_root=state,
        job_timeout_seconds=10.0,
    )
    job = wait_job(app, job_id)
    assert job["status"] == "succeeded", job
    assert job["run_id"]
    manifest = json.loads((runs / job["run_id"] / "manifest.json").read_text())
    assert manifest["technical_status"] == "succeeded"


# ----- M5.3 targeted review regressions -----------------------------------


def test_historical_background_origin_and_composition_provenance(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    cloud_scene = _write_generation_run(
        runs,
        "20261219T000100Z-aaaa0001-creative",
        {
            "kind": "creative",
            "technical_status": "succeeded",
            "backend": {"name": "cloud"},
            "inputs": {},
        },
        ["output"],
    )
    cloud_sha = hashlib.sha256((cloud_scene / "output.png").read_bytes()).hexdigest()
    fidelity = _write_generation_run(
        runs,
        "20261219T000101Z-bbbb0002-fidelity",
        {"kind": "fidelity", "technical_status": "succeeded"},
        ["reference", "background", "output"],
    )
    fidelity_bg_sha = hashlib.sha256(
        (fidelity / "background.png").read_bytes()
    ).hexdigest()
    c1 = _write_generation_run(
        runs,
        "20261219T000102Z-cccc0003-hybrid",
        {
            "kind": "hybrid",
            "technical_status": "succeeded",
            "background_source": {
                "kind": "supplied",
                "file_name": "output.png",
                "sha256": cloud_sha,
            },
            "inputs": {"background": {"sha256": cloud_sha}},
            "shadow": {"enabled": False},
        },
        ["reference", "background", "output"],
    )
    c2 = _write_generation_run(
        runs,
        "20261219T000103Z-dddd0004-hybrid",
        {
            "kind": "hybrid",
            "technical_status": "succeeded",
            "background_source": {
                "kind": "supplied",
                "file_name": "output.png",
                "sha256": cloud_sha,
            },
            "inputs": {"background": {"sha256": cloud_sha}},
            "shadow": {"enabled": True},
        },
        ["reference", "background", "output"],
    )
    _write_generation_run(
        runs,
        "20261219T000104Z-eeee0005-hybrid",
        {
            "kind": "hybrid",
            "technical_status": "succeeded",
            "background_source": {
                "kind": "supplied",
                "file_name": "background.png",
                "sha256": fidelity_bg_sha,
            },
            "inputs": {"background": {"sha256": fidelity_bg_sha}},
            "shadow": {"enabled": True},
        },
        ["reference", "background", "output"],
    )
    app = create_app(runs, state_root=tmp_path / "state")
    items = {r["id"]: r for r in call(app, "GET", "/api/v1/runs").json()}
    for run_id, operation in (
        (c1.name, "Shadow-free composite"),
        (c2.name, "Contact shadow"),
    ):
        run = items[run_id]
        assert run["title"] == (
            f"{operation} · Background scene: BFL Cloud · Composition: Local CPU"
        )
        assert run["composition_backend"] == "Local CPU"
        assert run["scene_backend"] == "BFL Cloud"
        assert run["background_origin_run_id"] == cloud_scene.name
        assert run["background_run_id"] is None
    hybrid_fidelity = items["20261219T000104Z-eeee0005-hybrid"]
    assert hybrid_fidelity["title"] == (
        "Contact shadow · Background: Fidelity · Composition: Local CPU"
    )
    assert hybrid_fidelity["scene_backend"] == "Fidelity"
    assert hybrid_fidelity["background_origin_run_id"] == fidelity.name
    options = {o["run_id"]: o for o in call(app, "GET", "/api/v1/backgrounds").json()}
    assert "BFL Cloud" in options[c2.name]["label"]
    assert "Composition: Local CPU" in options[c2.name]["label"]


def test_capability_limits_and_bf16_marked_unverified(app):
    caps = call(app, "GET", "/api/v1/capabilities").json()
    assert caps["max_upload_bytes"] == 25 * 1024 * 1024
    assert caps["max_image_pixels"] == 12_000_000
    assert caps["max_source_image_pixels"] == 64_000_000
    assert caps["fixture_mode"] is True
    assert caps["max_job_input_bytes"] == 100 * 1024 * 1024
    assert caps["max_job_input_pixels"] == 48_000_000
    local = next(b for b in caps["backends"] if b["id"] == "local")
    assert local["default_quantization"] == "q8"
    assert local["default_model"].endswith("-q8")
    assert "q8" in local["verified_quantizations"]
    assert "bf16" in local["unverified_quantizations"]
    assert "bf16" not in local["verified_quantizations"]


def test_aggregate_input_limits_are_enforced(tmp_path, monkeypatch):
    runs = tmp_path / "runs"
    runs.mkdir()
    app = create_app(
        runs,
        worker_plugin=PLUGIN,
        state_root=tmp_path / "state",
        job_timeout_seconds=10.0,
    )
    refs = [upload(app, "reference", f"ref-{i}.png") for i in range(2)]
    from objectloom.studio import jobs as jobs_module

    monkeypatch.setattr(jobs_module, "MAX_JOB_INPUT_PIXELS", 4096)
    too_many_pixels = submit(
        app,
        {
            "mode": "creative",
            "reference_upload_ids": [r["id"] for r in refs],
            "brief": {"scene": "x"},
            "backend": "local",
        },
    )
    assert too_many_pixels.status_code == 413
    assert too_many_pixels.json()["detail"]["code"] == "input_limit_exceeded"
    monkeypatch.setattr(jobs_module, "MAX_JOB_INPUT_PIXELS", 48_000_000)
    monkeypatch.setattr(jobs_module, "MAX_JOB_INPUT_BYTES", 200)
    too_many_bytes = submit(
        app,
        {
            "mode": "creative",
            "reference_upload_ids": [r["id"] for r in refs],
            "brief": {"scene": "x"},
            "backend": "local",
        },
    )
    assert too_many_bytes.status_code == 413
    assert too_many_bytes.json()["detail"]["code"] == "input_limit_exceeded"


def test_pixel_limit_and_webp_validation(tmp_path, monkeypatch):
    runs = tmp_path / "runs"
    runs.mkdir()
    app = create_app(
        runs,
        worker_plugin=PLUGIN,
        state_root=tmp_path / "state",
        job_timeout_seconds=10.0,
    )

    def webp_bytes(mode="RGB", animated=False):
        buf = BytesIO()
        if animated:
            frames = [Image.new("RGB", (32, 32), (i * 40, 80, 120)) for i in range(2)]
            frames[0].save(buf, format="WEBP", save_all=True, append_images=frames[1:])
        else:
            Image.new(
                mode, (32, 32), (20, 120, 200) if mode == "RGB" else (1, 2, 3, 128)
            ).save(buf, format="WEBP")
        return buf.getvalue()

    ref = upload(app, "reference", "reference.webp", webp_bytes())
    bg = upload(app, "background", "background.webp", webp_bytes())
    assert ref["media_type"] == "image/webp"
    served = call(app, "GET", f"/api/v1/uploads/{ref['id']}")
    assert served.status_code == 200
    assert served.headers["content-type"] == "image/webp"
    response = submit(
        app,
        {
            "mode": "fidelity",
            "reference_upload_ids": [ref["id"]],
            "background_upload_id": bg["id"],
        },
    )
    assert response.status_code == 201, response.text
    job = wait_job(app, response.json()["id"])
    assert job["status"] == "succeeded", job
    manifest = json.loads((runs / job["run_id"] / "manifest.json").read_text())
    assert manifest["inputs"]["reference"]["original_mode"] == "RGB"
    assert manifest["inputs"]["reference"]["normalized_size"] == [32, 32]
    alpha = call(
        app,
        "POST",
        "/api/v1/uploads",
        params={"kind": "reference", "filename": "alpha.webp"},
        content=webp_bytes("RGBA"),
    )
    assert alpha.status_code == 400
    animated = call(
        app,
        "POST",
        "/api/v1/uploads",
        params={"kind": "reference", "filename": "animated.webp"},
        content=webp_bytes(animated=True),
    )
    assert animated.status_code == 400
    monkeypatch.setattr(uploads_module, "MAX_IMAGE_PIXELS", 1000)
    over_pixels = call(
        app,
        "POST",
        "/api/v1/uploads",
        params={"kind": "reference", "filename": "big.png"},
        content=png_bytes(64, 64),
    )
    assert over_pixels.status_code == 201
    normalized = over_pixels.json()
    assert normalized["original_width"] == 64
    assert normalized["original_height"] == 64
    assert normalized["normalized_width"] * normalized["normalized_height"] <= 1000
    assert normalized["normalization"]["resized"] is True
    assert normalized["original_sha256"] != normalized["normalized_sha256"]


def test_test_worker_plugin_requires_explicit_test_ack(monkeypatch, tmp_path):
    from objectloom.studio import worker as worker_module

    monkeypatch.setenv("OBJECTLOOM_STUDIO_WORKER_PLUGIN", str(PLUGIN.resolve()))
    monkeypatch.delenv("OBJECTLOOM_STUDIO_TEST_WORKER", raising=False)
    assert worker_module._load_plugin() is None
    env = worker_environment(
        state_root=tmp_path,
        worker_plugin=None,
    )
    assert "OBJECTLOOM_STUDIO_WORKER_PLUGIN" not in env
    assert "OBJECTLOOM_STUDIO_TEST_WORKER" not in env
    test_env = worker_environment(state_root=tmp_path, worker_plugin=PLUGIN)
    assert test_env["OBJECTLOOM_STUDIO_TEST_WORKER"] == "1"
    assert test_env["OBJECTLOOM_STUDIO_WORKER_PLUGIN"] == str(PLUGIN.resolve())
    monkeypatch.setenv("OBJECTLOOM_STUDIO_TEST_WORKER", "1")
    assert worker_module._load_plugin() is not None
    plain = create_app(tmp_path / "runs", state_root=tmp_path / "plain-state")
    try:
        assert plain.state.supervisor.worker_plugin is None
    finally:
        plain.state.supervisor.close()


def test_multiple_server_instances_share_ownership_and_queue(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    state = tmp_path / "state"
    app1 = create_app(
        runs,
        worker_plugin=PLUGIN,
        state_root=state,
        max_queue=1,
        job_timeout_seconds=20.0,
    )
    app2 = create_app(
        runs,
        worker_plugin=PLUGIN,
        state_root=state,
        max_queue=1,
        job_timeout_seconds=20.0,
    )
    try:
        call(app1, "GET", "/api/v1/jobs")
        call(app2, "GET", "/api/v1/jobs")
        assert app1.state.supervisor._owner is True
        assert app2.state.supervisor._owner is False
        ref = upload(app1, "reference", "cup.png")
        body1 = creative_body([ref["id"]], "Instance one SLEEP_0.8")
        first = submit(app1, body1, key="multi-key")
        assert first.status_code == 201
        first_id = first.json()["id"]
        duplicate = submit(app2, body1, key="multi-key")
        assert duplicate.status_code == 200
        assert duplicate.json()["id"] == first_id
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if (
                call(app2, "GET", f"/api/v1/jobs/{first_id}").json()["status"]
                == "running"
            ):
                break
            time.sleep(0.05)
        second = submit(
            app2,
            creative_body([ref["id"]], "Instance two SLEEP_0.8"),
            key="multi-key-2",
        )
        assert second.status_code == 201
        second_id = second.json()["id"]
        assert (
            call(app1, "GET", f"/api/v1/jobs/{second_id}").json()["status"] == "queued"
        )
        third = submit(
            app2,
            creative_body([ref["id"]], "Queue overflow"),
            key="multi-key-3",
        )
        assert third.status_code == 429
        job1 = wait_job(app1, first_id, timeout=15)
        job2 = wait_job(app2, second_id, timeout=15)
        assert job1["status"] == "succeeded", job1
        assert job2["status"] == "succeeded", job2
        assert job1["finished_at"] <= job2["started_at"]
        assert job1["elapsed_seconds"] >= 0.7
        assert job2["elapsed_seconds"] >= 0.7
        # Failover: closing the owner releases the lock so the standby takes over.
        call(app1, "GET", "/api/v1/jobs")
        app1.state.supervisor.close()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if app2.state.supervisor._owner:
                break
            time.sleep(0.05)
        assert app2.state.supervisor._owner is True
        third_job = submit(
            app2,
            creative_body([ref["id"]], "After failover"),
            key="multi-key-4",
        )
        assert third_job.status_code == 201
        assert wait_job(app2, third_job.json()["id"])["status"] == "succeeded"
    finally:
        app1.state.supervisor.close()
        app2.state.supervisor.close()


def test_process_interruption_kills_orphaned_worker_and_descendants(tmp_path):
    import subprocess
    import sys

    runs = tmp_path / "runs"
    runs.mkdir()
    state = tmp_path / "state"
    store = UploadStore(state)
    info = store.save("reference", "cup.png", png_bytes())
    script = (
        "import sys, time\n"
        "from pathlib import Path\n"
        "from objectloom.studio.jobs import JobSupervisor\n"
        "from objectloom.studio.models import GenerationRequest\n"
        "runs, state, uid, plugin = sys.argv[1:5]\n"
        "sup = JobSupervisor(Path(runs), Path(state), "
        "worker_plugin=Path(plugin), timeout_seconds=60.0)\n"
        "sup.ensure_started()\n"
        "job, _ = sup.submit(GenerationRequest(mode='creative', "
        "reference_upload_ids=[uid], brief={'scene': 'SPAWN_CHILD_TEST SLEEP_30'}, "
        "backend='local', seed=1, steps=2, width=64, height=64), 'orphan')\n"
        "print(job.id, flush=True)\n"
        "while True:\n"
        "    time.sleep(1)\n"
    )
    server = subprocess.Popen(
        [
            sys.executable,
            "-c",
            script,
            str(runs),
            str(state),
            info.id,
            str(PLUGIN),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    job_id = ""
    pgid = None
    try:
        assert server.stdout is not None
        job_id = server.stdout.readline().strip()
        assert len(job_id) == 32
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            record = json.loads((state / "jobs" / f"{job_id}.json").read_text())
            if record.get("status") == "running" and record.get("pgid"):
                pgid = int(record["pgid"])
                if len(JobSupervisor._group_members(pgid)) >= 2:
                    break
            time.sleep(0.05)
        assert pgid is not None
        assert len(JobSupervisor._group_members(pgid)) >= 2
        server.kill()
        server.wait(timeout=5)
        # Worker and its descendant survive the abrupt server death.
        assert len(JobSupervisor._group_members(pgid)) >= 1
        app = create_app(
            runs,
            worker_plugin=PLUGIN,
            state_root=state,
            job_timeout_seconds=10.0,
        )
        try:
            recovered = call(app, "GET", f"/api/v1/jobs/{job_id}").json()
            assert recovered["status"] == "failed"
            assert recovered["error"]["code"] == "interrupted"
            assert JobSupervisor._group_members(pgid) == []
            ok = submit(
                app,
                creative_body([info.id], "After orphan cleanup"),
            )
            assert ok.status_code == 201
            assert wait_job(app, ok.json()["id"])["status"] == "succeeded"
        finally:
            app.state.supervisor.close()
    finally:
        if server.poll() is None:
            server.kill()
            server.wait(timeout=5)
        if pgid is not None:
            for pid, _cmd in JobSupervisor._group_members(pgid):
                try:
                    os.kill(pid, 9)
                except OSError:
                    pass
