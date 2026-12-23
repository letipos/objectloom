"""TEST FIXTURE ONLY — deterministic in-process engine doubles.

Loaded by the isolated Studio worker during automated tests and browser tests.
Never used for real inference or model downloads. Prompts may include
``SLEEP_<seconds>``, ``FAIL_TEST`` or ``CRASH_TEST`` to exercise job states.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path

from PIL import Image, ImageDraw

from objectloom.backends.base import BackendExecutionResult
from objectloom.contracts import (
    FLUX31_QUALITY_MODEL_CLOUD,
    AuthenticationError,
    BackendCapabilities,
    BackendError,
    CloudBackendError,
    CreativeRequest,
    SegmentationOutput,
)

SLEEP = re.compile(r"SLEEP_(\d+(?:\.\d+)?)")
FAIL_SEED = re.compile(r"FAIL_SEED_(\d+)")
FAIL_CLOUD_SEED = re.compile(r"FAIL_CLOUD_SEED_(\d+)")


class FakeSegmenter:
    def segment(self, image: Image.Image) -> SegmentationOutput:
        mask = Image.new("L", image.size, 0)
        draw = ImageDraw.Draw(mask)
        left = max(0, image.width // 4)
        top = max(0, image.height // 4)
        right = max(left + 1, image.width - left)
        bottom = max(top + 1, image.height - top)
        draw.rectangle([left, top, right - 1, bottom - 1], fill=255)
        return SegmentationOutput(
            mask=mask,
            model={"name": "test-fixture-segmenter", "version": "test-only"},
            init_seconds=0.0,
            inference_seconds=0.0,
        )


class FakeBackend:
    def get_capabilities(self) -> BackendCapabilities:
        return BackendCapabilities(
            backend_name="test-fixture-local",
            supported_models=("mflux-community/flux-3-image-klein-mflux-q8",),
            supports_text_to_image=True,
            supports_reference_edit=True,
            max_reference_images=10,
            supported_quantizations=("q8", "q4", "bf16"),
            default_model="mflux-community/flux-3-image-klein-mflux-q8",
            default_steps=16,
            default_dimensions=(1024, 1024),
            requires_dimensions_multiple_of=16,
        )

    def generate(
        self,
        request: CreativeRequest,
        effective_prompt: str,
        run_dir: Path,
    ) -> BackendExecutionResult:
        if "CRASH_TEST" in effective_prompt:
            os._exit(3)
        if "SPAWN_CHILD_TEST" in effective_prompt:
            subprocess.Popen(
                [sys.executable, "-c", "import time; time.sleep(120)"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        sleep_match = SLEEP.search(effective_prompt)
        if sleep_match:
            time.sleep(min(float(sleep_match.group(1)), 20.0))
        if "FAIL_TEST" in effective_prompt:
            raise BackendError("Test backend fixture failure.")
        fail_seed = FAIL_SEED.search(effective_prompt)
        if fail_seed and request.seed == int(fail_seed.group(1)):
            raise BackendError("Test backend fixture failure for selected seed.")
        started = time.perf_counter()
        seed = request.seed
        base = (
            int(
                hashlib.sha256(f"{seed}:{effective_prompt}".encode()).hexdigest()[:6],
                16,
            )
            % 160
        )
        image = Image.new("RGB", (request.width, request.height))
        draw = ImageDraw.Draw(image)
        for y in range(request.height):
            ratio = y / max(1, request.height - 1)
            color = (
                min(255, 30 + base // 3 + int(90 * ratio)),
                min(255, 60 + base // 2 + int(70 * ratio)),
                min(255, 55 + base // 4 + int(80 * (1 - ratio))),
            )
            draw.line([(0, y), (request.width, y)], fill=color)
        cx, cy = request.width // 2, request.height // 2
        radius = max(4, min(request.width, request.height) // 4)
        accent = (180, 205, 170) if seed % 2 == 0 else (205, 180, 160)
        draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=accent)
        metadata = {
            "test_fixture": True,
            "backend": "mflux-local",
            "bfl_key_present": "BFL_API_KEY" in os.environ,
            "hf_offline": os.environ.get("HF_HUB_OFFLINE"),
            "reference_count": len(request.references),
        }
        return BackendExecutionResult(
            image=image,
            model_name=request.model or "mflux-community/flux-3-image-klein-mflux-q8",
            init_seconds=0.001,
            inference_seconds=round(time.perf_counter() - started, 4),
            cost={
                "status": "measured",
                "estimated_usd": 0.0,
                "direct_api_cost_usd": 0.0,
                "currency": "USD",
            },
            metadata=metadata,
        )


class FakeCloudBackend:
    def get_capabilities(self) -> BackendCapabilities:
        return BackendCapabilities(
            backend_name="bfl-api",
            supported_models=("flux-3-image-klein", FLUX31_QUALITY_MODEL_CLOUD),
            supports_text_to_image=True,
            supports_reference_edit=True,
            max_reference_images=10,
            supported_quantizations=(),
            default_model="flux-3-image-klein",
            default_steps=16,
            default_dimensions=(1024, 1024),
            requires_dimensions_multiple_of=16,
        )

    def generate(
        self,
        request: CreativeRequest,
        effective_prompt: str,
        run_dir: Path,
    ) -> BackendExecutionResult:
        if not os.environ.get("BFL_API_KEY"):
            raise AuthenticationError("BFL_API_KEY missing in cloud worker.")
        if "AUTH_CLOUD_TEST" in effective_prompt:
            raise AuthenticationError("Simulated BFL authentication failure.")
        if "FAIL_CLOUD_TEST" in effective_prompt:
            raise CloudBackendError(
                "Simulated BFL cloud provider failure.",
                request_id="req-cloud-test-fail",
                cost={
                    "status": "estimated",
                    "provider_credits": None,
                    "estimated_usd": 0.009,
                    "reconciled_usd": None,
                    "direct_api_cost_usd": 0.009,
                    "economic_cost_usd": 0.009,
                    "currency": "USD",
                },
            )
        fail_seed = FAIL_CLOUD_SEED.search(effective_prompt)
        if fail_seed and request.seed == int(fail_seed.group(1)):
            raise CloudBackendError(
                "Simulated BFL cloud provider failure for selected seed.",
                request_id="req-cloud-test-fail-seed",
                cost={
                    "status": "estimated",
                    "provider_credits": None,
                    "estimated_usd": 0.009,
                    "reconciled_usd": None,
                    "direct_api_cost_usd": 0.009,
                    "economic_cost_usd": 0.009,
                    "currency": "USD",
                },
            )
        sleep_match = SLEEP.search(effective_prompt)
        if sleep_match:
            time.sleep(min(float(sleep_match.group(1)), 20.0))
        started = time.perf_counter()
        image = Image.new("RGB", (request.width, request.height), (120, 140, 150))
        draw = ImageDraw.Draw(image)
        draw.ellipse(
            [
                request.width // 4,
                request.height // 4,
                3 * request.width // 4,
                3 * request.height // 4,
            ],
            fill=(205, 180, 150),
        )
        is_flux31 = request.model == FLUX31_QUALITY_MODEL_CLOUD
        model_name = FLUX31_QUALITY_MODEL_CLOUD if is_flux31 else "flux-3-image-klein"
        provider_request_id = (
            f"req-cloud31-test-{request.width}-{request.height}"
            if is_flux31
            else f"req-cloud-test-{request.seed}"
        )
        metadata: dict[str, object] = {
            "test_fixture": True,
            "bfl_key_present": bool(os.environ.get("BFL_API_KEY")),
            "backend": "bfl-api",
            "request_id": provider_request_id,
            "model": model_name,
            "is_reference_edit": bool(request.references),
            "reference_count": len(request.references),
            "upsampled_prompt": None,
            "parameters": {
                "width": request.width,
                "height": request.height,
                "image_count": len(request.references),
                **(
                    {
                        "mode": "quality",
                        "output_format": "png",
                        "grounding": "off",
                        "seed_sent": False,
                        "steps_sent": False,
                    }
                    if is_flux31
                    else {"steps": request.steps, "seed": request.seed}
                ),
            },
        }
        if is_flux31:
            metadata.update(
                {
                    "adapter": "bfl-flux31-quality",
                    "mode": "quality",
                    "requested_parameters": {
                        "model": model_name,
                        "width": request.width,
                        "height": request.height,
                        "reference_count": len(request.references),
                        "seed": request.seed,
                        "steps": request.steps,
                    },
                    "effective_parameters": {
                        "width": request.width,
                        "height": request.height,
                        "mode": "quality",
                        "output_format": "png",
                        "grounding": "off",
                        "images_count": len(request.references),
                        "seed_sent": False,
                        "steps_sent": False,
                        "guidance_sent": False,
                    },
                    "effective_seed": None,
                    "effective_steps": None,
                    "omitted_unsupported_controls": ["seed", "steps", "guidance"],
                    "provider_reported_duration_seconds": 1.0,
                    "provider_reported_seed": None,
                }
            )
        credits = 2.5 if is_flux31 else 0.8
        usd = 0.025 if is_flux31 else 0.008
        original_bytes = None
        original_format = None
        if "CABX_TEST" in effective_prompt:
            buf = io.BytesIO()
            image.save(buf, format="PNG")
            base = buf.getvalue()
            chunk_type = b"caBX"
            payload = b'{"c2pa":"synthetic-export-fixture"}'
            chunk = (
                struct.pack(">I", len(payload))
                + chunk_type
                + payload
                + struct.pack(">I", zlib.crc32(chunk_type + payload) & 0xFFFFFFFF)
            )
            iend = base.rfind(b"IEND") - 4
            original_bytes = base[:iend] + chunk + base[iend:]
            original_format = "PNG"
        return BackendExecutionResult(
            image=image,
            model_name=model_name,
            init_seconds=0.0,
            inference_seconds=round(time.perf_counter() - started, 4),
            cost={
                "status": "measured",
                "provider_credits": credits,
                "estimated_usd": usd,
                "reconciled_usd": None,
                "direct_api_cost_usd": usd,
                "economic_cost_usd": usd,
                "currency": "USD",
            },
            metadata=metadata,
            original_bytes=original_bytes,
            original_format=original_format,
        )


def create_segmenter() -> FakeSegmenter:
    return FakeSegmenter()


def create_backend() -> FakeBackend:
    return FakeBackend()


def create_cloud_backend() -> FakeCloudBackend:
    return FakeCloudBackend()
