"""Official Black Forest Labs (BFL) Cloud Inference Adapter.

Supports verified text-to-image and reference-based editing with FLUX 3 Image Klein.
Never exposes API keys in logs, artifacts, exceptions, or forwards them to external hosts.
Enforces explicit deadlines and avoids blind retries on billable endpoints.

Importing this module never reads a ``.env`` file. The key is taken from the
``api_key`` argument or the process environment (``BFL_API_KEY``); the command-line
interface loads a local ``.env`` explicitly (see ``objectloom.cli``).
"""

from __future__ import annotations

import base64
import io
import os
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from PIL import Image

from objectloom.backends.base import BackendExecutionResult
from objectloom.contracts import (
    DEFAULT_CREATIVE_MODEL_CLOUD,
    AuthenticationError,
    BackendCapabilities,
    CloudBackendError,
    CreativeRequest,
    ObjectloomTimeoutError,
    UnsupportedParameterError,
)

BFL_API_BASE_URL = "https://api.bfl.ai/v1"
BFL_DEFAULT_MODEL = DEFAULT_CREATIVE_MODEL_CLOUD
BFL_SUPPORTED_MODELS = (DEFAULT_CREATIVE_MODEL_CLOUD,)
BFL_ESTIMATED_COST_PER_IMAGE_USD = 0.009
BFL_STANDARD_CREDITS_PER_IMAGE = 0.9
BFL_MAX_REFERENCE_IMAGES = 10
BFL_TRUSTED_API_HOSTS = ("api.bfl.ai", "api.blackforestlabs.ai")


def _encode_image_to_base64(path: Path) -> str:
    """Load normalized image from disk and encode as standard base64 string."""
    with Image.open(path) as img:
        rgb_img = img.convert("RGB")
        buf = io.BytesIO()
        rgb_img.save(buf, format="PNG")
        raw_bytes = buf.getvalue()
    return base64.b64encode(raw_bytes).decode("ascii")


def _validate_https_url(url: str) -> None:
    """Enforce HTTPS scheme on external cloud URLs."""
    parsed = urlparse(url)
    if parsed.scheme.lower() != "https":
        raise CloudBackendError(
            f"Insecure non-HTTPS URL rejected by security policy: {parsed.scheme}://..."
        )


def _is_trusted_bfl_api_host(url: str, base_url: str) -> bool:
    """Check if the target URL host matches a trusted official BFL API host."""
    parsed = urlparse(url)
    target_host = parsed.netloc.lower().split(":")[0]
    base_host = urlparse(base_url).netloc.lower().split(":")[0]
    return bool(
        target_host
        and (target_host == base_host or target_host in BFL_TRUSTED_API_HOSTS)
    )


class BFLCloudBackend:
    """Adapter for official Black Forest Labs cloud inference."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = BFL_API_BASE_URL,
        timeout_seconds: float = 30.0,
        polling_deadline_seconds: float = 120.0,
        poll_interval_seconds: float = 0.5,
        client: httpx.Client | None = None,
    ) -> None:
        self.api_key = api_key or os.getenv("BFL_API_KEY")
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.polling_deadline_seconds = polling_deadline_seconds
        self.poll_interval_seconds = poll_interval_seconds
        self._client = client

    def get_capabilities(self) -> BackendCapabilities:
        return BackendCapabilities(
            backend_name="bfl-api",
            supported_models=BFL_SUPPORTED_MODELS,
            supports_text_to_image=True,
            supports_reference_edit=True,
            max_reference_images=BFL_MAX_REFERENCE_IMAGES,
            supported_quantizations=(),
            default_model=BFL_DEFAULT_MODEL,
            default_steps=16,
            default_dimensions=(1024, 1024),
            requires_dimensions_multiple_of=16,
        )

    def _require_api_key(self) -> str:
        if not self.api_key:
            raise AuthenticationError(
                "BFL API key is required but not provided in environment (BFL_API_KEY)"
            )
        return self.api_key

    def generate(
        self,
        request: CreativeRequest,
        effective_prompt: str,
        run_dir: Path,
    ) -> BackendExecutionResult:
        """Submit text-to-image or reference-edit job, poll until ready and download resulting image."""
        api_key = self._require_api_key()

        if request.quantization:
            raise UnsupportedParameterError(
                "BFL cloud backend does not accept quantization parameters"
            )

        model = request.model or BFL_DEFAULT_MODEL
        if model not in BFL_SUPPORTED_MODELS:
            raise UnsupportedParameterError(
                f"Model '{model}' is not supported by BFL backend; "
                f"supported models: {BFL_SUPPORTED_MODELS}"
            )

        # Validate dimensions
        if request.width % 16 != 0 or request.height % 16 != 0:
            raise UnsupportedParameterError(
                f"BFL requires width ({request.width}) and height ({request.height}) "
                "to be multiples of 16"
            )

        if len(request.references) > BFL_MAX_REFERENCE_IMAGES:
            raise UnsupportedParameterError(
                f"BFL cloud backend supports at most {BFL_MAX_REFERENCE_IMAGES} reference images (got {len(request.references)})"
            )

        # Build payload according to official OpenAPI spec
        payload: dict[str, Any] = {
            "prompt": effective_prompt,
            "width": request.width,
            "height": request.height,
            "seed": request.seed,
            "steps": request.steps,
            "output_format": "png",
        }

        # If 1024x1024, standard aspect ratio / resolution can be provided
        if request.width == 1024 and request.height == 1024:
            payload["aspect_ratio"] = "1:1"
            payload["resolution"] = "1k"

        # Encode reference images as base64 strings if provided
        if request.references:
            b64_images: list[str] = []
            for ref_path in request.references:
                resolved = Path(ref_path).resolve()
                if not resolved.is_file():
                    raise UnsupportedParameterError(
                        f"Reference image '{resolved.name}' does not exist"
                    )
                b64_images.append(_encode_image_to_base64(resolved))
            payload["images"] = b64_images

        auth_headers = {
            "x-key": api_key,
            "accept": "application/json",
        }

        _validate_https_url(self.base_url)

        def _do_request(
            fn: Any,
            req_id: str | None = None,
            cost_data: dict[str, Any] | None = None,
        ) -> Any:
            try:
                return fn()
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                if status == 401 or status == 403:
                    raise AuthenticationError(
                        "BFL API authentication failed (invalid or unauthorized key)",
                        request_id=req_id,
                        cost=cost_data,
                    ) from None
                raise CloudBackendError(
                    f"BFL API returned error status HTTP {status}",
                    request_id=req_id,
                    cost=cost_data,
                ) from None
            except httpx.TimeoutException:
                raise ObjectloomTimeoutError(
                    "BFL API network request timed out",
                    request_id=req_id,
                    cost=cost_data,
                ) from None
            except httpx.RequestError as exc:
                raise CloudBackendError(
                    f"BFL API connection error ({type(exc).__name__})",
                    request_id=req_id,
                    cost=cost_data,
                ) from None

        client = (
            self._client
            if self._client is not None
            else httpx.Client(timeout=self.timeout_seconds)
        )
        should_close = self._client is None

        request_id: str | None = None
        reported_credits: float | None = None

        try:
            # Step 1: Submit job (no blind retries on billable POST; reject unsafe redirects)
            submit_url = f"{self.base_url}/{model}"
            _validate_https_url(submit_url)
            t_submit_start = time.perf_counter()

            def _submit() -> httpx.Response:
                resp = client.post(
                    submit_url,
                    headers=auth_headers,
                    json=payload,
                    follow_redirects=False,
                )
                if resp.is_redirect:
                    raise CloudBackendError(
                        "Unexpected redirect on authenticated BFL submission"
                    )
                resp.raise_for_status()
                return resp

            response = _do_request(_submit)
            submission_seconds = time.perf_counter() - t_submit_start

            try:
                job = response.json()
                request_id = job["id"]
                polling_url = job.get(
                    "polling_url", f"{self.base_url}/get_result?id={request_id}"
                )
            except (KeyError, ValueError) as exc:
                raise CloudBackendError(
                    "Malformed response from BFL submission"
                ) from exc

            reported_credits = job.get("cost")

            def _build_interim_cost() -> dict[str, Any]:
                eff_credits = (
                    float(reported_credits)
                    if reported_credits is not None
                    else BFL_STANDARD_CREDITS_PER_IMAGE
                )
                est_usd = eff_credits * 0.01
                return {
                    "status": (
                        "measured" if reported_credits is not None else "estimated"
                    ),
                    "provider_credits": (
                        float(reported_credits)
                        if reported_credits is not None
                        else None
                    ),
                    "estimated_usd": round(est_usd, 4),
                    "reconciled_usd": None,
                    "direct_api_cost_usd": round(est_usd, 4),
                    "economic_cost_usd": round(est_usd, 4),
                    "currency": "USD",
                }

            _validate_https_url(polling_url)

            # Step 2: Poll for completion (send x-key only to trusted BFL API host)
            poll_start = time.perf_counter()
            deadline = time.monotonic() + self.polling_deadline_seconds
            poll_count = 0
            final_result: dict[str, Any] | None = None

            is_trusted_poll = _is_trusted_bfl_api_host(polling_url, self.base_url)
            poll_headers = (
                auth_headers if is_trusted_poll else {"accept": "application/json"}
            )

            while time.monotonic() < deadline:
                poll_count += 1

                def _poll() -> httpx.Response:
                    resp = client.get(
                        polling_url, headers=poll_headers, follow_redirects=False
                    )
                    if resp.is_redirect:
                        raise CloudBackendError(
                            "Unexpected redirect on BFL status polling"
                        )
                    resp.raise_for_status()
                    return resp

                poll_resp = _do_request(
                    _poll, req_id=request_id, cost_data=_build_interim_cost()
                )
                try:
                    result_data = poll_resp.json()
                except ValueError as exc:
                    raise CloudBackendError(
                        "Malformed polling response from BFL API",
                        request_id=request_id,
                        cost=_build_interim_cost(),
                    ) from exc

                status = result_data.get("status")
                if status == "Ready":
                    final_result = result_data
                    break
                if status not in {"Pending", "Generating"}:
                    raise CloudBackendError(
                        f"BFL job terminated with failure status: {status}",
                        request_id=request_id,
                        cost=_build_interim_cost(),
                    )

                time.sleep(self.poll_interval_seconds)
            else:
                raise ObjectloomTimeoutError(
                    f"BFL inference polling deadline exceeded ({self.polling_deadline_seconds}s)",
                    request_id=request_id,
                    cost=_build_interim_cost(),
                )

            polling_seconds = time.perf_counter() - poll_start

            if not final_result or "result" not in final_result:
                raise CloudBackendError(
                    "BFL polling completed without result payload",
                    request_id=request_id,
                    cost=_build_interim_cost(),
                )

            media = final_result["result"]
            sample_url = media.get("sample")
            if not sample_url:
                raise CloudBackendError(
                    "BFL result payload missing image sample URL",
                    request_id=request_id,
                    cost=_build_interim_cost(),
                )

            _validate_https_url(sample_url)

            # Cost might also be updated in final_result
            if final_result.get("cost") is not None:
                reported_credits = final_result.get("cost")

            # Step 3: Download resulting image (NEVER attach x-key to download/CDN URLs)
            t_dl_start = time.perf_counter()

            def _download() -> httpx.Response:
                # Omit x-key header for artifact download
                resp = client.get(
                    sample_url, headers={"accept": "*/*"}, follow_redirects=True
                )
                resp.raise_for_status()
                return resp

            dl_resp = _do_request(
                _download, req_id=request_id, cost_data=_build_interim_cost()
            )
            download_seconds = time.perf_counter() - t_dl_start

            try:
                image = Image.open(io.BytesIO(dl_resp.content))
                image.load()
            except Exception as exc:
                raise CloudBackendError(
                    "Downloaded BFL output is not a valid image",
                    request_id=request_id,
                    cost=_build_interim_cost(),
                ) from exc

        finally:
            if should_close:
                client.close()

        reported_duration = media.get("duration")
        inference_seconds = (
            float(reported_duration)
            if reported_duration is not None
            else polling_seconds
        )

        cost_status = "measured" if reported_credits is not None else "estimated"
        effective_credits = (
            float(reported_credits)
            if reported_credits is not None
            else BFL_STANDARD_CREDITS_PER_IMAGE
        )
        estimated_usd = (
            effective_credits * 0.01
            if reported_credits is not None
            else BFL_ESTIMATED_COST_PER_IMAGE_USD
        )

        cost_info = {
            "status": cost_status,
            "provider_credits": (
                float(reported_credits) if reported_credits is not None else None
            ),
            "estimated_usd": round(estimated_usd, 4),
            "reconciled_usd": None,
            "direct_api_cost_usd": round(estimated_usd, 4),
            "economic_cost_usd": round(estimated_usd, 4),
            "currency": "USD",
        }

        # Sanitize parameters for manifest: omit heavy base64 strings
        sanitized_params = {k: v for k, v in payload.items() if k != "images"}
        if "images" in payload:
            sanitized_params["image_count"] = len(payload["images"])

        backend_metadata = {
            "backend": "bfl-api",
            "model": model,
            "request_id": request_id,
            "poll_count": poll_count,
            "submission_seconds": round(submission_seconds, 3),
            "polling_seconds": round(polling_seconds, 3),
            "download_seconds": round(download_seconds, 3),
            "provider_reported_duration_seconds": (
                float(reported_duration) if reported_duration is not None else None
            ),
            "input_mp": media.get("input_mp"),
            "output_mp": media.get("output_mp"),
            "upsampled_prompt": media.get("upsampled_prompt"),
            "reported_seed": media.get("seed", request.seed),
            "parameters": sanitized_params,
        }

        return BackendExecutionResult(
            image=image,
            model_name=model,
            init_seconds=0.0,
            inference_seconds=round(inference_seconds, 3),
            cost=cost_info,
            metadata=backend_metadata,
            warnings=(),
        )
