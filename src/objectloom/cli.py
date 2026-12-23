"""Command line interface for Objectloom engine (M1 Fidelity Mode + M2 Creative Mode).

    # Fidelity Mode
    uv run --locked --no-sync python -m objectloom.cli fidelity \
        --reference PATH --background PATH --output-dir runs

    # Creative Mode
    uv run --locked --no-sync python -m objectloom.cli creative \
        --prompt "Minimalist studio scene" --backend local --output-dir runs

Exit status: 0 verified success, 1 failed run / invalid input, 2 usage error.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from dotenv import dotenv_values, find_dotenv

from objectloom.backends.base import CreativeBackend
from objectloom.contracts import (
    DEFAULT_MAX_PIXELS,
    AlphaPolicy,
    AuthenticationError,
    CreativeBrief,
    CreativeRequest,
    FidelityRequest,
    HybridRequest,
    InvalidInputError,
    MissingDependencyError,
    ObjectloomError,
    RunFailedError,
    SceneOnlyBrief,
    Segmenter,
    ShadowParameters,
    SupportAnchor,
)
from objectloom.creative_pipeline import run_creative
from objectloom.evaluation.annotations import export_default_annotation_template
from objectloom.evaluation.contracts import EvaluationRequest
from objectloom.evaluation.engine import evaluate_run
from objectloom.evaluation.human import export_default_review_template
from objectloom.hybrid_pipeline import run_hybrid
from objectloom.pipeline import run_fidelity

_VISION_HINT = (
    "Hint: install the vision dependency group without removing other groups:\n"
    "  uv sync --locked --inexact --group vision\n"
    "This installs packages only. The BiRefNet model file is a separate, explicit step "
    "(Objectloom never downloads it); see README.md."
)

_LOCAL_HINT = (
    "Hint: install the local inference dependency group without removing other groups:\n"
    "  uv sync --locked --inexact --group local"
)

_AUTH_HINT = (
    "Hint: provide your Black Forest Labs API key via BFL_API_KEY environment variable."
)

# The only variable the CLI ever imports from a local ``.env`` file.
_CLI_DOTENV_KEYS = ("BFL_API_KEY",)
_CLOUD_BACKEND_NAMES = frozenset({"cloud", "bfl", "bfl-api"})


def load_cli_credentials() -> None:
    """Explicitly load the BFL key from a local ``.env`` for cloud CLI runs.

    The file is searched from the current working directory upward. Only the keys in
    ``_CLI_DOTENV_KEYS`` are read; every other entry (for example Studio opt-in
    settings) is ignored, and variables already present in the process environment
    are never overridden. This is called by the CLI only; importing the engine or
    the Studio API never reads a ``.env`` file.
    """
    path = find_dotenv(usecwd=True)
    if not path:
        return
    values = dotenv_values(path)
    for key in _CLI_DOTENV_KEYS:
        value = values.get(key)
        if value and key not in os.environ:
            os.environ[key] = value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="objectloom", description="Objectloom engine (M1 Fidelity + M2 Creative)"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # Fidelity subcommand (M1)
    fidelity = sub.add_parser(
        "fidelity",
        help="Replace the background of a product photo while preserving opaque pixels exactly",
    )
    fidelity.add_argument(
        "--reference", type=Path, required=True, help="original product image"
    )
    fidelity.add_argument(
        "--background", type=Path, required=True, help="background image"
    )
    fidelity.add_argument(
        "--output-dir",
        type=Path,
        default=Path("runs"),
        help="base directory (default: runs)",
    )
    fidelity.add_argument(
        "--opaque-threshold",
        type=int,
        default=250,
        help="alpha >= value becomes 255; 255 disables snapping (default: 250)",
    )
    fidelity.add_argument(
        "--transparent-threshold",
        type=int,
        default=0,
        help="alpha <= value becomes 0; 0 is a no-op (default: 0)",
    )
    fidelity.add_argument("--max-pixels", type=int, default=DEFAULT_MAX_PIXELS)

    # Creative subcommand (M2)
    creative = sub.add_parser(
        "creative",
        help="Generative creative scene synthesis (local MFLUX or BFL cloud)",
    )
    creative.add_argument(
        "--backend",
        choices=["local", "cloud", "bfl"],
        default="local",
        help="Inference backend: 'local' (MFLUX) or 'cloud' (BFL API) (default: local)",
    )
    creative.add_argument(
        "--prompt",
        type=str,
        default=None,
        help="Raw prompt or complete scene description",
    )
    creative.add_argument(
        "--scene",
        type=str,
        default="",
        help="Brief: scene setting description",
    )
    creative.add_argument(
        "--surface",
        type=str,
        default="",
        help="Brief: surface, pedestal or placement material",
    )
    creative.add_argument(
        "--lighting",
        type=str,
        default="",
        help="Brief: lighting direction and quality",
    )
    creative.add_argument(
        "--composition",
        type=str,
        default="",
        help="Brief: camera angle and composition",
    )
    creative.add_argument(
        "--mood",
        type=str,
        default="",
        help="Brief: visual mood and atmosphere",
    )
    creative.add_argument(
        "--reference",
        type=Path,
        default=None,
        help="Optional reference image for creative conditioning/editing",
    )
    creative.add_argument(
        "--references",
        nargs="+",
        type=Path,
        default=None,
        help="Optional list of reference images (MFLUX supports up to 10)",
    )
    creative.add_argument(
        "--model",
        type=str,
        default=None,
        help="Model checkpoint or API model identifier",
    )
    creative.add_argument(
        "--quantization",
        choices=["q8", "q4", "bf16"],
        default=None,
        help="Quantization level for local MFLUX backend (default: q8)",
    )
    creative.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Entropy seed (default: 42)",
    )
    creative.add_argument(
        "--steps",
        type=int,
        default=16,
        help="Inference steps (default: 16)",
    )
    creative.add_argument(
        "--width",
        type=int,
        default=1024,
        help="Image width in pixels, multiple of 16 (default: 1024)",
    )
    creative.add_argument(
        "--height",
        type=int,
        default=1024,
        help="Image height in pixels, multiple of 16 (default: 1024)",
    )
    creative.add_argument(
        "--output-dir",
        type=Path,
        default=Path("runs"),
        help="Base output directory (default: runs)",
    )
    creative.add_argument("--max-pixels", type=int, default=DEFAULT_MAX_PIXELS)

    # Hybrid subcommand (M3)
    hybrid = sub.add_parser(
        "hybrid",
        help="Combine generative scene creation with exact product pixel preservation and contact shadows",
    )
    hybrid.add_argument(
        "--reference", type=Path, required=True, help="Original product reference image"
    )
    hybrid.add_argument(
        "--background",
        type=Path,
        default=None,
        help="Optional supplied background image (mutually exclusive with scene generation)",
    )
    hybrid.add_argument(
        "--backend",
        choices=["local", "cloud", "bfl"],
        default=None,
        help="Backend for scene generation ('local' or 'cloud')",
    )
    hybrid.add_argument(
        "--scene-prompt",
        type=str,
        default=None,
        help="Scene prompt describing an empty product photography environment",
    )
    hybrid.add_argument(
        "--scene",
        type=str,
        default="",
        help="Brief: scene setting description",
    )
    hybrid.add_argument(
        "--surface",
        type=str,
        default="",
        help="Brief: surface, pedestal or placement material",
    )
    hybrid.add_argument(
        "--lighting",
        type=str,
        default="",
        help="Brief: lighting direction and quality",
    )
    hybrid.add_argument(
        "--composition",
        type=str,
        default="",
        help="Brief: camera angle and composition",
    )
    hybrid.add_argument(
        "--mood",
        type=str,
        default="",
        help="Brief: visual mood and atmosphere",
    )
    hybrid.add_argument(
        "--model",
        type=str,
        default=None,
        help="Model checkpoint or API identifier for scene generation",
    )
    hybrid.add_argument(
        "--quantization",
        choices=["q8", "q4", "bf16"],
        default=None,
        help="Quantization for local scene generation",
    )
    hybrid.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Entropy seed for scene generation (default: 42)",
    )
    hybrid.add_argument(
        "--steps",
        type=int,
        default=16,
        help="Inference steps for scene generation (default: 16)",
    )
    hybrid.add_argument(
        "--opaque-threshold",
        type=int,
        default=250,
        help="alpha >= value becomes 255; 255 disables snapping (default: 250)",
    )
    hybrid.add_argument(
        "--transparent-threshold",
        type=int,
        default=0,
        help="alpha <= value becomes 0; 0 is a no-op (default: 0)",
    )
    hybrid.add_argument(
        "--shadow-opacity",
        type=float,
        default=0.5,
        help="Contact shadow opacity 0.0..1.0 (default: 0.5)",
    )
    hybrid.add_argument(
        "--shadow-offset-x",
        type=int,
        default=0,
        help="Contact shadow horizontal offset in pixels (default: 0)",
    )
    hybrid.add_argument(
        "--shadow-offset-y",
        type=int,
        default=8,
        help="Contact shadow vertical offset in pixels (default: 8)",
    )
    hybrid.add_argument(
        "--shadow-spread",
        type=float,
        default=0.85,
        help="Contact shadow spread multiplier (default: 0.85)",
    )
    hybrid.add_argument(
        "--shadow-softness",
        type=float,
        default=24.0,
        help="Contact shadow gaussian blur softness (default: 24.0)",
    )
    hybrid.add_argument(
        "--no-shadow",
        action="store_true",
        help="Disable contact shadow synthesis completely",
    )
    hybrid.add_argument(
        "--anchor-y",
        type=int,
        default=None,
        help="Optional manual support anchor Y coordinate override",
    )
    hybrid.add_argument(
        "--anchor-x",
        type=int,
        default=None,
        help="Optional manual support anchor X coordinate override",
    )
    hybrid.add_argument(
        "--anchor-width",
        type=int,
        default=None,
        help="Optional manual support anchor contact width override",
    )
    hybrid.add_argument(
        "--output-dir",
        type=Path,
        default=Path("runs"),
        help="Base output directory (default: runs)",
    )
    hybrid.add_argument("--max-pixels", type=int, default=DEFAULT_MAX_PIXELS)

    # Evaluate subcommand (M4)
    eval_p = sub.add_parser(
        "evaluate",
        help="Multidimensional evaluation of Objectloom runs across geometry, color, texture and human review",
    )
    eval_p.add_argument(
        "--reference", type=Path, default=None, help="Original product reference image"
    )
    eval_p.add_argument(
        "--candidate-run",
        type=Path,
        default=None,
        help="Path to candidate run directory (e.g. runs/...-fidelity, -creative, -hybrid)",
    )
    eval_p.add_argument(
        "--candidate-image",
        type=Path,
        default=None,
        help="Optional direct path to candidate image file",
    )
    eval_p.add_argument(
        "--annotations",
        type=Path,
        default=None,
        help="Optional path to annotations JSON file (masks and material patch boxes)",
    )
    eval_p.add_argument(
        "--human-review",
        type=Path,
        default=None,
        help="Optional path to human review JSON or CSV file",
    )
    eval_p.add_argument(
        "--export-template",
        choices=["annotations", "review", "all"],
        default=None,
        help="Print a blank JSON template for manual annotation or human review",
    )
    eval_p.add_argument(
        "--output-dir",
        type=Path,
        default=Path("runs"),
        help="Base output directory (default: runs)",
    )
    eval_p.add_argument("--max-pixels", type=int, default=DEFAULT_MAX_PIXELS)

    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    segmenter: Segmenter | None = None,
    creative_backend: CreativeBackend | None = None,
) -> int:
    """CLI entry point. ``segmenter`` and ``creative_backend`` allow injection in tests."""
    args = build_parser().parse_args(argv)

    if (
        args.command in {"creative", "hybrid"}
        and creative_backend is None
        and str(getattr(args, "backend", "")).lower().strip() in _CLOUD_BACKEND_NAMES
    ):
        load_cli_credentials()

    if args.command == "fidelity":
        try:
            req = FidelityRequest(
                reference=args.reference,
                background=args.background,
                output_dir=args.output_dir,
                alpha_policy=AlphaPolicy(
                    args.opaque_threshold, args.transparent_threshold
                ),
                max_pixels=args.max_pixels,
            )
            if segmenter is None:
                from objectloom.segmentation import BiRefNetSegmenter

                segmenter = BiRefNetSegmenter()
            res = run_fidelity(req, segmenter)
        except RunFailedError as exc:
            print(f"FAILED [{exc.error_code}]: {exc}", file=sys.stderr)
            if exc.error_code == MissingDependencyError.code:
                print(_VISION_HINT, file=sys.stderr)
            print(
                f"run: {exc.run_id} (see manifest.json inside the run directory)",
                file=sys.stderr,
            )
            return 1
        except ObjectloomError as exc:
            print(f"FAILED [{exc.code}]: {exc}", file=sys.stderr)
            if exc.code == MissingDependencyError.code:
                print(_VISION_HINT, file=sys.stderr)
            return 1

        pres = res.preservation
        print(f"run_id: {res.run_id}")
        print(f"run_dir: {res.run_dir}")
        print(f"output: {res.output_path}")
        print(f"opaque_pixels: {pres.opaque_pixels}")
        print(f"opaque_rgb_mismatch_pixels: {pres.opaque_mismatch_pixels}")
        print(f"opaque_max_channel_error: {pres.opaque_max_channel_error}")
        print("identity_review_status: not_reviewed")
        return 0

    if args.command == "creative":
        try:
            brief = CreativeBrief(
                scene=args.scene,
                surface=args.surface,
                lighting=args.lighting,
                composition=args.composition,
                mood=args.mood,
                raw_prompt=args.prompt,
            )
            refs = tuple(args.references) if args.references else ()
            if args.reference and not refs:
                refs = (args.reference,)

            c_req = CreativeRequest(
                backend=args.backend,
                output_dir=args.output_dir,
                brief=brief,
                reference=args.reference,
                references=refs,
                model=args.model,
                quantization=args.quantization,
                seed=args.seed,
                steps=args.steps,
                width=args.width,
                height=args.height,
                max_pixels=args.max_pixels,
            )
            c_res = run_creative(c_req, backend=creative_backend)
        except RunFailedError as exc:
            print(f"FAILED [{exc.error_code}]: {exc}", file=sys.stderr)
            if exc.error_code == MissingDependencyError.code:
                print(_LOCAL_HINT, file=sys.stderr)
            elif exc.error_code == AuthenticationError.code:
                print(_AUTH_HINT, file=sys.stderr)
            print(
                f"run: {exc.run_id} (see manifest.json inside the run directory)",
                file=sys.stderr,
            )
            return 1
        except ObjectloomError as exc:
            print(f"FAILED [{exc.code}]: {exc}", file=sys.stderr)
            if exc.code == MissingDependencyError.code:
                print(_LOCAL_HINT, file=sys.stderr)
            elif exc.code == AuthenticationError.code:
                print(_AUTH_HINT, file=sys.stderr)
            return 1

        print(f"run_id: {c_res.run_id}")
        print(f"run_dir: {c_res.run_dir}")
        print(f"output: {c_res.output_path}")
        print(f"backend: {c_res.backend}")
        print(f"model: {c_res.model}")
        print(f"effective_prompt: {c_res.effective_prompt}")
        if c_res.cost and c_res.cost.get("estimated_usd") is not None:
            print(f"estimated_cost_usd: ${c_res.cost['estimated_usd']:.4f}")
        print("identity_review_status: not_reviewed")
        return 0

    if args.command == "hybrid":
        try:
            shadow_params = ShadowParameters(
                enabled=not args.no_shadow,
                opacity=args.shadow_opacity,
                offset_x=args.shadow_offset_x,
                offset_y=args.shadow_offset_y,
                spread=args.shadow_spread,
                softness=args.shadow_softness,
            )

            manual_anchor = None
            anchor_inputs = [args.anchor_y, args.anchor_x, args.anchor_width]
            if any(a is not None for a in anchor_inputs):
                if not all(a is not None for a in anchor_inputs):
                    raise InvalidInputError(
                        "Incomplete manual support anchor override: "
                        "--anchor-y, --anchor-x, and --anchor-width must all be specified together"
                    )
                manual_anchor = SupportAnchor(
                    y=args.anchor_y,
                    x=args.anchor_x,
                    width=args.anchor_width,
                    estimated_automatically=False,
                )

            structured_scene_fields = [
                args.scene,
                args.surface,
                args.lighting,
                args.composition,
                args.mood,
            ]
            scene_only_brief = None
            scene_prompt = args.scene_prompt
            if any(structured_scene_fields):
                if args.scene_prompt:
                    raise InvalidInputError(
                        "Specify either --scene-prompt or structured scene-only "
                        "flags (--scene/--surface/--lighting/--composition/--mood), "
                        "not both."
                    )
                scene_only_brief = SceneOnlyBrief(
                    scene=args.scene,
                    surface=args.surface,
                    lighting=args.lighting,
                    composition=args.composition,
                    mood=args.mood,
                )
            elif scene_prompt is not None:
                scene_prompt = scene_prompt.strip() or None

            h_req = HybridRequest(
                reference=args.reference,
                output_dir=args.output_dir,
                background=args.background,
                scene_prompt=scene_prompt,
                scene_only_brief=scene_only_brief,
                backend=args.backend,
                backend_model=args.model,
                backend_quantization=args.quantization,
                backend_seed=args.seed,
                backend_steps=args.steps,
                alpha_policy=AlphaPolicy(
                    args.opaque_threshold, args.transparent_threshold
                ),
                shadow=shadow_params,
                support_anchor=manual_anchor,
                max_pixels=args.max_pixels,
            )
            h_res = run_hybrid(
                h_req, segmenter=segmenter, creative_backend=creative_backend
            )
        except RunFailedError as exc:
            print(f"FAILED [{exc.error_code}]: {exc}", file=sys.stderr)
            if exc.error_code == MissingDependencyError.code:
                print(_VISION_HINT, file=sys.stderr)
            elif exc.error_code == AuthenticationError.code:
                print(_AUTH_HINT, file=sys.stderr)
            print(
                f"run: {exc.run_id} (see manifest.json inside the run directory)",
                file=sys.stderr,
            )
            return 1
        except ObjectloomError as exc:
            print(f"FAILED [{exc.code}]: {exc}", file=sys.stderr)
            if exc.code == MissingDependencyError.code:
                print(_VISION_HINT, file=sys.stderr)
            elif exc.code == AuthenticationError.code:
                print(_AUTH_HINT, file=sys.stderr)
            return 1

        pres = h_res.preservation
        print(f"run_id: {h_res.run_id}")
        print(f"run_dir: {h_res.run_dir}")
        print(f"output: {h_res.output_path}")
        if h_res.background_run_id:
            print(f"background_run_id: {h_res.background_run_id}")
        print(f"shadow_applied: {h_res.shadow_applied}")
        print(f"opaque_pixels: {pres.opaque_pixels}")
        print(f"opaque_rgb_mismatch_pixels: {pres.opaque_mismatch_pixels}")
        print(f"opaque_max_channel_error: {pres.opaque_max_channel_error}")
        print(f"transparent_rgb_mismatch_pixels: {pres.transparent_mismatch_pixels}")
        print(f"transparent_max_channel_error: {pres.transparent_max_channel_error}")
        if h_res.cost and h_res.cost.get("estimated_usd") is not None:
            print(f"estimated_cost_usd: ${h_res.cost['estimated_usd']:.4f}")
        print("identity_review_status: not_reviewed")
        return 0

    if args.command == "evaluate":
        if args.export_template:
            import json

            if args.export_template == "annotations":
                print(json.dumps(export_default_annotation_template(), indent=2))
            elif args.export_template == "review":
                print(json.dumps(export_default_review_template(), indent=2))
            elif args.export_template == "all":
                print(
                    json.dumps(
                        {
                            "annotations": export_default_annotation_template(),
                            "human_review": export_default_review_template(),
                        },
                        indent=2,
                    )
                )
            return 0

        if not args.reference:
            print(
                "FAILED [usage_error]: evaluate subcommand requires --reference",
                file=sys.stderr,
            )
            return 2

        if not args.candidate_run and not args.candidate_image:
            print(
                "FAILED [usage_error]: evaluate subcommand requires --candidate-run or --candidate-image",
                file=sys.stderr,
            )
            return 2

        try:
            e_req = EvaluationRequest(
                reference=args.reference,
                candidate_run=args.candidate_run,
                candidate_image=args.candidate_image,
                annotations=args.annotations,
                human_review=args.human_review,
                output_dir=args.output_dir,
                max_pixels=args.max_pixels,
            )
            e_res = evaluate_run(e_req)
        except ObjectloomError as exc:
            print(f"FAILED [{exc.code}]: {exc}", file=sys.stderr)
            return 1

        print(f"evaluation_id: {e_res.evaluation_id}")
        print(f"run_dir: {e_res.run_dir}")
        print(f"report: {e_res.report_path}")
        print(f"manifest: {e_res.manifest_path}")

        # Summary print of key metrics
        for m_name in (
            "frame_iou",
            "bbox_normalized_iou",
            "relative_aspect_error",
            "mean_delta_e00",
            "mean_texture_gradient_error",
        ):
            if m_name in e_res.metrics:
                m = e_res.metrics[m_name]
                val_s = f"{m.value:.4f}" if isinstance(m.value, float) else str(m.value)
                print(f"metric_{m_name}: {val_s}")

        if e_res.human_review:
            print(
                f"unacceptable_identity_change: {e_res.human_review.unacceptable_identity_change}"
            )
        return 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
