"""M6.2 scene-only prompt contract and FC-01 regression tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from helpers import StubCreativeBackend, StubSegmenter, noise_rgb, save_rgb

from objectloom.contracts import (
    CreativeBrief,
    HybridRequest,
    InvalidInputError,
    SceneOnlyBrief,
)
from objectloom.hybrid_pipeline import compile_empty_scene_prompt, run_hybrid

# Recorded FC-01 effective prompt (private runtime provenance retained outside
# the public repository; sanitized failure-case summary in docs).
FC01_EFFECTIVE_PROMPT = (
    "Empty minimalist product photography environment. Create an authentic "
    "product photograph of the referenced handmade object for a small "
    "independent studio. Place the object on a continuous, gently curved, warm "
    "off-white natural cotton canvas backdrop extending seamlessly from beneath "
    "the object into the background, with no visible horizon line, tabletop "
    "edge, wall junction or fabric fold. Illuminate the scene with soft natural "
    "window light from the upper left, very subtle diffuse light and shadow "
    "variation, realistic soft contact shadows and restrained contrast; avoid "
    "strong sunlight patterns, dramatic shadows and artificial lighting "
    "effects. Use a balanced portrait composition with sufficient negative "
    "space around the entire object and keep the whole object sharply in focus "
    "with natural photographic perspective and accurate colours. Warm, quiet, "
    "intimate and believable; preserve the referenced object's proportions, "
    "geometry, glaze, patterns, metallic components where applicable, surface "
    "texture and handmade imperfections; avoid props, additional objects, "
    "pedestals, decorative fabrics, exaggerated saturation, artificial glow, "
    "heavy background blur or synthetic 3D-render aesthetics. The scene must "
    "provide a stable horizontal support surface in the lower-third surface "
    "with a generous, completely clear centered placement area ready for "
    "product placement. Completely empty studio setting, clean support "
    "surface, unobstructed placement area, no products, no bottles, no "
    "teapots, no cups, no vessels, no props, no text, no typography."
)

FC01_CREATIVE_BRIEF = CreativeBrief(
    scene=(
        "Create an authentic product photograph of the referenced handmade "
        "object for a small independent studio."
    ),
    surface=(
        "Place the object on a continuous, gently curved, warm off-white natural "
        "cotton canvas backdrop extending seamlessly from beneath the object into "
        "the background, with no visible horizon line, tabletop edge, wall "
        "junction or fabric fold."
    ),
    lighting=(
        "Illuminate the scene with soft natural window light from the upper left, "
        "very subtle diffuse light and shadow variation, realistic soft contact "
        "shadows and restrained contrast; avoid strong sunlight patterns, "
        "dramatic shadows and artificial lighting effects."
    ),
    composition=(
        "Use a balanced portrait composition with sufficient negative space "
        "around the entire object and keep the whole object sharply in focus "
        "with natural photographic perspective and accurate colours."
    ),
    mood=(
        "Warm, quiet, intimate and believable; preserve the referenced object's "
        "proportions, geometry, glaze, patterns, metallic components where "
        "applicable, surface texture and handmade imperfections; avoid props, "
        "additional objects, pedestals, decorative fabrics, exaggerated "
        "saturation, artificial glow, heavy background blur or synthetic "
        "3D-render aesthetics."
    ),
)


def test_recorded_fc01_creative_brief_is_rejected_for_empty_scene():
    assert FC01_CREATIVE_BRIEF.compile_prompt().startswith(
        "Create an authentic product photograph of the referenced handmade object"
    )
    with pytest.raises(InvalidInputError, match="Legacy CreativeBrief"):
        compile_empty_scene_prompt(FC01_CREATIVE_BRIEF)
    # The recorded effective prompt is retained strictly as historical
    # evidence and is not the product-free scene-library prompt.
    assert "handmade object" in FC01_EFFECTIVE_PROMPT
    assert "glaze" in FC01_EFFECTIVE_PROMPT


def test_fc01_hybrid_request_legacy_brief_fails_before_scene_generation(tmp_path):
    ref_file = save_rgb(tmp_path / "product.png", noise_rgb(1))

    class SpyBackend(StubCreativeBackend):
        def __init__(self):
            super().__init__()
            self.calls = 0

        def generate(self, request, effective_prompt, run_dir):
            self.calls += 1
            return super().generate(request, effective_prompt, run_dir)

    spy = SpyBackend()
    req = HybridRequest(
        reference=ref_file,
        output_dir=tmp_path / "runs",
        scene_brief=FC01_CREATIVE_BRIEF,
        backend="local",
    )
    with pytest.raises(Exception) as exc_info:
        run_hybrid(req, segmenter=StubSegmenter(), creative_backend=spy)
    assert "Legacy CreativeBrief" in str(exc_info.value)
    assert spy.calls == 0
    failed_runs = list((tmp_path / "runs").iterdir())
    assert len(failed_runs) == 1
    manifest = json.loads((failed_runs[0] / "manifest.json").read_text())
    assert manifest["technical_status"] == "failed"
    assert manifest["failure"]["code"] == "invalid_input"
    assert "Legacy CreativeBrief" in manifest["failure"]["message"]


def test_scene_only_brief_compiles_product_free_prompt(tmp_path):
    ref_file = save_rgb(tmp_path / "product.png", noise_rgb(1))
    scene_only = SceneOnlyBrief(
        scene="Photorealistic interior photograph of an empty photography studio set.",
        surface="Seamless warm off-white natural cotton canvas sweep.",
        lighting="Soft natural window light from the upper left.",
        composition="Clear unoccupied foreground surface with generous open space.",
        mood="Warm, quiet, believable empty studio set.",
    )
    prompt = compile_empty_scene_prompt(scene_only)
    lowered = prompt.lower()
    for forbidden in (
        "handmade object",
        "referenced object",
        "preserve",
        "glaze",
        "ceramic",
        "vessel",
        "teapot",
        "bottle",
        "no products",
    ):
        assert forbidden not in lowered

    backend = StubCreativeBackend(model_name="mock-scene")
    req = HybridRequest(
        reference=ref_file,
        output_dir=tmp_path / "runs",
        scene_only_brief=scene_only,
        backend="local",
    )
    result = run_hybrid(req, segmenter=StubSegmenter(), creative_backend=backend)
    manifest = json.loads(result.manifest_path.read_text())
    source = manifest["background_source"]
    assert source["kind"] == "generated"
    assert source["prompt_contract"] == "objectloom.scene_only_brief.v1"
    assert source["scene_only_input_source"] == "explicit_scene_only_brief"
    assert source["reference_images_passed_to_scene_generation"] == 0
    assert source["product_preservation_instructions_passed"] is False
    child = next(
        d for d in (tmp_path / "runs").iterdir() if d.name == result.background_run_id
    )
    child_manifest = json.loads((child / "manifest.json").read_text())
    assert child_manifest["inputs"] == {}
    assert "handmade object" not in child_manifest["prompt"]["effective"]
    assert "glaze" not in child_manifest["prompt"]["effective"]
    assert "referenced" not in child_manifest["prompt"]["effective"]


def test_hybrid_request_rejects_multiple_scene_sources(tmp_path):
    with pytest.raises(InvalidInputError, match="only one scene generation input"):
        HybridRequest(
            reference=Path("ref.png"),
            output_dir=Path("runs"),
            scene_prompt="Explicit empty scene",
            scene_only_brief=SceneOnlyBrief(scene="Empty studio"),
        )
