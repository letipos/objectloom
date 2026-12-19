from __future__ import annotations

import json

import pytest
from helpers import StubCreativeBackend, noise_rgb, save_rgb

from objectloom.contracts import (
    CreativeBrief,
    CreativeRequest,
    LocalBackendError,
    RunFailedError,
)
from objectloom.creative_pipeline import run_creative


def test_creative_pipeline_text_to_image_success(tmp_path):
    backend = StubCreativeBackend(model_name="stub-flux")
    req = CreativeRequest(
        backend="local",
        output_dir=tmp_path / "runs",
        brief=CreativeBrief(
            scene="Minimalist editorial studio scene",
            surface="warm limestone pedestal",
        ),
        seed=42,
        steps=16,
        width=512,
        height=512,
    )
    result = run_creative(req, backend=backend)

    assert result.status == "succeeded"
    assert result.run_dir.exists()
    assert "-creative" in result.run_id
    assert result.output_path.is_file()
    assert (result.run_dir / "output.png").is_file()
    assert (result.run_dir / "prompt.txt").is_file()

    manifest = json.loads(result.manifest_path.read_text())
    assert manifest["schema_version"] == 1
    assert manifest["kind"] == "creative"
    assert manifest["technical_status"] == "succeeded"
    assert manifest["identity_review_status"] == "not_reviewed"
    assert "prompt" in manifest["artifacts"]
    assert "output" in manifest["artifacts"]
    assert manifest["prompt"]["effective"] == (
        "Minimalist editorial studio scene. warm limestone pedestal."
    )
    assert manifest["prompt"]["compiled_prompt"] == (
        "Minimalist editorial studio scene. warm limestone pedestal."
    )
    assert manifest["prompt"]["upsampling_policy"] == "none"
    assert manifest["backend"]["actual_model"] == "stub-flux"
    assert manifest["cost"]["estimated_usd"] == 0.0


def test_creative_pipeline_reference_conditioning_success(tmp_path):
    ref_file = save_rgb(tmp_path / "product.png", noise_rgb(1))
    backend = StubCreativeBackend()
    req = CreativeRequest(
        backend="local",
        output_dir=tmp_path / "runs",
        brief=CreativeBrief(raw_prompt="Editorial product photo"),
        reference=ref_file,
        seed=100,
        steps=20,
    )
    result = run_creative(req, backend=backend)

    assert result.status == "succeeded"
    assert (result.run_dir / "reference.png").is_file()
    # Verify F01: backend received the saved normalized reference path!
    assert backend.seen_requests[0].reference == result.run_dir / "reference.png"
    manifest = json.loads(result.manifest_path.read_text())
    assert "reference" in manifest["artifacts"]
    assert manifest["inputs"]["reference"]["file_name"] == "product.png"
    assert "sha256" in manifest["inputs"]["reference"]


def test_creative_pipeline_exif_rotation_normalization_provenance(tmp_path):
    # F01: Create an image with EXIF orientation 6 (90 deg CW, shape (32, 64) -> normalized size (32, 64) WxH)
    from PIL import Image

    raw_img = Image.fromarray(noise_rgb(42, (32, 64)))  # H=32, W=64
    exif = raw_img.getexif()
    exif[0x0112] = 6  # Orientation = 6 (transposes to W=32, H=64)
    ref_file = tmp_path / "exif_product.jpg"
    raw_img.save(ref_file, format="JPEG", exif=exif)

    backend = StubCreativeBackend()
    req = CreativeRequest(
        backend="local",
        output_dir=tmp_path / "runs",
        brief=CreativeBrief(raw_prompt="Editorial studio product"),
        reference=ref_file,
    )
    result = run_creative(req, backend=backend)

    assert result.status == "succeeded"
    normalized_ref_path = result.run_dir / "reference.png"
    assert normalized_ref_path.is_file()

    # Backend must receive the normalized reference file
    assert backend.seen_requests[0].reference == normalized_ref_path
    with Image.open(normalized_ref_path) as norm_img:
        assert norm_img.size == (32, 64)  # Transposed from (64, 32)
        assert norm_img.mode == "RGB"

    manifest = json.loads(result.manifest_path.read_text())
    ref_info = manifest["inputs"]["reference"]
    assert ref_info["exif_orientation"] == 6
    assert ref_info["original_size"] == [64, 32]
    assert ref_info["normalized_size"] == [32, 64]


def test_creative_pipeline_validates_output_mode_and_dimensions(tmp_path):
    from PIL import Image

    from objectloom.backends.base import BackendExecutionResult

    # Mismatched dimensions (F05)
    class WrongDimBackend(StubCreativeBackend):
        def generate(self, request, effective_prompt, run_dir):
            return BackendExecutionResult(
                image=Image.fromarray(noise_rgb(1, (128, 128))),
                model_name="stub",
                init_seconds=0.1,
                inference_seconds=0.1,
                cost={"status": "measured"},
            )

    req = CreativeRequest(
        backend="local",
        output_dir=tmp_path / "runs",
        brief=CreativeBrief(raw_prompt="test"),
        width=512,
        height=512,
    )
    with pytest.raises(RunFailedError) as exc_info:
        run_creative(req, backend=WrongDimBackend())

    assert exc_info.value.error_code == "backend_error"
    assert "dimensions" in str(exc_info.value)


def test_creative_pipeline_preserves_request_id_and_cost_on_failure(tmp_path):
    from objectloom.contracts import CloudBackendError

    class FailingCloudBackend(StubCreativeBackend):
        def generate(self, request, effective_prompt, run_dir):
            raise CloudBackendError(
                "Task moderation rejected",
                request_id="req-mod-999",
                cost={"provider_credits": 0.9, "estimated_usd": 0.009},
            )

    req = CreativeRequest(
        backend="cloud",
        output_dir=tmp_path / "runs",
        brief=CreativeBrief(raw_prompt="test"),
    )
    with pytest.raises(RunFailedError) as exc_info:
        run_creative(req, backend=FailingCloudBackend())

    manifest = json.loads((exc_info.value.run_dir / "manifest.json").read_text())
    assert manifest["technical_status"] == "failed"
    assert manifest["backend"]["metadata"]["request_id"] == "req-mod-999"
    assert manifest["cost"]["provider_credits"] == 0.9


def test_creative_pipeline_failure_persists_failed_manifest(tmp_path):
    class FailingBackend(StubCreativeBackend):
        def generate(self, request, effective_prompt, run_dir):
            raise LocalBackendError("Simulated GPU crash")

    req = CreativeRequest(
        backend="local",
        output_dir=tmp_path / "runs",
        brief=CreativeBrief(raw_prompt="Crash test"),
    )
    with pytest.raises(RunFailedError) as exc_info:
        run_creative(req, backend=FailingBackend())

    assert exc_info.value.error_code == "local_backend_error"
    run_dir = exc_info.value.run_dir
    manifest_file = run_dir / "manifest.json"
    assert manifest_file.exists()

    manifest = json.loads(manifest_file.read_text())
    assert manifest["technical_status"] == "failed"
    assert manifest["failure"]["code"] == "local_backend_error"
    assert manifest["failure"]["stage"] == "generation"
