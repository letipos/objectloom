"""Typed contracts for the Fidelity Mode pipeline (M1).

Only plain frozen dataclasses, a narrowly scoped ``Segmenter`` protocol and
the error taxonomy live here. No heavy imports, no I/O.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from PIL import Image

MANIFEST_SCHEMA_VERSION = 1
DEFAULT_MAX_PIXELS = 50_000_000
RUN_STATUS_SUCCEEDED = "succeeded"
RUN_STATUS_FAILED = "failed"
IDENTITY_NOT_REVIEWED = "not_reviewed"


class ObjectloomError(Exception):
    """Base class. Messages of subclasses are written to be safe to persist:
    they must not contain absolute paths, environment values or credentials."""

    code = "objectloom_error"

    def __init__(
        self,
        message: str = "",
        *,
        request_id: str | None = None,
        cost: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.request_id = request_id
        self.cost = cost


class InvalidInputError(ObjectloomError):
    code = "invalid_input"


class InvalidMaskError(ObjectloomError):
    code = "invalid_mask"


class ModelUnavailableError(ObjectloomError):
    code = "model_unavailable"


class MissingDependencyError(ObjectloomError):
    """An optional inference dependency (the ``vision`` group) is not importable.
    Distinct from ``ModelUnavailableError`` (package installed, model file absent)."""

    code = "missing_dependency"


class SegmentationError(ObjectloomError):
    code = "segmentation_failed"


class PreservationError(ObjectloomError):
    code = "preservation_failed"


class UnsupportedParameterError(ObjectloomError):
    code = "unsupported_parameter"


class AuthenticationError(ObjectloomError):
    code = "authentication_failed"


class BackendError(ObjectloomError):
    code = "backend_error"


class CloudBackendError(BackendError):
    code = "cloud_backend_error"


class LocalBackendError(BackendError):
    code = "local_backend_error"


class ObjectloomTimeoutError(ObjectloomError):
    code = "timeout_error"


class RunFailedError(ObjectloomError):
    """Raised by the pipeline after a failed run was persisted (best effort)."""

    code = "run_failed"

    def __init__(self, message: str, *, run_id: str, run_dir: Path, error_code: str):
        super().__init__(message)
        self.run_id = run_id
        self.run_dir = run_dir
        self.error_code = error_code


@dataclass(frozen=True)
class AlphaPolicy:
    """Engineering policy applied to the raw segmentation alpha (not a validated
    segmentation or identity guarantee).

    * alpha >= ``opaque_threshold``      -> 255 (255 disables snapping)
    * alpha <= ``transparent_threshold`` -> 0   (0 is a no-op)
    * every other value is kept unchanged. No feathering, erosion, dilation
      or binarisation is applied.
    """

    opaque_threshold: int = 250
    transparent_threshold: int = 0

    def __post_init__(self) -> None:
        for name in ("opaque_threshold", "transparent_threshold"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise InvalidInputError(f"{name} must be an integer")
        if not 1 <= self.opaque_threshold <= 255:
            raise InvalidInputError("opaque_threshold must be within 1..255")
        if not 0 <= self.transparent_threshold <= 254:
            raise InvalidInputError("transparent_threshold must be within 0..254")
        if self.transparent_threshold >= self.opaque_threshold:
            raise InvalidInputError(
                "transparent_threshold must be below opaque_threshold"
            )


@dataclass(frozen=True)
class FidelityRequest:
    reference: Path
    background: Path
    output_dir: Path
    alpha_policy: AlphaPolicy = field(default_factory=AlphaPolicy)
    max_pixels: int = DEFAULT_MAX_PIXELS


@dataclass(frozen=True)
class SegmentationOutput:
    """Result of one segmentation call.

    ``mask`` is an 8-bit grayscale ("L") image with the size of the input.
    ``init_seconds`` is 0.0 when an already initialised session was reused.
    ``warnings`` are numerical/runtime warnings observed during inference
    (recorded, never suppressed).
    """

    mask: Image.Image
    model: Mapping[str, Any]
    init_seconds: float
    inference_seconds: float
    warnings: tuple[str, ...] = ()


class Segmenter(Protocol):
    """Single dependency-injection seam: RGB image in, alpha mask out."""

    def segment(self, image: Image.Image) -> SegmentationOutput: ...


@dataclass(frozen=True)
class PreservationReport:
    """Pixel comparison of the *decoded saved PNG* against the normalized
    foreground (opaque region) and the fitted background (transparent region)."""

    opaque_pixels: int
    opaque_coverage: float
    opaque_mismatch_pixels: int
    opaque_max_channel_error: int
    transparent_pixels: int
    transparent_mismatch_pixels: int
    transparent_max_channel_error: int
    # opaque pixels / non-zero-alpha pixels; None when no pixel has alpha > 0.
    opaque_coverage_of_nontransparent_mask: float | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "opaque_pixels": self.opaque_pixels,
            # ``opaque_coverage`` is kept for manifest compatibility; it equals
            # ``opaque_coverage_of_image`` (denominator: all pixels of the image).
            "opaque_coverage": self.opaque_coverage,
            "opaque_coverage_of_image": self.opaque_coverage,
            "opaque_coverage_of_nontransparent_mask": (
                self.opaque_coverage_of_nontransparent_mask
            ),
            "opaque_rgb_mismatch_pixels": self.opaque_mismatch_pixels,
            "opaque_max_channel_error": self.opaque_max_channel_error,
            "transparent_pixels": self.transparent_pixels,
            "transparent_rgb_mismatch_pixels": self.transparent_mismatch_pixels,
            "transparent_max_channel_error": self.transparent_max_channel_error,
        }


@dataclass(frozen=True)
class FidelityResult:
    run_id: str
    run_dir: Path
    status: str
    manifest_path: Path
    output_path: Path
    preservation: PreservationReport
    manifest: Mapping[str, Any]


DEFAULT_CREATIVE_MODEL_LOCAL = "mflux-community/flux-3-image-klein-mflux-q8"
DEFAULT_CREATIVE_MODEL_CLOUD = "flux-3-image-klein"


@dataclass(frozen=True)
class CreativeBrief:
    """Scene-focused creative brief components compiled into a deterministic prompt.

    Product identity constraints are kept separate from scene instructions;
    this contract does not automatically generate detailed descriptions of
    the product's physical appearance.
    """

    scene: str = ""
    surface: str = ""
    lighting: str = ""
    composition: str = ""
    mood: str = ""
    raw_prompt: str | None = None

    def compile_prompt(self) -> str:
        """Compile brief components into a deterministic scene-focused prompt."""
        if self.raw_prompt is not None and self.raw_prompt.strip():
            return self.raw_prompt.strip()
        parts: list[str] = []
        for name in ("scene", "surface", "lighting", "composition", "mood"):
            val = getattr(self, name, "").strip()
            if val:
                if not val.endswith((".", ",", ";", ":", "!")):
                    val = val + "."
                parts.append(val)
        if not parts:
            raise InvalidInputError(
                "CreativeBrief must specify at least one scene component or a raw prompt"
            )
        return " ".join(parts)


@dataclass(frozen=True)
class BackendCapabilities:
    """Verified operational capabilities of a creative inference backend."""

    backend_name: str
    supported_models: tuple[str, ...]
    supports_text_to_image: bool = True
    supports_reference_edit: bool = False
    max_reference_images: int = 0
    supported_quantizations: tuple[str, ...] = ()
    default_model: str = ""
    default_steps: int = 16
    default_dimensions: tuple[int, int] = (1024, 1024)
    requires_dimensions_multiple_of: int = 16


@dataclass(frozen=True)
class CreativeRequest:
    """Input request for a creative generation run."""

    backend: str
    output_dir: Path
    brief: CreativeBrief
    reference: Path | None = None
    references: tuple[Path, ...] = ()
    model: str | None = None
    quantization: str | None = None
    seed: int = 42
    steps: int = 16
    width: int = 1024
    height: int = 1024
    max_pixels: int = DEFAULT_MAX_PIXELS

    def __post_init__(self) -> None:
        if self.reference is not None and not self.references:
            object.__setattr__(self, "references", (Path(self.reference),))
        elif self.references and self.reference is None:
            object.__setattr__(self, "reference", self.references[0])
        if self.seed < 0:
            raise InvalidInputError("seed must be non-negative")
        if self.steps < 1 or self.steps > 100:
            raise InvalidInputError("steps must be between 1 and 100")
        if self.width < 16 or self.height < 16:
            raise InvalidInputError("width and height must be at least 16 pixels")


@dataclass(frozen=True)
class CreativeResult:
    """Result of a successfully executed creative generation run."""

    run_id: str
    run_dir: Path
    status: str
    manifest_path: Path
    output_path: Path
    effective_prompt: str
    backend: str
    model: str
    seed: int
    steps: int
    timings: Mapping[str, float]
    cost: Mapping[str, Any] | None
    manifest: Mapping[str, Any]
