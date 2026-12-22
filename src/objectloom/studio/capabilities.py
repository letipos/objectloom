"""Capability descriptors exposed to the Studio frontend.

The local capabilities are read directly from the engine's backend contract.
Cloud capability metadata is descriptive only: cloud execution is disabled
during this implementation stage and the web process never imports or creates
provider clients.
"""

from __future__ import annotations

import os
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
from objectloom.backends.mflux import MFLUXLocalBackend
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
    local_info = BackendCapabilityInfo(
        id="local",
        label="MFLUX Local",
        enabled=True,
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
    cloud_enabled = bool(opt_in and credential_ready)
    if not opt_in:
        cloud_reason: str | None = (
            "Cloud inference is disabled by default. Set "
            f"{CLOUD_OPT_IN_ENV}=1 on the local Studio server to opt in."
        )
    elif not credential_ready:
        cloud_reason = (
            "Cloud execution is enabled but BFL_API_KEY is not configured in "
            "the Studio server environment."
        )
    else:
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
        model_capabilities=cloud_model_capabilities(),
    )
    shadow = ShadowParameters()
    alpha = AlphaPolicy()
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
    )
