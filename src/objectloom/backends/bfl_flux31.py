"""Native Black Forest Labs FLUX 3.1 Image Quality cloud adapter (M6.2).

Initial scope: Creative reference editing only, using documented parameters:
``prompt``, ``images`` (1-10 references, base64 PNG), ``width``, ``height``,
``mode=quality``, ``output_format=png`` and ``grounding=off``.

FLUX 3.1 documents no seed, steps or guidance controls; none are sent. Requests
without a reference image are rejected initially (text-to-image, masks,
bounding boxes, webhooks and interactive mask correction are out of scope).

Provider submission state is persisted privately (mode 0600) in the run
directory *before* polling. A second call for the same run directory resumes
polling from the persisted validated polling URL when safe and otherwise
refuses to submit again; transport failures never trigger automatic retries.
Signed URLs are never persisted in manifests, logs or public records.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import struct
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from PIL import Image

from objectloom.backends.base import BackendExecutionResult
from objectloom.contracts import (
    FLUX31_QUALITY_MODEL_CLOUD,
    AuthenticationError,
    BackendCapabilities,
    CloudBackendError,
    CreativeRequest,
    ModelCapabilities,
    ObjectloomTimeoutError,
    UnsupportedParameterError,
)

BFL_FLUX31_MODEL = FLUX31_QUALITY_MODEL_CLOUD
BFL_FLUX31_LABEL = "FLUX 3.1 Image Quality"
BFL_FLUX31_MODE = "quality"
BFL_FLUX31_ADAPTER = "bfl-flux31-quality"
BFL_FLUX31_BASE_URL = "https://api.bfl.ai/v1"
BFL_FLUX31_ENDPOINT_PATH = "/flux-3.1-image"
BFL_FLUX31_MAX_REFERENCE_IMAGES = 10
BFL_FLUX31_MIN_SIDE = 177
BFL_FLUX31_MIN_PIXELS = 250_000
BFL_FLUX31_MAX_PIXELS = 16_822_272
BFL_FLUX31_MAX_ASPECT_RATIO = 8.0
BFL_FLUX31_MAX_IMAGE_BYTES = 20 * 1024 * 1024
BFL_FLUX31_OUTPUT_FORMAT = "png"
BFL_FLUX31_GROUNDING = "off"
BFL_API_HOSTS = ("api.bfl.ai", "api.eu.bfl.ai", "api.us.bfl.ai")
BFL_TRUSTED_HOST_SUFFIX = ".bfl.ai"
STATE_FILE_NAME = "provider_submission.json"
STATE_SCHEMA = "objectloom.provider_submission.v1"

# Official list price per output tier for FLUX 3.1 Image Quality (checked
# 2026-12-22; 1 credit = USD 0.01). Estimates budget the conservative ceiling
# tier (never below the request's output area). Provider-reported cost is
# recorded separately when returned.
FLUX31_QUALITY_TIERS: tuple[tuple[int, str, float, float], ...] = (
    (1_048_576, "1K", 3.0, 0.03),
    (2_097_152, "1.5K", 4.2, 0.042),
    (4_194_304, "2K", 6.0, 0.06),
    (8_388_608, "2.5K", 13.0, 0.13),
    (12_582_912, "3.5K", 20.3, 0.203),
    (16_822_272, "4K", 28.0, 0.28),
)
FLUX31_PROMOTION_NOTE = (
    "List price is budgeted for authorization. BFL advertised a 25% launch "
    "promotion through 31 Dec 2026; provider-reported cost is recorded when "
    "returned and may be lower."
)


def flux31_quality_capabilities() -> ModelCapabilities:
    return ModelCapabilities(
        model=BFL_FLUX31_MODEL,
        label=BFL_FLUX31_LABEL,
        modes=("creative",),
        operations=("reference_edit",),
        supports_text_to_image=False,
        supports_reference_edit=True,
        max_reference_images=BFL_FLUX31_MAX_REFERENCE_IMAGES,
        supports_mask=False,
        supports_seed=False,
        supports_steps=False,
        supports_guidance=False,
        supports_quantization=False,
        min_width=BFL_FLUX31_MIN_SIDE,
        max_width=None,
        min_height=BFL_FLUX31_MIN_SIDE,
        max_height=None,
        min_pixels=BFL_FLUX31_MIN_PIXELS,
        max_pixels=BFL_FLUX31_MAX_PIXELS,
        max_aspect_ratio=BFL_FLUX31_MAX_ASPECT_RATIO,
        dimension_multiple_of=None,
        output_formats=(BFL_FLUX31_OUTPUT_FORMAT,),
        notes=(
            "Creative reference editing only in this milestone; no text-to-image, mask, bounding boxes or webhooks.",
            "No seed, steps or guidance controls are documented or sent.",
            "mode is fixed to quality; output_format is png; grounding is off.",
            "width and height are sent together; provider bounds: 0.25-16.82 MP, min side 177 px, aspect ratio <= 8:1, no multiple-of-16 constraint.",
        ),
    )


def flux31_quality_pricing(width: int, height: int) -> dict[str, Any]:
    if width <= 0 or height <= 0:
        raise UnsupportedParameterError(
            "FLUX 3.1 width and height must be positive integers"
        )
    pixels = width * height
    if pixels > BFL_FLUX31_MAX_PIXELS:
        raise UnsupportedParameterError(
            f"FLUX 3.1 output area {pixels} pixels exceeds the provider maximum "
            f"{BFL_FLUX31_MAX_PIXELS} pixels"
        )
    for threshold, name, credits, usd in FLUX31_QUALITY_TIERS:
        if pixels <= threshold:
            return {
                "tier": name,
                "output_pixels": pixels,
                "output_megapixels": round(pixels / 1_048_576, 3),
                "list_credits": credits,
                "list_usd": usd,
                "currency": "USD",
                "basis": (
                    f"FLUX 3.1 Image Quality conservative output tier {name} "
                    f"for {width}x{height} ({pixels} pixels); list price "
                    f"{credits} credits = USD {usd:.4f}. {FLUX31_PROMOTION_NOTE}"
                ),
            }
    raise UnsupportedParameterError(
        "FLUX 3.1 output area is outside documented provider bounds"
    )


def validate_flux31_dimensions(width: int, height: int) -> None:
    if not isinstance(width, int) or not isinstance(height, int):
        raise UnsupportedParameterError("FLUX 3.1 width and height must be integers")
    if width < BFL_FLUX31_MIN_SIDE or height < BFL_FLUX31_MIN_SIDE:
        raise UnsupportedParameterError(
            f"FLUX 3.1 requires both width and height >= {BFL_FLUX31_MIN_SIDE} pixels "
            f"(got {width}x{height})"
        )
    pixels = width * height
    if pixels < BFL_FLUX31_MIN_PIXELS or pixels > BFL_FLUX31_MAX_PIXELS:
        raise UnsupportedParameterError(
            f"FLUX 3.1 output area must be between {BFL_FLUX31_MIN_PIXELS} and "
            f"{BFL_FLUX31_MAX_PIXELS} pixels (got {pixels})"
        )
    ratio = max(width / height, height / width)
    if ratio > BFL_FLUX31_MAX_ASPECT_RATIO:
        raise UnsupportedParameterError(
            f"FLUX 3.1 aspect ratio must be within 8:1 (got {ratio:.2f}:1)"
        )


def _validate_https_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme.lower() != "https":
        raise CloudBackendError("Insecure non-HTTPS URL rejected by security policy.")
    if parsed.username or parsed.password:
        raise CloudBackendError("URL credentials are not permitted.")
    if any(ord(ch) < 33 for ch in url):
        raise CloudBackendError(
            "URL contains invalid whitespace or control characters."
        )


def _validate_submit_url(url: str) -> None:
    _validate_https_url(url)
    host = (urlparse(url).hostname or "").lower()
    if host not in BFL_API_HOSTS:
        raise CloudBackendError(
            "BFL submission URL host is not a trusted official BFL API host."
        )


def validate_bfl_polling_url(url: str) -> str:
    """Validate and return a trusted BFL polling URL (never log or export it)."""
    _validate_https_url(url)
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if not host or not (host == "bfl.ai" or host.endswith(BFL_TRUSTED_HOST_SUFFIX)):
        raise CloudBackendError(
            "BFL returned a polling URL outside the trusted bfl.ai domain."
        )
    if parsed.port not in (None, 443):
        raise CloudBackendError("BFL polling URL uses an unsupported port.")
    if not parsed.path:
        raise CloudBackendError("BFL polling URL has no path.")
    return url


def _validate_delivery_url(url: str) -> str:
    _validate_https_url(url)
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if not host or not (host == "bfl.ai" or host.endswith(BFL_TRUSTED_HOST_SUFFIX)):
        raise CloudBackendError(
            "Unexpected result download host outside the trusted bfl.ai domain."
        )
    if parsed.port not in (None, 443):
        raise CloudBackendError("Result download URL uses an unsupported port.")
    return url


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _write_private_json(path: Path, data: dict[str, Any]) -> None:
    if path.is_symlink():
        raise CloudBackendError("Provider state file cannot be a symlink.")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
        os.chmod(path, 0o600)
    except BaseException:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise


def _load_private_state(path: Path) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise CloudBackendError("Provider submission state is unavailable.")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as exc:
        raise CloudBackendError("Provider submission state is unreadable.") from exc
    if not isinstance(data, dict) or data.get("schema") != STATE_SCHEMA:
        raise CloudBackendError("Provider submission state has an invalid schema.")
    return data


def _inspect_png_provenance(data: bytes) -> dict[str, Any]:
    """Inspect PNG chunk types without modifying the original bytes."""
    chunks: list[str] = []
    pos = 8 if data.startswith(b"\x89PNG\r\n\x1a\n") else 0
    if pos == 0:
        return {
            "recognized": False,
            "chunk_types": [],
            "content_credentials_marker_present": False,
            "inspection_level": "structural_png_chunk_presence_only",
            "cryptographic_validation_performed": False,
        }
    while pos + 8 <= len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        chunk_type = data[pos + 4 : pos + 8].decode("latin-1", "replace")
        chunks.append(chunk_type)
        pos += 12 + length
        if chunk_type == "IEND":
            break
    marker = any(c.lower() in {"cabx", "c2pa"} for c in chunks) or (
        "c2pa" in data[: min(len(data), 4096)].decode("latin-1", "ignore").lower()
    )
    return {
        "recognized": True,
        "chunk_types": chunks,
        "content_credentials_marker_present": marker,
        "inspection_level": "structural_png_chunk_presence_only",
        "cryptographic_validation_performed": False,
    }


class BFLFlux31QualityBackend:
    """Adapter for Black Forest Labs FLUX 3.1 Image (mode=quality)."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = BFL_FLUX31_BASE_URL,
        timeout_seconds: float = 60.0,
        polling_deadline_seconds: float = 300.0,
        poll_interval_seconds: float = 1.0,
        download_timeout_seconds: float = 120.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.api_key = api_key or os.getenv("BFL_API_KEY")
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.polling_deadline_seconds = polling_deadline_seconds
        self.poll_interval_seconds = poll_interval_seconds
        self.download_timeout_seconds = download_timeout_seconds
        self._client = client

    def get_capabilities(self) -> BackendCapabilities:
        model = flux31_quality_capabilities()
        return BackendCapabilities(
            backend_name=BFL_FLUX31_ADAPTER,
            supported_models=(BFL_FLUX31_MODEL,),
            supports_text_to_image=False,
            supports_reference_edit=True,
            max_reference_images=BFL_FLUX31_MAX_REFERENCE_IMAGES,
            supported_quantizations=(),
            default_model=BFL_FLUX31_MODEL,
            default_steps=0,
            default_dimensions=(768, 1024),
            requires_dimensions_multiple_of=1,
            model_capabilities=(model,),
        )

    def _require_api_key(self) -> str:
        if not self.api_key:
            raise AuthenticationError(
                "BFL API key is required but not provided in environment (BFL_API_KEY)"
            )
        return self.api_key

    def _encode_references(
        self, references: tuple[Path, ...]
    ) -> tuple[list[str], list[str]]:
        encoded: list[str] = []
        hashes: list[str] = []
        for ref_path in references:
            resolved = Path(ref_path).resolve()
            if not resolved.is_file():
                raise UnsupportedParameterError(
                    f"Reference image '{resolved.name}' does not exist"
                )
            raw = resolved.read_bytes()
            if len(raw) > BFL_FLUX31_MAX_IMAGE_BYTES:
                raise UnsupportedParameterError(
                    f"Reference image '{resolved.name}' exceeds the 20 MB provider limit"
                )
            encoded.append(base64.b64encode(raw).decode("ascii"))
            hashes.append(hashlib.sha256(raw).hexdigest())
        return encoded, hashes

    def _request_fingerprint(
        self,
        effective_prompt: str,
        width: int,
        height: int,
        encoded_refs: list[str],
        ref_hashes: list[str],
    ) -> str:
        payload = {
            "provider": "bfl",
            "adapter": BFL_FLUX31_ADAPTER,
            "model": BFL_FLUX31_MODEL,
            "mode": BFL_FLUX31_MODE,
            "prompt": effective_prompt,
            "width": width,
            "height": height,
            "output_format": BFL_FLUX31_OUTPUT_FORMAT,
            "grounding": BFL_FLUX31_GROUNDING,
            "references": [
                {
                    "sha256": digest,
                    "encoded_sha256": hashlib.sha256(enc.encode("ascii")).hexdigest(),
                }
                for enc, digest in zip(encoded_refs, ref_hashes)
            ],
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def _do_request(
        self,
        fn: Any,
        *,
        request_id: str | None = None,
        cost_data: dict[str, Any] | None = None,
    ) -> Any:
        try:
            return fn()
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status in (401, 403):
                raise AuthenticationError(
                    "BFL API authentication failed (invalid or unauthorized key)",
                    request_id=request_id,
                    cost=cost_data,
                ) from None
            raise CloudBackendError(
                f"BFL API returned error status HTTP {status}",
                request_id=request_id,
                cost=cost_data,
            ) from None
        except httpx.TimeoutException:
            raise ObjectloomTimeoutError(
                "BFL API network request timed out",
                request_id=request_id,
                cost=cost_data,
            ) from None
        except httpx.RequestError as exc:
            raise CloudBackendError(
                f"BFL API connection error ({type(exc).__name__})",
                request_id=request_id,
                cost=cost_data,
            ) from None

    def _cost_info(
        self,
        width: int,
        height: int,
        reported_credits: float | None,
    ) -> dict[str, Any]:
        estimate = flux31_quality_pricing(width, height)
        if reported_credits is not None:
            effective_credits = float(reported_credits)
            direct_usd = round(effective_credits * 0.01, 4)
            status = "measured"
        else:
            effective_credits = None
            direct_usd = round(float(estimate["list_usd"]), 4)
            status = "estimated"
        return {
            "status": status,
            "provider_credits": effective_credits,
            "estimated_credits": estimate["list_credits"],
            "estimated_usd": direct_usd,
            "reconciled_usd": None,
            "direct_api_cost_usd": direct_usd,
            "economic_cost_usd": direct_usd,
            "currency": "USD",
            "pricing_tier": estimate["tier"],
            "list_estimate_credits": estimate["list_credits"],
            "list_estimate_usd": estimate["list_usd"],
        }

    def generate(
        self,
        request: CreativeRequest,
        effective_prompt: str,
        run_dir: Path,
    ) -> BackendExecutionResult:
        api_key = self._require_api_key()
        run_dir = Path(run_dir)
        run_dir.mkdir(parents=True, exist_ok=True)

        request_model = request.model or BFL_FLUX31_MODEL
        if request_model != BFL_FLUX31_MODEL:
            raise UnsupportedParameterError(
                f"FLUX 3.1 Quality adapter supports only model '{BFL_FLUX31_MODEL}'"
            )
        if request.quantization:
            raise UnsupportedParameterError(
                "FLUX 3.1 Quality cloud adapter does not accept quantization parameters"
            )
        if not request.references:
            raise UnsupportedParameterError(
                "FLUX 3.1 Image Quality adapter currently supports Creative "
                "reference editing only; at least one reference image is required"
            )
        if len(request.references) > BFL_FLUX31_MAX_REFERENCE_IMAGES:
            raise UnsupportedParameterError(
                f"FLUX 3.1 supports at most {BFL_FLUX31_MAX_REFERENCE_IMAGES} reference images"
            )
        validate_flux31_dimensions(request.width, request.height)
        if not effective_prompt.strip():
            raise UnsupportedParameterError("FLUX 3.1 prompt cannot be empty")

        encoded_refs, ref_hashes = self._encode_references(request.references)
        fingerprint = self._request_fingerprint(
            effective_prompt, request.width, request.height, encoded_refs, ref_hashes
        )
        payload: dict[str, Any] = {
            "prompt": effective_prompt,
            "images": encoded_refs,
            "width": request.width,
            "height": request.height,
            "mode": BFL_FLUX31_MODE,
            "output_format": BFL_FLUX31_OUTPUT_FORMAT,
            "grounding": BFL_FLUX31_GROUNDING,
        }
        effective_parameters: dict[str, Any] = {
            "prompt": effective_prompt,
            "images_count": len(encoded_refs),
            "image_inputs_sha256": ref_hashes,
            "width": request.width,
            "height": request.height,
            "mode": BFL_FLUX31_MODE,
            "output_format": BFL_FLUX31_OUTPUT_FORMAT,
            "grounding": BFL_FLUX31_GROUNDING,
            "seed_sent": False,
            "steps_sent": False,
            "guidance_sent": False,
        }
        requested_parameters = {
            "model": request_model,
            "backend": "cloud",
            "width": request.width,
            "height": request.height,
            "reference_count": len(encoded_refs),
            "seed": request.seed,
            "steps": request.steps,
            "quantization": request.quantization,
        }

        auth_headers = {"x-key": api_key, "accept": "application/json"}
        state_path = run_dir / STATE_FILE_NAME
        client = (
            self._client
            if self._client is not None
            else httpx.Client(timeout=self.timeout_seconds)
        )
        should_close = self._client is None
        request_id: str | None = None
        reported_credits: float | None = None
        submission_seconds = 0.0
        poll_count = 0
        polling_seconds = 0.0
        download_seconds = 0.0
        submission_metadata: dict[str, Any] = {}

        try:
            # Restart/duplicate guard. A persisted validated state is reused for
            # polling; an uncertain/refused attempt never triggers a second POST.
            if state_path.exists():
                state = _load_private_state(state_path)
                if state.get("request_fingerprint") != fingerprint:
                    raise CloudBackendError(
                        "Existing provider submission state belongs to a different "
                        "request; refusing a duplicate paid submission.",
                        request_id=str((state.get("submission") or {}).get("id") or "")
                        or None,
                    )
                status = state.get("status")
                submission = state.get("submission") or {}
                if status == "submitted" and isinstance(submission, dict):
                    stored_url = submission.get("polling_url")
                    if not isinstance(stored_url, str):
                        raise CloudBackendError(
                            "Persisted provider submission has no polling information; "
                            "refusing a duplicate paid submission."
                        )
                    try:
                        polling_url = validate_bfl_polling_url(stored_url)
                    except CloudBackendError:
                        raise CloudBackendError(
                            "Persisted provider polling URL is invalid; refusing a "
                            "duplicate paid submission.",
                            request_id=str(submission.get("id") or "") or None,
                        ) from None
                    request_id = str(submission.get("id"))
                    reported_credits = (
                        float(submission["cost"])
                        if submission.get("cost") is not None
                        else None
                    )
                    submission_metadata = dict(submission)
                else:
                    existing_id = (
                        str(submission.get("id"))
                        if isinstance(submission, dict) and submission.get("id")
                        else None
                    )
                    raise CloudBackendError(
                        "A provider submission was already attempted for this run "
                        f"(status: {status}); refusing an automatic duplicate paid submission.",
                        request_id=existing_id,
                    )
            else:
                state: dict[str, Any] = {
                    "schema": STATE_SCHEMA,
                    "provider": "bfl",
                    "adapter": BFL_FLUX31_ADAPTER,
                    "model": BFL_FLUX31_MODEL,
                    "mode": BFL_FLUX31_MODE,
                    "status": "submitting",
                    "request_fingerprint": fingerprint,
                    "created_at": _now(),
                    "updated_at": _now(),
                    "submission": None,
                }
                _write_private_json(state_path, state)
                submit_url = f"{self.base_url}{BFL_FLUX31_ENDPOINT_PATH}"
                _validate_https_url(submit_url)
                _validate_submit_url(submit_url)
                submit_start = time.perf_counter()

                def _submit() -> httpx.Response:
                    response = client.post(
                        submit_url,
                        headers=auth_headers,
                        json=payload,
                        follow_redirects=False,
                    )
                    if response.is_redirect:
                        raise CloudBackendError(
                            "Unexpected redirect on authenticated BFL submission"
                        )
                    response.raise_for_status()
                    return response

                try:
                    response = self._do_request(_submit)
                except (
                    ObjectloomTimeoutError,
                    CloudBackendError,
                    AuthenticationError,
                ) as exc:
                    state["status"] = "submission_uncertain"
                    state["updated_at"] = _now()
                    state["last_error"] = (
                        "submission_authentication_error"
                        if isinstance(exc, AuthenticationError)
                        else "submission_transport_or_service_error"
                    )
                    _write_private_json(state_path, state)
                    raise
                submission_seconds = time.perf_counter() - submit_start

                try:
                    submitted = response.json()
                    request_id = submitted["id"]
                    raw_polling_url = submitted["polling_url"]
                    if not isinstance(request_id, str) or not request_id:
                        raise TypeError("missing id")
                    if not isinstance(raw_polling_url, str):
                        raise TypeError("missing polling_url")
                    reported_credits = (
                        float(submitted["cost"])
                        if submitted.get("cost") is not None
                        else None
                    )
                except (KeyError, TypeError, ValueError):
                    state["status"] = "submission_uncertain"
                    state["updated_at"] = _now()
                    state["last_error"] = "malformed_submission_response"
                    _write_private_json(state_path, state)
                    raise CloudBackendError(
                        "Malformed response from BFL FLUX 3.1 submission; automatic "
                        "retry is disabled."
                    ) from None

                interim_cost = self._cost_info(
                    request.width, request.height, reported_credits
                )
                try:
                    polling_url = validate_bfl_polling_url(raw_polling_url)
                except CloudBackendError:
                    state["status"] = "unpollable"
                    state["updated_at"] = _now()
                    state["submission"] = {
                        "id": request_id,
                        "polling_url": None,
                        "polling_host": urlparse(raw_polling_url).hostname,
                        "cost": reported_credits,
                        "input_mp": submitted.get("input_mp"),
                        "output_mp": submitted.get("output_mp"),
                    }
                    _write_private_json(state_path, state)
                    raise CloudBackendError(
                        "BFL returned an untrusted polling URL; submission was not "
                        "polled and will not be retried automatically.",
                        request_id=request_id,
                        cost=interim_cost,
                    ) from None

                submission_metadata = {
                    "id": request_id,
                    "polling_url": polling_url,
                    "polling_host": urlparse(polling_url).hostname,
                    "cost": reported_credits,
                    "input_mp": submitted.get("input_mp"),
                    "output_mp": submitted.get("output_mp"),
                }
                state["status"] = "submitted"
                state["submission"] = submission_metadata
                state["updated_at"] = _now()
                _write_private_json(state_path, state)

            interim_cost = self._cost_info(
                request.width, request.height, reported_credits
            )
            polling_host = urlparse(polling_url).hostname

            poll_start = time.perf_counter()
            deadline = time.monotonic() + self.polling_deadline_seconds
            final_result: dict[str, Any] | None = None
            while time.monotonic() < deadline:
                poll_count += 1

                def _poll() -> httpx.Response:
                    resp = client.get(
                        polling_url,
                        headers=auth_headers,
                        follow_redirects=False,
                    )
                    if resp.is_redirect:
                        raise CloudBackendError(
                            "Unexpected redirect on BFL status polling",
                            request_id=request_id,
                            cost=interim_cost,
                        )
                    resp.raise_for_status()
                    return resp

                try:
                    poll_resp = self._do_request(
                        _poll, request_id=request_id, cost_data=interim_cost
                    )
                except (ObjectloomTimeoutError, CloudBackendError):
                    state["updated_at"] = _now()
                    state["last_poll_error"] = "poll_request_failed"
                    _write_private_json(state_path, state)
                    raise
                try:
                    polled = poll_resp.json()
                except ValueError:
                    raise CloudBackendError(
                        "Malformed polling response from BFL API",
                        request_id=request_id,
                        cost=interim_cost,
                    ) from None
                status_value = polled.get("status")
                if status_value == "Ready":
                    final_result = polled
                    break
                if status_value not in ("Pending", "Reasoning", "Generating"):
                    state["updated_at"] = _now()
                    state["last_provider_status"] = status_value
                    _write_private_json(state_path, state)
                    raise CloudBackendError(
                        f"BFL job terminated with failure status: {status_value}",
                        request_id=request_id,
                        cost=interim_cost,
                    )
                time.sleep(self.poll_interval_seconds)
            else:
                state["updated_at"] = _now()
                state["last_provider_status"] = "polling_deadline_exceeded"
                _write_private_json(state_path, state)
                raise ObjectloomTimeoutError(
                    f"BFL FLUX 3.1 polling deadline exceeded ({self.polling_deadline_seconds}s)",
                    request_id=request_id,
                    cost=interim_cost,
                )

            polling_seconds = time.perf_counter() - poll_start
            if not final_result or not isinstance(final_result.get("result"), dict):
                raise CloudBackendError(
                    "BFL polling completed without result payload",
                    request_id=request_id,
                    cost=interim_cost,
                )
            provider_result = final_result["result"]
            sample_url = provider_result.get("sample")
            if not isinstance(sample_url, str) or not sample_url:
                raise CloudBackendError(
                    "BFL result payload missing image sample URL",
                    request_id=request_id,
                    cost=interim_cost,
                )
            _validate_delivery_url(sample_url)
            if final_result.get("cost") is not None:
                reported_credits = float(final_result["cost"])

            download_start = time.perf_counter()

            def _download() -> httpx.Response:
                resp = client.get(
                    sample_url,
                    headers={"accept": "*/*"},
                    follow_redirects=False,
                    timeout=httpx.Timeout(self.download_timeout_seconds),
                )
                if resp.is_redirect:
                    raise CloudBackendError(
                        "Unexpected redirect on result download",
                        request_id=request_id,
                        cost=self._cost_info(
                            request.width, request.height, reported_credits
                        ),
                    )
                resp.raise_for_status()
                return resp

            download_response = self._do_request(
                _download,
                request_id=request_id,
                cost_data=self._cost_info(
                    request.width, request.height, reported_credits
                ),
            )
            download_seconds = time.perf_counter() - download_start
            raw_bytes = download_response.content
            original_sha256 = hashlib.sha256(raw_bytes).hexdigest()
            try:
                image = Image.open(io.BytesIO(raw_bytes))
                image.load()
                original_format = image.format
            except (OSError, ValueError, Image.DecompressionBombError):
                raise CloudBackendError(
                    "Downloaded BFL output is not a valid image",
                    request_id=request_id,
                    cost=self._cost_info(
                        request.width, request.height, reported_credits
                    ),
                ) from None
            if original_format != "PNG":
                raise CloudBackendError(
                    "BFL FLUX 3.1 returned a non-PNG output despite output_format=png",
                    request_id=request_id,
                    cost=self._cost_info(
                        request.width, request.height, reported_credits
                    ),
                )
            png_provenance = _inspect_png_provenance(raw_bytes)
            state["status"] = "ready"
            state["updated_at"] = _now()
            state["output_sha256"] = original_sha256
            state["output_size_bytes"] = len(raw_bytes)
            state["output_dimensions"] = [image.width, image.height]
            state["last_provider_status"] = "Ready"
            _write_private_json(state_path, state)
            state_sha256 = hashlib.sha256(state_path.read_bytes()).hexdigest()
        finally:
            if should_close:
                client.close()

        cost_info = self._cost_info(request.width, request.height, reported_credits)
        reported_duration = provider_result.get("duration")
        inference_seconds = (
            float(reported_duration)
            if reported_duration is not None
            else round(polling_seconds, 3)
        )
        provider_seed = provider_result.get("seed")
        provider_metadata = {
            "backend": "bfl-api",
            "provider": "bfl",
            "adapter": BFL_FLUX31_ADAPTER,
            "model": BFL_FLUX31_MODEL,
            "model_label": BFL_FLUX31_LABEL,
            "mode": BFL_FLUX31_MODE,
            "request_id": request_id,
            "endpoint_path": BFL_FLUX31_ENDPOINT_PATH,
            "polling_host": polling_host,
            "sample_host": urlparse(sample_url).hostname,
            "provider_status": final_result.get("status"),
            "provider_reported_duration_seconds": (
                float(reported_duration) if reported_duration is not None else None
            ),
            "provider_reported_seed": provider_seed,
            "upsampled_prompt": provider_result.get("upsampled_prompt"),
            "input_mp": (
                submission_metadata.get("input_mp") if submission_metadata else None
            ),
            "output_mp": (
                submission_metadata.get("output_mp") if submission_metadata else None
            ),
            "provider_reported_cost_credits": reported_credits,
            "submission_seconds": round(submission_seconds, 3),
            "polling_seconds": round(polling_seconds, 3),
            "download_seconds": round(download_seconds, 3),
            "poll_count": poll_count,
            "submission_state": {
                "file_name": STATE_FILE_NAME,
                "status": "ready",
                "sha256": state_sha256,
                "private_mode": "0600",
                "submission_attempts": 1,
                "provider_exactly_once_guarantee": False,
                "polling_url_persisted_before_polling": True,
                "polling_url_excluded_from_manifest": True,
            },
            "requested_parameters": requested_parameters,
            "effective_parameters": effective_parameters,
            "omitted_unsupported_controls": ["seed", "steps", "guidance"],
            "effective_seed": None,
            "effective_steps": None,
            "parameters": {
                k: v
                for k, v in effective_parameters.items()
                if k not in ("prompt", "image_inputs_sha256")
            },
            "content_credentials": {
                "provider_original_bytes_preserved": True,
                "original_format": "PNG",
                "original_bytes_sha256": original_sha256,
                "original_size_bytes": len(raw_bytes),
                "output_dimensions": [image.width, image.height],
                **png_provenance,
            },
            "lineage": {
                "provider_request_id": request_id,
                "adapter": BFL_FLUX31_ADAPTER,
                "model": BFL_FLUX31_MODEL,
                "reference_inputs_sha256": ref_hashes,
                "reference_count": len(ref_hashes),
                "request_fingerprint": fingerprint,
                "provider_reported_seed": provider_seed,
            },
        }
        return BackendExecutionResult(
            image=image,
            model_name=BFL_FLUX31_MODEL,
            init_seconds=0.0,
            inference_seconds=round(inference_seconds, 3),
            cost=cost_info,
            metadata=provider_metadata,
            original_bytes=raw_bytes,
            original_format="PNG",
        )
