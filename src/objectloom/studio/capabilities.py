"""Capability descriptors exposed to the Studio frontend.

The local capabilities are read directly from the engine's backend contract.
Cloud capability metadata is descriptive only: cloud execution is disabled
during this implementation stage and the web process never imports or creates
provider clients.
"""

from __future__ import annotations

import importlib.util
import os
import platform
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from objectloom.backends.bfl_flux31 import (
    BFL_FLUX31_MAX_PIXELS,
    BFL_FLUX31_MAX_REFERENCE_IMAGES,
    BFL_FLUX31_MIN_PIXELS,
    BFL_FLUX31_MIN_SIDE,
    BFL_FLUX31_MODEL,
    FLUX31_PROMOTION_NOTE,
    FLUX31_QUALITY_TIERS,
    flux31_quality_pricing,
)
from objectloom.backends.mflux import (
    MFLUX_MODEL_Q8,
    MFLUXLocalBackend,
    _find_mflux_cli,
    _is_hf_model_cached,
)
from objectloom.contracts import (
    DEFAULT_CREATIVE_MODEL_CLOUD,
    FLUX31_QUALITY_MODEL_CLOUD,
    AlphaPolicy,
    ShadowParameters,
)

from .models import (
    BackendCapabilityInfo,
    Capabilities,
    CloudModelCapability,
    CloudPricing,
    PricingTier,
    RuntimeStatus,
)

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
# Existing normalized working-image limit; high-resolution source uploads are
# downsampled to at most this many pixels while preserving aspect ratio.
MAX_IMAGE_PIXELS = 12_000_000
# Explicit decoded-pixel safety ceiling for the original uploaded photograph.
# Ordinary ~50 MP smartphone photographs are accepted; larger files are rejected
# before decode rather than disabling Pillow decompression-bomb protections.
MAX_SOURCE_IMAGE_PIXELS = 64_000_000
MAX_JOB_INPUT_BYTES = 100 * 1024 * 1024
MAX_JOB_INPUT_PIXELS = 48_000_000
MIN_DIMENSION = 16
MAX_DIMENSION = 4096
UPLOAD_MEDIA_TYPES = ["image/png", "image/jpeg", "image/webp"]

# Verified engine standard pricing (objectloom.backends.bfl): 0.9 BFL credits
# at USD 0.01 per credit = USD 0.009 per generated image. The provider-reported
# actual credits/USD are recorded after submission by the BFL adapter.
CLOUD_OPT_IN_ENV = "OBJECTLOOM_STUDIO_ALLOW_CLOUD"
CLOUD_PROVIDER = "bfl"
CLOUD_ESTIMATED_CREDITS_PER_IMAGE = 0.9
CLOUD_ESTIMATED_USD_PER_IMAGE = 0.009
CLOUD_CREDENTIAL_ENV = "BFL_API_KEY"
CLOUD_PRICING_BASIS = (
    "Engine standard estimate for one BFL FLUX 3 Image Klein image: "
    "0.9 credits at USD 0.01 per credit (USD 0.009). The actual "
    "provider-reported credits and USD cost are recorded after submission."
)
CLOUD_REFERENCE_DISCLOSURE = (
    "Creative cloud reference editing transmits the selected reference image(s) "
    "to Black Forest Labs (BFL). Hybrid generated-scene execution sends only the "
    "text scene prompt to BFL; the product reference is processed locally. "
    "FLUX 3.1 Image Quality is limited to Creative reference editing and sends "
    "the selected reference image(s) and prompt to BFL."
)


def cloud_opt_in_enabled() -> bool:
    value = os.environ.get(CLOUD_OPT_IN_ENV, "").strip().lower()
    return value in {"1", "true"}


def cloud_credential_available() -> bool:
    return bool(os.environ.get(CLOUD_CREDENTIAL_ENV, "").strip())


LOCAL_ENV_GUIDANCE = (
    "Start Studio with the existing Python environment that has the local/vision "
    "dependency groups installed and the cached checkpoints, e.g. "
    "$LOCAL_ENV/bin/python -m uvicorn objectloom.studio.api:app "
    "with PYTHONPATH pointing at src; see docs/QUICKSTART.md section 2."
)


@dataclass(frozen=True)
class LocalRuntimeStatus:
    """Actual local dependency/checkpoint readiness for the Studio worker interpreter."""

    fixture_mode: bool
    environment: str
    python_version: str
    mflux_edit_cli: bool
    mflux_scene_cli: bool
    mflux_q8_cached: bool
    vision_dependencies: bool
    vision_model_cached: bool

    @property
    def creative_ready(self) -> bool:
        return self.mflux_edit_cli and self.mflux_q8_cached

    @property
    def scene_ready(self) -> bool:
        return self.mflux_scene_cli and self.mflux_q8_cached

    @property
    def vision_ready(self) -> bool:
        return self.vision_dependencies and self.vision_model_cached

    @property
    def any_ready(self) -> bool:
        return self.creative_ready or self.scene_ready or self.vision_ready

    def components(self) -> dict[str, bool]:
        return {
            "mflux_edit_cli": self.mflux_edit_cli,
            "mflux_scene_cli": self.mflux_scene_cli,
            "mflux_q8_cached": self.mflux_q8_cached,
            "vision_dependencies": self.vision_dependencies,
            "vision_model_cached": self.vision_model_cached,
        }

    def mflux_reason(self, *, edit: bool) -> str | None:
        missing: list[str] = []
        if edit and not self.mflux_edit_cli:
            missing.append(
                "MFLUX reference-edit CLI (mflux-generate-flux3-edit) is not available "
                "in the Studio Python environment"
            )
        if not edit and not self.mflux_scene_cli:
            missing.append(
                "MFLUX scene CLI (mflux-generate-flux3) is not available in the "
                "Studio Python environment"
            )
        if not self.mflux_q8_cached:
            missing.append(
                "the cached Q8 FLUX 3 Image Klein model is not available in the "
                "Studio worker environment (automatic downloads are disabled)"
            )
        if not missing:
            return None
        return ". ".join(missing) + ". " + LOCAL_ENV_GUIDANCE

    def vision_reason(self) -> str | None:
        missing: list[str] = []
        if not self.vision_dependencies:
            missing.append(
                "segmentation dependencies (rembg, onnxruntime) are not available "
                "in the Studio Python environment"
            )
        if not self.vision_model_cached:
            missing.append(
                "the cached BiRefNet segmentation model is not available in the "
                "Studio worker environment (automatic downloads are disabled)"
            )
        if not missing:
            return None
        return ". ".join(missing) + ". " + LOCAL_ENV_GUIDANCE

    def reason_for_method(self, method_id: str) -> str | None:
        if self.fixture_mode:
            return None
        if method_id == "creative_local":
            return self.mflux_reason(edit=True)
        if method_id == "hybrid_local":
            parts = [self.mflux_reason(edit=False), self.vision_reason()]
        elif method_id in {"hybrid_locked", "fidelity_locked"}:
            parts = [self.vision_reason()]
        else:
            return None
        reasons = [part for part in parts if part]
        return " ".join(reasons) if reasons else None

    def reason(self) -> str | None:
        if self.fixture_mode or self.any_ready:
            return None
        parts = [
            self.mflux_reason(edit=True),
            self.vision_reason(),
        ]
        uniq: list[str] = []
        for part in parts:
            if part and part not in uniq:
                uniq.append(part)
        return " ".join(uniq) or "Local inference runtime is unavailable."


def local_runtime_status(*, fixture_mode: bool = False) -> LocalRuntimeStatus:
    """Inspect the actual Studio/server interpreter used to spawn workers.

    This is a filesystem/import-metadata preflight only: it never loads a model,
    downloads weights or runs inference. Fixture workers bypass the real checks.
    """
    if fixture_mode:
        return LocalRuntimeStatus(
            fixture_mode=True,
            environment="fixture",
            python_version=platform.python_version(),
            mflux_edit_cli=True,
            mflux_scene_cli=True,
            mflux_q8_cached=True,
            vision_dependencies=True,
            vision_model_cached=True,
        )
    edit_cli = _find_mflux_cli("mflux-generate-flux3-edit") is not None
    scene_cli = _find_mflux_cli("mflux-generate-flux3") is not None
    q8_cached = _is_hf_model_cached(MFLUX_MODEL_Q8)
    vision_dependencies = (
        importlib.util.find_spec("rembg") is not None
        and importlib.util.find_spec("onnxruntime") is not None
    )
    vision_model = False
    if vision_dependencies:
        try:
            from objectloom.segmentation import _rembg_cached_model

            cached = _rembg_cached_model()
            vision_model = bool(cached and Path(cached).is_file())
        except Exception:  # noqa: BLE001 - missing/broken vision runtime is unavailable
            vision_model = False
    return LocalRuntimeStatus(
        fixture_mode=False,
        environment="virtualenv" if sys.prefix != sys.base_prefix else "system",
        python_version=platform.python_version(),
        mflux_edit_cli=edit_cli,
        mflux_scene_cli=scene_cli,
        mflux_q8_cached=q8_cached,
        vision_dependencies=vision_dependencies,
        vision_model_cached=vision_model,
    )


def pricing_tiers() -> list[PricingTier]:
    return [
        PricingTier(
            tier=name,
            max_output_pixels=threshold,
            credits=credits,
            usd=usd,
        )
        for threshold, name, credits, usd in FLUX31_QUALITY_TIERS
    ]


def cloud_pricing() -> CloudPricing:
    return CloudPricing(
        provider=CLOUD_PROVIDER,
        model=DEFAULT_CREATIVE_MODEL_CLOUD,
        estimated_credits_per_image=CLOUD_ESTIMATED_CREDITS_PER_IMAGE,
        estimated_usd_per_image=CLOUD_ESTIMATED_USD_PER_IMAGE,
        currency="USD",
        basis=CLOUD_PRICING_BASIS,
    )


def flux31_cloud_pricing(width: int = 768, height: int = 1024) -> CloudPricing:
    estimate = flux31_quality_pricing(width, height)
    return CloudPricing(
        provider=CLOUD_PROVIDER,
        model=FLUX31_QUALITY_MODEL_CLOUD,
        estimated_credits_per_image=float(estimate["list_credits"]),
        estimated_usd_per_image=float(estimate["list_usd"]),
        currency="USD",
        basis=(
            "FLUX 3.1 Image Quality is billed per output tier; authorization "
            "uses the conservative ceiling tier and list price. "
            + FLUX31_PROMOTION_NOTE
        ),
        pricing_tiers=pricing_tiers(),
    )


def cloud_estimate_for_model(
    model: str | None, width: int, height: int
) -> dict[str, Any]:
    resolved = model or DEFAULT_CREATIVE_MODEL_CLOUD
    if resolved == FLUX31_QUALITY_MODEL_CLOUD:
        try:
            estimate = flux31_quality_pricing(width, height)
        except Exception as exc:  # pragma: no cover - validated before use
            raise ValueError(str(exc)) from exc
        return {
            "model": resolved,
            "credits": float(estimate["list_credits"]),
            "usd": float(estimate["list_usd"]),
            "tier": estimate["tier"],
            "basis": estimate["basis"],
        }
    if resolved == DEFAULT_CREATIVE_MODEL_CLOUD:
        return {
            "model": resolved,
            "credits": CLOUD_ESTIMATED_CREDITS_PER_IMAGE,
            "usd": CLOUD_ESTIMATED_USD_PER_IMAGE,
            "tier": "standard",
            "basis": CLOUD_PRICING_BASIS,
        }
    raise ValueError(f"Unsupported cloud model: {resolved}")


def cloud_model_supports_seed(model: str | None) -> bool:
    return model != FLUX31_QUALITY_MODEL_CLOUD


def cloud_model_supports_steps(model: str | None) -> bool:
    return model != FLUX31_QUALITY_MODEL_CLOUD


def cloud_model_capabilities() -> list[CloudModelCapability]:
    klein_pricing = cloud_pricing()
    flux_pricing = flux31_cloud_pricing()
    return [
        CloudModelCapability(
            model=DEFAULT_CREATIVE_MODEL_CLOUD,
            label="FLUX 3 Image Klein",
            modes=["creative", "hybrid"],
            operations=["text_to_image", "reference_edit"],
            supports_text_to_image=True,
            supports_reference_edit=True,
            supports_mask=False,
            max_reference_images=10,
            supports_seed=True,
            supports_steps=True,
            supports_guidance=False,
            supports_quantization=False,
            min_width=16,
            max_width=4096,
            min_height=16,
            max_height=4096,
            dimension_multiple_of=16,
            output_formats=["png"],
            pricing=klein_pricing,
            pricing_tiers=[],
            notes=[
                "Existing BFL cloud adapter; seed and steps are supported.",
            ],
        ),
        CloudModelCapability(
            model=BFL_FLUX31_MODEL,
            label="FLUX 3.1 Image Quality",
            modes=["creative"],
            operations=["reference_edit"],
            supports_text_to_image=False,
            supports_reference_edit=True,
            supports_mask=False,
            max_reference_images=BFL_FLUX31_MAX_REFERENCE_IMAGES,
            supports_seed=False,
            supports_steps=False,
            supports_guidance=False,
            supports_quantization=False,
            min_width=BFL_FLUX31_MIN_SIDE,
            max_width=4096,
            min_height=BFL_FLUX31_MIN_SIDE,
            max_height=4096,
            min_pixels=BFL_FLUX31_MIN_PIXELS,
            max_pixels=BFL_FLUX31_MAX_PIXELS,
            max_aspect_ratio=8.0,
            dimension_multiple_of=None,
            output_formats=["png"],
            pricing=flux_pricing,
            pricing_tiers=pricing_tiers(),
            notes=[
                "Creative reference editing only in this milestone; text-to-image, masks, bounding boxes and webhooks are out of scope.",
                "No seed, steps or guidance controls are supported or sent.",
                "Documented provider bounds: 0.25-16.82 MP, min side 177 px, aspect ratio <= 8:1, no multiple-of-16 rule; Studio request schema caps each side at 4096 px.",
                "Provider-original PNG bytes and Content Credentials are preserved verbatim.",
                "Pricing is per output tier: " + FLUX31_PROMOTION_NOTE,
            ],
        ),
    ]


def studio_capabilities(
    allow_cloud: bool | None = None, *, fixture_mode: bool = False
) -> Capabilities:
    local = MFLUXLocalBackend().get_capabilities()
    local_status = local_runtime_status(fixture_mode=fixture_mode)
    local_info = BackendCapabilityInfo(
        id="local",
        label="MFLUX Local",
        enabled=local_status.any_ready,
        reason=local_status.reason(),
        supported_models=list(local.supported_models),
        supports_text_to_image=local.supports_text_to_image,
        supports_reference_edit=local.supports_reference_edit,
        max_reference_images=local.max_reference_images,
        supported_quantizations=list(local.supported_quantizations),
        verified_quantizations=["q8", "q4"],
        unverified_quantizations=["bf16"],
        default_quantization="q8",
        default_model=local.default_model,
        default_steps=local.default_steps,
        default_dimensions=list(local.default_dimensions),
        requires_dimensions_multiple_of=local.requires_dimensions_multiple_of,
    )
    opt_in = cloud_opt_in_enabled() if allow_cloud is None else allow_cloud
    credential_ready = cloud_credential_available()
    models = cloud_model_capabilities()
    cloud_models_available = bool(models)
    cloud_enabled = bool(opt_in and credential_ready and cloud_models_available)
    if not opt_in:
        cloud_status = "disabled_by_default"
        cloud_reason: str | None = (
            "Cloud inference is disabled by default. Set "
            f"{CLOUD_OPT_IN_ENV}=1 on the local Studio server to opt in."
        )
    elif not credential_ready:
        cloud_status = "missing_credentials"
        cloud_reason = (
            "Cloud execution is enabled with server opt-in but BFL_API_KEY is "
            "not configured in the Studio server environment."
        )
    elif not cloud_models_available:
        cloud_status = "no_models"
        cloud_reason = (
            "Cloud execution is configured but no compatible cloud model "
            "capability is available."
        )
    else:
        cloud_status = "enabled"
        cloud_reason = None
    cloud_info = BackendCapabilityInfo(
        id="cloud",
        label="BFL Cloud",
        enabled=cloud_enabled,
        reason=cloud_reason,
        supported_models=[DEFAULT_CREATIVE_MODEL_CLOUD, BFL_FLUX31_MODEL],
        supports_text_to_image=True,
        supports_reference_edit=True,
        max_reference_images=10,
        supported_quantizations=[],
        verified_quantizations=[],
        unverified_quantizations=[],
        default_quantization=None,
        default_model=DEFAULT_CREATIVE_MODEL_CLOUD,
        default_steps=16,
        default_dimensions=[1024, 1024],
        requires_dimensions_multiple_of=16,
        pricing=cloud_pricing(),
        disclosure=CLOUD_REFERENCE_DISCLOSURE,
        model_capabilities=models,
    )
    shadow = ShadowParameters()
    alpha = AlphaPolicy()
    runtime_status = RuntimeStatus(
        fixture_mode=bool(fixture_mode),
        environment=local_status.environment,
        python_version=local_status.python_version,
        local_available=local_status.any_ready,
        local_reason=local_status.reason(),
        local_components=local_status.components(),
        cloud_opt_in=bool(opt_in),
        cloud_credentials_available=bool(credential_ready),
        cloud_enabled=cloud_enabled,
        cloud_status=cloud_status,
        cloud_reason=cloud_reason,
        cloud_models_available=cloud_models_available,
    )
    return Capabilities(
        modes=["fidelity", "creative", "hybrid"],
        backends=[local_info, cloud_info],
        max_reference_images=local.max_reference_images,
        max_upload_bytes=MAX_UPLOAD_BYTES,
        max_image_pixels=MAX_IMAGE_PIXELS,
        max_source_image_pixels=MAX_SOURCE_IMAGE_PIXELS,
        max_job_input_bytes=MAX_JOB_INPUT_BYTES,
        max_job_input_pixels=MAX_JOB_INPUT_PIXELS,
        min_dimension=MIN_DIMENSION,
        max_dimension=MAX_DIMENSION,
        dimension_multiple=local.requires_dimensions_multiple_of,
        upload_media_types=UPLOAD_MEDIA_TYPES,
        shadow_defaults=shadow.as_dict(),
        alpha_defaults={
            "opaque_threshold": alpha.opaque_threshold,
            "transparent_threshold": alpha.transparent_threshold,
        },
        fixture_mode=bool(fixture_mode),
        runtime_status=runtime_status,
    )
