"""Minimal command line interface.

    uv run --locked --no-sync python -m objectloom.cli fidelity \
        --reference PATH --background PATH --output-dir runs

Exit status: 0 verified success, 1 failed run / invalid input, 2 usage error.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from objectloom.contracts import (
    DEFAULT_MAX_PIXELS,
    AlphaPolicy,
    FidelityRequest,
    MissingDependencyError,
    ObjectloomError,
    RunFailedError,
    Segmenter,
)
from objectloom.pipeline import run_fidelity

_VISION_HINT = (
    "Hint: install the vision dependency group without removing other groups:\n"
    "  uv sync --locked --inexact --group vision\n"
    "This installs packages only. The BiRefNet model file is a separate, explicit step "
    "(Objectloom never downloads it); see README.md."
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="objectloom", description="Objectloom engine (M1)"
    )
    sub = parser.add_subparsers(dest="command", required=True)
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
    return parser


def main(
    argv: Sequence[str] | None = None, *, segmenter: Segmenter | None = None
) -> int:
    """CLI entry point. ``segmenter`` allows injection in tests; by default a
    lazily initialised BiRefNet segmenter is used."""
    args = build_parser().parse_args(argv)
    try:
        request = FidelityRequest(
            reference=args.reference,
            background=args.background,
            output_dir=args.output_dir,
            alpha_policy=AlphaPolicy(args.opaque_threshold, args.transparent_threshold),
            max_pixels=args.max_pixels,
        )
        if segmenter is None:
            from objectloom.segmentation import BiRefNetSegmenter

            segmenter = BiRefNetSegmenter()
        result = run_fidelity(request, segmenter)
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

    pres = result.preservation
    print(f"run_id: {result.run_id}")
    print(f"run_dir: {result.run_dir}")
    print(f"output: {result.output_path}")
    print(f"opaque_pixels: {pres.opaque_pixels}")
    print(f"opaque_rgb_mismatch_pixels: {pres.opaque_mismatch_pixels}")
    print(f"opaque_max_channel_error: {pres.opaque_max_channel_error}")
    print("identity_review_status: not_reviewed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
