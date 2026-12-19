"""Fidelity pipeline orchestration (M1).

reference + background -> normalize -> segment -> alpha policy -> compose ->
save lossless PNGs -> decode and verify pixel preservation -> manifest.

The original *normalized foreground RGB* is composited; no cutout RGB is used.
Every run gets a unique directory; a failed run persists a sanitized
``manifest.json`` (``technical_status: "failed"``) and raises
``RunFailedError``. There is no silent fallback.
"""

from __future__ import annotations

import platform
import time
from collections.abc import Iterator
from contextlib import contextmanager
from importlib import metadata
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from objectloom.compose import (
    apply_alpha_policy,
    composite_rgb_alpha,
    mask_statistics,
    require_usable_mask,
)
from objectloom.contracts import (
    IDENTITY_NOT_REVIEWED,
    MANIFEST_SCHEMA_VERSION,
    RUN_STATUS_FAILED,
    RUN_STATUS_SUCCEEDED,
    FidelityRequest,
    FidelityResult,
    InvalidMaskError,
    ObjectloomError,
    RunFailedError,
    Segmenter,
)
from objectloom.imaging import (
    BACKGROUND_ALIGNMENT,
    BACKGROUND_INTERPOLATION,
    NormalizedImage,
    fit_background,
    load_normalized_rgb,
    to_rgb_array,
)
from objectloom.runstore import (
    create_run_dir,
    save_png_exclusive,
    sha256_file,
    utc_now,
    write_json_atomic,
)
from objectloom.verify import decode_png_rgb, measure_preservation, require_preserved

_PACKAGES = ("objectloom", "numpy", "pillow", "rembg", "onnxruntime")
_NORMALIZATION_POLICY = {
    "exif_orientation": "applied once at load (ImageOps.exif_transpose); never again",
    "accepted_modes": ["RGB", "L", "P (without transparency)"],
    "icc_with_profile": "embedded RGB profile converted to sRGB; invalid/non-RGB profile is an error",
    "icc_without_profile": "pixel values assumed to be sRGB and left unchanged",
    "foreground_geometry": "never resized, cropped or rotated after normalization",
}


def _package_versions() -> dict[str, str | None]:
    versions: dict[str, str | None] = {}
    for name in _PACKAGES:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
    versions["python"] = platform.python_version()
    return versions


def _describe_input(path: Path, loaded: NormalizedImage) -> dict[str, Any]:
    return {
        "file_name": Path(path).name,
        "sha256": sha256_file(path),
        "size_bytes": Path(path).stat().st_size,
        "original_size": list(loaded.original_size),
        "original_mode": loaded.original_mode,
        "exif_orientation": loaded.exif_orientation,
        "normalized_size": list(loaded.size),
        "color_policy": loaded.color_policy,
    }


def run_fidelity(request: FidelityRequest, segmenter: Segmenter) -> FidelityResult:
    """Execute one Fidelity run. Returns only for a fully verified success."""
    started_at = utc_now()
    t_start = time.perf_counter()
    run_id, run_dir = create_run_dir(request.output_dir, started_at)

    timings: dict[str, float] = {}
    artifacts: dict[str, dict[str, Any]] = {}
    manifest: dict[str, Any] = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "kind": "fidelity",
        "run_id": run_id,
        "technical_status": RUN_STATUS_FAILED,
        "identity_review_status": IDENTITY_NOT_REVIEWED,
        "identity_review_note": (
            "Pixel preservation does not verify segmentation quality or product identity."
        ),
        "timestamps": {
            "started_at_utc": started_at.isoformat(),
            "finished_at_utc": None,
        },
        "policies": {
            "normalization": _NORMALIZATION_POLICY,
            "alpha": {
                "opaque_threshold": request.alpha_policy.opaque_threshold,
                "transparent_threshold": request.alpha_policy.transparent_threshold,
                "rule": "alpha>=opaque_threshold -> 255; alpha<=transparent_threshold -> 0; "
                "others unchanged; no feathering/erosion/dilation/binarisation",
                "status": "provisional engineering policy",
            },
            "background": {
                "matching_dimensions": "pixels preserved unchanged",
                "otherwise": "centered cover-crop, never stretched",
                "interpolation": BACKGROUND_INTERPOLATION,
                "alignment": BACKGROUND_ALIGNMENT,
            },
            "composition": "uint32 integer blend, round to nearest: (fg*a + bg*(255-a) + 127)//255",
            "max_pixels": request.max_pixels,
        },
        "inputs": {},
        "segmentation": None,
        "alpha": None,
        "preservation": None,
        "artifacts": artifacts,
        "timings_seconds": timings,
        "packages": _package_versions(),
        "failure": None,
    }
    stage = "start"

    @contextmanager
    def timed(name: str) -> Iterator[None]:
        nonlocal stage
        stage = name
        begin = time.perf_counter()
        try:
            yield
        finally:
            timings[name] = time.perf_counter() - begin

    def put_image(name: str, filename: str, image: Image.Image) -> Path:
        path = run_dir / filename
        save_png_exclusive(image, path)
        artifacts[name] = {
            "path": filename,
            "sha256": sha256_file(path),
            "size_bytes": path.stat().st_size,
            "format": "PNG (lossless)",
        }
        return path

    def finish(status: str) -> None:
        manifest["technical_status"] = status
        manifest["timestamps"]["finished_at_utc"] = utc_now().isoformat()
        timings["total_wall_clock"] = time.perf_counter() - t_start
        write_json_atomic(run_dir / "manifest.json", manifest)

    try:
        with timed("load_reference"):
            reference = load_normalized_rgb(
                request.reference, role="reference", max_pixels=request.max_pixels
            )
            manifest["inputs"]["reference"] = _describe_input(
                request.reference, reference
            )
        with timed("load_background"):
            background_raw = load_normalized_rgb(
                request.background, role="background", max_pixels=request.max_pixels
            )
            background_image, fit = fit_background(background_raw.image, reference.size)
            manifest["inputs"]["background"] = {
                **_describe_input(request.background, background_raw),
                "fit": fit.as_dict(),
            }
        foreground = to_rgb_array(reference.image)
        background = to_rgb_array(background_image)
        with timed("write_inputs"):
            put_image("reference", "reference.png", reference.image)
            put_image("background", "background.png", background_image)

        with timed("segmentation"):
            seg = segmenter.segment(reference.image)
        timings["model_initialization"] = seg.init_seconds
        timings["segmentation_inference"] = seg.inference_seconds
        manifest["segmentation"] = {
            "model": dict(seg.model),
            "warnings": list(seg.warnings),
        }
        if not isinstance(seg.mask, Image.Image) or seg.mask.mode != "L":
            raise InvalidMaskError("segmentation mask must be an 8-bit grayscale image")
        if seg.mask.size != reference.size:
            raise InvalidMaskError(
                "segmentation mask dimensions do not match the foreground"
            )
        raw = np.array(seg.mask, dtype=np.uint8)
        raw.setflags(write=False)
        with timed("write_raw_mask"):
            put_image("mask_raw", "mask_raw.png", Image.fromarray(raw))

        with timed("alpha_policy"):
            result = apply_alpha_policy(raw, request.alpha_policy)
            effective = result.effective
            manifest["alpha"] = {
                "raw": mask_statistics(raw),
                "effective": mask_statistics(effective),
                "snapped_to_opaque_pixels": result.snapped_to_opaque,
                "snapped_to_transparent_pixels": result.snapped_to_transparent,
                "changed_pixels": result.changed_pixels,
            }
            require_usable_mask(effective)

        with timed("compose"):
            output = composite_rgb_alpha(foreground, background, effective)
        with timed("write_outputs"):
            put_image(
                "mask_effective", "mask_effective.png", Image.fromarray(effective)
            )
            output_path = put_image("output", "output.png", Image.fromarray(output))

        with timed("verify"):
            decoded = decode_png_rgb(output_path)
            report = measure_preservation(foreground, background, decoded, effective)
            manifest["preservation"] = {
                **report.as_dict(),
                "invariant_satisfied": False,
            }
            require_preserved(report)
            manifest["preservation"]["invariant_satisfied"] = True
        stage = "write_manifest"
        finish(RUN_STATUS_SUCCEEDED)
    except Exception as exc:
        if isinstance(exc, ObjectloomError):
            code, message = exc.code, str(exc)
        else:
            code, message = (
                "internal_error",
                f"unexpected internal error ({type(exc).__name__})",
            )
        manifest["failure"] = {"code": code, "stage": stage, "message": message}
        try:
            finish(RUN_STATUS_FAILED)
        except Exception:  # noqa: BLE001 - original failure takes precedence
            message += " (failure record could not be written)"
        raise RunFailedError(
            message, run_id=run_id, run_dir=run_dir, error_code=code
        ) from exc

    return FidelityResult(
        run_id=run_id,
        run_dir=run_dir,
        status=RUN_STATUS_SUCCEEDED,
        manifest_path=run_dir / "manifest.json",
        output_path=output_path,
        preservation=report,
        manifest=manifest,
    )
