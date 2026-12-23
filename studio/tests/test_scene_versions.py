"""Quiet Craft Natural Canvas V3.1 versioning and historical V2 compatibility."""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import time
from pathlib import Path

import httpx
import pytest
from PIL import Image

from objectloom.studio.api import create_app

PLUGIN = Path(__file__).parent / "fake_worker_plugin.py"

V31_ID = "quiet-craft-natural-canvas-v3-1"
V2_ID = "quiet-craft-natural-canvas-v2"

V31_CREATIVE_PROMPT = (
    "Create an authentic product photograph of the referenced handmade object "
    "for a small independent studio. Place the object on a continuous, gently "
    "curved, warm ivory natural cotton canvas backdrop extending seamlessly "
    "from beneath the object into the background, with no visible horizon "
    "line, tabletop edge or wall junction. The canvas should be smoothly "
    "stretched, with a fine, subtle woven texture and gentle organic tonal "
    "variations. Avoid prominent wrinkles, creases, coarse fabric texture or "
    "visible folds. The background should remain understated and visually "
    "calm.\n\n"
    "Illuminate the scene with warm, directional natural sunlight from the "
    "upper left, creating a distinct, realistically defined cast shadow "
    "extending towards the lower right, natural contact shadows and gentle "
    "highlights on the glazed surfaces. Use moderately pronounced contrast "
    "while preserving detail in both highlights and shadows; avoid harsh "
    "artificial lighting effects.\n\n"
    "Use a balanced portrait composition with sufficient negative space around "
    "the entire object and keep the whole object sharply in focus with natural "
    "photographic perspective and accurate colours. Warm, tactile, quiet, "
    "intimate and believable; preserve the referenced object's proportions, "
    "geometry, glaze, patterns, metallic components where applicable, surface "
    "texture and handmade imperfections; avoid props, additional objects, "
    "pedestals, decorative fabrics, exaggerated saturation, artificial glow, "
    "heavy background blur or synthetic 3D-render aesthetics."
)

V31_SCENE_ONLY_PROMPT = (
    "Photorealistic interior photograph of an empty photography studio set. A "
    "continuous, gently curved, warm ivory natural cotton canvas backdrop "
    "extends seamlessly from the bare foreground floor into the background, "
    "with no visible horizon line, tabletop edge or wall junction. The canvas "
    "is smoothly stretched, with a fine, subtle woven texture and gentle "
    "organic tonal variations. Avoid prominent wrinkles, creases, coarse "
    "fabric texture or visible folds.\n\n"
    "Warm, directional natural sunlight enters from the upper left, creating "
    "gentle directional illumination, natural tonal gradients and moderately "
    "pronounced contrast while retaining detail in highlights and shadows. "
    "The atmosphere is warm, tactile, quiet and believable, with realistic "
    "photographic perspective and restrained editorial styling.\n\n"
    "Keep the centre and lower portion of the scene completely clear and "
    "unoccupied. The backdrop and foreground must remain empty, with no "
    "products, ceramics, vessels, props, furniture, pedestals, decorative "
    "objects or text. Do not introduce isolated cast shadows from nonexistent "
    "foreground objects."
)

# Historical V2 prompt hashes. V2 prompt definitions must remain byte-identical.
V2_CREATIVE_SHA256 = "ed00cf4cca11a749e5e532c04fd65a23e69f271b60d5305fd19b6f156af9f2df"
V2_SCENE_ONLY_SHA256 = (
    "db18b989318a99e37844a723d8775c6ac3dd42fd6c52b067359f63c4b410c5f9"
)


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


def upload(app):
    response = call(
        app,
        "POST",
        "/api/v1/uploads",
        params={"kind": "reference", "filename": "product.png"},
        content=png_bytes(),
        headers={"Content-Type": "application/octet-stream"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def plan_body(ref_id, *, scene_id=V31_ID, methods=None, scene_extra=None):
    scene = {"scene_id": scene_id, "mode": "style_consistent"}
    if scene_extra:
        scene.update(scene_extra)
    return {
        "reference_upload_id": ref_id,
        "scene": scene,
        "methods": methods or [{"method_id": "creative_local", "candidate_count": 1}],
        "advanced": {
            "seed": 42,
            "steps": 2,
            "width": 128,
            "height": 160,
            "quantization": "q8",
        },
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


def test_v31_is_first_default_preset_with_exact_prompts_and_metadata(app_factory):
    app = app_factory()
    scenes = call(app, "GET", "/api/v1/scenes").json()
    assert scenes[0]["id"] == V31_ID
    assert scenes[0]["name"] == "Quiet Craft — Natural Canvas V3.1"
    v31 = {scene["id"]: scene for scene in scenes}[V31_ID]
    assert v31["version"] == "3.1"
    assert v31["material"] == (
        "Smoothly stretched warm ivory cotton canvas with fine woven texture."
    )
    assert v31["atmosphere"] == (
        "Warm, tactile, understated, artisanal editorial photography."
    )
    assert v31["lighting"] == (
        "Directional natural sunlight from the upper left, moderately "
        "pronounced contrast."
    )
    assert v31["shadow_direction"] == (
        "Distinct natural cast shadow towards the lower right."
    )
    assert v31["compiled_prompt"] == V31_CREATIVE_PROMPT
    assert v31["scene_only_compiled_prompt"] == V31_SCENE_ONLY_PROMPT
    assert v31["scene_only_prompt"]["contract"] == "objectloom.scene_only_brief.v1"
    assert v31["scene_only_compiled_prompt"] != v31["compiled_prompt"]
    assert "handmade object" in v31["compiled_prompt"].lower()
    lowered = v31["scene_only_compiled_prompt"].lower()
    for creative_only in (
        "referenced",
        "preserve",
        "glaze",
        "handmade object",
    ):
        assert creative_only not in lowered
    # Existing approved public fallback is labelled as illustrative, not a
    # verified V3.1 render, and does not relabel the generated V2 preview.
    assert v31["preview_kind"] == "procedural_illustration"
    assert v31["preview_image"] == "/scenes/quiet-craft-natural-canvas-v2.png"
    note = v31["preview_note"].lower()
    assert "illustrative" in note
    assert "not a verified v3.1" in note
    assert "v2" in note


def test_historical_v2_prompts_and_version_are_preserved(app_factory):
    app = app_factory()
    scenes = {scene["id"]: scene for scene in call(app, "GET", "/api/v1/scenes").json()}
    assert V2_ID in scenes
    v2 = scenes[V2_ID]
    assert v2["version"] == "2"
    assert v2["name"] == "Quiet Craft — Natural Canvas V2"
    assert (
        hashlib.sha256(v2["compiled_prompt"].encode()).hexdigest() == V2_CREATIVE_SHA256
    )
    assert (
        hashlib.sha256(v2["scene_only_compiled_prompt"].encode()).hexdigest()
        == V2_SCENE_ONLY_SHA256
    )
    assert "soft natural window light" in v2["compiled_prompt"].lower()
    assert "warm off-white" in v2["compiled_prompt"].lower()


def test_v31_plan_and_candidate_lineage_match_exact_prompts(app_factory):
    app = app_factory()
    ref = upload(app)
    body = plan_body(ref["id"])
    preview = call(app, "POST", "/api/v1/collections/plan", json_body=body)
    assert preview.status_code == 200, preview.text
    plan = preview.json()
    assert plan["scene"]["id"] == V31_ID
    assert plan["scene"]["version"] == "3.1"
    assert plan["scene"]["compiled_prompt"] == V31_CREATIVE_PROMPT
    assert plan["scene"]["scene_only_compiled_prompt"] == V31_SCENE_ONLY_PROMPT
    assert plan["scene"]["original_compiled_prompt"] == V31_CREATIVE_PROMPT
    assert plan["scene"]["original_scene_only_compiled_prompt"] == V31_SCENE_ONLY_PROMPT
    assert plan["scene"]["prompt_source"] == "preset_default"
    assert plan["scene"]["creative_prompt_modified"] is False
    assert plan["scene"]["scene_only_prompt_modified"] is False

    created = call(
        app,
        "POST",
        "/api/v1/collections",
        json_body={**body, "expected_plan_hash": plan["plan_hash"]},
        headers={"Idempotency-Key": "v31-default-plan"},
    )
    assert created.status_code == 201, created.text
    final = wait_collection(app, created.json()["id"])
    assert final["status"] == "succeeded", final
    run_dir = Path(app.state.supervisor.runs_root) / final["candidates"][0]["run_id"]
    manifest = json.loads((run_dir / "manifest.json").read_text())
    assert manifest["prompt"]["effective"] == V31_CREATIVE_PROMPT

    # A per-collection override changes the plan hash and is recorded, while
    # the global preset remains immutable. Omitting the override restores V3.1.
    override = V31_CREATIVE_PROMPT + " Collection-only override."
    edited_body = plan_body(
        ref["id"], scene_extra={"custom_prompt": {"raw_prompt": override}}
    )
    edited = call(app, "POST", "/api/v1/collections/plan", json_body=edited_body)
    assert edited.status_code == 200, edited.text
    edited_plan = edited.json()
    assert edited_plan["plan_hash"] != plan["plan_hash"]
    assert edited_plan["scene"]["compiled_prompt"] == override
    assert edited_plan["scene"]["original_compiled_prompt"] == V31_CREATIVE_PROMPT
    assert edited_plan["scene"]["scene_only_compiled_prompt"] == V31_SCENE_ONLY_PROMPT
    assert edited_plan["scene"]["creative_prompt_modified"] is True
    assert edited_plan["scene"]["scene_only_prompt_modified"] is False
    assert edited_plan["scene"]["prompt_source"] == "preset_edited"

    restored = call(app, "POST", "/api/v1/collections/plan", json_body=body)
    assert restored.status_code == 200, restored.text
    assert restored.json()["plan_hash"] == plan["plan_hash"]
    assert restored.json()["scene"]["compiled_prompt"] == V31_CREATIVE_PROMPT

    scenes = {scene["id"]: scene for scene in call(app, "GET", "/api/v1/scenes").json()}
    assert scenes[V31_ID]["compiled_prompt"] == V31_CREATIVE_PROMPT


def test_v2_collection_plans_remain_backward_compatible(app_factory):
    app = app_factory()
    ref = upload(app)
    body = plan_body(ref["id"], scene_id=V2_ID)
    plan = call(app, "POST", "/api/v1/collections/plan", json_body=body)
    assert plan.status_code == 200, plan.text
    payload = plan.json()
    assert payload["scene"]["id"] == V2_ID
    assert payload["scene"]["version"] == "2"
    assert payload["scene"]["name"] == "Quiet Craft — Natural Canvas V2"
    assert "soft natural window light" in payload["scene"]["compiled_prompt"].lower()
    assert payload["scene"]["scene_only_compiled_prompt"]
    assert payload["scene"]["prompt_source"] == "preset_default"


def test_v31_hybrid_uses_exact_scene_only_prompt_without_reference(app_factory):
    app = app_factory()
    ref = upload(app)
    body = plan_body(
        ref["id"],
        methods=[{"method_id": "hybrid_local", "candidate_count": 1}],
    )
    preview = call(app, "POST", "/api/v1/collections/plan", json_body=body).json()
    created = call(
        app,
        "POST",
        "/api/v1/collections",
        json_body={**body, "expected_plan_hash": preview["plan_hash"]},
        headers={"Idempotency-Key": "v31-hybrid-scene-only"},
    )
    assert created.status_code == 201, created.text
    final = wait_collection(app, created.json()["id"])
    assert final["status"] == "succeeded", final
    run_dir = Path(app.state.supervisor.runs_root) / final["candidates"][0]["run_id"]
    manifest = json.loads((run_dir / "manifest.json").read_text())
    source = manifest["background_source"]
    assert source["prompt_contract"] == "objectloom.scene_only_brief.v1"
    assert source["reference_images_passed_to_scene_generation"] == 0
    assert source["product_preservation_instructions_passed"] is False
    # The scene-only compilation contract wraps the owner prompt with its
    # product-free framing and placement anchor; the exact prompt is retained.
    assert V31_SCENE_ONLY_PROMPT in source["effective_prompt"]
    assert V31_CREATIVE_PROMPT not in source["effective_prompt"]
    child = Path(app.state.supervisor.runs_root) / source["creative_run_id"]
    child_manifest = json.loads((child / "manifest.json").read_text())
    assert child_manifest["inputs"] == {}
    assert child_manifest["prompt"]["effective"] == source["effective_prompt"]
    assert V31_CREATIVE_PROMPT not in child_manifest["prompt"]["effective"]
