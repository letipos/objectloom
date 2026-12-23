"""Per-collection scene prompt customization and prompt lineage tests."""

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

from objectloom.studio.api import create_app

PLUGIN = Path(__file__).parent / "fake_worker_plugin.py"


def png_bytes(width: int = 96, height: int = 128, color=(180, 170, 160)):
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
def app_factory(tmp_path, monkeypatch):
    monkeypatch.delenv("OBJECTLOOM_STUDIO_ALLOW_CLOUD", raising=False)
    monkeypatch.delenv("BFL_API_KEY", raising=False)
    created = []

    def factory():
        runs = tmp_path / "runs"
        runs.mkdir(exist_ok=True)
        app = create_app(
            runs,
            worker_plugin=PLUGIN,
            state_root=tmp_path / "state",
            allow_cloud=False,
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
        content=png_bytes(),
        headers={"Content-Type": "application/octet-stream"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def plan_body(
    ref_id,
    *,
    methods,
    scene_id="quiet-gallery",
    scene_mode="style_consistent",
    scene_extra=None,
    **extra,
):
    scene = {"scene_id": scene_id, "mode": scene_mode}
    if scene_extra:
        scene.update(scene_extra)
    return {
        "reference_upload_id": ref_id,
        "scene": scene,
        "methods": methods,
        "advanced": {
            "seed": 42,
            "steps": 2,
            "width": 128,
            "height": 160,
            "quantization": "q8",
        },
        **extra,
    }


def wait_collection(app, collection_id, timeout=20.0):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = call(app, "GET", f"/api/v1/collections/{collection_id}").json()
        if last["status"] in ("succeeded", "partial", "failed", "cancelled"):
            return last
        time.sleep(0.05)
    raise AssertionError(f"collection did not finish: {last}")


def test_builtin_creative_override_plan_manifest_and_export_lineage(app_factory):
    app = app_factory()
    ref = upload(app)
    scenes = {s["id"]: s for s in call(app, "GET", "/api/v1/scenes").json()}
    preset = scenes["quiet-gallery"]
    original_creative = preset["compiled_prompt"]
    original_scene_only = preset["scene_only_compiled_prompt"]

    baseline_body = plan_body(
        ref["id"], methods=[{"method_id": "creative_local", "candidate_count": 1}]
    )
    baseline = call(
        app, "POST", "/api/v1/collections/plan", json_body=baseline_body
    ).json()
    assert baseline["scene"]["prompt_source"] == "preset_default"
    assert baseline["scene"]["creative_prompt_modified"] is False
    assert baseline["scene"]["compiled_prompt"] == original_creative
    assert baseline["scene"]["original_compiled_prompt"] == original_creative
    assert baseline["scene"]["scene_only_compiled_prompt"] == original_scene_only
    assert (
        baseline["scene"]["original_scene_only_compiled_prompt"] == original_scene_only
    )

    edited = (
        "Fixture edited Creative prompt — soft museum light and quiet porcelain wall."
    )
    edited_body = plan_body(
        ref["id"],
        methods=[{"method_id": "creative_local", "candidate_count": 1}],
        scene_extra={"custom_prompt": {"raw_prompt": edited}},
    )
    preview = call(
        app, "POST", "/api/v1/collections/plan", json_body=edited_body
    ).json()
    scene = preview["scene"]
    assert scene["id"] == "quiet-gallery"
    assert scene["version"] == "1"
    assert scene["prompt_source"] == "preset_edited"
    assert scene["creative_prompt_modified"] is True
    assert scene["scene_only_prompt_modified"] is False
    assert scene["compiled_prompt"] == edited
    assert scene["original_compiled_prompt"] == original_creative
    assert scene["scene_only_compiled_prompt"] == original_scene_only
    assert scene["original_scene_only_compiled_prompt"] == original_scene_only
    assert preview["plan_hash"] != baseline["plan_hash"]
    assert any(
        "Per-collection scene prompt edited (Creative)" in w
        for w in preview["warnings"]
    )

    # Override equal to preset compiles to preset state and same plan hash as baseline.
    same_body = plan_body(
        ref["id"],
        methods=[{"method_id": "creative_local", "candidate_count": 1}],
        scene_extra={"custom_prompt": {"raw_prompt": original_creative}},
    )
    same = call(app, "POST", "/api/v1/collections/plan", json_body=same_body).json()
    assert same["scene"]["prompt_source"] == "preset_default"
    assert same["scene"]["creative_prompt_modified"] is False
    assert same["plan_hash"] == baseline["plan_hash"]

    created = call(
        app,
        "POST",
        "/api/v1/collections",
        json_body={**edited_body, "expected_plan_hash": preview["plan_hash"]},
        headers={"Idempotency-Key": "prompt-edit-creative-1"},
    )
    assert created.status_code == 201, created.text
    final = wait_collection(app, created.json()["id"])
    assert final["status"] == "succeeded"
    candidate = final["candidates"][0]
    run_dir = Path(app.state.supervisor.runs_root) / candidate["run_id"]
    manifest = json.loads((run_dir / "manifest.json").read_text())
    assert manifest["prompt"]["effective"] == edited
    assert (run_dir / "prompt.txt").read_text() == edited
    lineage = manifest["prompt_lineage"]
    assert lineage["contract"] == "objectloom.prompt_lineage.v1"
    assert lineage["original_preset_id"] == "quiet-gallery"
    assert lineage["original_preset_version"] == "1"
    assert lineage["prompt_source"] == "preset_edited"
    assert lineage["creative_prompt"]["effective_prompt"] == edited
    assert lineage["creative_prompt"]["original_prompt"] == original_creative
    assert lineage["creative_prompt"]["modified"] is True
    assert (
        lineage["creative_prompt"]["sha256"]
        == hashlib.sha256(edited.encode()).hexdigest()
    )
    assert lineage["scene_only_prompt"]["effective_prompt"] == original_scene_only
    assert lineage["scene_only_prompt"]["modified"] is False

    # Global preset definitions are unchanged by per-collection editing.
    after_scenes = {s["id"]: s for s in call(app, "GET", "/api/v1/scenes").json()}
    assert after_scenes["quiet-gallery"]["compiled_prompt"] == original_creative
    assert after_scenes["quiet-gallery"]["version"] == "1"

    # Approve and export: sanitized export manifest retains prompt lineage only.
    decision = call(
        app,
        "POST",
        f"/api/v1/collections/{final['id']}/candidates/c01/decision",
        json_body={"decision": "approved", "reviewer": "fixture-owner"},
    )
    assert decision.status_code == 200, decision.text
    export_plan = call(
        app, "GET", f"/api/v1/collections/{final['id']}/export/plan"
    ).json()
    exported = call(
        app,
        "POST",
        f"/api/v1/collections/{final['id']}/export",
        json_body={"expected_snapshot_hash": export_plan["snapshot_hash"]},
    )
    assert exported.status_code == 200, exported.text
    zf = zipfile.ZipFile(io.BytesIO(exported.content))
    export_manifest = json.loads(zf.read("objectloom-export/export-manifest.json"))
    export_lineage = export_manifest["scene"]["prompt_lineage"]
    assert export_lineage["original_preset_id"] == "quiet-gallery"
    assert export_lineage["creative_prompt"]["effective_prompt"] == edited
    assert export_lineage["creative_prompt"]["original_prompt"] == original_creative
    assert export_lineage["creative_prompt"]["modified"] is True
    assert (
        export_lineage["scene_only_prompt"]["effective_prompt"] == original_scene_only
    )
    assert export_lineage["scene_only_prompt"]["modified"] is False


def test_builtin_creative_edit_never_contaminates_hybrid_scene_only(app_factory):
    app = app_factory()
    ref = upload(app)
    preset = {s["id"]: s for s in call(app, "GET", "/api/v1/scenes").json()}[
        "quiet-gallery"
    ]
    original_scene_only = preset["scene_only_compiled_prompt"]
    contaminated_creative = "Handmade ceramic object with glossy glaze, preserve proportions and product placement."
    body = plan_body(
        ref["id"],
        methods=[{"method_id": "hybrid_local", "candidate_count": 1}],
        scene_extra={"custom_prompt": {"raw_prompt": contaminated_creative}},
    )
    preview = call(app, "POST", "/api/v1/collections/plan", json_body=body).json()
    scene = preview["scene"]
    assert scene["creative_prompt_modified"] is True
    assert scene["scene_only_prompt_modified"] is False
    assert scene["compiled_prompt"] == contaminated_creative
    assert scene["scene_only_compiled_prompt"] == original_scene_only
    lowered = scene["scene_only_compiled_prompt"].lower()
    for forbidden in ("handmade", "glaze", "ceramic", "preserve"):
        assert forbidden not in lowered

    created = call(
        app,
        "POST",
        "/api/v1/collections",
        json_body={**body, "expected_plan_hash": preview["plan_hash"]},
        headers={"Idempotency-Key": "prompt-edit-no-hybrid-leak"},
    )
    assert created.status_code == 201, created.text
    final = wait_collection(app, created.json()["id"])
    assert final["status"] == "succeeded", final
    run_dir = Path(app.state.supervisor.runs_root) / final["candidates"][0]["run_id"]
    manifest = json.loads((run_dir / "manifest.json").read_text())
    effective = manifest["background_source"]["effective_prompt"]
    assert contaminated_creative not in effective
    assert "handmade" not in effective.lower()
    assert "glaze" not in effective.lower()
    assert (
        manifest["background_source"]["reference_images_passed_to_scene_generation"]
        == 0
    )
    assert (
        manifest["background_source"]["prompt_contract"]
        == "objectloom.scene_only_brief.v1"
    )
    child = (
        Path(app.state.supervisor.runs_root)
        / manifest["background_source"]["creative_run_id"]
    )
    child_manifest = json.loads((child / "manifest.json").read_text())
    assert child_manifest["inputs"] == {}
    assert contaminated_creative not in child_manifest["prompt"]["effective"]
    assert child_manifest["prompt_lineage"]["scene_only_prompt"]["modified"] is False


def test_hybrid_scene_only_override_independent_and_effective_in_worker(app_factory):
    app = app_factory()
    ref = upload(app)
    preset = {s["id"]: s for s in call(app, "GET", "/api/v1/scenes").json()}[
        "quiet-gallery"
    ]
    edited_scene_only = (
        "Photorealistic empty gallery set with pale plaster wall, warm limestone floor "
        "and soft daylight only; completely vacant with no objects."
    )
    body = plan_body(
        ref["id"],
        methods=[{"method_id": "hybrid_local", "candidate_count": 1}],
        scene_extra={
            "scene_only_prompt": {
                "contract": "objectloom.scene_only_brief.v1",
                "raw_prompt": edited_scene_only,
            }
        },
    )
    preview = call(app, "POST", "/api/v1/collections/plan", json_body=body).json()
    scene = preview["scene"]
    assert scene["prompt_source"] == "preset_edited"
    assert scene["creative_prompt_modified"] is False
    assert scene["scene_only_prompt_modified"] is True
    assert scene["compiled_prompt"] == preset["compiled_prompt"]
    assert scene["scene_only_compiled_prompt"] == edited_scene_only
    assert (
        scene["original_scene_only_compiled_prompt"]
        == preset["scene_only_compiled_prompt"]
    )
    assert any("Hybrid scene-only" in w for w in preview["warnings"])

    created = call(
        app,
        "POST",
        "/api/v1/collections",
        json_body={**body, "expected_plan_hash": preview["plan_hash"]},
        headers={"Idempotency-Key": "prompt-edit-hybrid-only"},
    )
    assert created.status_code == 201, created.text
    final = wait_collection(app, created.json()["id"])
    assert final["status"] == "succeeded", final
    run_dir = Path(app.state.supervisor.runs_root) / final["candidates"][0]["run_id"]
    manifest = json.loads((run_dir / "manifest.json").read_text())
    assert edited_scene_only in manifest["background_source"]["effective_prompt"]
    assert (
        edited_scene_only
        in manifest["prompt_lineage"]["scene_only_prompt"]["effective_prompt"]
    )
    assert manifest["prompt_lineage"]["scene_only_prompt"]["modified"] is True
    assert (
        manifest["prompt_lineage"]["scene_only_prompt"]["original_prompt"]
        == preset["scene_only_compiled_prompt"]
    )
    assert manifest["prompt_lineage"]["creative_prompt"]["modified"] is False
    assert (
        manifest["background_source"]["reference_images_passed_to_scene_generation"]
        == 0
    )
    child_manifest = json.loads(
        (
            Path(app.state.supervisor.runs_root)
            / manifest["background_source"]["creative_run_id"]
            / "manifest.json"
        ).read_text()
    )
    assert edited_scene_only in child_manifest["prompt"]["effective"]
    assert child_manifest["inputs"] == {}


def test_prompt_override_validation_and_locked_scene_warning(app_factory):
    app = app_factory()
    ref = upload(app)
    background = upload(app, kind="background", name="backdrop.png")

    empty_cases = [
        {"custom_prompt": {"raw_prompt": "   "}},
        {"scene_only_prompt": {"raw_prompt": "   "}},
        {"custom_prompt": {"scene": ""}},
        {"scene_only_prompt": {"scene": ""}},
    ]
    for scene_extra in empty_cases:
        response = call(
            app,
            "POST",
            "/api/v1/collections/plan",
            json_body=plan_body(
                ref["id"],
                methods=[{"method_id": "creative_local", "candidate_count": 1}],
                scene_extra=scene_extra,
            ),
        )
        assert response.status_code == 400, (scene_extra, response.text)
        assert response.json()["detail"]["code"] == "invalid_input"

    too_long_raw = call(
        app,
        "POST",
        "/api/v1/collections/plan",
        json_body=plan_body(
            ref["id"],
            methods=[{"method_id": "creative_local", "candidate_count": 1}],
            scene_extra={"custom_prompt": {"raw_prompt": "x" * 6001}},
        ),
    )
    assert too_long_raw.status_code == 422
    too_long_structured = call(
        app,
        "POST",
        "/api/v1/collections/plan",
        json_body=plan_body(
            ref["id"],
            methods=[{"method_id": "creative_local", "candidate_count": 1}],
            scene_extra={
                "custom_prompt": {
                    "scene": "a" * 2000,
                    "surface": "b" * 2000,
                    "lighting": "c" * 2000,
                    "composition": "d" * 2000,
                }
            },
        ),
    )
    assert too_long_structured.status_code == 400
    assert "6000" in too_long_structured.json()["detail"]["message"]

    locked_edit = plan_body(
        ref["id"],
        scene_mode="scene_locked",
        methods=[{"method_id": "hybrid_locked", "candidate_count": 1}],
        scene_extra={
            "custom_prompt": {
                "raw_prompt": "Edited prose that must not alter locked background."
            }
        },
        background_upload_id=background["id"],
    )
    locked = call(app, "POST", "/api/v1/collections/plan", json_body=locked_edit).json()
    assert locked["scene"]["creative_prompt_modified"] is True
    assert locked["scene"]["mode"] == "scene_locked"
    assert any("does not modify or regenerate" in w for w in locked["warnings"])
    assert any(
        "not modified by generative prompt edits" in w for w in locked["warnings"]
    )
    assert locked["candidates"][0]["deterministic"] is True
