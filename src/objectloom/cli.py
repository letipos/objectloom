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
import sys
from collections.abc import Sequence
from pathlib import Path

from objectloom.backends.base import CreativeBackend
from objectloom.contracts import (
    DEFAULT_MAX_PIXELS,
    AlphaPolicy,
    AuthenticationError,
    CreativeBrief,
    CreativeRequest,
    FidelityRequest,
    MissingDependencyError,
    ObjectloomError,
    RunFailedError,
    Segmenter,
)
from objectloom.creative_pipeline import run_creative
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

    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    segmenter: Segmenter | None = None,
    creative_backend: CreativeBackend | None = None,
) -> int:
    """CLI entry point. ``segmenter`` and ``creative_backend`` allow injection in tests."""
    args = build_parser().parse_args(argv)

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

    return 2


if __name__ == "__main__":
    sys.exit(main())
