"""Supervised local generation jobs with persistent, atomic state.

The web process never runs inference. A single supervisor thread owns a
bounded FIFO queue and spawns one isolated worker subprocess at a time.
Job records are JSON files replaced atomically; worker logs stay local and are
never exposed through the API.

Execution ownership is coordinated across Studio server processes sharing a
state directory with advisory file locks. Only the process holding
``supervisor.lock`` may recover stale jobs or spawn workers; all job-state
mutations are serialized by ``state.lock``.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from objectloom.backends.bfl_flux31 import validate_flux31_dimensions
from objectloom.backends.mflux import MFLUX_QUANTIZATION_MAP, MFLUX_SUPPORTED_MODELS
from objectloom.contracts import (
    DEFAULT_CREATIVE_MODEL_CLOUD,
    FLUX31_QUALITY_MODEL_CLOUD,
    AlphaPolicy,
    CreativeBrief,
    InvalidInputError,
    ObjectloomError,
    SceneOnlyBrief,
    ShadowParameters,
    SupportAnchor,
)
from objectloom.runstore import utc_now, write_json_atomic

from .capabilities import (
    CLOUD_ESTIMATED_CREDITS_PER_IMAGE,
    CLOUD_ESTIMATED_USD_PER_IMAGE,
    CLOUD_PROVIDER,
    MAX_DIMENSION,
    MAX_IMAGE_PIXELS,
    MAX_JOB_INPUT_BYTES,
    MAX_JOB_INPUT_PIXELS,
    MIN_DIMENSION,
    cloud_credential_available,
    cloud_estimate_for_model,
    cloud_model_supports_seed,
    cloud_model_supports_steps,
    cloud_opt_in_enabled,
    local_runtime_status,
    studio_capabilities,
)
from .catalog import historical_background
from .errors import StudioError
from .evaluation import build_evaluation_spec
from .models import (
    EvaluationJobRequest,
    GenerationJob,
    GenerationRequest,
    JobCost,
    JobError,
    JobSummary,
)
from .uploads import UploadStore

JOB_ID = re.compile(r"[a-f0-9]{32}")
IDEMPOTENCY_KEY = re.compile(r"[\x21-\x7e]{1,200}")
CLOUD_BACKENDS = {"cloud", "bfl", "bfl-api"}
TERMINAL = {"succeeded", "failed", "cancelled"}


def _utc_text() -> str:
    return utc_now().isoformat()


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _scrub(message: str, state_root: Path, runs_root: Path) -> str:
    text = " ".join(str(message).split())
    for path in (state_root, runs_root, Path.home()):
        try:
            text = text.replace(str(path.resolve()), "")
            text = text.replace(str(path), "")
        except OSError:
            pass
    text = text.strip()
    return (text or "Generation failed.")[:400]


def _has_brief_content(request: GenerationRequest) -> bool:
    brief = request.brief
    if brief.raw_prompt is not None and brief.raw_prompt.strip():
        return True
    return any(
        bool(getattr(brief, name).strip())
        for name in ("scene", "surface", "lighting", "composition", "mood")
    )


def _compile_brief(request: GenerationRequest) -> str:
    brief = request.brief
    try:
        return CreativeBrief(
            scene=brief.scene,
            surface=brief.surface,
            lighting=brief.lighting,
            composition=brief.composition,
            mood=brief.mood,
            raw_prompt=brief.raw_prompt,
        ).compile_prompt()
    except InvalidInputError as exc:
        raise StudioError("invalid_input", str(exc), 400) from None


def _has_scene_only_content(request: GenerationRequest) -> bool:
    brief = request.scene_only_brief
    if brief is None:
        return False
    if brief.raw_prompt is not None and brief.raw_prompt.strip():
        return True
    return any(
        bool(getattr(brief, name).strip())
        for name in ("scene", "surface", "lighting", "composition", "mood")
    )


def _compile_scene_only_brief(request: GenerationRequest) -> str:
    brief = request.scene_only_brief
    if brief is None:
        raise StudioError(
            "invalid_input",
            "Hybrid generated scenes require an explicit scene-only brief "
            "(scene_only_brief). Legacy creative/product briefs are not accepted "
            "for empty-scene generation (FC-01).",
            400,
        )
    try:
        return SceneOnlyBrief(
            scene=brief.scene,
            surface=brief.surface,
            lighting=brief.lighting,
            composition=brief.composition,
            mood=brief.mood,
            raw_prompt=brief.raw_prompt,
        ).compile_prompt()
    except InvalidInputError as exc:
        raise StudioError("invalid_input", str(exc), 400) from None


def _normalize_backend(value: str | None, allow_cloud: bool) -> str:
    canonical = (value or "").lower().strip()
    if canonical in CLOUD_BACKENDS:
        if not allow_cloud:
            raise StudioError(
                "cloud_disabled",
                "Cloud inference is disabled by default. Set "
                "OBJECTLOOM_STUDIO_ALLOW_CLOUD=1 on the local Studio server to opt in.",
                403,
            )
        if not cloud_credential_available():
            raise StudioError(
                "cloud_unavailable",
                "Cloud execution is enabled but BFL_API_KEY is not configured "
                "in the Studio server environment.",
                503,
            )
        return "cloud"
    if canonical in ("local", "mflux", "mflux-local"):
        return "local"
    if canonical == "":
        return "local"
    raise StudioError(
        "invalid_input",
        "Unsupported backend. Available backends: local, cloud.",
        400,
    )


def _resolve_cloud_model(
    request: GenerationRequest, *, reference_count: int | None = None
) -> str:
    model = request.model.strip() if request.model else None
    if model == "":
        model = None
    supported = {DEFAULT_CREATIVE_MODEL_CLOUD, FLUX31_QUALITY_MODEL_CLOUD}
    if model is not None and model not in supported:
        raise StudioError(
            "invalid_input",
            "Unsupported cloud model. Supported models: "
            f"{DEFAULT_CREATIVE_MODEL_CLOUD}, {FLUX31_QUALITY_MODEL_CLOUD}.",
            400,
        )
    resolved = model or DEFAULT_CREATIVE_MODEL_CLOUD
    if request.quantization:
        raise StudioError(
            "invalid_input",
            "BFL cloud backend does not accept quantization parameters.",
            400,
        )
    if resolved == FLUX31_QUALITY_MODEL_CLOUD:
        if request.mode != "creative":
            raise StudioError(
                "invalid_input",
                "FLUX 3.1 Image Quality is supported only for Creative reference editing in this milestone.",
                400,
            )
        refs = (
            reference_count
            if reference_count is not None
            else len(request.reference_upload_ids)
        )
        if refs < 1:
            raise StudioError(
                "invalid_input",
                "FLUX 3.1 Image Quality currently supports Creative reference editing only; select at least one reference image.",
                400,
            )
    return resolved


def _validate_cloud_authorization(
    request: GenerationRequest,
    *,
    require_reference_disclosure: bool,
    model: str | None = None,
) -> Any:
    resolved_model = model or request.model or DEFAULT_CREATIVE_MODEL_CLOUD
    estimate = cloud_estimate_for_model(resolved_model, request.width, request.height)
    expected_credits = float(estimate["credits"])
    expected_usd = float(estimate["usd"])
    auth = request.cloud_cost_authorization
    if auth is None:
        raise StudioError(
            "cost_authorization_required",
            "Explicit per-job cloud cost authorization is required before submission.",
            400,
        )
    if auth.provider != CLOUD_PROVIDER:
        raise StudioError(
            "invalid_input", "Cloud cost authorization provider must be bfl.", 400
        )
    if not auth.acknowledged:
        raise StudioError(
            "cost_authorization_required",
            "Authorize the estimated cloud cost for this job before submission.",
            400,
        )
    if (
        abs(auth.estimated_credits - expected_credits) > 1e-6
        or abs(auth.estimated_usd - expected_usd) > 1e-6
    ):
        raise StudioError(
            "cost_authorization_mismatch",
            "Authorized estimate does not match the current server estimate "
            f"({expected_credits} credits / USD {expected_usd:.4f} for "
            f"{resolved_model} at {request.width}x{request.height}).",
            409,
        )
    if auth.max_authorized_usd + 1e-9 < expected_usd:
        raise StudioError(
            "invalid_input",
            "max_authorized_usd must cover the estimated cloud cost.",
            400,
        )
    if require_reference_disclosure and not auth.reference_transfer_acknowledged:
        raise StudioError(
            "reference_transfer_not_acknowledged",
            "Acknowledge that reference images are transmitted to BFL for "
            "Creative cloud reference editing.",
            400,
        )
    return auth


def _cloud_spec_authorization(auth: Any) -> dict[str, Any]:
    return {
        "provider": CLOUD_PROVIDER,
        "acknowledged": True,
        "estimated_credits": auth.estimated_credits,
        "estimated_usd": auth.estimated_usd,
        "max_authorized_usd": auth.max_authorized_usd,
        "reference_transfer_acknowledged": auth.reference_transfer_acknowledged,
    }


def _resolve_local_model(request: GenerationRequest) -> tuple[str, str | None]:
    model = request.model.strip() if request.model else None
    if model == "":
        model = None
    quantization = (
        request.quantization.strip().lower() if request.quantization else None
    )
    if quantization == "":
        quantization = None
    if quantization is not None:
        if quantization not in ("q8", "q4", "bf16"):
            raise StudioError(
                "invalid_input",
                f"Unsupported quantization '{quantization}'. Supported: q8, q4, bf16.",
                400,
            )
        mapped = MFLUX_QUANTIZATION_MAP[quantization]
        if model is not None and model != mapped:
            raise StudioError(
                "invalid_input",
                "Selected model and quantization do not match.",
                400,
            )
    if model is not None and model not in MFLUX_SUPPORTED_MODELS:
        raise StudioError(
            "invalid_input",
            "Unsupported model for local inference.",
            400,
        )
    if model is None and quantization is not None:
        model = MFLUX_QUANTIZATION_MAP[quantization]
    if model is not None and quantization is None:
        for key, candidate in MFLUX_QUANTIZATION_MAP.items():
            if candidate == model:
                quantization = key
                break
    if model is None:
        model = MFLUX_SUPPORTED_MODELS[0]
    if quantization is None:
        quantization = "q8"
    return model, quantization


def _validate_alpha(request: GenerationRequest) -> AlphaPolicy:
    try:
        return AlphaPolicy(
            request.alpha_policy.opaque_threshold,
            request.alpha_policy.transparent_threshold,
        )
    except InvalidInputError as exc:
        raise StudioError("invalid_input", str(exc), 400) from None


def _validate_shadow(request: GenerationRequest) -> ShadowParameters:
    shadow = request.shadow
    try:
        return ShadowParameters(
            enabled=shadow.enabled,
            opacity=shadow.opacity,
            offset_x=shadow.offset_x,
            offset_y=shadow.offset_y,
            spread=shadow.spread,
            softness=shadow.softness,
        )
    except InvalidInputError as exc:
        raise StudioError("invalid_input", str(exc), 400) from None


def _validate_anchor(request: GenerationRequest) -> SupportAnchor | None:
    if request.support_anchor is None:
        return None
    anchor = request.support_anchor
    try:
        return SupportAnchor(
            y=anchor.y,
            x=anchor.x,
            width=anchor.width,
            estimated_automatically=False,
        )
    except InvalidInputError as exc:
        raise StudioError("invalid_input", str(exc), 400) from None


def _validate_dimensions(
    request: GenerationRequest, *, cloud_model: str | None = None
) -> None:
    if cloud_model == FLUX31_QUALITY_MODEL_CLOUD:
        if request.width > MAX_DIMENSION or request.height > MAX_DIMENSION:
            raise StudioError(
                "invalid_input",
                f"width and height must not exceed {MAX_DIMENSION} pixels.",
                400,
            )
        try:
            validate_flux31_dimensions(request.width, request.height)
        except ObjectloomError as exc:
            raise StudioError("invalid_input", str(exc), 400) from None
        return
    capabilities = studio_capabilities()
    multiple = capabilities.dimension_multiple
    for name in ("width", "height"):
        value = getattr(request, name)
        if value < MIN_DIMENSION or value > MAX_DIMENSION:
            raise StudioError(
                "invalid_input",
                f"{name} must be between {MIN_DIMENSION} and {MAX_DIMENSION} pixels.",
                400,
            )
        if value % multiple != 0:
            raise StudioError(
                "invalid_input",
                f"{name} must be a multiple of {multiple} pixels.",
                400,
            )


def _stage_upload(
    store: UploadStore,
    upload_id: str,
    kind: str,
    work_dir: Path,
    subdir: str,
    filename: str | None = None,
) -> tuple[Path, dict]:
    return store.stage(
        upload_id,
        kind,
        work_dir / "inputs" / subdir,
        filename=filename,
    )


def _stage_historical_background(
    runs_root: Path,
    run_id: str,
    key: str,
    work_dir: Path,
) -> tuple[Path, str, dict]:
    try:
        source, option = historical_background(runs_root, run_id, key)
    except KeyError:
        raise StudioError(
            "invalid_input",
            "Selected historical background is unavailable.",
            400,
        ) from None
    destination = work_dir / "inputs" / "background"
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / source.name
    if target.exists() or target.is_symlink():
        raise StudioError("invalid_input", "Background staging conflict.", 400)
    shutil.copyfile(source, target)
    provenance = {
        "source_run_id": option.run_id,
        "source_key": option.artifact_key,
        "width": option.width,
        "height": option.height,
        "size_bytes": target.stat().st_size,
    }
    return target, f"Archive · {option.label}", provenance


def _check_aggregate_inputs(total_pixels: int, total_bytes: int) -> None:
    if total_pixels > MAX_JOB_INPUT_PIXELS:
        raise StudioError(
            "input_limit_exceeded",
            (
                "Combined input images exceed the "
                f"{MAX_JOB_INPUT_PIXELS // 1_000_000} MP aggregate limit."
            ),
            413,
        )
    if total_bytes > MAX_JOB_INPUT_BYTES:
        raise StudioError(
            "input_limit_exceeded",
            (
                "Combined input images exceed the "
                f"{MAX_JOB_INPUT_BYTES // (1024 * 1024)} MiB aggregate limit."
            ),
            413,
        )


def _require_local_method(method_id: str, fixture_mode: bool) -> None:
    if fixture_mode:
        return
    status = local_runtime_status(fixture_mode=False)
    reason = status.reason_for_method(method_id)
    if reason:
        raise StudioError("local_unavailable", reason, 503)


def build_job_spec(
    request: GenerationRequest,
    upload_store: UploadStore,
    runs_root: Path,
    work_dir: Path,
    job_id: str,
    allow_cloud: bool = False,
    *,
    fixture_mode: bool = False,
) -> tuple[dict[str, Any], JobSummary]:
    """Validate a browser request against engine contracts and stage inputs."""
    mode = request.mode
    max_refs = studio_capabilities(fixture_mode=fixture_mode).max_reference_images

    reference_paths: list[dict[str, str]] = []
    total_pixels = 0
    total_bytes = 0
    ids = request.reference_upload_ids
    if mode == "creative":
        if len(ids) > max_refs:
            raise StudioError(
                "invalid_input",
                f"At most {max_refs} reference images are supported.",
                400,
            )
    elif len(ids) != 1:
        raise StudioError(
            "invalid_input",
            f"{mode.title()} mode requires exactly one reference image.",
            400,
        )
    for index, upload_id in enumerate(ids):
        path, meta = _stage_upload(
            upload_store,
            upload_id,
            "reference",
            work_dir,
            f"ref_{index}",
        )
        reference_paths.append({"path": str(path), "name": meta["display_name"]})
        total_pixels += int(meta["width"]) * int(meta["height"])
        total_bytes += int(meta["size_bytes"])
    reference_names = [item["name"] for item in reference_paths]

    has_background_upload = request.background_upload_id is not None
    has_historical_background = request.historical_background is not None
    if has_background_upload and has_historical_background:
        raise StudioError(
            "invalid_input",
            "Specify only one background source.",
            400,
        )

    background_path: str | None = None
    background_name: str | None = None
    background_summary: str | None = None
    background_provenance: dict | None = None
    if has_background_upload:
        path, meta = _stage_upload(
            upload_store,
            request.background_upload_id or "",
            "background",
            work_dir,
            "background",
        )
        background_path = str(path)
        background_name = meta["display_name"]
        background_summary = f"Uploaded · {meta['display_name']}"
        total_pixels += int(meta["width"]) * int(meta["height"])
        total_bytes += int(meta["size_bytes"])
    elif has_historical_background:
        selected = request.historical_background
        assert selected is not None
        path, background_summary, background_provenance = _stage_historical_background(
            runs_root,
            selected.run_id,
            selected.artifact_key,
            work_dir,
        )
        background_path = str(path)
        background_name = path.name
        total_pixels += int(background_provenance["width"]) * int(
            background_provenance["height"]
        )
        total_bytes += int(background_provenance["size_bytes"])

    if mode == "fidelity":
        if (request.backend or "").lower().strip() in CLOUD_BACKENDS:
            raise StudioError(
                "invalid_input",
                "Cloud backend applies only to Creative and generated Hybrid scenes; "
                "Fidelity mode is deterministic local CPU composition.",
                400,
            )
        if background_path is None:
            raise StudioError(
                "invalid_input",
                "Fidelity mode requires a background image.",
                400,
            )
        if _has_brief_content(request) or _has_scene_only_content(request):
            raise StudioError(
                "invalid_input",
                "Fidelity mode does not accept brief or scene prompt inputs.",
                400,
            )
        _check_aggregate_inputs(total_pixels, total_bytes)
        _require_local_method("fidelity_locked", fixture_mode)
        alpha = _validate_alpha(request)
        spec = {
            "job_id": job_id,
            "mode": "fidelity",
            "runs_root": str(runs_root),
            "reference": reference_paths[0]["path"],
            "background": background_path,
            "alpha_policy": {
                "opaque_threshold": alpha.opaque_threshold,
                "transparent_threshold": alpha.transparent_threshold,
            },
            "max_pixels": MAX_IMAGE_PIXELS,
        }
        summary = JobSummary(
            mode="fidelity",
            reference_names=reference_names,
            background=background_summary,
        )
        return spec, summary

    if mode == "creative":
        backend = _normalize_backend(request.backend, allow_cloud)
        if background_path is not None:
            raise StudioError(
                "invalid_input",
                "Creative mode does not use a background image.",
                400,
            )
        if request.scene_only_brief is not None:
            raise StudioError(
                "invalid_input",
                "Creative mode uses the creative brief; scene_only_brief applies to Hybrid generated scenes.",
                400,
            )
        _check_aggregate_inputs(total_pixels, total_bytes)
        prompt = _compile_brief(request)
        cloud_auth = None
        if backend == "cloud":
            model = _resolve_cloud_model(request, reference_count=len(reference_paths))
            _validate_dimensions(request, cloud_model=model)
            quantization = None
            cloud_auth = _validate_cloud_authorization(
                request,
                require_reference_disclosure=bool(reference_paths)
                or model == FLUX31_QUALITY_MODEL_CLOUD,
                model=model,
            )
        else:
            _require_local_method("creative_local", fixture_mode)
            _validate_dimensions(request)
            model, quantization = _resolve_local_model(request)
        spec = {
            "job_id": job_id,
            "mode": "creative",
            "runs_root": str(runs_root),
            "references": [item["path"] for item in reference_paths],
            "brief": request.brief.model_dump(),
            "backend": backend,
            "model": model,
            "quantization": quantization,
            "seed": request.seed,
            "steps": request.steps,
            "width": request.width,
            "height": request.height,
            "max_pixels": MAX_IMAGE_PIXELS,
            "prompt_lineage": (
                request.prompt_lineage.model_dump(mode="json")
                if request.prompt_lineage is not None
                else None
            ),
        }
        if cloud_auth is not None:
            spec["cloud_cost_authorization"] = _cloud_spec_authorization(cloud_auth)
        effective_seed = request.seed if cloud_model_supports_seed(model) else None
        effective_steps = request.steps if cloud_model_supports_steps(model) else None
        summary = JobSummary(
            mode="creative",
            backend=backend,
            model=model,
            quantization=quantization,
            seed=effective_seed,
            steps=effective_steps,
            width=request.width,
            height=request.height,
            prompt=prompt,
            reference_names=reference_names,
        )
        return spec, summary

    # Hybrid mode
    shadow = _validate_shadow(request)
    anchor = _validate_anchor(request)
    alpha = _validate_alpha(request)
    supplied = background_path is not None
    if supplied:
        if (request.backend or "").lower().strip() in CLOUD_BACKENDS:
            raise StudioError(
                "invalid_input",
                "Cloud backend applies only to generated Hybrid scenes; supplied "
                "background composition is local CPU.",
                400,
            )
        _normalize_backend(request.backend, allow_cloud)
        if _has_brief_content(request) or _has_scene_only_content(request):
            raise StudioError(
                "invalid_input",
                "Hybrid mode accepts either a supplied background or a scene prompt, not both.",
                400,
            )
        _check_aggregate_inputs(total_pixels, total_bytes)
        _require_local_method("hybrid_locked", fixture_mode)
        spec = {
            "job_id": job_id,
            "mode": "hybrid",
            "runs_root": str(runs_root),
            "reference": reference_paths[0]["path"],
            "background": background_path,
            "background_name": background_name,
            "background_provenance": background_provenance,
            "scene_brief": None,
            "scene_only_brief": None,
            "backend": None,
            "model": None,
            "quantization": None,
            "seed": None,
            "steps": None,
            "alpha_policy": {
                "opaque_threshold": alpha.opaque_threshold,
                "transparent_threshold": alpha.transparent_threshold,
            },
            "shadow": shadow.as_dict(),
            "support_anchor": anchor.as_dict() if anchor else None,
            "max_pixels": MAX_IMAGE_PIXELS,
            "prompt_lineage": (
                request.prompt_lineage.model_dump(mode="json")
                if request.prompt_lineage is not None
                else None
            ),
        }
        summary = JobSummary(
            mode="hybrid",
            reference_names=reference_names,
            background=background_summary,
            shadow_enabled=shadow.enabled,
        )
        return spec, summary

    backend = _normalize_backend(request.backend, allow_cloud)
    if _has_brief_content(request):
        raise StudioError(
            "invalid_input",
            "Hybrid generated scenes require an explicit scene-only brief "
            "(scene_only_brief). Legacy creative/product briefs are not accepted "
            "for empty-scene generation (FC-01).",
            400,
        )
    if not _has_scene_only_content(request):
        raise StudioError(
            "invalid_input",
            "Hybrid generated scenes require an explicit scene-only brief "
            "(scene_only_brief).",
            400,
        )
    _check_aggregate_inputs(total_pixels, total_bytes)
    prompt = _compile_scene_only_brief(request)
    cloud_auth = None
    if backend == "cloud":
        model = _resolve_cloud_model(request)
        quantization = None
        _require_local_method("hybrid_locked", fixture_mode)
        cloud_auth = _validate_cloud_authorization(
            request, require_reference_disclosure=False, model=model
        )
    else:
        _require_local_method("hybrid_local", fixture_mode)
        model, quantization = _resolve_local_model(request)
    spec = {
        "job_id": job_id,
        "mode": "hybrid",
        "runs_root": str(runs_root),
        "reference": reference_paths[0]["path"],
        "background": None,
        "background_name": None,
        "background_provenance": None,
        "scene_brief": None,
        "scene_only_brief": request.scene_only_brief.model_dump()
        if request.scene_only_brief is not None
        else None,
        "backend": backend,
        "model": model,
        "quantization": quantization,
        "seed": request.seed,
        "steps": request.steps,
        "alpha_policy": {
            "opaque_threshold": alpha.opaque_threshold,
            "transparent_threshold": alpha.transparent_threshold,
        },
        "shadow": shadow.as_dict(),
        "support_anchor": anchor.as_dict() if anchor else None,
        "max_pixels": MAX_IMAGE_PIXELS,
        "prompt_lineage": (
            request.prompt_lineage.model_dump(mode="json")
            if request.prompt_lineage is not None
            else None
        ),
    }
    if cloud_auth is not None:
        spec["cloud_cost_authorization"] = _cloud_spec_authorization(cloud_auth)
    summary = JobSummary(
        mode="hybrid",
        backend=backend,
        model=model,
        quantization=quantization,
        seed=request.seed,
        steps=request.steps,
        prompt=prompt,
        reference_names=reference_names,
        background="Generated scene",
        shadow_enabled=shadow.enabled,
    )
    return spec, summary


def worker_environment(
    *,
    state_root: Path,
    worker_plugin: Path | None,
    cloud_authorized: bool = False,
) -> dict[str, str]:
    """Build a minimal worker environment without credentials or network hints."""
    allow = {
        "PATH",
        "HOME",
        "USER",
        "LOGNAME",
        "TMPDIR",
        "TEMP",
        "TMP",
        "LANG",
        "LC_ALL",
        "LC_CTYPE",
        "VIRTUAL_ENV",
        "SYSTEMROOT",
        "HF_HOME",
        "HUGGINGFACE_HUB_CACHE",
        "HF_HUB_CACHE",
        "XDG_CACHE_HOME",
    }
    env: dict[str, str] = {}
    for key in allow:
        value = os.environ.get(key)
        if value is not None:
            env[key] = value
    src_root = str(Path(__file__).resolve().parents[2])
    existing_pythonpath = os.environ.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        f"{src_root}{os.pathsep}{existing_pythonpath}"
        if existing_pythonpath
        else src_root
    )
    env["PYTHONUNBUFFERED"] = "1"
    env["HF_HUB_OFFLINE"] = "1"
    env["TRANSFORMERS_OFFLINE"] = "1"
    env["HF_HUB_DISABLE_TELEMETRY"] = "1"
    env["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
    if cloud_authorized:
        credential = os.environ.get("BFL_API_KEY", "").strip()
        if credential:
            env["BFL_API_KEY"] = credential
    if worker_plugin is not None:
        env["OBJECTLOOM_STUDIO_WORKER_PLUGIN"] = str(worker_plugin.resolve())
        env["OBJECTLOOM_STUDIO_TEST_WORKER"] = "1"
    return env


class JobSupervisor:
    def __init__(
        self,
        runs_root: Path,
        state_root: Path,
        *,
        worker_plugin: Path | None = None,
        allow_cloud: bool | None = None,
        timeout_seconds: float = 900.0,
        max_queue: int = 4,
        poll_interval: float = 0.05,
        cancel_grace_seconds: float = 2.0,
    ) -> None:
        self.runs_root = Path(runs_root).resolve()
        self.state_root = Path(state_root).resolve()
        self.worker_plugin = worker_plugin
        self.allow_cloud = (
            cloud_opt_in_enabled() if allow_cloud is None else bool(allow_cloud)
        )
        self.timeout_seconds = timeout_seconds
        self.max_queue = max_queue
        self.poll_interval = poll_interval
        self.cancel_grace_seconds = cancel_grace_seconds
        self.jobs_root = self.state_root / "jobs"
        self.work_root = self.state_root / "work"
        self.logs_root = self.state_root / "logs"
        self.idempotency_root = self.state_root / "idempotency"
        self.execution_lock_path = self.state_root / "supervisor.lock"
        self.state_lock_path = self.state_root / "state.lock"
        self.uploads = UploadStore(self.state_root)
        self._lock = threading.RLock()
        self._condition = threading.Condition(self._lock)
        self._tls = threading.local()
        self._start_lock = threading.Lock()
        self._records: dict[str, dict[str, Any]] = {}
        self._stop = threading.Event()
        self._started = False
        self._owner = False
        self._owner_fd: int | None = None
        self._recovery_blocked = False
        self._thread: threading.Thread | None = None

    # ----- startup, ownership and cross-process locking ----------------
    def _ensure_state_dirs(self) -> None:
        self.state_root.mkdir(parents=True, exist_ok=True)
        for folder in (
            self.jobs_root,
            self.work_root,
            self.logs_root,
            self.idempotency_root,
        ):
            folder.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def _state_locked(self) -> Iterator[None]:
        """Serialize job-state mutations across threads and server processes."""
        with self._lock:
            depth = getattr(self._tls, "state_depth", 0)
            if depth > 0:
                self._tls.state_depth = depth + 1
                try:
                    yield
                finally:
                    self._tls.state_depth = depth
                return
            self._ensure_state_dirs()
            with self.state_lock_path.open("a+", encoding="utf-8") as handle:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                self._tls.state_depth = 1
                try:
                    yield
                finally:
                    self._tls.state_depth = 0
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def ensure_started(self) -> None:
        if self._started:
            return
        with self._start_lock:
            if self._started:
                return
            self._ensure_state_dirs()
            if self._try_acquire_owner():
                with self._state_locked():
                    if not self._recover_owned_locked():
                        self._recovery_blocked = True
            self._started = True
            self._thread = threading.Thread(
                target=self._run,
                name="objectloom-studio-supervisor",
                daemon=True,
            )
            self._thread.start()

    def _try_acquire_owner(self) -> bool:
        if self._owner:
            return True
        if self._owner_fd is None:
            self._ensure_state_dirs()
            fd = os.open(self.execution_lock_path, os.O_RDWR | os.O_CREAT, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                os.close(fd)
                return False
            self._owner_fd = fd
        self._owner = True
        self._recovery_blocked = False
        return True

    def _release_owner(self) -> None:
        fd = self._owner_fd
        self._owner_fd = None
        self._owner = False
        if fd is not None:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                os.close(fd)
            except OSError:
                pass

    def close(self) -> None:
        self._stop.set()
        with self._condition:
            self._condition.notify_all()
        if (
            self._thread is not None
            and self._thread.is_alive()
            and threading.current_thread() is not self._thread
        ):
            self._thread.join(timeout=self.cancel_grace_seconds + 6.0)
        self._release_owner()

    # ----- persistence -------------------------------------------------
    def _job_path(self, job_id: str) -> Path:
        if not JOB_ID.fullmatch(job_id):
            raise StudioError("not_found", "Job unavailable.", 404)
        return self.jobs_root / f"{job_id}.json"

    def _result_path(self, job_id: str) -> Path:
        return self.jobs_root / f"{job_id}.result.json"

    def _write_record(self, record: dict[str, Any]) -> None:
        write_json_atomic(self._job_path(record["id"]), record)

    def _read_record_file(self, job_id: str) -> dict[str, Any] | None:
        if not JOB_ID.fullmatch(job_id):
            return None
        path = self.jobs_root / f"{job_id}.json"
        if path.is_symlink() or not path.is_file():
            return None
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            return None
        if not isinstance(record, dict) or record.get("id") != job_id:
            return None
        return record

    def _load_records_from_disk(self) -> dict[str, dict[str, Any]]:
        records: dict[str, dict[str, Any]] = {}
        if not self.jobs_root.is_dir():
            return records
        for path in sorted(self.jobs_root.iterdir()):
            if (
                not path.name.endswith(".json")
                or path.is_symlink()
                or not path.is_file()
            ):
                continue
            job_id = path.name[: -len(".json")]
            if not JOB_ID.fullmatch(job_id):
                continue
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError):
                continue
            if not isinstance(record, dict) or record.get("id") != job_id:
                continue
            records[job_id] = record
        return records

    def _reload_locked(self) -> None:
        self._records = self._load_records_from_disk()

    def _update_record(
        self,
        job_id: str,
        update: Callable[[dict[str, Any]], dict[str, Any]],
    ) -> dict[str, Any] | None:
        with self._state_locked():
            records = self._load_records_from_disk()
            record = records.get(job_id)
            if record is None:
                self._records = records
                return None
            updated = update(dict(record))
            records[job_id] = updated
            self._records = records
            self._write_record(updated)
            self._condition.notify_all()
            return updated

    def _cleanup_work(self, job_id: str) -> None:
        path = self.work_root / job_id
        try:
            path.resolve().relative_to(self.work_root.resolve())
        except (OSError, ValueError):
            return
        if path.is_symlink():
            return
        shutil.rmtree(path, ignore_errors=True)

    def _cleanup_result(self, job_id: str) -> None:
        try:
            self._result_path(job_id).unlink()
        except OSError:
            pass

    # ----- orphan detection and recovery -------------------------------
    @staticmethod
    def _group_members(pgid: int) -> list[tuple[int, str]]:
        try:
            result = subprocess.run(
                ["ps", "-axo", "pid=,pgid=,command="],
                capture_output=True,
                text=True,
                timeout=2.0,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return []
        members: list[tuple[int, str]] = []
        for line in (result.stdout or "").splitlines():
            parts = line.strip().split(None, 2)
            if len(parts) < 2:
                continue
            try:
                pid = int(parts[0])
                process_pgid = int(parts[1])
            except ValueError:
                continue
            command = parts[2] if len(parts) > 2 else ""
            if process_pgid == pgid:
                members.append((pid, command))
        return members

    @staticmethod
    def _safe_group_member(command: str, job_id: str) -> bool:
        lowered = command.lower()
        return job_id in command and ("objectloom" in lowered or "mflux" in lowered)

    @staticmethod
    def _signal_group(pid: int, sig: int) -> None:
        try:
            os.killpg(os.getpgid(pid), sig)
        except (ProcessLookupError, PermissionError, OSError):
            try:
                os.kill(pid, sig)
            except (ProcessLookupError, PermissionError, OSError):
                pass

    def _terminate_stale_group(self, pgid: int, job_id: str) -> bool:
        """Terminate a persisted worker process group and wait until it is gone."""
        members = self._group_members(pgid)
        if not members:
            return True
        if not any(self._safe_group_member(cmd, job_id) for _pid, cmd in members):
            # Never signal a process group we cannot attribute to this job.
            return True
        self._signal_group(pgid, signal.SIGTERM)
        deadline = time.monotonic() + self.cancel_grace_seconds
        while time.monotonic() < deadline:
            if not self._group_members(pgid):
                return True
            time.sleep(0.05)
        self._signal_group(pgid, signal.SIGKILL)
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if not self._group_members(pgid):
                return True
            time.sleep(0.05)
        return not self._group_members(pgid)

    def _terminate_process(
        self,
        proc: subprocess.Popen,
        pgid: int,
    ) -> None:
        if not self._group_members(pgid) and proc.poll() is not None:
            return
        self._signal_group(pgid, signal.SIGTERM)
        deadline = time.monotonic() + self.cancel_grace_seconds
        while time.monotonic() < deadline:
            proc.poll()
            if proc.poll() is not None and not self._group_members(pgid):
                return
            time.sleep(0.05)
        self._signal_group(pgid, signal.SIGKILL)
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            proc.poll()
            if proc.poll() is not None and not self._group_members(pgid):
                return
            time.sleep(0.05)
        try:
            proc.wait(timeout=1.0)
        except subprocess.TimeoutExpired:
            pass

    def _recover_owned_locked(self) -> bool:
        self._reload_locked()
        all_ok = True
        for job_id, record in list(self._records.items()):
            status = record.get("status")
            if status == "running":
                pid = record.get("pid")
                pgid = record.get("pgid", pid)
                gone = True
                if isinstance(pgid, int) and pgid > 0:
                    gone = self._terminate_stale_group(pgid, job_id)
                if not gone:
                    all_ok = False
                    continue
                updated = dict(record)
                updated["status"] = "failed"
                updated["finished_at"] = _utc_text()
                updated["error"] = {
                    "code": "interrupted",
                    "message": "Generation was interrupted before completion.",
                }
                updated["pid"] = None
                updated["pgid"] = None
                updated["cancel_requested"] = False
                self._cleanup_result(job_id)
                self._cleanup_work(job_id)
                self._write_record(updated)
                self._records[job_id] = updated
            elif status == "queued":
                spec_path = self.work_root / job_id / "request.json"
                if not spec_path.is_file() or spec_path.is_symlink():
                    updated = dict(record)
                    updated["status"] = "failed"
                    updated["finished_at"] = _utc_text()
                    updated["error"] = {
                        "code": "interrupted",
                        "message": "Generation inputs were lost before the worker started.",
                    }
                    self._write_record(updated)
                    self._records[job_id] = updated
                else:
                    self._cleanup_result(job_id)
        return all_ok

    # ----- public projection -------------------------------------------
    def _public(self, record: dict[str, Any]) -> GenerationJob:
        status = record["status"]
        started = _parse_time(record.get("started_at"))
        finished = _parse_time(record.get("finished_at"))
        elapsed: float | None = None
        if started is not None:
            end = finished or utc_now()
            elapsed = round(max(0.0, (end - started).total_seconds()), 3)
        elif finished is not None:
            elapsed = 0.0
        position = None
        if status == "queued":
            queued = sorted(
                (
                    item
                    for item in self._records.values()
                    if item.get("status") == "queued"
                ),
                key=lambda item: (item["created_at"], item["id"]),
            )
            for index, item in enumerate(queued, start=1):
                if item["id"] == record["id"]:
                    position = index
                    break
        error = record.get("error")
        return GenerationJob(
            id=record["id"],
            status=status,
            mode=record["mode"],
            created_at=record["created_at"],
            started_at=record.get("started_at"),
            finished_at=record.get("finished_at"),
            elapsed_seconds=elapsed,
            queue_position=position,
            run_id=record.get("run_id"),
            background_run_id=record.get("background_run_id"),
            evaluation_id=record.get("evaluation_id"),
            error=JobError(**error) if isinstance(error, dict) else None,
            cost=JobCost(**record["cost"])
            if isinstance(record.get("cost"), dict)
            else None,
            summary=JobSummary(**record["summary"]),
        )

    # ----- submission ---------------------------------------------------
    @staticmethod
    def _payload_hash(request: Any) -> str:
        canonical = json.dumps(
            request.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def _idempotency_path(self, key: str) -> Path:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
        return self.idempotency_root / f"{digest}.json"

    def _submit_common(
        self,
        *,
        mode: str,
        payload_hash: str,
        idempotency_key: str | None,
        spec_builder: Callable[[Path, str], tuple[dict[str, Any], JobSummary]],
    ) -> tuple[GenerationJob, bool]:
        if idempotency_key is not None and not IDEMPOTENCY_KEY.fullmatch(
            idempotency_key
        ):
            raise StudioError(
                "invalid_input",
                "Idempotency-Key must be 1-200 printable characters.",
                400,
            )
        self.ensure_started()
        with self._state_locked():
            self._reload_locked()
            idem_path = (
                self._idempotency_path(idempotency_key)
                if idempotency_key is not None
                else None
            )
            if idem_path is not None and idem_path.is_file():
                try:
                    stored = json.loads(idem_path.read_text(encoding="utf-8"))
                except (OSError, ValueError, TypeError):
                    stored = {}
                if not isinstance(stored, dict) or not isinstance(
                    stored.get("job_id"), str
                ):
                    raise StudioError(
                        "conflict",
                        "Idempotency record is unreadable.",
                        409,
                    )
                if stored.get("payload_hash") != payload_hash:
                    raise StudioError(
                        "conflict",
                        "Idempotency-Key was already used with a different request.",
                        409,
                    )
                existing = self._records.get(stored["job_id"])
                if existing is None:
                    raise StudioError(
                        "not_found",
                        "The job for this Idempotency-Key is unavailable.",
                        404,
                    )
                return self._public(existing), False
            queued = sum(
                1 for item in self._records.values() if item.get("status") == "queued"
            )
            if queued >= self.max_queue:
                raise StudioError(
                    "queue_full",
                    "The local generation queue is full. Wait for an active job to finish.",
                    429,
                )
            job_id = uuid.uuid4().hex
            work_dir = self.work_root / job_id
            work_dir.mkdir(parents=True, exist_ok=False)
            try:
                spec, summary = spec_builder(work_dir, job_id)
                write_json_atomic(work_dir / "request.json", spec)
            except Exception:
                self._cleanup_work(job_id)
                raise
            cloud_job = spec.get("backend") == "cloud"
            initial_cost: dict[str, Any] | None = None
            auth = spec.get("cloud_cost_authorization")
            if cloud_job and isinstance(auth, dict):
                initial_cost = {
                    "provider": CLOUD_PROVIDER,
                    "status": "estimated",
                    "estimated_credits": float(
                        auth.get("estimated_credits", CLOUD_ESTIMATED_CREDITS_PER_IMAGE)
                    ),
                    "estimated_usd": float(
                        auth.get("estimated_usd", CLOUD_ESTIMATED_USD_PER_IMAGE)
                    ),
                    "max_authorized_usd": float(auth.get("max_authorized_usd", 0.0)),
                    "reference_transfer_acknowledged": bool(
                        auth.get("reference_transfer_acknowledged", False)
                    ),
                    "actual_provider_credits": None,
                    "actual_cost_usd": None,
                    "reconciled_usd": None,
                    "currency": "USD",
                    "provider_request_id": None,
                    "provider_backend": None,
                }
            record: dict[str, Any] = {
                "id": job_id,
                "status": "queued",
                "mode": mode,
                "created_at": _utc_text(),
                "started_at": None,
                "finished_at": None,
                "run_id": None,
                "background_run_id": None,
                "evaluation_id": None,
                "error": None,
                "pid": None,
                "pgid": None,
                "cancel_requested": False,
                "cloud": cloud_job,
                "cost": initial_cost,
                "summary": summary.model_dump(mode="json"),
            }
            self._records[job_id] = record
            self._write_record(record)
            if idem_path is not None:
                write_json_atomic(
                    idem_path,
                    {
                        "payload_hash": payload_hash,
                        "job_id": job_id,
                        "created_at": record["created_at"],
                    },
                )
            self._condition.notify_all()
            return self._public(record), True

    def submit(
        self, request: GenerationRequest, idempotency_key: str | None
    ) -> tuple[GenerationJob, bool]:
        return self._submit_common(
            mode=request.mode,
            payload_hash=self._payload_hash(request),
            idempotency_key=idempotency_key,
            spec_builder=lambda work_dir, job_id: build_job_spec(
                request,
                self.uploads,
                self.runs_root,
                work_dir,
                job_id,
                self.allow_cloud,
                fixture_mode=self.worker_plugin is not None,
            ),
        )

    def submit_evaluation(
        self, request: EvaluationJobRequest, idempotency_key: str | None
    ) -> tuple[GenerationJob, bool]:
        return self._submit_common(
            mode="evaluation",
            payload_hash=self._payload_hash(request),
            idempotency_key=idempotency_key,
            spec_builder=lambda work_dir, job_id: build_evaluation_spec(
                request,
                self.runs_root,
                self.state_root,
                work_dir,
                job_id,
            ),
        )

    def get(self, job_id: str) -> GenerationJob:
        self.ensure_started()
        with self._state_locked():
            self._reload_locked()
            record = self._records.get(job_id)
            if record is None:
                raise StudioError("not_found", "Job unavailable.", 404)
            return self._public(record)

    def list_jobs(self) -> list[GenerationJob]:
        self.ensure_started()
        with self._state_locked():
            self._reload_locked()
            records = sorted(
                self._records.values(),
                key=lambda item: (item["created_at"], item["id"]),
                reverse=True,
            )
            return [self._public(record) for record in records]

    def cancel(self, job_id: str) -> GenerationJob:
        self.ensure_started()
        wait_for_terminal = False
        with self._state_locked():
            self._reload_locked()
            record = self._records.get(job_id)
            if record is None:
                raise StudioError("not_found", "Job unavailable.", 404)
            status = record["status"]
            if status in TERMINAL:
                return self._public(record)
            if status == "queued":
                record = dict(record)
                record["status"] = "cancelled"
                record["finished_at"] = _utc_text()
                record["error"] = {
                    "code": "cancelled",
                    "message": "Generation was cancelled before it started.",
                }
                self._records[job_id] = record
                self._cleanup_work(job_id)
                self._write_record(record)
                self._condition.notify_all()
                return self._public(record)
            record = dict(record)
            record["cancel_requested"] = True
            self._records[job_id] = record
            self._write_record(record)
            self._condition.notify_all()
            wait_for_terminal = True
        if wait_for_terminal:
            deadline = time.monotonic() + self.cancel_grace_seconds + 6.0
            while time.monotonic() < deadline:
                with self._state_locked():
                    self._reload_locked()
                    current = self._records.get(job_id)
                    if current is None:
                        raise StudioError("not_found", "Job unavailable.", 404)
                    if current.get("status") in TERMINAL:
                        return self._public(current)
                time.sleep(0.05)
            with self._state_locked():
                self._reload_locked()
                current = self._records.get(job_id)
                if current is None:
                    raise StudioError("not_found", "Job unavailable.", 404)
                return self._public(current)
        raise StudioError("not_found", "Job unavailable.", 404)

    # ----- supervisor loop ---------------------------------------------
    def _claim_job(self, job_id: str) -> dict[str, Any] | None:
        with self._state_locked():
            records = self._load_records_from_disk()
            record = records.get(job_id)
            if record is None or record.get("status") != "queued":
                self._records = records
                return None
            record = dict(record)
            record["status"] = "running"
            record["started_at"] = _utc_text()
            record["cancel_requested"] = False
            record["pid"] = None
            record["pgid"] = None
            records[job_id] = record
            self._records = records
            self._write_record(record)
            self._condition.notify_all()
            return record

    def _run(self) -> None:
        while not self._stop.is_set():
            if not self._owner:
                if self._try_acquire_owner():
                    with self._state_locked():
                        if not self._recover_owned_locked():
                            self._recovery_blocked = True
                    with self._condition:
                        self._condition.notify_all()
                else:
                    with self._condition:
                        self._condition.wait(timeout=0.2)
                    continue
            if self._recovery_blocked:
                with self._state_locked():
                    if not self._recover_owned_locked():
                        time.sleep(0.2)
                        continue
                self._recovery_blocked = False
            with self._state_locked():
                self._reload_locked()
                queued = sorted(
                    (
                        item
                        for item in self._records.values()
                        if item.get("status") == "queued"
                    ),
                    key=lambda item: (item["created_at"], item["id"]),
                )
            if not queued:
                with self._condition:
                    self._condition.wait(timeout=0.2)
                continue
            claimed = self._claim_job(queued[0]["id"])
            if claimed is None:
                continue
            job_id = claimed["id"]
            try:
                self._execute(job_id)
            except Exception:  # noqa: BLE001
                self._finalize_worker_failure(job_id)

    def _finalize_worker_failure(self, job_id: str) -> None:
        def update(record: dict[str, Any]) -> dict[str, Any]:
            if record.get("status") == "running":
                record["status"] = "failed"
                record["finished_at"] = _utc_text()
                record["error"] = {
                    "code": "worker_failed",
                    "message": "Generation worker could not be supervised.",
                }
                record["pid"] = None
                record["pgid"] = None
            return record

        updated = self._update_record(job_id, update)
        if updated is not None and updated.get("status") != "running":
            self._cleanup_result(job_id)
            self._cleanup_work(job_id)

    def _execute(self, job_id: str) -> None:
        self.logs_root.mkdir(parents=True, exist_ok=True)
        log_path = self.logs_root / f"{job_id}.log"
        current = self._read_record_file(job_id)
        cloud_authorized = bool(current and current.get("cloud"))
        env = worker_environment(
            state_root=self.state_root,
            worker_plugin=self.worker_plugin,
            cloud_authorized=cloud_authorized,
        )
        with log_path.open("wb") as log:
            try:
                proc = subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "objectloom.studio.worker",
                        job_id,
                        str(self.state_root),
                    ],
                    cwd=tempfile.gettempdir(),
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                    close_fds=True,
                )
            except OSError:

                def fail_start(record: dict[str, Any]) -> dict[str, Any]:
                    record["status"] = "failed"
                    record["finished_at"] = _utc_text()
                    record["error"] = {
                        "code": "worker_failed",
                        "message": "Generation worker could not be started.",
                    }
                    record["pid"] = None
                    record["pgid"] = None
                    return record

                self._update_record(job_id, fail_start)
                self._cleanup_work(job_id)
                return

            def mark_started(record: dict[str, Any]) -> dict[str, Any]:
                record["pid"] = proc.pid
                record["pgid"] = proc.pid
                return record

            self._update_record(job_id, mark_started)

            monotonic_start = time.monotonic()
            cancelled = False
            timed_out = False
            interrupted = False
            while proc.poll() is None:
                current = self._read_record_file(job_id)
                cancel_requested = bool(current and current.get("cancel_requested"))
                if self._stop.is_set():
                    interrupted = True
                    self._terminate_process(proc, proc.pid)
                    break
                if cancel_requested and not cancelled:
                    cancelled = True
                    self._terminate_process(proc, proc.pid)
                    break
                if (
                    time.monotonic() - monotonic_start >= self.timeout_seconds
                    and not timed_out
                ):
                    timed_out = True
                    self._terminate_process(proc, proc.pid)
                    break
                time.sleep(self.poll_interval)
            try:
                proc.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                self._terminate_process(proc, proc.pid)

        result: dict[str, Any] | None = None
        result_path = self._result_path(job_id)
        if result_path.is_file() and not result_path.is_symlink():
            try:
                loaded = json.loads(result_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    result = loaded
            except (OSError, ValueError, TypeError):
                result = None

        def finalize(record: dict[str, Any]) -> dict[str, Any]:
            record["finished_at"] = _utc_text()
            record["pid"] = None
            record["pgid"] = None
            if result is not None:
                reported_cost = result.get("cost")
                provider_backend = result.get("provider_backend")
                request_id = result.get("provider_request_id")
                base_cost = dict(record.get("cost") or {})
                if isinstance(reported_cost, dict):
                    status = reported_cost.get("status")
                    provider_credits = reported_cost.get("provider_credits")
                    direct_cost = reported_cost.get("direct_api_cost_usd")
                    if direct_cost is None:
                        direct_cost = reported_cost.get("estimated_usd")
                    if provider_backend == "bfl-api":
                        provider = "bfl"
                    elif provider_backend:
                        provider = "local"
                    else:
                        provider = base_cost.get("provider") or (
                            "local"
                            if record.get("mode") in ("creative", "hybrid")
                            else None
                        )
                    base_cost.update(
                        {
                            "provider": provider,
                            "status": status,
                            "actual_provider_credits": provider_credits,
                            "actual_cost_usd": direct_cost
                            if (status == "measured" or provider_credits is not None)
                            else None,
                            "reconciled_usd": reported_cost.get("reconciled_usd"),
                            "currency": reported_cost.get("currency")
                            or base_cost.get("currency")
                            or "USD",
                        }
                    )
                if provider_backend:
                    base_cost["provider_backend"] = provider_backend
                if isinstance(request_id, str) and request_id:
                    base_cost["provider_request_id"] = request_id
                if base_cost:
                    record["cost"] = base_cost
            if cancelled or record.get("cancel_requested"):
                record["status"] = "cancelled"
                record["error"] = {
                    "code": "cancelled",
                    "message": "Generation was cancelled.",
                }
            elif timed_out:
                record["status"] = "failed"
                record["error"] = {
                    "code": "timeout",
                    "message": "Generation exceeded the local time limit and was stopped.",
                }
            elif interrupted:
                record["status"] = "failed"
                record["error"] = {
                    "code": "interrupted",
                    "message": "Generation was interrupted when the local Studio stopped.",
                }
            elif result is not None and result.get("status") == "succeeded":
                run_id = result.get("run_id")
                evaluation_id = result.get("evaluation_id")
                if isinstance(evaluation_id, str) and evaluation_id:
                    record["status"] = "succeeded"
                    record["evaluation_id"] = evaluation_id
                    record["run_id"] = (
                        run_id if isinstance(run_id, str) and run_id else None
                    )
                    background_run_id = result.get("background_run_id")
                    record["background_run_id"] = (
                        background_run_id
                        if isinstance(background_run_id, str) and background_run_id
                        else None
                    )
                    record["error"] = None
                elif isinstance(run_id, str) and run_id:
                    record["status"] = "succeeded"
                    record["run_id"] = run_id
                    background_run_id = result.get("background_run_id")
                    record["background_run_id"] = (
                        background_run_id
                        if isinstance(background_run_id, str) and background_run_id
                        else None
                    )
                    record["error"] = None
                else:
                    record["status"] = "failed"
                    record["error"] = {
                        "code": "worker_failed",
                        "message": "Generation finished without a recorded run.",
                    }
            elif result is not None and result.get("status") == "failed":
                error = result.get("error") or {}
                code = error.get("code") if isinstance(error, dict) else None
                message = error.get("message") if isinstance(error, dict) else None
                record["status"] = "failed"
                run_id = result.get("run_id")
                record["run_id"] = (
                    run_id if isinstance(run_id, str) and run_id else None
                )
                background_run_id = result.get("background_run_id")
                record["background_run_id"] = (
                    background_run_id
                    if isinstance(background_run_id, str) and background_run_id
                    else None
                )
                record["error"] = {
                    "code": str(code or "generation_failed")[:64],
                    "message": _scrub(
                        str(message or "Generation failed."),
                        self.state_root,
                        self.runs_root,
                    ),
                }
            else:
                exit_code = proc.returncode
                record["status"] = "failed"
                record["error"] = {
                    "code": "worker_failed",
                    "message": (
                        "Generation worker stopped unexpectedly"
                        if exit_code is None
                        else f"Generation worker stopped unexpectedly (exit code {exit_code})."
                    ),
                }
            record["cancel_requested"] = False
            return record

        self._update_record(job_id, finalize)
        self._cleanup_result(job_id)
        self._cleanup_work(job_id)
