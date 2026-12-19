"""BiRefNet-general segmentation wrapper (rembg 2.0.94 / onnxruntime, CPU).

Adapted from ``notebooks/10_automatic_segmentation.ipynb`` cell 0
(``new_session("birefnet-general")`` + ``remove(..., only_mask=True)``).
Differences:

* ``session.predict`` is called directly. ``remove(only_mask=True)`` does the
  same (``post_process_mask=False``) but additionally runs a second EXIF
  transpose; Objectloom normalizes orientation exactly once in ``imaging``.
* ``rembg``/``onnxruntime`` are imported lazily; importing ``objectloom`` never
  loads a model.
* The cached model file is verified (MD5 published in rembg's own
  ``BiRefNetSessionGeneral.download_models``) *before* a session is created,
  and rembg's downloader is replaced by a function that raises while the
  session is built. rembg itself returns an existing file without hash check,
  but would otherwise download if the file were absent; neither can happen here.
* Execution provider is pinned to CPU and the provider actually used is
  checked and recorded.
* Numerical warnings emitted during inference (rembg's sigmoid can overflow in
  ``np.exp`` for very negative logits, which correctly yields 0) are recorded,
  not suppressed.
"""

from __future__ import annotations

import hashlib
import time
import warnings
from collections import Counter
from importlib import metadata
from pathlib import Path
from typing import Any
from unittest import mock

from PIL import Image

from objectloom.contracts import (
    MissingDependencyError,
    ModelUnavailableError,
    SegmentationError,
    SegmentationOutput,
)

MODEL_NAME = "birefnet-general"
MODEL_FILENAME = "birefnet-general.onnx"
# From rembg 2.0.94, sessions/birefnet_general.py::BiRefNetSessionGeneral.download_models
MODEL_MD5 = "7a35a0141cbbc80de11d9c9a28f52697"
CPU_PROVIDER = "CPUExecutionProvider"
_HASH_CHUNK = 8 * 1024 * 1024
_MISSING_VISION = (
    "segmentation dependencies (rembg, onnxruntime) are not installed or cannot be imported; "
    "provision the 'vision' dependency group (see README.md)"
)
_NOT_CACHED = "segmentation model is not cached; downloads are disabled, no network access attempted"


def _rembg_cached_model() -> Path | None:
    """Where rembg would look for the model (honours REMBG_HOME / U2NET_HOME),
    or ``None`` if no cached file exists. Never downloads."""
    try:
        from rembg.sessions.birefnet_general import BiRefNetSessionGeneral
    except ImportError:
        raise MissingDependencyError(_MISSING_VISION) from None

    found = BiRefNetSessionGeneral.resolve_existing(MODEL_FILENAME)
    return Path(found) if found else None


def verify_model_file(path: Path, expected_md5: str) -> dict[str, Any]:
    """Hash the cached model and compare with ``expected_md5`` (single pass)."""
    path = Path(path)
    if not path.is_file():
        raise ModelUnavailableError(_NOT_CACHED)
    md5 = hashlib.md5(usedforsecurity=False)
    sha256 = hashlib.sha256()
    size = 0
    try:
        with path.open("rb") as handle:
            while chunk := handle.read(_HASH_CHUNK):
                md5.update(chunk)
                sha256.update(chunk)
                size += len(chunk)
    except OSError:
        raise ModelUnavailableError(
            "cached segmentation model cannot be read"
        ) from None
    if md5.hexdigest() != expected_md5.lower():
        raise ModelUnavailableError(
            "cached segmentation model failed checksum verification; "
            "downloads are disabled, no re-fetch attempted"
        )
    return {
        "file_name": path.name,
        "file_size_bytes": size,
        "file_sha256": sha256.hexdigest(),
    }


def _refuse_download(*_args: object, **_kwargs: object) -> str:
    raise ModelUnavailableError("model download attempt blocked")


def _version(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


class BiRefNetSegmenter:
    """Lazy, reusable BiRefNet-general session. Satisfies ``Segmenter``."""

    def __init__(self) -> None:
        self._session: Any | None = None
        self._model_info: dict[str, Any] | None = None

    def _initialize(self) -> tuple[Any, dict[str, Any]]:
        cached = _rembg_cached_model()
        if cached is None:
            raise ModelUnavailableError(_NOT_CACHED)
        info = verify_model_file(cached, MODEL_MD5)

        try:
            from rembg import download as rembg_download
            from rembg import new_session
        except ImportError:
            raise MissingDependencyError(_MISSING_VISION) from None

        try:
            with mock.patch.object(rembg_download, "retrieve", _refuse_download):
                session = new_session(MODEL_NAME, providers=[CPU_PROVIDER])
        except ModelUnavailableError:
            raise
        except Exception:  # noqa: BLE001 - third-party errors are mapped to a sanitized error
            raise SegmentationError(
                "segmentation session could not be created"
            ) from None
        actual = list(session.inner_session.get_providers())
        if actual != [CPU_PROVIDER]:
            raise SegmentationError(
                "segmentation session is not running on the CPU provider"
            )
        model_info = {
            "name": MODEL_NAME,
            "runtime": "rembg",
            "expected_md5": MODEL_MD5,
            "md5_verified": True,
            **info,
            "execution_provider_requested": [CPU_PROVIDER],
            "execution_provider_actual": actual,
            "rembg_version": _version("rembg"),
            "onnxruntime_version": _version("onnxruntime"),
            "post_processing": "none (soft alpha from rembg predict, no matting)",
        }
        return session, model_info

    def segment(self, image: Image.Image) -> SegmentationOutput:
        if image.mode != "RGB":
            raise SegmentationError("segmentation input must be RGB")
        init_seconds = 0.0
        if self._session is None or self._model_info is None:
            started = time.perf_counter()
            self._session, self._model_info = self._initialize()
            init_seconds = time.perf_counter() - started

        started = time.perf_counter()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                masks = self._session.predict(image)
            except Exception:  # noqa: BLE001 - third-party errors are mapped to a sanitized error
                raise SegmentationError("segmentation inference failed") from None
        inference_seconds = time.perf_counter() - started

        if len(masks) != 1:
            raise SegmentationError(
                "segmentation returned an unexpected number of masks"
            )
        mask = masks[0]
        if mask.mode != "L" or mask.size != image.size:
            raise SegmentationError("segmentation mask has an unexpected mode or size")
        counts = Counter(
            f"{w.category.__name__}: {str(w.message)[:200]}" for w in caught
        )
        recorded = tuple(f"{text} (x{n})" for text, n in sorted(counts.items()))
        return SegmentationOutput(
            mask=mask,
            model=dict(self._model_info),
            init_seconds=init_seconds,
            inference_seconds=inference_seconds,
            warnings=recorded,
        )
