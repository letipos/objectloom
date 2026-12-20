"""Capability descriptors exposed to the Studio frontend.

The local capabilities are read directly from the engine's backend contract.
Cloud capability metadata is descriptive only: cloud execution is disabled
during this implementation stage and the web process never imports or creates
provider clients.
"""

from __future__ import annotations

import os

from objectloom.backends.mflux import MFLUXLocalBackend
from objectloom.contracts import (
    DEFAULT_CREATIVE_MODEL_CLOUD,
    AlphaPolicy,
    ShadowParameters,
)

from .models import BackendCapabilityInfo, Capabilities, CloudPricing

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_IMAGE_PIXELS = 12_000_000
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
    "text scene prompt to BFL; the product reference is processed locally."
)


def cloud_opt_in_enabled() -> bool:
    value = os.environ.get(CLOUD_OPT_IN_ENV, "").strip().lower()
    return value in {"1", "true"}


def cloud_credential_available() -> bool:
    return bool(os.environ.get(CLOUD_CREDENTIAL_ENV, "").strip())


def cloud_pricing() -> CloudPricing:
    return CloudPricing(
        provider=CLOUD_PROVIDER,
        model=DEFAULT_CREATIVE_MODEL_CLOUD,
        estimated_credits_per_image=CLOUD_ESTIMATED_CREDITS_PER_IMAGE,
        estimated_usd_per_image=CLOUD_ESTIMATED_USD_PER_IMAGE,
        currency="USD",
        basis=CLOUD_PRICING_BASIS,
    )


def studio_capabilities(allow_cloud: bool | None = None) -> Capabilities:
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
        supported_models=[DEFAULT_CREATIVE_MODEL_CLOUD],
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
    )
    shadow = ShadowParameters()
    alpha = AlphaPolicy()
    return Capabilities(
        modes=["fidelity", "creative", "hybrid"],
        backends=[local_info, cloud_info],
        max_reference_images=local.max_reference_images,
        max_upload_bytes=MAX_UPLOAD_BYTES,
        max_image_pixels=MAX_IMAGE_PIXELS,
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
    )
