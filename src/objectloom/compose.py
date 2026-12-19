"""Pure RGB/alpha composition and the alpha policy.

``composite_rgb_alpha`` follows ``notebooks/_objectloom_fidelity.py::composite``
(`Image.composite(source, background, alpha)`) but is implemented with integer
arithmetic so that results are exact and deterministic:

    out = (fg * a + bg * (255 - a) + 127) // 255      (uint32 intermediates)

* a == 255 -> out == fg exactly; a == 0 -> out == bg exactly.
* Intermediate values are rounded to nearest; because 255 is odd there are no
  exact ties, so ``+127`` (floor) equals round-half-anything.
* The maximum intermediate is 255 * 255 + 127 = 65152, far below the uint32 range.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from objectloom.contracts import AlphaPolicy, InvalidInputError, InvalidMaskError


def _require_rgb(array: np.ndarray, name: str) -> None:
    if not isinstance(array, np.ndarray) or array.dtype != np.uint8:
        raise InvalidInputError(f"{name} must be a uint8 array")
    if (
        array.ndim != 3
        or array.shape[2] != 3
        or array.shape[0] < 1
        or array.shape[1] < 1
    ):
        raise InvalidInputError(f"{name} must have shape (H, W, 3)")


def _require_alpha(alpha: np.ndarray, shape: tuple[int, int]) -> None:
    if not isinstance(alpha, np.ndarray) or alpha.dtype != np.uint8:
        raise InvalidMaskError("alpha must be a uint8 array")
    if alpha.ndim != 2:
        raise InvalidMaskError("alpha must be a 2-D array")
    if alpha.shape != shape:
        raise InvalidMaskError("alpha dimensions do not match the foreground")


def composite_rgb_alpha(
    foreground: np.ndarray, background: np.ndarray, alpha: np.ndarray
) -> np.ndarray:
    """Blend ``foreground`` over ``background`` with an 8-bit ``alpha``.

    Neither input is modified and no resizing ever happens: shapes must match.
    """
    _require_rgb(foreground, "foreground")
    _require_rgb(background, "background")
    if foreground.shape != background.shape:
        raise InvalidInputError("foreground and background dimensions differ")
    _require_alpha(alpha, foreground.shape[:2])
    a = alpha.astype(np.uint32)[..., None]
    blended = (
        foreground.astype(np.uint32) * a
        + background.astype(np.uint32) * (255 - a)
        + 127
    ) // 255
    return blended.astype(np.uint8)


@dataclass(frozen=True)
class AlphaPolicyResult:
    effective: np.ndarray
    snapped_to_opaque: int
    snapped_to_transparent: int

    @property
    def changed_pixels(self) -> int:
        return self.snapped_to_opaque + self.snapped_to_transparent


def apply_alpha_policy(raw: np.ndarray, policy: AlphaPolicy) -> AlphaPolicyResult:
    """Return a *new* effective alpha; ``raw`` is never modified."""
    if not isinstance(raw, np.ndarray) or raw.dtype != np.uint8 or raw.ndim != 2:
        raise InvalidMaskError("raw alpha must be a 2-D uint8 array")
    effective = raw.copy()
    to_opaque = (raw >= policy.opaque_threshold) & (raw != 255)
    to_transparent = (raw <= policy.transparent_threshold) & (raw != 0)
    effective[to_opaque] = 255
    effective[to_transparent] = 0
    return AlphaPolicyResult(effective, int(to_opaque.sum()), int(to_transparent.sum()))


def mask_statistics(alpha: np.ndarray) -> dict[str, Any]:
    """Counts and simple summary of an 8-bit alpha mask."""
    if not isinstance(alpha, np.ndarray) or alpha.dtype != np.uint8 or alpha.ndim != 2:
        raise InvalidMaskError("alpha must be a 2-D uint8 array")
    total = int(alpha.size)
    opaque = int((alpha == 255).sum())
    transparent = int((alpha == 0).sum())
    nonzero = total - transparent
    return {
        "pixels": total,
        "transparent_pixels": transparent,
        "opaque_pixels": opaque,
        "partial_pixels": total - opaque - transparent,
        "nonzero_pixels": nonzero,
        # ``opaque_coverage`` is kept for compatibility; it equals
        # ``opaque_coverage_of_image`` (denominator: all pixels).
        "opaque_coverage": opaque / total if total else 0.0,
        "opaque_coverage_of_image": opaque / total if total else 0.0,
        # denominator: pixels with alpha > 0; None if there are none.
        "opaque_coverage_of_nontransparent_mask": opaque / nonzero if nonzero else None,
        "min": int(alpha.min()) if total else 0,
        "max": int(alpha.max()) if total else 0,
        "mean": float(alpha.mean()) if total else 0.0,
    }


def require_usable_mask(effective: np.ndarray) -> None:
    """Pipeline-level rejection of degenerate masks (background replacement
    needs both foreground and background pixels). The pure composition
    function itself still accepts fully transparent / fully opaque alpha."""
    stats = mask_statistics(effective)
    if stats["nonzero_pixels"] == 0:
        raise InvalidMaskError("segmentation mask is empty")
    if stats["opaque_pixels"] == 0:
        raise InvalidMaskError("effective mask contains no fully opaque pixels")
    if stats["opaque_pixels"] == stats["pixels"]:
        raise InvalidMaskError(
            "effective mask is fully opaque; no background would remain"
        )
