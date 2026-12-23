"""Isolated generation worker process.

Invoked by the Studio supervisor as
``python -m objectloom.studio.worker <job_id> <state_root>``.
Only this subprocess imports engine pipelines and runs inference. It writes a
sanitized result file; raw logs stay in the supervisor's local state directory.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any

from objectloom.runstore import write_json_atomic


def _load_plugin() -> Any | None:
    if os.environ.get("OBJECTLOOM_STUDIO_TEST_WORKER") != "1":
        return None
    plugin_path = os.environ.get("OBJECTLOOM_STUDIO_WORKER_PLUGIN")
    if not plugin_path:
        return None
    path = Path(plugin_path)
    if not path.is_file():
        raise RuntimeError("worker plugin unavailable")
    spec = importlib.util.spec_from_file_location(
        "objectloom_studio_worker_plugin", path
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("worker plugin could not be loaded")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _read_manifest(run_dir: Path) -> dict[str, Any]:
    try:
        manifest_path = Path(run_dir) / "manifest.json"
        if not manifest_path.is_file() or manifest_path.is_symlink():
            return {}
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def _failed_background_run_id(run_dir: Path) -> str | None:
    manifest = _read_manifest(run_dir)
    source = manifest.get("background_source") or {}
    value = source.get("creative_run_id")
    return value if isinstance(value, str) and value else None


def _manifest_provenance(
    run_dir: Path,
    background_run_id: str | None = None,
    fallback_cost: Any = None,
) -> dict[str, Any]:
    """Read one non-duplicated cost record and provider request provenance.

    For a generated Hybrid scene the parent manifest carries the child
    background cost; the child manifest carries the BFL request ID. The two
    are provenance views of the same single billable image, never summed.
    """
    parent = _read_manifest(run_dir)
    child = (
        _read_manifest(Path(run_dir).parent / background_run_id)
        if background_run_id
        else {}
    )
    parent_cost = parent.get("cost")
    child_cost = child.get("cost")
    if isinstance(parent_cost, dict):
        cost: dict[str, Any] | None = dict(parent_cost)
    elif isinstance(child_cost, dict):
        cost = dict(child_cost)
    elif isinstance(fallback_cost, dict):
        cost = dict(fallback_cost)
    else:
        cost = None
    parent_backend = (
        parent.get("backend") if isinstance(parent.get("backend"), dict) else {}
    )
    child_backend = (
        child.get("backend") if isinstance(child.get("backend"), dict) else {}
    )
    parent_meta = (
        parent_backend.get("metadata")
        if isinstance(parent_backend.get("metadata"), dict)
        else {}
    )
    child_meta = (
        child_backend.get("metadata")
        if isinstance(child_backend.get("metadata"), dict)
        else {}
    )
    request_id = parent_meta.get("request_id") or child_meta.get("request_id")
    provider_backend = parent_meta.get("backend") or child_meta.get("backend")
    return {
        "cost": cost,
        "provider_request_id": request_id if isinstance(request_id, str) else None,
        "provider_backend": (
            provider_backend if isinstance(provider_backend, str) else None
        ),
    }


def execute(job_id: str, state_root: Path) -> dict[str, Any]:
    work_dir = state_root / "work" / job_id
    spec = json.loads((work_dir / "request.json").read_text(encoding="utf-8"))
    runs_root = Path(spec["runs_root"])
    mode = spec["mode"]
    cloud_worker = spec.get("backend") == "cloud"
    # Defense in depth: the engine no longer reads .env files on import, but the
    # worker still leaves the repository directory and disables .env loading
    # entirely: credentials only come from the supervisor-provided environment
    # for an explicitly authorized cloud job.
    os.chdir(tempfile.gettempdir())
    for key in list(os.environ):
        if key == "BFL_API_KEY":
            if cloud_worker:
                continue
            os.environ.pop(key, None)
            continue
        upper = key.upper()
        if any(
            marker in upper
            for marker in ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL")
        ):
            os.environ.pop(key, None)
    try:
        import dotenv

        dotenv.load_dotenv = lambda *args, **kwargs: False  # type: ignore[assignment]
    except ImportError:
        pass
    from objectloom.contracts import (
        AlphaPolicy,
        CreativeBrief,
        CreativeRequest,
        FidelityRequest,
        HybridRequest,
        ObjectloomError,
        RunFailedError,
        SceneOnlyBrief,
        ShadowParameters,
        SupportAnchor,
    )

    plugin = _load_plugin()
    preflight_error: str | None = None
    if plugin is None and mode in {"fidelity", "creative", "hybrid"}:
        from objectloom.studio.capabilities import local_runtime_status

        status = local_runtime_status(fixture_mode=False)
        required_method: str | None = None
        if mode == "fidelity":
            required_method = "fidelity_locked"
        elif mode == "creative" and spec.get("backend") == "local":
            required_method = "creative_local"
        elif mode == "hybrid":
            if spec.get("background"):
                required_method = "hybrid_locked"
            elif spec.get("backend") == "local":
                required_method = "hybrid_local"
            else:
                required_method = "hybrid_locked"
        if required_method is not None:
            reason = status.reason_for_method(required_method)
            if reason:
                preflight_error = (
                    "Local execution prerequisites are unavailable in the worker "
                    f"environment: {reason}"
                )
    segmenter = None
    backend = None
    if plugin is not None:
        if hasattr(plugin, "create_segmenter"):
            segmenter = plugin.create_segmenter()
        if cloud_worker:
            if hasattr(plugin, "create_cloud_backend"):
                backend = plugin.create_cloud_backend()
        elif hasattr(plugin, "create_backend"):
            backend = plugin.create_backend()

    try:
        if preflight_error is not None:
            from objectloom.contracts import MissingDependencyError

            raise MissingDependencyError(preflight_error)
        if mode == "fidelity":
            alpha = AlphaPolicy(
                opaque_threshold=spec["alpha_policy"]["opaque_threshold"],
                transparent_threshold=spec["alpha_policy"]["transparent_threshold"],
            )
            if segmenter is None:
                from objectloom.segmentation import BiRefNetSegmenter

                segmenter = BiRefNetSegmenter()
            request = FidelityRequest(
                reference=Path(spec["reference"]),
                background=Path(spec["background"]),
                output_dir=runs_root,
                alpha_policy=alpha,
                max_pixels=spec["max_pixels"],
            )
            from objectloom.pipeline import run_fidelity

            result = run_fidelity(request, segmenter)
            provenance = _manifest_provenance(result.run_dir)
            return {
                "status": "succeeded",
                "run_id": result.run_id,
                "background_run_id": None,
                **provenance,
            }

        if mode == "creative":
            brief_data = spec["brief"]
            brief = CreativeBrief(
                scene=brief_data.get("scene", ""),
                surface=brief_data.get("surface", ""),
                lighting=brief_data.get("lighting", ""),
                composition=brief_data.get("composition", ""),
                mood=brief_data.get("mood", ""),
                raw_prompt=brief_data.get("raw_prompt"),
            )
            references = tuple(Path(item) for item in spec.get("references", []))
            request = CreativeRequest(
                backend=spec["backend"],
                output_dir=runs_root,
                brief=brief,
                references=references,
                model=spec.get("model"),
                quantization=spec.get("quantization"),
                seed=spec["seed"],
                steps=spec["steps"],
                width=spec["width"],
                height=spec["height"],
                max_pixels=spec["max_pixels"],
                prompt_lineage=spec.get("prompt_lineage"),
            )
            from objectloom.creative_pipeline import run_creative

            result = run_creative(request, backend=backend)
            provenance = _manifest_provenance(result.run_dir, None, result.cost)
            return {
                "status": "succeeded",
                "run_id": result.run_id,
                "background_run_id": None,
                **provenance,
            }

        if mode == "evaluation":
            from objectloom.evaluation import (
                EvaluationAnnotation,
                EvaluationRequest,
                HumanReview,
                evaluate_run,
            )

            annotation_data = spec.get("annotation")
            annotation = None
            if annotation_data:
                patches = {
                    name: (tuple(boxes[0]), tuple(boxes[1]))
                    for name, boxes in (annotation_data.get("patches") or {}).items()
                }
                annotation = EvaluationAnnotation(
                    annotation_id=annotation_data.get("annotation_id"),
                    mask_status=annotation_data.get("mask_status", "missing"),
                    same_viewpoint=annotation_data.get("same_viewpoint", True),
                    reference_polygon=annotation_data.get("reference_polygon"),
                    candidate_polygon=annotation_data.get("candidate_polygon"),
                    patches=patches,
                    patches_status=annotation_data.get("patches_status", "missing"),
                    feature_checklist=tuple(
                        annotation_data.get("feature_checklist", [])
                    ),
                    reference_sha256=annotation_data.get("reference_sha256"),
                    reference_size=tuple(annotation_data.get("reference_size", []))
                    or None,
                    candidate_sha256=annotation_data.get("candidate_sha256"),
                    candidate_size=tuple(annotation_data.get("candidate_size", []))
                    or None,
                    candidate_run_id=annotation_data.get("candidate_run_id"),
                )
            review_data = spec.get("human_review")
            review = None
            if review_data:
                review = HumanReview(
                    rater_id=review_data["rater_id"],
                    timestamp_utc=review_data["timestamp_utc"],
                    review_type=review_data.get("review_type", "unreviewed"),
                    candidate_sha256=review_data.get("candidate_sha256"),
                    candidate_run_id=review_data.get("candidate_run_id"),
                    geometry=review_data.get("geometry"),
                    color=review_data.get("color"),
                    texture=review_data.get("texture"),
                    distinctive_details=review_data.get("distinctive_details"),
                    creative_adherence=review_data.get("creative_adherence"),
                    photorealism=review_data.get("photorealism"),
                    unacceptable_identity_change=review_data.get(
                        "unacceptable_identity_change"
                    ),
                    identity_failure_reason=review_data.get(
                        "identity_failure_reason", ""
                    ),
                    feature_ratings=review_data.get("feature_ratings") or {},
                    notes=review_data.get("notes", ""),
                )
            evaluation_request = EvaluationRequest(
                reference=Path(spec["reference"]),
                candidate_run=Path(spec["candidate_run"]),
                output_dir=Path(spec["output_dir"]),
                annotations=annotation,
                human_review=review,
                max_pixels=spec["max_pixels"],
            )
            evaluation_result = evaluate_run(evaluation_request)
            return {
                "status": "succeeded",
                "run_id": None,
                "background_run_id": None,
                "evaluation_id": evaluation_result.evaluation_id,
                "cost": None,
                "provider_request_id": None,
                "provider_backend": None,
            }

        # Hybrid
        if mode == "hybrid":
            from objectloom.hybrid_pipeline import run_hybrid

            alpha = AlphaPolicy(
                opaque_threshold=spec["alpha_policy"]["opaque_threshold"],
                transparent_threshold=spec["alpha_policy"]["transparent_threshold"],
            )
            shadow_data = spec["shadow"]
            shadow = ShadowParameters(
                enabled=shadow_data["enabled"],
                opacity=shadow_data["opacity"],
                offset_x=shadow_data["offset_x"],
                offset_y=shadow_data["offset_y"],
                spread=shadow_data["spread"],
                softness=shadow_data["softness"],
                color=tuple(shadow_data.get("color", [0, 0, 0])),
                blending_space=shadow_data.get("blending_space", "linear_sRGB"),
            )
            anchor_data = spec.get("support_anchor")
            anchor = (
                SupportAnchor(
                    y=anchor_data["y"],
                    x=anchor_data["x"],
                    width=anchor_data["width"],
                    estimated_automatically=anchor_data.get(
                        "estimated_automatically", False
                    ),
                )
                if anchor_data
                else None
            )
            background = Path(spec["background"]) if spec.get("background") else None
            scene_only_data = spec.get("scene_only_brief")
            scene_only_brief = (
                SceneOnlyBrief(
                    scene=scene_only_data.get("scene", ""),
                    surface=scene_only_data.get("surface", ""),
                    lighting=scene_only_data.get("lighting", ""),
                    composition=scene_only_data.get("composition", ""),
                    mood=scene_only_data.get("mood", ""),
                    raw_prompt=scene_only_data.get("raw_prompt"),
                )
                if isinstance(scene_only_data, dict)
                else None
            )
            request = HybridRequest(
                reference=Path(spec["reference"]),
                output_dir=runs_root,
                background=background,
                scene_prompt=None,
                scene_brief=None,
                scene_only_brief=scene_only_brief,
                backend=spec.get("backend"),
                backend_model=spec.get("model"),
                backend_quantization=spec.get("quantization"),
                backend_seed=spec.get("seed") or 42,
                backend_steps=spec.get("steps") or 16,
                alpha_policy=alpha,
                shadow=shadow,
                support_anchor=anchor,
                max_pixels=spec["max_pixels"],
                prompt_lineage=spec.get("prompt_lineage"),
            )
            result = run_hybrid(
                request,
                segmenter=segmenter,
                creative_backend=backend if scene_only_brief is not None else None,
            )
            provenance = _manifest_provenance(
                result.run_dir, result.background_run_id, result.cost
            )
            return {
                "status": "succeeded",
                "run_id": result.run_id,
                "background_run_id": result.background_run_id,
                **provenance,
            }
        raise RuntimeError("unknown generation mode")
    except RunFailedError as exc:
        background_run_id = _failed_background_run_id(exc.run_dir)
        provenance = _manifest_provenance(exc.run_dir, background_run_id)
        return {
            "status": "failed",
            "run_id": exc.run_id,
            "background_run_id": background_run_id,
            "error": {"code": exc.error_code, "message": str(exc)},
            **provenance,
        }
    except ObjectloomError as exc:
        cost = dict(exc.cost) if isinstance(getattr(exc, "cost", None), dict) else None
        request_id = getattr(exc, "request_id", None)
        return {
            "status": "failed",
            "run_id": None,
            "background_run_id": None,
            "error": {"code": exc.code, "message": str(exc)},
            "cost": cost,
            "provider_request_id": request_id if isinstance(request_id, str) else None,
            "provider_backend": "bfl-api" if cost or request_id else None,
        }


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2:
        return 2
    job_id, state_root_text = args
    state_root = Path(state_root_text)
    result: dict[str, Any]
    try:
        result = execute(job_id, state_root)
    except Exception as exc:  # noqa: BLE001 - sanitize everything leaving the worker
        traceback.print_exc()
        result = {
            "status": "failed",
            "run_id": None,
            "background_run_id": None,
            "error": {
                "code": "internal_error",
                "message": "Generation failed due to an unexpected worker error.",
                "_type": type(exc).__name__,
            },
        }
    # Drop local diagnostics before persisting the browser-visible result shape.
    if isinstance(result.get("error"), dict):
        result["error"].pop("_type", None)
    try:
        write_json_atomic(state_root / "jobs" / f"{job_id}.result.json", result)
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
