"""Hybrid pipeline orchestration (M3).

Combines generative scene creation / supplied background loading with
deterministic BiRefNet segmentation, contact shadow synthesis, pure integer
composition and exact opaque-pixel verification.

Preserves the original normalized product RGB values without regeneration or
pixel degradation.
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

from objectloom.backends.base import CreativeBackend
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
    CreativeBrief,
    CreativeRequest,
    HybridRequest,
    HybridResult,
    InvalidInputError,
    ObjectloomError,
    RunFailedError,
    SceneOnlyBrief,
    Segmenter,
    SupportAnchor,
)
from objectloom.creative_pipeline import run_creative
from objectloom.imaging import (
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
from objectloom.segmentation import BiRefNetSegmenter
from objectloom.shadow import estimate_support_anchor, synthesize_contact_shadow
from objectloom.verify import decode_png_rgb, measure_preservation, require_preserved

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

_NORMALIZATION_POLICY = {
    "exif_orientation": "applied once at load (ImageOps.exif_transpose); never again",
    "accepted_modes": ["RGB", "L", "P (without transparency)"],
    "icc_with_profile": (
        "embedded RGB profile converted to sRGB; invalid/non-RGB profile is an error"
    ),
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


SCENE_ONLY_PROMPT_CONTRACT_VERSION = "m6.2.scene_only.v1"


def compile_empty_scene_prompt(
    brief_or_prompt: SceneOnlyBrief | str,
    anchor: SupportAnchor | None = None,
    canvas_size: tuple[int, int] | None = None,
) -> str:
    """Compile an explicit scene-only brief into an anchor-aware empty-set prompt.

    Legacy ``CreativeBrief`` inputs are rejected: creative briefs may contain
    product descriptions, glaze details or product-preservation instructions
    (FC-01). Callers must provide a :class:`SceneOnlyBrief` (preferred) or an
    explicit raw scene-only string (legacy compatibility; Objectloom cannot
    semantically verify arbitrary prose, so emptiness is not guaranteed).
    """
    if isinstance(brief_or_prompt, str):
        base_prompt = brief_or_prompt.strip()
        if not base_prompt:
            raise InvalidInputError("Scene prompt cannot be empty")
    elif isinstance(brief_or_prompt, SceneOnlyBrief):
        base_prompt = brief_or_prompt.compile_prompt().strip()
        if not base_prompt:
            raise InvalidInputError("Scene prompt cannot be empty")
    elif isinstance(brief_or_prompt, CreativeBrief):
        raise InvalidInputError(
            "Legacy CreativeBrief is not accepted for Hybrid empty-scene "
            "generation because creative briefs may contain product "
            "descriptions or product-preservation instructions (FC-01). "
            "Provide an explicit SceneOnlyBrief instead."
        )
    else:
        raise InvalidInputError("Invalid scene-only brief or prompt specification")

    placement_clause = ""
    if (
        anchor is not None
        and canvas_size is not None
        and canvas_size[0] > 0
        and canvas_size[1] > 0
    ):
        canvas_w, canvas_h = canvas_size
        rel_y = anchor.y / canvas_h
        rel_x = anchor.x / canvas_w

        if rel_y > 0.65:
            v_text = "in the lower third of the frame"
        elif rel_y < 0.45:
            v_text = "in the upper third of the frame"
        else:
            v_text = "at mid-height in the frame"

        if rel_x < 0.4:
            h_desc = "left of centre"
        elif rel_x > 0.6:
            h_desc = "right of centre"
        else:
            h_desc = "centred"

        placement_clause = (
            f" The set must provide a stable bare horizontal support surface {v_text} "
            f"with a generous, completely clear, unoccupied open area {h_desc} for "
            "scene composition."
        )

    return (
        f"Photorealistic empty photography studio set. {base_prompt}{placement_clause} "
        "Completely vacant, unoccupied scene with a bare unobstructed surface and "
        "nothing placed in the frame; clean empty studio environment, natural "
        "photographic realism, no text or lettering."
    )


def _compute_scene_dimensions(canvas_w: int, canvas_h: int) -> tuple[int, int]:
    """Select standard multiple-of-16 dimensions for empty scene generation.

    Computes dimensions matching canvas aspect ratio with longer side at 1024px.
    """
    if canvas_w == canvas_h:
        return 1024, 1024
    if canvas_w < canvas_h:
        ratio = canvas_w / canvas_h
        raw_w = round((1024 * ratio) / 16.0) * 16
        gen_w = max(512, min(1024, raw_w))
        return gen_w, 1024
    ratio = canvas_h / canvas_w
    raw_h = round((1024 * ratio) / 16.0) * 16
    gen_h = max(512, min(1024, raw_h))
    return 1024, gen_h


def run_hybrid(
    request: HybridRequest,
    segmenter: Segmenter | None = None,
    creative_backend: CreativeBackend | None = None,
) -> HybridResult:
    """Execute one verified Hybrid Mode run."""
    started_at = utc_now()
    t_start = time.perf_counter()
    run_id, run_dir = create_run_dir(request.output_dir, started_at, label="hybrid")

    timings: dict[str, float] = {}
    artifacts: dict[str, dict[str, Any]] = {}
    manifest: dict[str, Any] = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "kind": "hybrid",
        "run_id": run_id,
        "technical_status": RUN_STATUS_FAILED,
        "identity_review_status": IDENTITY_NOT_REVIEWED,
        "identity_review_note": (
            "Pixel preservation guarantees exact opaque product pixel invariance, but "
            "does not verify visual scene suitability, contact realism, relighting, "
            "or identity approval."
        ),
        "timestamps": {
            "started_at_utc": started_at.isoformat(),
            "finished_at_utc": None,
        },
        "background_source": None,
        "background_fit": None,
        "segmentation": None,
        "policies": {
            "normalization": _NORMALIZATION_POLICY,
            "alpha": {
                "opaque_threshold": request.alpha_policy.opaque_threshold,
                "transparent_threshold": request.alpha_policy.transparent_threshold,
                "rule": (
                    "alpha>=opaque_threshold -> 255; "
                    "alpha<=transparent_threshold -> 0; "
                    "intermediate values preserved without modification"
                ),
            },
        },
        "mask_statistics": None,
        "support_anchor": None,
        "shadow": request.shadow.as_dict(),
        "inputs": {},
        "artifacts": artifacts,
        "preservation": None,
        "cost": None,
        "timings_seconds": timings,
        "packages": _package_versions(),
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
        # Step 1: Load and normalize original product reference
        with timed("load_reference"):
            norm_ref = load_normalized_rgb(
                request.reference, role="reference", max_pixels=request.max_pixels
            )
            put_image("reference", "reference.png", norm_ref.image)
            manifest["inputs"]["reference"] = _describe_input(
                request.reference, norm_ref
            )
            ref_arr = to_rgb_array(norm_ref.image)
            canvas_w, canvas_h = norm_ref.size

        # Step 2: Segment product and validate mask BEFORE any billable scene generation (F01)
        if segmenter is None:
            segmenter = BiRefNetSegmenter()

        with timed("segmentation"):
            seg_out = segmenter.segment(norm_ref.image)
            timings["segmentation_init"] = seg_out.init_seconds
            timings["segmentation_inference"] = seg_out.inference_seconds

            raw_mask_img = seg_out.mask
            if raw_mask_img.size != (canvas_w, canvas_h):
                raise InvalidInputError("segmentation mask size mismatch")
            raw_mask_arr = np.array(raw_mask_img, dtype=np.uint8)
            put_image("mask_raw", "mask_raw.png", raw_mask_img)

            policy_res = apply_alpha_policy(raw_mask_arr, request.alpha_policy)
            effective_alpha = policy_res.effective
            require_usable_mask(effective_alpha)
            put_image(
                "mask_effective",
                "mask_effective.png",
                Image.fromarray(effective_alpha, mode="L"),
            )

            manifest["segmentation"] = {
                "model": dict(seg_out.model),
                "warnings": list(seg_out.warnings),
            }
            manifest["mask_statistics"] = mask_statistics(effective_alpha)

        # Step 3: Estimate or resolve support anchor (F01/F04)
        if request.support_anchor is not None:
            anchor = request.support_anchor
        else:
            anchor = estimate_support_anchor(effective_alpha)
        manifest["support_anchor"] = anchor.as_dict()

        # Step 4: Acquire and fit background image (supplied or anchor-conditioned generation)
        background_run_id: str | None = None
        background_cost: dict[str, Any] | None = None

        if request.background is not None:
            with timed("load_background"):
                norm_bg = load_normalized_rgb(
                    request.background, role="background", max_pixels=request.max_pixels
                )
                fitted_bg_img, fit_bg = fit_background(
                    norm_bg.image, (canvas_w, canvas_h)
                )
                put_image("background", "background.png", fitted_bg_img)
                manifest["inputs"]["background"] = _describe_input(
                    request.background, norm_bg
                )
                manifest["background_source"] = {
                    "kind": "supplied",
                    "file_name": Path(request.background).name,
                    "sha256": sha256_file(request.background),
                }
                manifest["background_fit"] = fit_bg.as_dict()
                background_cost = {
                    "status": "measured",
                    "provider_credits": None,
                    "direct_api_cost_usd": 0.0,
                    "economic_cost_usd": None,
                    "estimated_usd": 0.0,
                    "reconciled_usd": None,
                    "currency": "USD",
                }
                bg_arr = to_rgb_array(fitted_bg_img)
        else:
            with timed("generate_background"):
                if request.scene_only_brief is not None:
                    scene_source: SceneOnlyBrief | str = request.scene_only_brief
                    scene_prompt_contract = request.scene_only_brief.contract
                    scene_only_source = "explicit_scene_only_brief"
                elif request.scene_prompt is not None:
                    scene_source = request.scene_prompt
                    scene_prompt_contract = "legacy_explicit_raw_scene_prompt"
                    scene_only_source = "explicit_raw_scene_prompt"
                elif request.scene_brief is not None:
                    # Deliberately rejected by compile_empty_scene_prompt with
                    # an explicit compatibility error (FC-01).
                    scene_source = request.scene_brief  # type: ignore[assignment]
                    scene_prompt_contract = "rejected_legacy_creative_brief"
                    scene_only_source = "rejected_legacy_creative_brief"
                else:
                    raise InvalidInputError("No background or scene prompt specified")
                compiled_scene_prompt = compile_empty_scene_prompt(
                    scene_source, anchor=anchor, canvas_size=(canvas_w, canvas_h)
                )
                gen_w, gen_h = _compute_scene_dimensions(canvas_w, canvas_h)

                creative_req = CreativeRequest(
                    backend=request.backend or "cloud",
                    output_dir=request.output_dir,
                    brief=CreativeBrief(raw_prompt=compiled_scene_prompt),
                    model=request.backend_model,
                    quantization=request.backend_quantization,
                    seed=request.backend_seed,
                    steps=request.backend_steps,
                    width=gen_w,
                    height=gen_h,
                    max_pixels=request.max_pixels,
                    prompt_lineage=request.prompt_lineage,
                )
                try:
                    creative_result = run_creative(
                        creative_req, backend=creative_backend
                    )
                except RunFailedError as exc:
                    manifest["background_source"] = {
                        "kind": "generated",
                        "creative_run_id": exc.run_id,
                        "status": "failed",
                        "backend": request.backend or "cloud",
                    }
                    if exc.cost:
                        manifest["cost"] = dict(exc.cost)
                    raise

                background_run_id = creative_result.run_id
                background_cost = (
                    dict(creative_result.cost)
                    if creative_result.cost is not None
                    else None
                )

                norm_bg = load_normalized_rgb(
                    creative_result.output_path,
                    role="background",
                    max_pixels=request.max_pixels,
                )
                fitted_bg_img, fit_bg = fit_background(
                    norm_bg.image, (canvas_w, canvas_h)
                )
                put_image("background", "background.png", fitted_bg_img)
                manifest["inputs"]["background"] = _describe_input(
                    creative_result.output_path, norm_bg
                )
                manifest["background_source"] = {
                    "kind": "generated",
                    "creative_run_id": creative_result.run_id,
                    "effective_prompt": compiled_scene_prompt,
                    "prompt_contract": scene_prompt_contract,
                    "prompt_contract_version": SCENE_ONLY_PROMPT_CONTRACT_VERSION,
                    "scene_only_input_source": scene_only_source,
                    "reference_images_passed_to_scene_generation": 0,
                    "product_preservation_instructions_passed": False,
                    "backend": request.backend or "cloud",
                    "model": creative_result.model,
                    "seed": request.backend_seed,
                    "steps": request.backend_steps,
                    "generated_dimensions": [gen_w, gen_h],
                }
                manifest["background_fit"] = fit_bg.as_dict()
                bg_arr = to_rgb_array(fitted_bg_img)

        manifest["cost"] = background_cost

        # Step 5: Synthesize contact shadow
        with timed("shadow_synthesis"):
            shadowed_bg_arr, shadow_mask_arr = synthesize_contact_shadow(
                bg_arr, anchor, request.shadow
            )
            put_image(
                "shadow_mask",
                "shadow_mask.png",
                Image.fromarray(shadow_mask_arr, mode="L"),
            )
            put_image(
                "background_shadowed",
                "background_shadowed.png",
                Image.fromarray(shadowed_bg_arr, mode="RGB"),
            )

        # Step 5: Pure pixel-preserving composition
        with timed("composition"):
            out_arr = composite_rgb_alpha(
                foreground=ref_arr,
                background=shadowed_bg_arr,
                alpha=effective_alpha,
            )
            output_img = Image.fromarray(out_arr, mode="RGB")
            output_path = put_image("output", "output.png", output_img)

        # Step 6: Post-save runtime verification against shadowed background (Stage F)
        with timed("verification"):
            decoded_out = decode_png_rgb(output_path)
            preservation_report = measure_preservation(
                foreground=ref_arr,
                background=shadowed_bg_arr,
                decoded_output=decoded_out,
                effective_alpha=effective_alpha,
            )
            require_preserved(preservation_report)
            manifest["preservation"] = preservation_report.as_dict()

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

    return HybridResult(
        run_id=run_id,
        run_dir=run_dir,
        status=RUN_STATUS_SUCCEEDED,
        manifest_path=run_dir / "manifest.json",
        output_path=output_path,
        background_run_id=background_run_id,
        preservation=preservation_report,
        support_anchor=anchor,
        shadow_applied=request.shadow.enabled and request.shadow.opacity > 0.0,
        timings=timings,
        cost=manifest["cost"],
        manifest=manifest,
    )
