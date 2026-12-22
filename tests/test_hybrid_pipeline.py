from __future__ import annotations

import json

import numpy as np
import pytest
from helpers import StubCreativeBackend, StubSegmenter, noise_rgb, save_rgb
from PIL import Image

from objectloom.contracts import (
    FidelityRequest,
    HybridRequest,
    RunFailedError,
    ShadowParameters,
    SupportAnchor,
)
from objectloom.hybrid_pipeline import run_hybrid
from objectloom.pipeline import run_fidelity


def test_hybrid_pipeline_supplied_background_success(tmp_path):
    ref_file = save_rgb(tmp_path / "product.png", noise_rgb(1))
    bg_file = save_rgb(tmp_path / "studio.png", noise_rgb(2))

    segmenter = StubSegmenter()
    req = HybridRequest(
        reference=ref_file,
        background=bg_file,
        output_dir=tmp_path / "runs",
        shadow=ShadowParameters(enabled=True, opacity=0.5, softness=10.0),
    )
    result = run_hybrid(req, segmenter=segmenter)

    assert result.status == "succeeded"
    assert result.background_run_id is None
    assert result.shadow_applied is True
    assert (result.run_dir / "reference.png").is_file()
    assert (result.run_dir / "background.png").is_file()
    assert (result.run_dir / "mask_raw.png").is_file()
    assert (result.run_dir / "mask_effective.png").is_file()
    assert (result.run_dir / "shadow_mask.png").is_file()
    assert (result.run_dir / "background_shadowed.png").is_file()
    assert (result.run_dir / "output.png").is_file()

    manifest = json.loads(result.manifest_path.read_text())
    assert manifest["schema_version"] == 1
    assert manifest["kind"] == "hybrid"
    assert manifest["technical_status"] == "succeeded"
    assert manifest["identity_review_status"] == "not_reviewed"
    assert manifest["background_source"]["kind"] == "supplied"
    assert manifest["preservation"]["opaque_rgb_mismatch_pixels"] == 0
    assert manifest["preservation"]["opaque_max_channel_error"] == 0
    assert manifest["preservation"]["transparent_rgb_mismatch_pixels"] == 0


def test_hybrid_pipeline_generated_background_mocked_success(tmp_path):
    ref_file = save_rgb(tmp_path / "product.png", noise_rgb(1))
    segmenter = StubSegmenter()
    creative_backend = StubCreativeBackend(model_name="mock-flux-scene")

    req = HybridRequest(
        reference=ref_file,
        scene_prompt="Warm limestone pedestal in minimalist studio",
        backend="cloud",
        output_dir=tmp_path / "runs",
        shadow=ShadowParameters(enabled=True, opacity=0.4),
    )
    result = run_hybrid(req, segmenter=segmenter, creative_backend=creative_backend)

    assert result.status == "succeeded"
    assert result.background_run_id is not None
    assert "-creative" in result.background_run_id
    assert "-hybrid" in result.run_id

    manifest = json.loads(result.manifest_path.read_text())
    assert manifest["background_source"]["kind"] == "generated"
    assert manifest["background_source"]["creative_run_id"] == result.background_run_id
    assert (
        "Photorealistic empty photography studio set"
        in manifest["background_source"]["effective_prompt"]
    )
    assert manifest["background_source"]["prompt_contract"] == (
        "legacy_explicit_raw_scene_prompt"
    )
    assert (
        manifest["background_source"]["reference_images_passed_to_scene_generation"]
        == 0
    )
    assert manifest["preservation"]["opaque_rgb_mismatch_pixels"] == 0


def test_hybrid_pipeline_no_shadow_equivalent_to_fidelity(tmp_path):
    ref_file = save_rgb(tmp_path / "product.png", noise_rgb(10))
    bg_file = save_rgb(tmp_path / "bg.png", noise_rgb(20))

    seg_hybrid = StubSegmenter()
    seg_fidelity = StubSegmenter()

    h_req = HybridRequest(
        reference=ref_file,
        background=bg_file,
        output_dir=tmp_path / "hybrid_runs",
        shadow=ShadowParameters(enabled=False),
    )
    h_res = run_hybrid(h_req, segmenter=seg_hybrid)

    f_req = FidelityRequest(
        reference=ref_file,
        background=bg_file,
        output_dir=tmp_path / "fidelity_runs",
    )
    f_res = run_fidelity(f_req, segmenter=seg_fidelity)

    h_out = np.array(Image.open(h_res.output_path))
    f_out = np.array(Image.open(f_res.output_path))

    # With shadow disabled, output must be mathematically identical to Fidelity Mode
    assert np.array_equal(h_out, f_out)


def test_hybrid_pipeline_opaque_pixels_exact_invariance(tmp_path):
    ref_arr = noise_rgb(42)
    ref_file = save_rgb(tmp_path / "ref.png", ref_arr)
    bg_file = save_rgb(tmp_path / "bg.png", noise_rgb(99))

    segmenter = StubSegmenter()
    req = HybridRequest(
        reference=ref_file,
        background=bg_file,
        output_dir=tmp_path / "runs",
        shadow=ShadowParameters(enabled=True, opacity=0.8, softness=15.0),
    )
    result = run_hybrid(req, segmenter=segmenter)

    output_arr = np.array(Image.open(result.output_path))
    effective_mask_arr = np.array(Image.open(result.run_dir / "mask_effective.png"))

    opaque_region = effective_mask_arr == 255
    assert np.any(opaque_region)
    # The opaque product pixels must be preserved exactly without any modification
    assert np.array_equal(output_arr[opaque_region], ref_arr[opaque_region])


def test_hybrid_pipeline_transparent_region_verified_against_shadowed_background(
    tmp_path,
):
    ref_file = save_rgb(tmp_path / "ref.png", noise_rgb(5))
    bg_file = save_rgb(tmp_path / "bg.png", noise_rgb(15))

    segmenter = StubSegmenter()
    req = HybridRequest(
        reference=ref_file,
        background=bg_file,
        output_dir=tmp_path / "runs",
        shadow=ShadowParameters(enabled=True, opacity=0.6, softness=8.0),
    )
    result = run_hybrid(req, segmenter=segmenter)

    output_arr = np.array(Image.open(result.output_path))
    shadowed_bg_arr = np.array(Image.open(result.run_dir / "background_shadowed.png"))
    effective_mask_arr = np.array(Image.open(result.run_dir / "mask_effective.png"))

    transparent_region = effective_mask_arr == 0
    assert np.any(transparent_region)
    # Transparent region matches shadowed background
    assert np.array_equal(
        output_arr[transparent_region], shadowed_bg_arr[transparent_region]
    )


def test_hybrid_pipeline_preserves_manual_support_anchor(tmp_path):
    ref_file = save_rgb(tmp_path / "ref.png", noise_rgb(1))
    bg_file = save_rgb(tmp_path / "bg.png", noise_rgb(2))

    manual_anchor = SupportAnchor(y=58, x=32, width=28, estimated_automatically=False)
    req = HybridRequest(
        reference=ref_file,
        background=bg_file,
        output_dir=tmp_path / "runs",
        support_anchor=manual_anchor,
    )
    result = run_hybrid(req, segmenter=StubSegmenter())

    assert result.support_anchor == manual_anchor
    manifest = json.loads(result.manifest_path.read_text())
    assert manifest["support_anchor"]["estimated_automatically"] is False
    assert manifest["support_anchor"]["y"] == 58


def test_hybrid_pipeline_segmentation_failure_prevents_scene_generation(tmp_path):
    ref_file = save_rgb(tmp_path / "ref.png", noise_rgb(1))

    class FailingSegmenter(StubSegmenter):
        def segment(self, image):
            from objectloom.contracts import SegmentationError

            raise SegmentationError("Segmentation model failed")

    class SpyCreativeBackend(StubCreativeBackend):
        def __init__(self):
            super().__init__()
            self.was_called = False

        def generate(self, request, effective_prompt):
            self.was_called = True
            return super().generate(request, effective_prompt)

    spy_backend = SpyCreativeBackend()
    req = HybridRequest(
        reference=ref_file,
        scene_prompt="Warm studio pedestal",
        output_dir=tmp_path / "runs",
    )
    with pytest.raises(RunFailedError) as exc_info:
        run_hybrid(req, segmenter=FailingSegmenter(), creative_backend=spy_backend)

    assert exc_info.value.error_code == "segmentation_failed"
    # Segmentation failed before scene generation was invoked -> no billable call made
    assert spy_backend.was_called is False


def test_hybrid_pipeline_failure_persists_failed_manifest(tmp_path):
    ref_file = save_rgb(tmp_path / "ref.png", noise_rgb(1))

    class FailingSegmenter(StubSegmenter):
        def segment(self, image):
            from objectloom.contracts import SegmentationError

            raise SegmentationError("Model internal fault")

    req = HybridRequest(
        reference=ref_file,
        background=save_rgb(tmp_path / "bg.png", noise_rgb(2)),
        output_dir=tmp_path / "runs",
    )
    with pytest.raises(RunFailedError) as exc_info:
        run_hybrid(req, segmenter=FailingSegmenter())

    assert exc_info.value.error_code == "segmentation_failed"
    manifest = json.loads((exc_info.value.run_dir / "manifest.json").read_text())
    assert manifest["technical_status"] == "failed"
    assert manifest["failure"]["code"] == "segmentation_failed"
