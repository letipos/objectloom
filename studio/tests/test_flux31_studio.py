"""M6.2 Studio integration tests: FLUX 3.1 Quality, scene-only contract, fit geometry."""

from __future__ import annotations

import asyncio
import json
import time
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from PIL import Image

from objectloom.backends.bfl_flux31 import FLUX31_QUALITY_TIERS
from objectloom.studio.api import create_app

PLUGIN = Path(__file__).parent / "fake_worker_plugin.py"


def png_bytes(width=64, height=128, color=(190, 170, 150)):
    buf = BytesIO()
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


def make_app(tmp_path, *, allow_cloud=False):
    runs = tmp_path / "runs"
    runs.mkdir(exist_ok=True)
    return create_app(
        runs,
        worker_plugin=PLUGIN,
        state_root=tmp_path / "state",
        allow_cloud=allow_cloud,
        job_timeout_seconds=30.0,
    )


def upload(
    app,
    kind="reference",
    name="reference.png",
    width=64,
    height=128,
    data=None,
):
    content = data if data is not None else png_bytes(width, height)
    response = call(
        app,
        "POST",
        "/api/v1/uploads",
        params={"kind": kind, "filename": name},
        content=content,
        headers={"Content-Type": "application/octet-stream"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def wait_job(app, job_id, timeout=20.0):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = call(app, "GET", f"/api/v1/jobs/{job_id}").json()
        if last["status"] in ("succeeded", "failed", "cancelled"):
            return last
        time.sleep(0.03)
    raise AssertionError(f"job did not finish: {last}")


def wait_collection(app, collection_id, timeout=20.0):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = call(app, "GET", f"/api/v1/collections/{collection_id}").json()
        if last["status"] in ("succeeded", "partial", "failed", "cancelled"):
            return last
        time.sleep(0.03)
    raise AssertionError(f"collection did not finish: {last}")


def submit(app, body, key=None):
    headers = {"Idempotency-Key": key} if key else None
    return call(app, "POST", "/api/v1/generations", json_body=body, headers=headers)


def flux31_auth(
    *,
    credits=3.0,
    usd=0.03,
    max_usd=0.03,
    transfer=True,
    acknowledged=True,
):
    return {
        "provider": "bfl",
        "acknowledged": acknowledged,
        "estimated_credits": credits,
        "estimated_usd": usd,
        "max_authorized_usd": max_usd,
        "reference_transfer_acknowledged": transfer,
    }


def flux31_creative_body(ref_ids, **overrides):
    body = {
        "mode": "creative",
        "reference_upload_ids": ref_ids,
        "brief": {"scene": "Cloud FLUX 3.1 fixture reference edit"},
        "backend": "cloud",
        "model": "flux-3.1-image",
        "seed": 42,
        "steps": 16,
        "width": 768,
        "height": 1024,
        "cloud_cost_authorization": flux31_auth(),
    }
    body.update(overrides)
    return body


def plan_body(
    ref_id, *, methods, scene_id="quiet-gallery", scene_mode="style_consistent", **extra
):
    scene = {"scene_id": scene_id, "mode": scene_mode}
    if "scene_extra" in extra:
        scene.update(extra.pop("scene_extra"))
    body = {
        "reference_upload_id": ref_id,
        "scene": scene,
        "methods": methods,
        "advanced": {
            "seed": 42,
            "steps": 16,
            "width": 768,
            "height": 1024,
            "quantization": "q8",
        },
        **extra,
    }
    return body


def test_capabilities_expose_flux31_matrix_pricing_and_method(isolated_env, tmp_path):
    app = make_app(tmp_path, allow_cloud=False)
    caps = call(app, "GET", "/api/v1/capabilities").json()
    cloud = next(back for back in caps["backends"] if back["id"] == "cloud")
    assert cloud["enabled"] is False
    assert cloud["supported_models"] == ["flux-3-image-klein", "flux-3.1-image"]
    models = {item["model"]: item for item in cloud["model_capabilities"]}
    klein = models["flux-3-image-klein"]
    flux = models["flux-3.1-image"]
    assert klein["supports_seed"] is True and klein["supports_steps"] is True
    assert flux["label"] == "FLUX 3.1 Image Quality"
    assert flux["modes"] == ["creative"]
    assert flux["operations"] == ["reference_edit"]
    assert flux["supports_reference_edit"] is True
    assert flux["supports_text_to_image"] is False
    assert flux["supports_seed"] is False
    assert flux["supports_steps"] is False
    assert flux["supports_guidance"] is False
    assert flux["supports_mask"] is False
    assert flux["min_width"] == 177
    assert flux["min_pixels"] == 250_000
    assert flux["max_pixels"] == 16_822_272
    assert flux["max_aspect_ratio"] == 8.0
    assert flux["dimension_multiple_of"] is None
    assert len(flux["pricing_tiers"]) == len(FLUX31_QUALITY_TIERS)
    assert flux["pricing_tiers"][0] == {
        "tier": "1K",
        "max_output_pixels": 1_048_576,
        "credits": 3.0,
        "usd": 0.03,
        "currency": "USD",
    }
    assert flux["pricing"]["estimated_credits_per_image"] == 3.0
    assert flux["pricing"]["estimated_usd_per_image"] == 0.03
    methods = {m["id"]: m for m in call(app, "GET", "/api/v1/methods").json()}
    flux_method = methods["creative_cloud_flux31"]
    assert flux_method["label"] == "Creative · BFL FLUX 3.1 Quality"
    assert flux_method["model"] == "flux-3.1-image"
    assert flux_method["enabled"] is False
    assert flux_method["requires_cost_authorization"] is True
    assert flux_method["requires_reference_transfer_authorization"] is True
    assert flux_method["supports_seed"] is False
    assert flux_method["supports_steps"] is False
    assert flux_method["pricing"]["estimated_usd_per_image"] == 0.03


def test_flux31_job_validation_auth_and_generation_provenance(isolated_env, tmp_path):
    isolated_env.setenv("OBJECTLOOM_STUDIO_ALLOW_CLOUD", "1")
    isolated_env.setenv("BFL_API_KEY", "fixture-cloud-test-key")
    app = make_app(tmp_path, allow_cloud=True)
    ref = upload(app)

    text_only = submit(
        app,
        flux31_creative_body([]),
    )
    assert text_only.status_code == 400
    assert "reference" in text_only.json()["detail"]["message"].lower()

    hybrid = submit(
        app,
        {
            "mode": "hybrid",
            "reference_upload_ids": [ref["id"]],
            "scene_only_brief": {"scene": "Empty studio"},
            "backend": "cloud",
            "model": "flux-3.1-image",
        },
    )
    assert hybrid.status_code == 400
    assert "Creative reference editing" in hybrid.json()["detail"]["message"]

    wrong_estimate = dict(flux31_auth(credits=0.9, usd=0.009, max_usd=0.03))
    response = submit(
        app, flux31_creative_body([ref["id"]], cloud_cost_authorization=wrong_estimate)
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "cost_authorization_mismatch"

    no_transfer = submit(
        app,
        flux31_creative_body(
            [ref["id"]], cloud_cost_authorization=flux31_auth(transfer=False)
        ),
    )
    assert no_transfer.status_code == 400
    assert no_transfer.json()["detail"]["code"] == "reference_transfer_not_acknowledged"

    low_budget = submit(
        app,
        flux31_creative_body(
            [ref["id"]], cloud_cost_authorization=flux31_auth(max_usd=0.01)
        ),
    )
    assert low_budget.status_code == 400

    bad_dims = submit(app, flux31_creative_body([ref["id"]], width=177, height=177))
    assert bad_dims.status_code == 400
    assert "output area" in bad_dims.json()["detail"]["message"]

    # Non-multiple-of-16 dimensions are valid for FLUX 3.1 (1.5K tier estimate).
    ok = submit(
        app,
        flux31_creative_body(
            [ref["id"]],
            width=1000,
            height=1300,
            cloud_cost_authorization=flux31_auth(credits=4.2, usd=0.042, max_usd=0.042),
        ),
    )
    assert ok.status_code == 201, ok.text
    job = wait_job(app, ok.json()["id"])
    assert job["status"] == "succeeded", job
    assert job["summary"]["backend"] == "cloud"
    assert job["summary"]["model"] == "flux-3.1-image"
    assert job["summary"]["seed"] is None
    assert job["summary"]["steps"] is None
    assert job["summary"]["width"] == 1000
    assert job["summary"]["height"] == 1300
    assert job["cost"]["provider"] == "bfl"
    assert job["cost"]["estimated_credits"] == 4.2
    assert job["cost"]["estimated_usd"] == 0.042
    assert job["cost"]["actual_provider_credits"] == 2.5
    assert job["cost"]["actual_cost_usd"] == 0.025
    assert job["cost"]["provider_request_id"] == "req-cloud31-test-1000-1300"
    assert job["cost"]["reference_transfer_acknowledged"] is True

    manifest = json.loads(
        (
            Path(app.state.supervisor.runs_root) / job["run_id"] / "manifest.json"
        ).read_text()
    )
    assert manifest["backend"]["actual_model"] == "flux-3.1-image"
    assert manifest["backend"]["seed"] is None
    assert manifest["backend"]["steps"] is None
    assert manifest["backend"]["requested_seed"] == 42
    assert manifest["backend"]["requested_steps"] == 16
    assert manifest["backend"]["metadata"]["adapter"] == "bfl-flux31-quality"
    assert manifest["backend"]["metadata"]["effective_parameters"]["seed_sent"] is False
    assert (
        manifest["backend"]["metadata"]["effective_parameters"]["steps_sent"] is False
    )
    assert manifest["requested_parameters"]["seed"] == 42
    assert manifest["effective_parameters"]["mode"] == "quality"
    assert manifest["lineage"]["provider_request_id"] == "req-cloud31-test-1000-1300"
    assert "fixture-cloud-test-key" not in json.dumps(job)
    assert "fixture-cloud-test-key" not in json.dumps(manifest)
    catalog_run = next(
        r for r in call(app, "GET", "/api/v1/runs").json() if r["id"] == job["run_id"]
    )
    assert catalog_run["title"] == "Reference edit · BFL FLUX 3.1 Quality"
    assert catalog_run["model"] == "flux-3.1-image"
    assert catalog_run["seed"] is None
    assert catalog_run["steps"] is None
    assert catalog_run["provider_request_id"] == "req-cloud31-test-1000-1300"
    evidence = call(app, "GET", f"/api/v1/runs/{job['run_id']}/evaluations")
    assert evidence.status_code == 200 and evidence.json() == []
    evaluation_context = call(
        app, "GET", f"/api/v1/runs/{job['run_id']}/evaluation-context"
    )
    assert evaluation_context.status_code == 200, evaluation_context.text


def test_collection_flux31_plan_generation_and_regeneration_auth(
    isolated_env, tmp_path
):
    isolated_env.setenv("OBJECTLOOM_STUDIO_ALLOW_CLOUD", "1")
    isolated_env.setenv("BFL_API_KEY", "fixture-cloud-test-key")
    app = make_app(tmp_path, allow_cloud=True)
    ref = upload(app)
    body = plan_body(
        ref["id"],
        methods=[
            {"method_id": "creative_local", "candidate_count": 1},
            {"method_id": "creative_cloud_flux31", "candidate_count": 1},
        ],
    )
    preview = call(app, "POST", "/api/v1/collections/plan", json_body=body)
    assert preview.status_code == 200, preview.text
    plan = preview.json()
    assert plan["cloud_authorization_required"] is True
    assert plan["reference_transfer_required"] is True
    assert plan["estimated_credits"] == 3.0
    assert plan["estimated_usd"] == 0.03
    flux_candidate = plan["candidates"][1]
    assert flux_candidate["method_id"] == "creative_cloud_flux31"
    assert flux_candidate["model"] == "flux-3.1-image"
    assert flux_candidate["seed"] is None
    assert flux_candidate["steps"] is None
    assert flux_candidate["estimated_credits"] == 3.0
    assert flux_candidate["estimated_usd"] == 0.03
    assert flux_candidate["requires_reference_transfer"] is True
    assert any("FLUX 3.1 Image Quality" in warning for warning in plan["warnings"])

    no_auth = call(app, "POST", "/api/v1/collections", json_body=body)
    assert no_auth.status_code == 400
    assert no_auth.json()["detail"]["code"] == "cost_authorization_required"
    valid = {
        **body,
        "cloud_cost_authorization": {
            "provider": "bfl",
            "acknowledged": True,
            "max_authorized_usd": 0.03,
            "reference_transfer_acknowledged": True,
        },
    }
    created = call(app, "POST", "/api/v1/collections", json_body=valid)
    assert created.status_code == 201, created.text
    final = wait_collection(app, created.json()["id"])
    assert final["status"] == "succeeded"
    local_c, flux_c = final["candidates"]
    assert local_c["status"] == "succeeded"
    assert flux_c["status"] == "succeeded"
    assert flux_c["model"] == "flux-3.1-image"
    assert flux_c["seed"] is None and flux_c["steps"] is None
    assert flux_c["cost"]["provider_request_id"] == "req-cloud31-test-768-1024"
    assert "fixture-cloud-test-key" not in json.dumps(final)

    # Regeneration requires fresh explicit authorization at the flux31 estimate.
    regen_no_auth = call(
        app,
        "POST",
        f"/api/v1/collections/{created.json()['id']}/candidates/c02/regenerate",
        json_body={"expected_candidate_sha256": flux_c["output_sha256"]},
    )
    assert regen_no_auth.status_code == 400
    assert regen_no_auth.json()["detail"]["code"] == "cost_authorization_required"
    regen = call(
        app,
        "POST",
        f"/api/v1/collections/{created.json()['id']}/candidates/c02/regenerate",
        json_body={
            "expected_candidate_sha256": flux_c["output_sha256"],
            "cloud_cost_authorization": {
                "provider": "bfl",
                "acknowledged": True,
                "max_authorized_usd": 0.03,
                "reference_transfer_acknowledged": True,
            },
        },
    )
    assert regen.status_code == 200, regen.text
    after = wait_collection(app, created.json()["id"])
    assert after["status"] == "succeeded"
    regenerated = after["candidates"][-1]
    assert regenerated["origin"] == "regenerated"
    assert regenerated["model"] == "flux-3.1-image"
    assert regenerated["seed"] is None and regenerated["steps"] is None
    assert regenerated["estimated_usd"] == 0.03


def test_flux31_collection_plan_dynamic_dimension_estimate(isolated_env, tmp_path):
    isolated_env.setenv("OBJECTLOOM_STUDIO_ALLOW_CLOUD", "1")
    isolated_env.setenv("BFL_API_KEY", "fixture-cloud-test-key")
    app = make_app(tmp_path, allow_cloud=True)
    ref = upload(app)
    body = plan_body(
        ref["id"],
        methods=[{"method_id": "creative_cloud_flux31", "candidate_count": 1}],
    )
    body["advanced"]["width"] = 1000
    body["advanced"]["height"] = 1300
    plan = call(app, "POST", "/api/v1/collections/plan", json_body=body).json()
    assert plan["estimated_credits"] == 4.2
    assert plan["estimated_usd"] == 0.042
    assert plan["candidates"][0]["estimated_usd"] == 0.042


def test_builtin_scenes_use_verified_scene_only_prompt_not_creative_prompt(tmp_path):
    app = make_app(tmp_path, allow_cloud=False)
    scenes = {s["id"]: s for s in call(app, "GET", "/api/v1/scenes").json()}
    quiet = scenes["quiet-craft-natural-canvas-v2"]
    assert quiet["scene_only_prompt"]["contract"] == "objectloom.scene_only_brief.v1"
    scene_only = quiet["scene_only_compiled_prompt"].lower()
    assert scene_only
    for forbidden in (
        "handmade object",
        "referenced",
        "preserve",
        "glaze",
        "ceramic",
        "vessel",
        "product placement",
        "no products",
    ):
        assert forbidden not in scene_only
    # Original versioned creative prompt remains preserved separately.
    assert "handmade object" in quiet["compiled_prompt"].lower()
    assert scenes["custom-scene"]["scene_only_compiled_prompt"] == ""

    ref = upload(app)
    body = plan_body(
        ref["id"],
        scene_id="quiet-craft-natural-canvas-v2",
        methods=[{"method_id": "hybrid_local", "candidate_count": 1}],
    )
    created = call(app, "POST", "/api/v1/collections", json_body=body)
    assert created.status_code == 201, created.text
    final = wait_collection(app, created.json()["id"])
    assert final["status"] == "succeeded", final
    candidate = final["candidates"][0]
    run_dir = Path(app.state.supervisor.runs_root) / candidate["run_id"]
    manifest = json.loads((run_dir / "manifest.json").read_text())
    source = manifest["background_source"]
    assert source["prompt_contract"] == "objectloom.scene_only_brief.v1"
    assert source["scene_only_input_source"] == "explicit_scene_only_brief"
    assert source["reference_images_passed_to_scene_generation"] == 0
    assert source["product_preservation_instructions_passed"] is False
    effective = source["effective_prompt"].lower()
    for forbidden in ("handmade object", "referenced", "glaze", "ceramic"):
        assert forbidden not in effective
    child_dir = Path(app.state.supervisor.runs_root) / source["creative_run_id"]
    child = json.loads((child_dir / "manifest.json").read_text())
    assert child["inputs"] == {}
    assert "handmade object" not in child["prompt"]["effective"].lower()
    assert "glaze" not in child["prompt"]["effective"].lower()


def test_flux31_partial_collection_failure_does_not_retry_or_fallback(
    isolated_env, tmp_path
):
    isolated_env.setenv("OBJECTLOOM_STUDIO_ALLOW_CLOUD", "1")
    isolated_env.setenv("BFL_API_KEY", "fixture-cloud-test-key")
    app = make_app(tmp_path, allow_cloud=True)
    ref = upload(app)
    body = plan_body(
        ref["id"],
        scene_id="custom-scene",
        methods=[
            {"method_id": "creative_local", "candidate_count": 1},
            {"method_id": "creative_cloud_flux31", "candidate_count": 1},
        ],
        scene_extra={"custom_prompt": {"scene": "Fixture FAIL_CLOUD_TEST scene"}},
    )
    created = call(
        app,
        "POST",
        "/api/v1/collections",
        json_body={
            **body,
            "cloud_cost_authorization": {
                "provider": "bfl",
                "acknowledged": True,
                "max_authorized_usd": 0.03,
                "reference_transfer_acknowledged": True,
            },
        },
    )
    assert created.status_code == 201, created.text
    final = wait_collection(app, created.json()["id"])
    assert final["status"] == "partial"
    local_c, flux_c = final["candidates"]
    assert local_c["status"] == "succeeded"
    assert flux_c["status"] == "failed"
    assert flux_c["model"] == "flux-3.1-image"
    assert "simulated bfl cloud provider failure" in (
        flux_c["error"]["message"].lower()
    )
    jobs = call(app, "GET", "/api/v1/jobs").json()
    assert len(jobs) == 2
    assert "fixture-cloud-test-key" not in json.dumps(final)


def test_custom_scene_hybrid_requires_explicit_scene_only_prompt(tmp_path):
    app = make_app(tmp_path, allow_cloud=False)
    ref = upload(app)
    body = plan_body(
        ref["id"],
        scene_id="custom-scene",
        methods=[{"method_id": "hybrid_local", "candidate_count": 1}],
        scene_extra={
            "custom_prompt": {"scene": "Editorial studio with glossy glaze details"}
        },
    )
    response = call(app, "POST", "/api/v1/collections/plan", json_body=body)
    assert response.status_code == 400
    assert "scene-only" in response.json()["detail"]["message"].lower()

    body["scene"]["scene_only_prompt"] = {
        "scene": "Photorealistic empty studio with warm limestone surface and soft daylight."
    }
    created = call(app, "POST", "/api/v1/collections", json_body=body)
    assert created.status_code == 201, created.text
    final = wait_collection(app, created.json()["id"])
    assert final["status"] == "succeeded", final
    candidate = final["candidates"][0]
    manifest = json.loads(
        (
            Path(app.state.supervisor.runs_root) / candidate["run_id"] / "manifest.json"
        ).read_text()
    )
    assert manifest["background_source"]["prompt_contract"] == (
        "objectloom.scene_only_brief.v1"
    )
    assert "glossy glaze" not in manifest["background_source"]["effective_prompt"]
    assert "warm limestone surface" in manifest["background_source"]["effective_prompt"]


def test_scene_locked_background_fit_preview_matches_manifest_geometry(tmp_path):
    app = make_app(tmp_path, allow_cloud=False)
    ref = upload(app, width=64, height=128, name="portrait-ref.png")
    background = upload(
        app, kind="background", name="landscape-backdrop.png", width=128, height=64
    )
    body = plan_body(
        ref["id"],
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
    fit = plan["background"]["fit_preview"]
    assert fit["policy"] == "cover_crop"
    assert fit["source_size"] == [128, 64]
    assert fit["target_size"] == [64, 128]
    assert fit["stretched"] is False
    assert fit["resized"] is True
    assert fit["cropped_source_area_fraction"] == pytest.approx(0.75)
    assert fit["retained_source_area_fraction"] == pytest.approx(0.25)
    assert any(
        "cover-crop" in warning and "75.00%" in warning for warning in plan["warnings"]
    )

    created = call(app, "POST", "/api/v1/collections", json_body=body)
    assert created.status_code == 201, created.text
    final = wait_collection(app, created.json()["id"])
    assert final["status"] == "succeeded", final
    for candidate in final["candidates"]:
        manifest = json.loads(
            (
                Path(app.state.supervisor.runs_root)
                / candidate["run_id"]
                / "manifest.json"
            ).read_text()
        )
        assert manifest["technical_status"] == "succeeded"
        fit_data = (
            manifest.get("background_fit") or manifest["inputs"]["background"]["fit"]
        )
        assert fit_data["policy"] == "cover_crop"
        assert fit_data["source_size"] == [128, 64]
        assert fit_data["effective_size"] == [64, 128]
        if candidate["mode"] == "hybrid":
            anchor = manifest["support_anchor"]
            assert 0 <= anchor["x"] < 64
            assert 0 <= anchor["y"] < 128
            assert anchor["width"] > 0
            assert manifest["support_anchor"]["estimated_automatically"] is True

    # Matching dimensions are reported as unchanged rather than cropped.
    matching_bg = upload(
        app, kind="background", name="matching-backdrop.png", width=64, height=128
    )
    matching_body = plan_body(
        ref["id"],
        scene_mode="scene_locked",
        methods=[{"method_id": "hybrid_locked", "candidate_count": 1}],
        background_upload_id=matching_bg["id"],
    )
    matching_plan = call(
        app, "POST", "/api/v1/collections/plan", json_body=matching_body
    ).json()
    matching_fit = matching_plan["background"]["fit_preview"]
    assert matching_fit["policy"] == "unchanged_matching_dimensions"
    assert matching_fit["cropped_source_area_fraction"] == 0.0
    assert matching_fit["resized"] is False
    assert any(
        "dimensions match the working reference canvas" in warning
        for warning in matching_plan["warnings"]
    )
