"""Capability descriptors exposed to the Studio frontend.

The local capabilities are read directly from the engine's backend contract.
Cloud capability metadata is descriptive only: cloud execution is disabled
during this implementation stage and the web process never imports or creates
provider clients.
"""

from __future__ import annotations

from objectloom.backends.mflux import MFLUXLocalBackend
from objectloom.contracts import (
    DEFAULT_CREATIVE_MODEL_CLOUD,
    AlphaPolicy,
    ShadowParameters,
)

from .models import BackendCapabilityInfo, Capabilities

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_IMAGE_PIXELS = 12_000_000
MAX_JOB_INPUT_BYTES = 100 * 1024 * 1024
MAX_JOB_INPUT_PIXELS = 48_000_000
MIN_DIMENSION = 16
MAX_DIMENSION = 4096
UPLOAD_MEDIA_TYPES = ["image/png", "image/jpeg", "image/webp"]


def studio_capabilities() -> Capabilities:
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
    cloud_info = BackendCapabilityInfo(
        id="cloud",
        label="BFL Cloud",
        enabled=False,
        reason="Cloud inference is disabled in this local Studio build.",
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
