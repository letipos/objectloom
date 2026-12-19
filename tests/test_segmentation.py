"""Segmentation wrapper tests. No model weights, no network: rembg is replaced
by a stub module wherever the wrapper would import it."""

from __future__ import annotations

import hashlib
import subprocess
import sys
import types
import warnings

import pytest
from PIL import Image

from objectloom import segmentation
from objectloom.contracts import (
    MissingDependencyError,
    ModelUnavailableError,
    SegmentationError,
)
from objectloom.segmentation import BiRefNetSegmenter, verify_model_file


def _model_file(tmp_path, content=b"fake-model-bytes"):
    path = tmp_path / "birefnet-general.onnx"
    path.write_bytes(content)
    return path, hashlib.md5(content, usedforsecurity=False).hexdigest()


class _FakeSession:
    def __init__(
        self, providers=("CPUExecutionProvider",), mask=None, emit_warning=False
    ):
        self.inner_session = types.SimpleNamespace(
            get_providers=lambda: list(providers)
        )
        self.mask = mask
        self.emit_warning = emit_warning
        self.calls = 0

    def predict(self, image):
        self.calls += 1
        if self.emit_warning:
            warnings.warn("overflow encountered in exp", RuntimeWarning, stacklevel=1)
        return [self.mask if self.mask is not None else Image.new("L", image.size, 255)]


def _install_fake_rembg(monkeypatch, tmp_path, session, *, call_download=False):
    model, md5 = _model_file(tmp_path)
    monkeypatch.setattr(segmentation, "_rembg_cached_model", lambda: model)
    monkeypatch.setattr(segmentation, "MODEL_MD5", md5)
    module = types.ModuleType("rembg")
    module.download = types.SimpleNamespace(retrieve=lambda *a, **k: "downloaded!")
    module.created = []

    def new_session(name, **kwargs):
        module.created.append((name, kwargs))
        if call_download:
            module.download.retrieve("https://example.invalid/model.onnx")
        return session

    module.new_session = new_session
    monkeypatch.setitem(sys.modules, "rembg", module)
    return module


def test_verify_model_file_accepts_matching_checksum(tmp_path):
    path, md5 = _model_file(tmp_path)
    info = verify_model_file(path, md5)
    assert info["file_sha256"] == hashlib.sha256(b"fake-model-bytes").hexdigest()
    assert info["file_size_bytes"] == len(b"fake-model-bytes")
    assert info["file_name"] == "birefnet-general.onnx"


def test_verify_model_file_rejects_missing_file(tmp_path):
    with pytest.raises(ModelUnavailableError, match="not cached"):
        verify_model_file(tmp_path / "absent.onnx", "0" * 32)


def test_verify_model_file_rejects_checksum_mismatch_without_refetch(tmp_path):
    path, _ = _model_file(tmp_path)
    with pytest.raises(ModelUnavailableError, match="checksum"):
        verify_model_file(path, "0" * 32)


def test_missing_cached_model_fails_before_any_session_is_created(monkeypatch):
    monkeypatch.setattr(segmentation, "_rembg_cached_model", lambda: None)
    sentinel = types.ModuleType("rembg")  # importing names from it would fail loudly
    monkeypatch.setitem(sys.modules, "rembg", sentinel)
    segmenter = BiRefNetSegmenter()
    with pytest.raises(ModelUnavailableError, match="downloads are disabled"):
        segmenter.segment(Image.new("RGB", (4, 4)))
    assert segmenter._session is None


def test_invalid_cached_model_fails_before_any_session_is_created(
    monkeypatch, tmp_path
):
    path, _ = _model_file(tmp_path, b"truncated")
    monkeypatch.setattr(segmentation, "_rembg_cached_model", lambda: path)
    sentinel = types.ModuleType("rembg")
    monkeypatch.setitem(sys.modules, "rembg", sentinel)
    with pytest.raises(ModelUnavailableError, match="checksum"):
        BiRefNetSegmenter().segment(Image.new("RGB", (4, 4)))


def test_session_is_created_lazily_once_and_reused(monkeypatch, tmp_path):
    session = _FakeSession()
    rembg = _install_fake_rembg(monkeypatch, tmp_path, session)
    segmenter = BiRefNetSegmenter()
    assert rembg.created == []  # nothing at construction time
    first = segmenter.segment(Image.new("RGB", (8, 6)))
    second = segmenter.segment(Image.new("RGB", (8, 6)))
    assert len(rembg.created) == 1
    assert rembg.created[0] == (
        "birefnet-general",
        {"providers": ["CPUExecutionProvider"]},
    )
    assert session.calls == 2
    assert first.init_seconds > 0.0
    assert second.init_seconds == 0.0
    assert first.inference_seconds > 0.0
    assert first.mask.mode == "L"
    assert first.mask.size == (8, 6)
    assert first.model["execution_provider_actual"] == ["CPUExecutionProvider"]
    assert first.model["md5_verified"] is True


def test_non_cpu_execution_provider_is_rejected(monkeypatch, tmp_path):
    session = _FakeSession(
        providers=("CoreMLExecutionProvider", "CPUExecutionProvider")
    )
    _install_fake_rembg(monkeypatch, tmp_path, session)
    with pytest.raises(SegmentationError, match="CPU provider"):
        BiRefNetSegmenter().segment(Image.new("RGB", (4, 4)))


def test_download_attempts_during_session_creation_are_blocked(monkeypatch, tmp_path):
    rembg = _install_fake_rembg(
        monkeypatch, tmp_path, _FakeSession(), call_download=True
    )
    original = rembg.download.retrieve
    with pytest.raises(ModelUnavailableError, match="download attempt blocked"):
        BiRefNetSegmenter().segment(Image.new("RGB", (4, 4)))
    assert rembg.download.retrieve is original  # guard is removed again


def test_numerical_warnings_are_recorded_and_not_suppressed_globally(
    monkeypatch, tmp_path
):
    _install_fake_rembg(monkeypatch, tmp_path, _FakeSession(emit_warning=True))
    filters_before = list(warnings.filters)
    output = BiRefNetSegmenter().segment(Image.new("RGB", (4, 4)))
    assert output.warnings == ("RuntimeWarning: overflow encountered in exp (x1)",)
    assert warnings.filters == filters_before


@pytest.mark.parametrize("mask", [Image.new("RGB", (4, 4)), Image.new("L", (5, 5))])
def test_malformed_mask_from_model_is_rejected(monkeypatch, tmp_path, mask):
    _install_fake_rembg(monkeypatch, tmp_path, _FakeSession(mask=mask))
    with pytest.raises(SegmentationError, match="unexpected mode or size"):
        BiRefNetSegmenter().segment(Image.new("RGB", (4, 4)))


def test_inference_errors_are_sanitized(monkeypatch, tmp_path):
    class Exploding(_FakeSession):
        def predict(self, image):
            raise RuntimeError("secret /Users/someone/token=abc")

    _install_fake_rembg(monkeypatch, tmp_path, Exploding())
    with pytest.raises(SegmentationError) as info:
        BiRefNetSegmenter().segment(Image.new("RGB", (4, 4)))
    assert "secret" not in str(info.value)


def test_non_rgb_input_is_rejected():
    with pytest.raises(SegmentationError, match="RGB"):
        BiRefNetSegmenter().segment(Image.new("L", (4, 4)))


def test_importing_the_package_does_not_load_segmentation_runtime():
    code = (
        "import sys, objectloom, objectloom.cli, objectloom.pipeline, objectloom.segmentation;"
        "bad = [m for m in ('rembg', 'onnxruntime', 'mlx', 'mflux', 'torch') if m in sys.modules];"
        "sys.exit(1 if bad else 0)"
    )
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def test_missing_rembg_raises_typed_sanitized_error(monkeypatch):
    # ``None`` in sys.modules makes ``import rembg`` raise ImportError, as in a
    # fresh environment without the ``vision`` dependency group.
    monkeypatch.setitem(sys.modules, "rembg", None)
    segmenter = BiRefNetSegmenter()
    with pytest.raises(MissingDependencyError) as info:
        segmenter.segment(Image.new("RGB", (4, 4)))
    assert info.value.code == "missing_dependency"
    assert "vision" in str(info.value)
    assert "/" not in str(info.value).replace("(see README.md)", "")  # no paths
    assert segmenter._session is None


def test_missing_session_factory_after_cache_check_is_also_typed(monkeypatch, tmp_path):
    path, md5 = _model_file(tmp_path)
    monkeypatch.setattr(segmentation, "_rembg_cached_model", lambda: path)
    monkeypatch.setattr(segmentation, "MODEL_MD5", md5)
    monkeypatch.setitem(sys.modules, "rembg", None)
    with pytest.raises(MissingDependencyError):
        BiRefNetSegmenter().segment(Image.new("RGB", (4, 4)))


def test_missing_dependency_is_distinct_from_missing_model():
    assert MissingDependencyError.code != ModelUnavailableError.code
