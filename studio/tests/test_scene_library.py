"""Private generated scene-library resolution and scene-locked selection tests."""

from __future__ import annotations

import asyncio
import hashlib
import json
from io import BytesIO
from pathlib import Path

import httpx
from PIL import Image

from objectloom.studio.api import create_app

PLUGIN = Path(__file__).parent / "fake_worker_plugin.py"


def png_bytes(width: int = 96, height: int = 128, color=(170, 150, 130)):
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


def write_scene_run(runs: Path, run_id: str, *, with_reference: bool = False):
    d = runs / run_id
    d.mkdir(parents=True)
    data = png_bytes(320, 240)
    (d / "output.png").write_bytes(data)
    inputs = {}
    if with_reference:
        inputs["reference"] = {"file_name": "reference.png"}
    manifest = {
        "schema_version": 1,
        "kind": "creative",
        "run_id": run_id,
        "technical_status": "succeeded",
        "identity_review_status": "not_reviewed",
        "timestamps": {
            "started_at_utc": "2026-12-22T10:00:00+00:00",
            "finished_at_utc": "2026-12-22T10:00:20+00:00",
        },
        "backend": {"name": "local", "actual_model": "mflux-q8"},
        "prompt": {"effective": "empty scene"},
        "inputs": inputs,
        "artifacts": {
            "output": {
                "path": "output.png",
                "sha256": hashlib.sha256(data).hexdigest(),
                "size_bytes": len(data),
                "format": "PNG (lossless)",
            }
        },
        "cost": None,
        "failure": None,
    }
    (d / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return hashlib.sha256(data).hexdigest()


def write_registry(state: Path, scene_id: str, run_id: str):
    state.mkdir(parents=True, exist_ok=True)
    registry = {
        "schema": "objectloom.scene_library.assets.v1",
        "visibility": "private_review_pending_publication_rights_review",
        "scenes": {
            scene_id: {
                "run_id": run_id,
                "artifact_key": "output",
                "generation": {
                    "generation_id": "test-generation",
                    "seed": 6101,
                    "steps": 16,
                    "width": 320,
                    "height": 240,
                    "model": "mflux-community/flux-3-image-klein-mflux-q8",
                    "quantization": "q8",
                    "prompt_sha256": "b" * 64,
                    "generated_at": "2026-12-22T10:00:20+00:00",
                },
            }
        },
    }
    (state / "scene-library.json").write_text(json.dumps(registry), encoding="utf-8")


def test_scene_library_manifest_replaces_preview_and_exposes_provenance(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    run_id = "20261222T100000000000Z-aaaa1111-creative"
    sha = write_scene_run(runs, run_id)
    state = tmp_path / "state"
    write_registry(state, "quiet-gallery", run_id)
    app = create_app(runs, state_root=state, worker_plugin=PLUGIN, allow_cloud=False)
    try:
        scenes = call(app, "GET", "/api/v1/scenes").json()
        by_id = {scene["id"]: scene for scene in scenes}
        gallery = by_id["quiet-gallery"]
        assert gallery["preview_kind"] == "generated_photograph"
        assert gallery["preview_image"] == f"/api/v1/runs/{run_id}/artifacts/output"
        assert gallery["generated_scene"]["run_id"] == run_id
        assert gallery["generated_scene"]["seed"] == 6101
        assert gallery["generated_scene"]["quantization"] == "q8"
        assert (
            gallery["generated_scene"]["visibility"]
            == "private_review_pending_publication_rights_review"
        )
        # Other presets and custom scene retain their procedural fallbacks.
        for scene_id in (
            "quiet-craft-natural-canvas-v3-1",
            "quiet-craft-natural-canvas-v2",
            "mediterranean-minimal",
            "sculptural-editorial",
            "custom-scene",
        ):
            assert by_id[scene_id]["preview_kind"] == "procedural_illustration"
            assert by_id[scene_id]["preview_image"].startswith("/scenes/")
        image = call(app, "GET", f"/api/v1/runs/{run_id}/artifacts/output")
        assert image.status_code == 200
        assert hashlib.sha256(image.content).hexdigest() == sha
    finally:
        app.state.collections.close()
        app.state.supervisor.close()


def test_missing_or_referenced_scene_artifact_keeps_procedural_fallback(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    state = tmp_path / "state"
    write_registry(state, "quiet-gallery", "20261222T100000000000Z-missingx-creative")
    app = create_app(runs, state_root=state, worker_plugin=PLUGIN, allow_cloud=False)
    try:
        gallery = {
            scene["id"]: scene for scene in call(app, "GET", "/api/v1/scenes").json()
        }["quiet-gallery"]
        assert gallery["preview_kind"] == "procedural_illustration"
        assert gallery["preview_image"] == "/scenes/quiet-gallery.png"
        assert gallery["generated_scene"] is None
    finally:
        app.state.collections.close()
        app.state.supervisor.close()

    # Reference-based creative outputs are never mistaken for scene assets.
    referenced_run = "20261222T100000000000Z-bbbb2222-creative"
    write_scene_run(runs, referenced_run, with_reference=True)
    write_registry(state, "quiet-gallery", referenced_run)
    app = create_app(runs, state_root=state, worker_plugin=PLUGIN, allow_cloud=False)
    try:
        gallery = {
            scene["id"]: scene for scene in call(app, "GET", "/api/v1/scenes").json()
        }["quiet-gallery"]
        assert gallery["preview_kind"] == "procedural_illustration"
        backgrounds = call(app, "GET", "/api/v1/backgrounds").json()
        assert all(item["run_id"] != referenced_run for item in backgrounds)
    finally:
        app.state.collections.close()
        app.state.supervisor.close()


def test_v2_generated_preview_lineage_is_preserved_and_not_relabelled_v31(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    run_id = "20261222T100000000000Z-dddd4444-creative"
    write_scene_run(runs, run_id)
    state = tmp_path / "state"
    write_registry(state, "quiet-craft-natural-canvas-v2", run_id)
    app = create_app(runs, state_root=state, worker_plugin=PLUGIN, allow_cloud=False)
    try:
        scenes = {
            scene["id"]: scene for scene in call(app, "GET", "/api/v1/scenes").json()
        }
        v2 = scenes["quiet-craft-natural-canvas-v2"]
        v31 = scenes["quiet-craft-natural-canvas-v3-1"]
        assert v2["preview_kind"] == "generated_photograph"
        assert v2["preview_image"] == f"/api/v1/runs/{run_id}/artifacts/output"
        assert v2["generated_scene"]["run_id"] == run_id
        # V3.1 uses the approved procedural fallback labelled illustrative and
        # does not claim the V2 generated artifact as a verified V3.1 render.
        assert v31["preview_kind"] == "procedural_illustration"
        assert v31["preview_image"] == "/scenes/quiet-craft-natural-canvas-v2.png"
        assert v31["generated_scene"] is None
        assert "not a verified v3.1" in v31["preview_note"].lower()
        assert "v2" in v31["preview_note"].lower()
    finally:
        app.state.collections.close()
        app.state.supervisor.close()


def test_generated_scene_artifact_is_selectable_for_scene_locked_plan(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    run_id = "20261222T100000000000Z-cccc3333-creative"
    write_scene_run(runs, run_id)
    state = tmp_path / "state"
    write_registry(state, "quiet-gallery", run_id)
    app = create_app(runs, state_root=state, worker_plugin=PLUGIN, allow_cloud=False)
    try:
        backgrounds = call(app, "GET", "/api/v1/backgrounds").json()
        option = next(item for item in backgrounds if item["run_id"] == run_id)
        assert option["artifact_key"] == "output"
        assert option["label"] == "Scene library · Quiet Gallery (v1)"
        assert (option["width"], option["height"]) == (320, 240)

        upload = call(
            app,
            "POST",
            "/api/v1/uploads",
            params={"kind": "reference", "filename": "product.png"},
            content=png_bytes(),
            headers={"Content-Type": "application/octet-stream"},
        )
        assert upload.status_code == 201, upload.text
        plan = call(
            app,
            "POST",
            "/api/v1/collections/plan",
            json_body={
                "reference_upload_id": upload.json()["id"],
                "scene": {
                    "scene_id": "quiet-gallery",
                    "mode": "scene_locked",
                },
                "methods": [{"method_id": "hybrid_locked", "candidate_count": 1}],
                "advanced": {
                    "seed": 42,
                    "steps": 2,
                    "width": 128,
                    "height": 160,
                    "quantization": "q8",
                },
                "historical_background": {
                    "run_id": run_id,
                    "artifact_key": "output",
                },
            },
        )
        assert plan.status_code == 200, plan.text
        payload = plan.json()
        assert payload["background"]["label"] == ("Scene library · Quiet Gallery (v1)")
        assert payload["background"]["kind"] == "archive"
        assert payload["candidates"][0]["method_id"] == "hybrid_locked"
    finally:
        app.state.collections.close()
        app.state.supervisor.close()
