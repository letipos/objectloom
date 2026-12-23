"""Creative pipeline orchestration (M2).

Compiles creative brief into a deterministic scene-focused prompt ->
loads and records reference image(s) if provided ->
dispatches to chosen inference backend (BFL cloud or MFLUX local) ->
saves generated output lossless PNG ->
records structured manifest with experiment metadata and cost tracking.

Does not claim deterministic pixel-level reproduction of stochastic generative
inference; keeps identity_review_status as 'not_reviewed'.
"""

from __future__ import annotations

import dataclasses
import platform
import time
from collections.abc import Iterator
from contextlib import contextmanager
from importlib import metadata
from pathlib import Path
from typing import Any

from PIL import Image

from objectloom.backends.base import CreativeBackend
from objectloom.backends.bfl import BFLCloudBackend
from objectloom.backends.bfl_flux31 import BFLFlux31QualityBackend
from objectloom.backends.mflux import MFLUXLocalBackend
from objectloom.contracts import (
    FLUX31_QUALITY_MODEL_CLOUD,
    IDENTITY_NOT_REVIEWED,
    MANIFEST_SCHEMA_VERSION,
    RUN_STATUS_FAILED,
    RUN_STATUS_SUCCEEDED,
    BackendError,
    CreativeRequest,
    CreativeResult,
    ObjectloomError,
    RunFailedError,
    UnsupportedParameterError,
)
from objectloom.imaging import (
    NormalizedImage,
    load_normalized_rgb,
)
from objectloom.runstore import (
    create_run_dir,
    save_bytes_exclusive,
    save_png_exclusive,
    sha256_file,
    utc_now,
    write_json_atomic,
)

_PACKAGES = (
    "objectloom",
    "numpy",
    "pillow",
    "httpx",
    "mflux",
    "mlx",
    "rembg",
    "onnxruntime",
)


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


def _select_default_backend(
    backend_name: str, model: str | None = None
) -> CreativeBackend:
    canonical = backend_name.lower().strip()
    if canonical in ("bfl", "bfl-api", "cloud"):
        if model == FLUX31_QUALITY_MODEL_CLOUD:
            return BFLFlux31QualityBackend()
        return BFLCloudBackend()
    if canonical in ("local", "mflux", "mflux-local"):
        return MFLUXLocalBackend()
    raise UnsupportedParameterError(
        f"Unknown backend '{backend_name}'; supported: 'local', 'cloud'"
    )


def run_creative(
    request: CreativeRequest,
    backend: CreativeBackend | None = None,
) -> CreativeResult:
    """Execute one Creative Mode generation run."""
    started_at = utc_now()
    t_start = time.perf_counter()
    run_id, run_dir = create_run_dir(request.output_dir, started_at, label="creative")

    if backend is None:
        backend = _select_default_backend(request.backend, request.model)

    effective_prompt = request.brief.compile_prompt()

    timings: dict[str, float] = {}
    artifacts: dict[str, dict[str, Any]] = {}
    manifest: dict[str, Any] = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "kind": "creative",
        "run_id": run_id,
        "technical_status": RUN_STATUS_FAILED,
        "identity_review_status": IDENTITY_NOT_REVIEWED,
        "identity_review_note": (
            "Creative mode generative inference does not guarantee pixel preservation "
            "or product identity."
        ),
        "timestamps": {
            "started_at_utc": started_at.isoformat(),
            "finished_at_utc": None,
        },
        "backend": {
            "name": request.backend,
            "requested_model": request.model,
            "actual_model": None,
            "quantization": request.quantization,
            "seed": request.seed,
            "steps": request.steps,
            "width": request.width,
            "height": request.height,
            "metadata": None,
        },
        "prompt": {
            "user_prompt": (
                request.brief.raw_prompt
                if request.brief.raw_prompt is not None
                else {
                    "scene": request.brief.scene,
                    "surface": request.brief.surface,
                    "lighting": request.brief.lighting,
                    "composition": request.brief.composition,
                    "mood": request.brief.mood,
                }
            ),
            "compiled_prompt": effective_prompt,
            "effective": effective_prompt,
            "upsampling_policy": (
                "provider_automatic"
                if request.backend in ("bfl", "bfl-api", "cloud")
                else "none"
            ),
            "upsampled_prompt": None,
            "brief": {
                "scene": request.brief.scene,
                "surface": request.brief.surface,
                "lighting": request.brief.lighting,
                "composition": request.brief.composition,
                "mood": request.brief.mood,
                "raw_prompt": request.brief.raw_prompt,
            },
        },
        "inputs": {},
        "artifacts": artifacts,
        "cost": None,
        "timings_seconds": timings,
        "packages": _package_versions(),
        "requested_parameters": {
            "backend": request.backend,
            "model": request.model,
            "quantization": request.quantization,
            "seed": request.seed,
            "steps": request.steps,
            "width": request.width,
            "height": request.height,
            "reference_count": len(request.references),
            "max_pixels": request.max_pixels,
        },
        "effective_parameters": None,
        "lineage": {
            "parent_run_id": None,
            "reference_hashes": [],
            "provider_request_id": None,
        },
        "prompt_lineage": (
            dict(request.prompt_lineage) if request.prompt_lineage is not None else None
        ),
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
        # Step 1: Write prompt file artifact
        prompt_path = run_dir / "prompt.txt"
        prompt_path.write_text(effective_prompt, encoding="utf-8")
        artifacts["prompt"] = {
            "path": "prompt.txt",
            "sha256": sha256_file(prompt_path),
            "size_bytes": prompt_path.stat().st_size,
            "format": "text/plain; charset=utf-8",
        }

        # Step 2: Load and save reference image(s) if provided (F01: Reference provenance)
        saved_reference_paths: list[Path] = []
        if request.references:
            with timed("load_references"):
                refs_input_info = []
                for idx, ref_path in enumerate(request.references):
                    ref_loaded = load_normalized_rgb(
                        ref_path, role="reference", max_pixels=request.max_pixels
                    )
                    file_name = (
                        "reference.png"
                        if len(request.references) == 1
                        else f"reference_{idx}.png"
                    )
                    art_name = (
                        "reference"
                        if len(request.references) == 1
                        else f"reference_{idx}"
                    )
                    saved_path = put_image(art_name, file_name, ref_loaded.image)
                    saved_reference_paths.append(saved_path)
                    refs_input_info.append(_describe_input(ref_path, ref_loaded))
                manifest["inputs"]["references"] = refs_input_info
                if len(refs_input_info) == 1:
                    manifest["inputs"]["reference"] = refs_input_info[0]

        # Step 3: Run backend generation with normalized references (F01)
        backend_request = (
            dataclasses.replace(
                request,
                references=tuple(saved_reference_paths),
                reference=saved_reference_paths[0] if saved_reference_paths else None,
            )
            if saved_reference_paths
            else request
        )

        with timed("generation"):
            exec_result = backend.generate(backend_request, effective_prompt, run_dir)

        # Step 4: Validate output image mode and dimensions (F05)
        if exec_result.image.mode != "RGB":
            raise BackendError(
                f"Generated output mode '{exec_result.image.mode}' is not RGB"
            )
        if exec_result.image.size != (request.width, request.height):
            raise BackendError(
                f"Generated output dimensions {exec_result.image.size} do not match "
                f"requested dimensions ({request.width}, {request.height})"
            )

        timings["model_initialization"] = exec_result.init_seconds
        timings["inference"] = exec_result.inference_seconds

        manifest["backend"]["actual_model"] = exec_result.model_name
        manifest["backend"]["metadata"] = dict(exec_result.metadata)
        if "effective_seed" in exec_result.metadata:
            manifest["backend"]["requested_seed"] = request.seed
            manifest["backend"]["seed"] = exec_result.metadata["effective_seed"]
        if "effective_steps" in exec_result.metadata:
            manifest["backend"]["requested_steps"] = request.steps
            manifest["backend"]["steps"] = exec_result.metadata["effective_steps"]
        manifest["prompt"]["upsampled_prompt"] = exec_result.metadata.get(
            "upsampled_prompt"
        )
        manifest["cost"] = dict(exec_result.cost)
        metadata_effective = exec_result.metadata.get("effective_parameters")
        manifest["effective_parameters"] = (
            dict(metadata_effective)
            if isinstance(metadata_effective, dict)
            else {
                "backend": request.backend,
                "model": exec_result.model_name,
                "width": request.width,
                "height": request.height,
                "seed": request.seed,
                "steps": request.steps,
                "reference_count": len(request.references),
            }
        )
        reference_hashes = [
            item.get("sha256")
            for item in manifest["inputs"].get("references", [])
            if isinstance(item, dict) and isinstance(item.get("sha256"), str)
        ]
        manifest["lineage"] = {
            "parent_run_id": None,
            "reference_hashes": reference_hashes,
            "provider_request_id": exec_result.metadata.get("request_id"),
            "provider_submission_state_file": (
                (exec_result.metadata.get("submission_state") or {}).get("file_name")
                if isinstance(exec_result.metadata.get("submission_state"), dict)
                else None
            ),
            "provider_submission_state_sha256": (
                (exec_result.metadata.get("submission_state") or {}).get("sha256")
                if isinstance(exec_result.metadata.get("submission_state"), dict)
                else None
            ),
        }

        # Step 4: Write output image. Provider-original PNG bytes are preserved
        # verbatim when supplied so embedded Content Credentials are not lost.
        with timed("write_output"):
            if (
                exec_result.original_bytes is not None
                and exec_result.original_format == "PNG"
            ):
                output_path = run_dir / "output.png"
                save_bytes_exclusive(exec_result.original_bytes, output_path)
                artifacts["output"] = {
                    "path": "output.png",
                    "sha256": sha256_file(output_path),
                    "size_bytes": output_path.stat().st_size,
                    "format": "PNG (provider-original bytes preserved)",
                    "provider_original_bytes_preserved": True,
                }
            else:
                output_path = put_image("output", "output.png", exec_result.image)

        stage = "write_manifest"
        finish(RUN_STATUS_SUCCEEDED)

    except Exception as exc:
        if isinstance(exc, ObjectloomError):
            code, message = exc.code, str(exc)
            if getattr(exc, "request_id", None):
                if manifest["backend"]["metadata"] is None:
                    manifest["backend"]["metadata"] = {}
                manifest["backend"]["metadata"]["request_id"] = exc.request_id
            if getattr(exc, "cost", None):
                manifest["cost"] = dict(exc.cost)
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

    return CreativeResult(
        run_id=run_id,
        run_dir=run_dir,
        status=RUN_STATUS_SUCCEEDED,
        manifest_path=run_dir / "manifest.json",
        output_path=output_path,
        effective_prompt=effective_prompt,
        backend=request.backend,
        model=exec_result.model_name,
        seed=request.seed,
        steps=request.steps,
        timings=timings,
        cost=manifest["cost"],
        manifest=manifest,
    )
