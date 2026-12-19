"""Synthetic fixtures shared by the offline tests (no model, no network, no private assets)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from objectloom.contracts import SegmentationOutput

H, W = 48, 64


def noise_rgb(seed: int, shape: tuple[int, int] = (H, W)) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.integers(0, 256, size=(*shape, 3), dtype=np.uint8)


def save_rgb(path: Path, array: np.ndarray, **params: object) -> Path:
    Image.fromarray(array).save(path, **params)
    return path


def make_alpha(shape: tuple[int, int] = (H, W)) -> np.ndarray:
    """Core 255, ring of partial values (incl. 250 and 254), rest 0."""
    alpha = np.zeros(shape, dtype=np.uint8)
    alpha[10:38, 14:50] = 100  # outer ring
    alpha[12:36, 16:48] = 254
    alpha[14:34, 18:46] = 250
    alpha[16:32, 20:44] = 255
    return alpha


class StubSegmenter:
    """Injected segmenter returning a prepared mask; records what it saw."""

    def __init__(
        self,
        alpha: np.ndarray | Image.Image | None = None,
        *,
        init_seconds: float = 0.25,
        inference_seconds: float = 0.5,
        warnings: tuple[str, ...] = (),
    ) -> None:
        self.alpha = make_alpha() if alpha is None else alpha
        self.init_seconds = init_seconds
        self.inference_seconds = inference_seconds
        self.warnings = warnings
        self.seen_sizes: list[tuple[int, int]] = []
        self.seen_arrays: list[np.ndarray] = []

    def segment(self, image: Image.Image) -> SegmentationOutput:
        self.seen_sizes.append(image.size)
        self.seen_arrays.append(np.array(image))
        mask = (
            self.alpha
            if isinstance(self.alpha, Image.Image)
            else Image.fromarray(self.alpha)
        )
        return SegmentationOutput(
            mask=mask.copy(),
            model={"name": "stub", "execution_provider_actual": ["StubProvider"]},
            init_seconds=self.init_seconds,
            inference_seconds=self.inference_seconds,
            warnings=self.warnings,
        )
