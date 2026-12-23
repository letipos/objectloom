"""Offline Studio M5.5 controlled BFL cloud-execution tests (fixture backend only)."""

from __future__ import annotations

import asyncio
import json
import time
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from PIL import Image

from objectloom.backends.bfl import (
    BFL_ESTIMATED_COST_PER_IMAGE_USD,
    BFL_STANDARD_CREDITS_PER_IMAGE,
)
from objectloom.studio.api import create_app
from objectloom.studio.jobs import worker_environment

PLUGIN = Path(__file__).parent / "fake_worker_plugin.py"


def png_bytes(width: int = 64, height: int = 64):
    buf = BytesIO()
    Image.new("RGB", (width, height), (180, 180, 180)).save(buf, format="PNG")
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
                content=content,
                headers=headers,
                params=params,
            )

    return asyncio.run(fetch())


@pytest.fixture
def isolated_env(monkeypatch):
    monkeypatch.delenv("OBJECTLOOM_STUDIO_ALLOW_CLOUD", raising=False)
    monkeypatch.delenv("BFL_API_KEY", raising=False)
    return monkeypatch


@pytest.fixture
def app(tmp_path, isolated_env):
    runs = tmp_path / "runs"
    runs.mkdir()
    return create_app(
        runs,
        worker_plugin=PLUGIN,
        state_root=tmp_path / "state",
        job_timeout_seconds=20.0,
    )


def upload(app, kind="reference", name="reference.png"):
    response = call(
        app,
        "POST",
        "/api/v1/uploads",
        params={"kind": kind, "filename": name},
        content=png_bytes(),
    )
    assert response.status_code == 201, response.text
    return response.json()


def wait_job(app, job_id, timeout=20.0):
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


def cost_auth(
    *,
    acknowledged=True,
    credits=0.9,
    usd=0.009,
    max_usd=0.01,
    reference_transfer=False,
):
    return {
        "provider": "bfl",
        "acknowledged": acknowledged,
        "estimated_credits": credits,
        "estimated_usd": usd,
        "max_authorized_usd": max_usd,
        "reference_transfer_acknowledged": reference_transfer,
    }


def creative_body(ref_ids, prompt="Cloud fixture scene", **overrides):
    body = {
        "mode": "creative",
        "reference_upload_ids": ref_ids,
        "brief": {"scene": prompt},
        "backend": "cloud",
        "seed": 7,
        "steps": 4,
        "width": 64,
        "height": 64,
        "cloud_cost_authorization": cost_auth(reference_transfer=bool(ref_ids)),
    }
    body.update(overrides)
    return body


def submit(app, body, key=None):
    headers = {"Idempotency-Key": key} if key else None
    return call(app, "POST", "/api/v1/generations", json_body=body, headers=headers)


def test_cloud_is_disabled_by_default_even_with_key(tmp_path, isolated_env):
    isolated_env.setenv("BFL_API_KEY", "server-secret-key")
    runs = tmp_path / "runs"
    runs.mkdir()
    app = create_app(runs, worker_plugin=PLUGIN, state_root=tmp_path / "state")
    caps = call(app, "GET", "/api/v1/capabilities").json()
    cloud = next(b for b in caps["backends"] if b["id"] == "cloud")
    assert cloud["enabled"] is False
    assert "disabled by default" in cloud["reason"].lower()
    assert cloud["pricing"]["estimated_credits_per_image"] == 0.9
    assert cloud["pricing"]["estimated_usd_per_image"] == 0.009
    ref = upload(app)
    response = submit(app, creative_body([ref["id"]]))
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "cloud_disabled"
    hybrid = submit(
        app,
        {
            "mode": "hybrid",
            "reference_upload_ids": [ref["id"]],
            "brief": {"scene": "Cloud studio"},
            "backend": "cloud",
            "cloud_cost_authorization": cost_auth(),
        },
    )
    assert hybrid.status_code == 403
    assert hybrid.json()["detail"]["code"] == "cloud_disabled"


def test_cloud_opt_in_without_server_credential_fails_closed(tmp_path, isolated_env):
    isolated_env.setenv("OBJECTLOOM_STUDIO_ALLOW_CLOUD", "1")
    runs = tmp_path / "runs"
    runs.mkdir()
    app = create_app(runs, worker_plugin=PLUGIN, state_root=tmp_path / "state")
    caps = call(app, "GET", "/api/v1/capabilities").json()
    cloud = next(b for b in caps["backends"] if b["id"] == "cloud")
    assert cloud["enabled"] is False
    assert "BFL_API_KEY" in cloud["reason"]
    ref = upload(app)
    response = submit(app, creative_body([ref["id"]]))
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "cloud_unavailable"


def test_cloud_cost_authorization_and_reference_disclosure(app, isolated_env):
    isolated_env.setenv("OBJECTLOOM_STUDIO_ALLOW_CLOUD", "1")
    isolated_env.setenv("BFL_API_KEY", "top-secret-bfl-key")
    # The fixture app was created before the opt-in; create an opted-in app.
    runs = Path(app.state.supervisor.runs_root)
    app = create_app(
        runs,
        worker_plugin=PLUGIN,
        state_root=Path(app.state.supervisor.state_root),
        allow_cloud=True,
    )
    caps = call(app, "GET", "/api/v1/capabilities").json()
    cloud = next(b for b in caps["backends"] if b["id"] == "cloud")
    assert cloud["enabled"] is True
    assert (
        cloud["pricing"]["estimated_credits_per_image"]
        == BFL_STANDARD_CREDITS_PER_IMAGE
    )
    assert (
        cloud["pricing"]["estimated_usd_per_image"] == BFL_ESTIMATED_COST_PER_IMAGE_USD
    )
    assert "transmits" in cloud["disclosure"]
    ref = upload(app)

    missing = creative_body([ref["id"]], cloud_cost_authorization=None)
    response = submit(app, missing)
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "cost_authorization_required"

    unack = creative_body(
        [ref["id"]],
        cloud_cost_authorization=cost_auth(acknowledged=False, reference_transfer=True),
    )
    assert submit(app, unack).json()["detail"]["code"] == "cost_authorization_required"

    wrong_estimate = creative_body(
        [ref["id"]],
        cloud_cost_authorization=cost_auth(
            credits=0.8, usd=0.008, reference_transfer=True
        ),
    )
    mismatch = submit(app, wrong_estimate)
    assert mismatch.status_code == 409
    assert mismatch.json()["detail"]["code"] == "cost_authorization_mismatch"

    too_low = creative_body(
        [ref["id"]],
        cloud_cost_authorization=cost_auth(max_usd=0.001, reference_transfer=True),
    )
    assert submit(app, too_low).status_code == 400

    no_transfer_ack = creative_body(
        [ref["id"]],
        cloud_cost_authorization=cost_auth(reference_transfer=False),
    )
    disclosure = submit(app, no_transfer_ack)
    assert disclosure.status_code == 400
    assert disclosure.json()["detail"]["code"] == "reference_transfer_not_acknowledged"

    bad_provider = creative_body(
        [ref["id"]],
        cloud_cost_authorization={
            **cost_auth(reference_transfer=True),
            "provider": "other",
        },
    )
    assert submit(app, bad_provider).status_code == 422

    quantization = creative_body(
        [ref["id"]],
        quantization="q8",
        cloud_cost_authorization=cost_auth(reference_transfer=True),
    )
    assert submit(app, quantization).status_code == 400


def test_cloud_creative_fixture_success_cost_provenance_and_isolation(
    app, isolated_env
):
    isolated_env.setenv("OBJECTLOOM_STUDIO_ALLOW_CLOUD", "1")
    isolated_env.setenv("BFL_API_KEY", "top-secret-bfl-key")
    runs = Path(app.state.supervisor.runs_root)
    app = create_app(
        runs,
        worker_plugin=PLUGIN,
        state_root=Path(app.state.supervisor.state_root),
        allow_cloud=True,
    )
    ref = upload(app)
    response = submit(app, creative_body([ref["id"]], prompt="Cloud fixture studio"))
    assert response.status_code == 201, response.text
    job = wait_job(app, response.json()["id"])
    assert job["status"] == "succeeded", job
    assert job["summary"]["backend"] == "cloud"
    assert job["summary"]["model"] == "flux-3-image-klein"
    cost = job["cost"]
    assert cost["provider"] == "bfl"
    assert cost["status"] == "measured"
    assert cost["estimated_credits"] == 0.9
    assert cost["estimated_usd"] == 0.009
    assert cost["max_authorized_usd"] == 0.01
    assert cost["reference_transfer_acknowledged"] is True
    assert cost["actual_provider_credits"] == 0.8
    assert cost["actual_cost_usd"] == 0.008
    assert cost["provider_request_id"] == "req-cloud-test-7"
    assert cost["provider_backend"] == "bfl-api"

    manifest = json.loads((runs / job["run_id"] / "manifest.json").read_text())
    assert manifest["backend"]["name"] == "cloud"
    assert manifest["backend"]["actual_model"] == "flux-3-image-klein"
    assert manifest["backend"]["metadata"]["backend"] == "bfl-api"
    assert manifest["backend"]["metadata"]["request_id"] == "req-cloud-test-7"
    assert manifest["backend"]["metadata"]["bfl_key_present"] is True
    assert manifest["backend"]["metadata"]["is_reference_edit"] is True
    assert manifest["backend"]["metadata"]["parameters"]["image_count"] == 1
    assert "images" not in manifest["backend"]["metadata"]["parameters"]
    assert manifest["cost"]["provider_credits"] == 0.8
    assert manifest["cost"]["direct_api_cost_usd"] == 0.008

    # The browser-visible API never contains the server credential.
    for path in (
        "/api/v1/capabilities",
        "/api/v1/runs",
        f"/api/v1/jobs/{job['id']}",
    ):
        assert "top-secret-bfl-key" not in call(app, "GET", path).text
    catalog_run = next(
        r for r in call(app, "GET", "/api/v1/runs").json() if r["id"] == job["run_id"]
    )
    assert catalog_run["provider_request_id"] == "req-cloud-test-7"
    assert catalog_run["provider_credits"] == 0.8
    assert catalog_run["cost_usd"] == 0.008
    assert catalog_run["cost_status"] == "measured"

    # A local job on the same opted-in server never receives the cloud key.
    local = submit(
        app,
        {
            "mode": "creative",
            "reference_upload_ids": [ref["id"]],
            "brief": {"scene": "Local fixture"},
            "backend": "local",
            "seed": 4,
            "steps": 2,
            "width": 64,
            "height": 64,
        },
    )
    local_job = wait_job(app, local.json()["id"])
    assert local_job["status"] == "succeeded", local_job
    local_manifest = json.loads(
        (runs / local_job["run_id"] / "manifest.json").read_text()
    )
    assert local_manifest["backend"]["metadata"]["bfl_key_present"] is False
    assert local_job["cost"]["provider"] == "local"
    assert local_job["cost"]["actual_cost_usd"] == 0.0
    assert local_job["cost"]["provider_request_id"] is None


def test_worker_environment_cloud_key_isolation(isolated_env, tmp_path):
    isolated_env.setenv("BFL_API_KEY", "top-secret-bfl-key")
    local_env = worker_environment(
        state_root=tmp_path, worker_plugin=None, cloud_authorized=False
    )
    assert "BFL_API_KEY" not in local_env
    cloud_env = worker_environment(
        state_root=tmp_path, worker_plugin=None, cloud_authorized=True
    )
    assert cloud_env["BFL_API_KEY"] == "top-secret-bfl-key"
    assert cloud_env["HF_HUB_OFFLINE"] == "1"


def test_cloud_text_to_image_does_not_require_reference_disclosure(app, isolated_env):
    isolated_env.setenv("OBJECTLOOM_STUDIO_ALLOW_CLOUD", "1")
    isolated_env.setenv("BFL_API_KEY", "top-secret-bfl-key")
    runs = Path(app.state.supervisor.runs_root)
    app = create_app(
        runs,
        worker_plugin=PLUGIN,
        state_root=Path(app.state.supervisor.state_root),
        allow_cloud=True,
    )
    response = submit(
        app,
        creative_body(
            [],
            prompt="Text-only cloud fixture",
            cloud_cost_authorization=cost_auth(reference_transfer=False),
        ),
    )
    assert response.status_code == 201, response.text
    job = wait_job(app, response.json()["id"])
    assert job["status"] == "succeeded", job
    manifest = json.loads((runs / job["run_id"] / "manifest.json").read_text())
    assert manifest["backend"]["metadata"]["is_reference_edit"] is False
    assert manifest["backend"]["metadata"]["reference_count"] == 0


def test_cloud_hybrid_generated_scene_single_cost_and_child_provenance(
    app, isolated_env
):
    isolated_env.setenv("OBJECTLOOM_STUDIO_ALLOW_CLOUD", "1")
    isolated_env.setenv("BFL_API_KEY", "top-secret-bfl-key")
    runs = Path(app.state.supervisor.runs_root)
    app = create_app(
        runs,
        worker_plugin=PLUGIN,
        state_root=Path(app.state.supervisor.state_root),
        allow_cloud=True,
    )
    ref = upload(app)
    response = submit(
        app,
        {
            "mode": "hybrid",
            "reference_upload_ids": [ref["id"]],
            "scene_only_brief": {"scene": "Cloud empty studio scene"},
            "backend": "cloud",
            "seed": 11,
            "steps": 4,
            "shadow": {"enabled": True, "opacity": 0.4},
            "cloud_cost_authorization": cost_auth(reference_transfer=False),
        },
    )
    assert response.status_code == 201, response.text
    job = wait_job(app, response.json()["id"])
    assert job["status"] == "succeeded", job
    assert job["run_id"] and job["background_run_id"]
    assert job["summary"]["backend"] == "cloud"
    cost = job["cost"]
    assert cost["provider"] == "bfl"
    assert cost["status"] == "measured"
    assert cost["actual_provider_credits"] == 0.8
    assert cost["actual_cost_usd"] == 0.008
    assert cost["provider_request_id"] == "req-cloud-test-11"
    assert cost["provider_backend"] == "bfl-api"
    assert cost["estimated_credits"] == 0.9

    parent = json.loads((runs / job["run_id"] / "manifest.json").read_text())
    child = json.loads((runs / job["background_run_id"] / "manifest.json").read_text())
    assert parent["background_source"]["kind"] == "generated"
    assert parent["background_source"]["backend"] == "cloud"
    assert parent["background_source"]["creative_run_id"] == job["background_run_id"]
    assert parent["background_source"]["model"] == "flux-3-image-klein"
    assert child["backend"]["name"] == "cloud"
    assert child["backend"]["actual_model"] == "flux-3-image-klein"
    assert child["backend"]["metadata"]["backend"] == "bfl-api"
    assert child["backend"]["metadata"]["request_id"] == "req-cloud-test-11"
    assert child["backend"]["metadata"]["reference_count"] == 0
    assert parent["cost"]["provider_credits"] == 0.8
    assert child["cost"]["provider_credits"] == 0.8
    assert parent["cost"]["direct_api_cost_usd"] == 0.008
    # Single image cost, not doubled across parent and child manifests.
    assert cost["actual_provider_credits"] == parent["cost"]["provider_credits"]
    assert cost["actual_cost_usd"] == parent["cost"]["direct_api_cost_usd"]
    assert parent["preservation"]["opaque_rgb_mismatch_pixels"] == 0


def test_cloud_duplicate_submission_is_idempotent_and_no_retries(app, isolated_env):
    isolated_env.setenv("OBJECTLOOM_STUDIO_ALLOW_CLOUD", "1")
    isolated_env.setenv("BFL_API_KEY", "top-secret-bfl-key")
    runs = Path(app.state.supervisor.runs_root)
    app = create_app(
        runs,
        worker_plugin=PLUGIN,
        state_root=Path(app.state.supervisor.state_root),
        allow_cloud=True,
    )
    ref = upload(app)
    body = creative_body([ref["id"]], prompt="Cloud idempotent fixture")
    first = submit(app, body, key="cloud-idem-1")
    assert first.status_code == 201
    second = submit(app, body, key="cloud-idem-1")
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    first_job = wait_job(app, first.json()["id"])
    assert first_job["status"] == "succeeded"
    creative_runs = [
        d for d in runs.iterdir() if d.is_dir() and d.name.endswith("-creative")
    ]
    assert len(creative_runs) == 1


def test_cloud_provider_and_auth_failures_are_sanitized_and_not_retried(
    app, isolated_env
):
    isolated_env.setenv("OBJECTLOOM_STUDIO_ALLOW_CLOUD", "1")
    isolated_env.setenv("BFL_API_KEY", "top-secret-bfl-key")
    runs = Path(app.state.supervisor.runs_root)
    app = create_app(
        runs,
        worker_plugin=PLUGIN,
        state_root=Path(app.state.supervisor.state_root),
        allow_cloud=True,
    )
    ref = upload(app)

    failed = submit(app, creative_body([ref["id"]], prompt="FAIL_CLOUD_TEST scene"))
    assert failed.status_code == 201
    failed_job = wait_job(app, failed.json()["id"])
    assert failed_job["status"] == "failed"
    assert failed_job["error"]["code"] == "cloud_backend_error"
    assert failed_job["error"]["message"] == "Simulated BFL cloud provider failure."
    assert "top-secret-bfl-key" not in json.dumps(failed_job)
    assert failed_job["cost"]["provider"] == "bfl"
    assert failed_job["cost"]["status"] == "estimated"
    assert failed_job["cost"]["actual_provider_credits"] is None
    assert failed_job["cost"]["estimated_usd"] == 0.009
    assert failed_job["cost"]["provider_request_id"] == "req-cloud-test-fail"
    failed_manifest = json.loads(
        (runs / failed_job["run_id"] / "manifest.json").read_text()
    )
    assert failed_manifest["technical_status"] == "failed"
    assert failed_manifest["backend"]["name"] == "cloud"
    assert failed_manifest["backend"]["metadata"]["request_id"] == "req-cloud-test-fail"
    assert not (runs / failed_job["run_id"] / "output.png").exists()

    auth_failed = submit(
        app, creative_body([ref["id"]], prompt="AUTH_CLOUD_TEST scene")
    )
    auth_job = wait_job(app, auth_failed.json()["id"])
    assert auth_job["status"] == "failed"
    assert auth_job["error"]["code"] == "authentication_failed"
    assert "Simulated BFL authentication failure." in auth_job["error"]["message"]
    assert "top-secret-bfl-key" not in json.dumps(auth_job)

    # No automatic retries and no silent local fallback: exactly two failed cloud runs.
    time.sleep(0.2)
    creative_runs = sorted(
        d for d in runs.iterdir() if d.is_dir() and d.name.endswith("-creative")
    )
    assert len(creative_runs) == 2
    for run_dir in creative_runs:
        manifest = json.loads((run_dir / "manifest.json").read_text())
        assert manifest["technical_status"] == "failed"
        assert manifest["backend"]["name"] == "cloud"
    jobs = call(app, "GET", "/api/v1/jobs").json()
    assert len(jobs) == 2
    assert all(job["status"] == "failed" for job in jobs)
