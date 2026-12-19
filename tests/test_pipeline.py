from __future__ import annotations

import hashlib
import json

import numpy as np
import pytest
from helpers import StubSegmenter, make_alpha, noise_rgb, save_rgb
from PIL import Image

from objectloom import pipeline
from objectloom.contracts import (
    AlphaPolicy,
    FidelityRequest,
    ModelUnavailableError,
    RunFailedError,
    SegmentationError,
)
from objectloom.pipeline import run_fidelity

ARTIFACTS = {
    "reference": "reference.png",
    "background": "background.png",
    "mask_raw": "mask_raw.png",
    "mask_effective": "mask_effective.png",
    "output": "output.png",
}


@pytest.fixture
def inputs(tmp_path):
    reference = save_rgb(tmp_path / "ref.png", noise_rgb(1))
    background = save_rgb(tmp_path / "bg.png", noise_rgb(2))
    return reference, background


def _request(inputs, tmp_path, **kwargs):
    return FidelityRequest(inputs[0], inputs[1], tmp_path / "runs", **kwargs)


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _png(path):
    with Image.open(path) as im:
        return np.array(im)


def test_pipeline_runs_without_a_real_model_and_writes_all_artifacts(inputs, tmp_path):
    result = run_fidelity(_request(inputs, tmp_path), StubSegmenter())
    assert result.status == "succeeded"
    for filename in [*ARTIFACTS.values(), "manifest.json"]:
        assert (result.run_dir / filename).is_file()
    assert result.run_dir.parent == tmp_path / "runs"
    assert result.preservation.opaque_pixels > 0
    assert result.preservation.opaque_mismatch_pixels == 0
    assert result.preservation.opaque_max_channel_error == 0


def test_output_uses_original_normalized_foreground_and_background(inputs, tmp_path):
    fg, bg = noise_rgb(1), noise_rgb(2)
    result = run_fidelity(_request(inputs, tmp_path), StubSegmenter())
    out = _png(result.output_path)
    effective = _png(result.run_dir / "mask_effective.png")
    assert np.array_equal(out[effective == 255], fg[effective == 255])  # opaque: exact
    assert np.array_equal(out[effective == 0], bg[effective == 0])  # transparent: exact
    partial = effective == 100  # partial alpha is blended, not copied
    expected = (
        fg[partial].astype(int) * 100 + bg[partial].astype(int) * 155 + 127
    ) // 255
    assert np.array_equal(out[partial], expected.astype(np.uint8))
    assert np.array_equal(_png(result.run_dir / "reference.png"), fg)
    assert np.array_equal(_png(result.run_dir / "background.png"), bg)


def test_alpha_policy_is_applied_and_both_masks_are_preserved(inputs, tmp_path):
    raw = make_alpha()
    result = run_fidelity(_request(inputs, tmp_path), StubSegmenter(raw))
    assert np.array_equal(
        _png(result.run_dir / "mask_raw.png"), raw
    )  # raw mask untouched
    effective = _png(result.run_dir / "mask_effective.png")
    snapped = int(((raw >= 250) & (raw != 255)).sum())
    assert int((effective == 255).sum()) == int((raw == 255).sum()) + snapped
    assert np.array_equal(
        effective[raw < 250], raw[raw < 250]
    )  # intermediate values unchanged
    alpha = result.manifest["alpha"]
    assert alpha["snapped_to_opaque_pixels"] == snapped
    assert alpha["changed_pixels"] == snapped
    assert alpha["raw"]["opaque_pixels"] == int((raw == 255).sum())
    assert alpha["effective"]["opaque_pixels"] == int((effective == 255).sum())
    assert result.manifest["policies"]["alpha"]["opaque_threshold"] == 250


def test_disabled_snapping_changes_nothing(inputs, tmp_path):
    raw = make_alpha()
    request = _request(inputs, tmp_path, alpha_policy=AlphaPolicy(opaque_threshold=255))
    result = run_fidelity(request, StubSegmenter(raw))
    assert np.array_equal(_png(result.run_dir / "mask_effective.png"), raw)
    assert result.manifest["alpha"]["changed_pixels"] == 0
    assert result.preservation.opaque_pixels == int((raw == 255).sum())


def test_manifest_contents_and_hashes(inputs, tmp_path):
    result = run_fidelity(
        _request(inputs, tmp_path),
        StubSegmenter(init_seconds=0.25, inference_seconds=0.5),
    )
    manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    assert manifest == json.loads(json.dumps(result.manifest))
    assert manifest["schema_version"] == 1
    assert manifest["run_id"] == result.run_dir.name
    assert manifest["technical_status"] == "succeeded"
    assert manifest["identity_review_status"] == "not_reviewed"
    assert manifest["failure"] is None
    assert manifest["inputs"]["reference"]["sha256"] == _sha(inputs[0])
    assert manifest["inputs"]["background"]["sha256"] == _sha(inputs[1])
    assert manifest["inputs"]["reference"]["file_name"] == "ref.png"
    assert manifest["inputs"]["reference"]["original_size"] == [64, 48]
    assert manifest["inputs"]["reference"]["normalized_size"] == [64, 48]
    assert (
        manifest["inputs"]["background"]["fit"]["policy"]
        == "unchanged_matching_dimensions"
    )
    for name, filename in ARTIFACTS.items():
        entry = manifest["artifacts"][name]
        assert entry["path"] == filename  # relative
        assert entry["sha256"] == _sha(result.run_dir / filename)
    timings = manifest["timings_seconds"]
    assert timings["model_initialization"] == 0.25
    assert timings["segmentation_inference"] == 0.5
    assert timings["total_wall_clock"] >= timings["segmentation"] >= 0
    for key in ("load_reference", "load_background", "compose", "verify"):
        assert key in timings
    assert manifest["segmentation"]["model"]["name"] == "stub"
    assert manifest["packages"]["numpy"] and manifest["packages"]["pillow"]
    preservation = manifest["preservation"]
    assert preservation["invariant_satisfied"] is True
    assert preservation["opaque_rgb_mismatch_pixels"] == 0
    assert preservation["opaque_max_channel_error"] == 0
    assert 0 < preservation["opaque_coverage"] < 1
    effective = manifest["alpha"]["effective"]
    opaque, nonzero, pixels = (
        effective["opaque_pixels"],
        effective["nonzero_pixels"],
        effective["pixels"],
    )
    for block in (preservation, effective):
        assert (
            block["opaque_coverage"]
            == block["opaque_coverage_of_image"]
            == opaque / pixels
        )
        assert block["opaque_coverage_of_nontransparent_mask"] == opaque / nonzero
    started = manifest["timestamps"]["started_at_utc"]
    assert started <= manifest["timestamps"]["finished_at_utc"]
    assert str(tmp_path) not in json.dumps(manifest)  # no absolute paths
    assert not list(result.run_dir.glob(".*"))  # no temp files left


def test_runs_are_unique_and_never_overwrite_each_other(inputs, tmp_path):
    first = run_fidelity(_request(inputs, tmp_path), StubSegmenter())
    hashes = {p.name: _sha(p) for p in first.run_dir.iterdir()}
    second = run_fidelity(_request(inputs, tmp_path), StubSegmenter())
    assert first.run_id != second.run_id
    assert first.run_dir != second.run_dir
    assert {p.name: _sha(p) for p in first.run_dir.iterdir()} == hashes


def test_segmenter_receives_the_normalized_foreground_and_orientation_is_applied_once(
    tmp_path,
):
    array = noise_rgb(31)
    image = Image.fromarray(array)
    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 270 degrees -> 48 x 64
    image.save(tmp_path / "ref.png", exif=exif)
    save_rgb(tmp_path / "bg.png", noise_rgb(32, (64, 48)))
    stub = StubSegmenter(make_alpha((64, 48)))
    result = run_fidelity(
        FidelityRequest(tmp_path / "ref.png", tmp_path / "bg.png", tmp_path / "r"), stub
    )
    assert stub.seen_sizes == [(48, 64)]
    assert result.manifest["inputs"]["reference"]["exif_orientation"] == 6
    assert result.manifest["inputs"]["reference"]["original_size"] == [64, 48]
    assert result.manifest["inputs"]["reference"]["normalized_size"] == [48, 64]
    saved = _png(result.run_dir / "reference.png")
    assert saved.shape == (64, 48, 3)
    assert np.array_equal(
        saved, stub.seen_arrays[0]
    )  # exactly what was segmented/composited
    assert np.array_equal(
        _png(result.output_path)[make_alpha((64, 48)) == 255],
        saved[make_alpha((64, 48)) == 255],
    )


def test_different_background_size_is_fitted_and_the_foreground_is_never_resized(
    tmp_path,
):
    save_rgb(tmp_path / "ref.png", noise_rgb(41))
    save_rgb(tmp_path / "bg.png", noise_rgb(42, (150, 200)))
    result = run_fidelity(
        FidelityRequest(tmp_path / "ref.png", tmp_path / "bg.png", tmp_path / "r"),
        StubSegmenter(),
    )
    fit = result.manifest["inputs"]["background"]["fit"]
    assert fit["policy"] == "cover_crop"
    assert fit["source_size"] == [200, 150]
    assert fit["effective_size"] == [64, 48]
    assert fit["interpolation"] == "LANCZOS"
    assert "centered" in fit["alignment"]
    out = _png(result.output_path)
    assert out.shape == (48, 64, 3)
    opaque = make_alpha() == 255
    assert np.array_equal(out[opaque], noise_rgb(41)[opaque])


@pytest.mark.parametrize(
    "alpha",
    [
        np.zeros((48, 64), np.uint8),
        np.full((48, 64), 255, np.uint8),
        np.full((48, 64), 100, np.uint8),
    ],
    ids=["empty", "fully-opaque", "no-opaque-pixels"],
)
def test_degenerate_masks_fail_the_run(inputs, tmp_path, alpha):
    with pytest.raises(RunFailedError) as info:
        run_fidelity(_request(inputs, tmp_path), StubSegmenter(alpha))
    assert info.value.error_code == "invalid_mask"
    manifest = json.loads((info.value.run_dir / "manifest.json").read_text())
    assert manifest["technical_status"] == "failed"
    assert manifest["failure"]["code"] == "invalid_mask"
    assert manifest["failure"]["stage"] == "alpha_policy"
    assert not (info.value.run_dir / "output.png").exists()


@pytest.mark.parametrize(
    "mask",
    [Image.new("L", (10, 10), 255), Image.new("RGB", (64, 48), (255, 255, 255))],
    ids=["wrong-size", "wrong-mode"],
)
def test_invalid_mask_geometry_or_mode_fails_the_run(inputs, tmp_path, mask):
    with pytest.raises(RunFailedError) as info:
        run_fidelity(_request(inputs, tmp_path), StubSegmenter(mask))
    assert info.value.error_code == "invalid_mask"
    assert not (info.value.run_dir / "output.png").exists()


def test_missing_and_corrupt_inputs_persist_a_sanitized_failure(tmp_path):
    save_rgb(tmp_path / "bg.png", noise_rgb(2))
    (tmp_path / "corrupt.png").write_bytes(b"garbage")
    for reference, expected in [
        (tmp_path / "missing.png", "does not exist"),
        (tmp_path / "corrupt.png", "cannot be decoded"),
    ]:
        with pytest.raises(RunFailedError) as info:
            run_fidelity(
                FidelityRequest(reference, tmp_path / "bg.png", tmp_path / "r"),
                StubSegmenter(),
            )
        assert info.value.error_code == "invalid_input"
        text = (info.value.run_dir / "manifest.json").read_text()
        manifest = json.loads(text)
        assert manifest["technical_status"] == "failed"
        assert expected in manifest["failure"]["message"]
        assert manifest["failure"]["stage"] == "load_reference"
        assert str(tmp_path) not in text
        assert not (info.value.run_dir / "output.png").exists()


def test_missing_background_fails(inputs, tmp_path):
    request = FidelityRequest(inputs[0], tmp_path / "nope.png", tmp_path / "runs")
    with pytest.raises(RunFailedError, match="background image does not exist"):
        run_fidelity(request, StubSegmenter())


def test_segmentation_errors_propagate_without_fallback(inputs, tmp_path):
    class Failing:
        def segment(self, image):
            raise ModelUnavailableError("segmentation model is not cached")

    with pytest.raises(RunFailedError) as info:
        run_fidelity(_request(inputs, tmp_path), Failing())
    assert info.value.error_code == "model_unavailable"
    manifest = json.loads((info.value.run_dir / "manifest.json").read_text())
    assert manifest["technical_status"] == "failed"
    assert manifest["preservation"] is None
    assert not (info.value.run_dir / "output.png").exists()


def test_unexpected_errors_are_sanitized_in_the_failure_record(inputs, tmp_path):
    class Leaky:
        def segment(self, image):
            raise RuntimeError("token=abc123 /Users/someone/secret")

    with pytest.raises(RunFailedError) as info:
        run_fidelity(_request(inputs, tmp_path), Leaky())
    text = (info.value.run_dir / "manifest.json").read_text()
    assert "abc123" not in text and "/Users/" not in text
    assert json.loads(text)["failure"]["code"] == "internal_error"
    assert "abc123" not in str(info.value)


def test_corrupted_output_causes_a_hard_runtime_failure(inputs, tmp_path, monkeypatch):
    real = pipeline.composite_rgb_alpha

    def corrupting(fg, bg, alpha):
        out = real(fg, bg, alpha).copy()
        y, x = np.argwhere(alpha == 255)[0]
        out[y, x, 2] ^= 1
        return out

    monkeypatch.setattr(pipeline, "composite_rgb_alpha", corrupting)
    with pytest.raises(RunFailedError) as info:
        run_fidelity(_request(inputs, tmp_path), StubSegmenter())
    assert info.value.error_code == "preservation_failed"
    manifest = json.loads((info.value.run_dir / "manifest.json").read_text())
    assert manifest["technical_status"] == "failed"
    assert manifest["failure"]["stage"] == "verify"
    assert manifest["preservation"]["opaque_rgb_mismatch_pixels"] == 1
    assert manifest["preservation"]["opaque_max_channel_error"] == 1
    assert manifest["preservation"]["invariant_satisfied"] is False


def test_failed_manifest_write_is_atomic_and_does_not_report_success(
    inputs, tmp_path, monkeypatch
):
    calls = []
    real = pipeline.write_json_atomic

    def flaky(path, data):
        calls.append(data["technical_status"])
        if len(calls) == 1:
            raise OSError("disk full")
        real(path, data)

    monkeypatch.setattr(pipeline, "write_json_atomic", flaky)
    with pytest.raises(RunFailedError) as info:
        run_fidelity(_request(inputs, tmp_path), StubSegmenter())
    assert calls == ["succeeded", "failed"]
    manifest = json.loads((info.value.run_dir / "manifest.json").read_text())
    assert manifest["technical_status"] == "failed"


def test_segmentation_error_class_is_reported_with_its_code(inputs, tmp_path):
    class Failing:
        def segment(self, image):
            raise SegmentationError("segmentation inference failed")

    with pytest.raises(RunFailedError) as info:
        run_fidelity(_request(inputs, tmp_path), Failing())
    assert info.value.error_code == "segmentation_failed"
