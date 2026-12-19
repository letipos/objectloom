"""Post-save verification of pixel preservation.

Adapted from the round-trip check in ``notebooks/09_pixel_preserving_composition``
cell 9 (``np.array_equal(saved[core], source[core])``) but implemented as an
explicit runtime validation that returns metrics and raises ``PreservationError``
instead of using ``assert``.

Pixel preservation is *not* evidence of a correct segmentation or of product
identity.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, UnidentifiedImageError

from objectloom.contracts import (
    InvalidInputError,
    PreservationError,
    PreservationReport,
)


def decode_png_rgb(path: Path) -> np.ndarray:
    """Decode a saved PNG without any mode conversion; it must already be RGB."""
    try:
        with Image.open(path) as im:
            if im.format != "PNG" or im.mode != "RGB":
                raise PreservationError("saved output is not an 8-bit RGB PNG")
            im.load()
            return np.array(im, dtype=np.uint8)
    except PreservationError:
        raise
    except (UnidentifiedImageError, OSError, ValueError):
        raise PreservationError("saved output cannot be decoded") from None


def _region_stats(
    expected: np.ndarray, decoded: np.ndarray, region: np.ndarray
) -> tuple[int, int, int]:
    pixels = int(region.sum())
    if pixels == 0:
        return 0, 0, 0
    diff = np.abs(expected[region].astype(np.int16) - decoded[region].astype(np.int16))
    mismatching = int(np.any(diff != 0, axis=-1).sum())
    return pixels, mismatching, int(diff.max())


def measure_preservation(
    foreground: np.ndarray,
    background: np.ndarray,
    decoded_output: np.ndarray,
    effective_alpha: np.ndarray,
) -> PreservationReport:
    """Compare the decoded output with foreground (alpha == 255) and background
    (alpha == 0). All arrays must have identical spatial dimensions."""
    if not (foreground.shape == background.shape == decoded_output.shape):
        raise InvalidInputError("verification arrays have different shapes")
    if effective_alpha.shape != foreground.shape[:2]:
        raise InvalidInputError("verification alpha has a different shape")
    opaque, opaque_bad, opaque_max = _region_stats(
        foreground, decoded_output, effective_alpha == 255
    )
    clear, clear_bad, clear_max = _region_stats(
        background, decoded_output, effective_alpha == 0
    )
    nonzero = int((effective_alpha > 0).sum())
    return PreservationReport(
        opaque_pixels=opaque,
        opaque_coverage=opaque / effective_alpha.size,
        opaque_coverage_of_nontransparent_mask=opaque / nonzero if nonzero else None,
        opaque_mismatch_pixels=opaque_bad,
        opaque_max_channel_error=opaque_max,
        transparent_pixels=clear,
        transparent_mismatch_pixels=clear_bad,
        transparent_max_channel_error=clear_max,
    )


def require_preserved(report: PreservationReport) -> None:
    """Hard runtime validation (never an ``assert``)."""
    if report.opaque_pixels <= 0:
        raise PreservationError("opaque region is empty")
    if report.opaque_mismatch_pixels != 0 or report.opaque_max_channel_error != 0:
        raise PreservationError(
            f"opaque RGB mismatch: {report.opaque_mismatch_pixels} pixels, "
            f"max channel error {report.opaque_max_channel_error}"
        )
    if (
        report.transparent_mismatch_pixels != 0
        or report.transparent_max_channel_error != 0
    ):
        raise PreservationError(
            f"transparent-region RGB mismatch: {report.transparent_mismatch_pixels} pixels, "
            f"max channel error {report.transparent_max_channel_error}"
        )
