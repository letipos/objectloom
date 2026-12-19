from __future__ import annotations

import base64
import io
from pathlib import Path

import httpx
import pytest
from helpers import noise_rgb, save_rgb
from PIL import Image

from objectloom.backends.bfl import BFLCloudBackend
from objectloom.contracts import (
    AuthenticationError,
    CloudBackendError,
    CreativeBrief,
    CreativeRequest,
    ObjectloomTimeoutError,
    UnsupportedParameterError,
)


def _make_sample_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.fromarray(noise_rgb(42, (64, 64))).save(buf, format="PNG")
    return buf.getvalue()


def test_bfl_missing_api_key_raises_authentication_error(monkeypatch):
    monkeypatch.delenv("BFL_API_KEY", raising=False)
    monkeypatch.setattr("objectloom.backends.bfl.load_dotenv", lambda: None)
    backend = BFLCloudBackend(api_key=None)
    req = CreativeRequest(
        backend="cloud",
        output_dir=Path("runs"),
        brief=CreativeBrief(raw_prompt="A ceramic cup"),
    )
    with pytest.raises(AuthenticationError, match="BFL API key is required"):
        backend.generate(req, "A ceramic cup", Path("runs"))


def test_bfl_rejects_more_than_ten_references(tmp_path):
    backend = BFLCloudBackend(api_key="secret-key")
    fake_refs = [save_rgb(tmp_path / f"ref_{i}.png", noise_rgb(i)) for i in range(11)]
    req = CreativeRequest(
        backend="cloud",
        output_dir=tmp_path,
        brief=CreativeBrief(raw_prompt="A cup"),
        references=tuple(fake_refs),
    )
    with pytest.raises(UnsupportedParameterError, match="at most 10 reference images"):
        backend.generate(req, "A cup", tmp_path)


def test_bfl_rejects_non_multiple_of_16_dimensions():
    backend = BFLCloudBackend(api_key="secret-key")
    req = CreativeRequest(
        backend="cloud",
        output_dir=Path("runs"),
        brief=CreativeBrief(raw_prompt="A cup"),
        width=767,
        height=1024,
    )
    with pytest.raises(UnsupportedParameterError, match="multiples of 16"):
        backend.generate(req, "A cup", Path("runs"))


def test_bfl_rejects_quantization_parameter():
    backend = BFLCloudBackend(api_key="secret-key")
    req = CreativeRequest(
        backend="cloud",
        output_dir=Path("runs"),
        brief=CreativeBrief(raw_prompt="A cup"),
        quantization="q8",
    )
    with pytest.raises(UnsupportedParameterError, match="quantization"):
        backend.generate(req, "A cup", Path("runs"))


def test_bfl_successful_reference_edit_flow(tmp_path):
    sample_bytes = _make_sample_png_bytes()
    ref_file = save_rgb(tmp_path / "reference.png", noise_rgb(1, (128, 128)))
    captured_payloads = []
    captured_headers = []

    def mock_handler(request: httpx.Request) -> httpx.Response:
        url_str = str(request.url)
        captured_headers.append((url_str, dict(request.headers)))

        if request.method == "POST" and url_str.endswith("/flux-3-image-klein"):
            import json

            body = json.loads(request.read())
            captured_payloads.append(body)
            assert request.headers.get("x-key") == "test-api-key"
            return httpx.Response(
                200,
                json={
                    "id": "req-edit-12345",
                    "polling_url": "https://api.bfl.ai/v1/get_result?id=req-edit-12345",
                    "cost": 0.9,
                },
            )
        if request.method == "GET" and "get_result" in url_str:
            assert request.headers.get("x-key") == "test-api-key"
            return httpx.Response(
                200,
                json={
                    "id": "req-edit-12345",
                    "status": "Ready",
                    "result": {
                        "sample": "https://delivery.bfl.ai/sample.png",
                        "upsampled_prompt": "Editorial product shot of handcrafted cup",
                        "seed": 42,
                        "duration": 3.12,
                        "input_mp": 0.786,
                        "output_mp": 1.048,
                    },
                },
            )
        if request.method == "GET" and "delivery.bfl.ai" in url_str:
            # Crucial check: x-key must NOT be sent to sample download host
            assert "x-key" not in request.headers
            return httpx.Response(200, content=sample_bytes)

        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(mock_handler))
    backend = BFLCloudBackend(api_key="test-api-key", client=client)

    req = CreativeRequest(
        backend="cloud",
        output_dir=tmp_path,
        brief=CreativeBrief(raw_prompt="Studio ceramic cup on limestone pedestal"),
        reference=ref_file,
        seed=42,
        steps=16,
        width=768,
        height=1024,
    )
    result = backend.generate(req, "Studio ceramic cup on limestone pedestal", tmp_path)

    assert result.model_name == "flux-3-image-klein"
    assert result.image.size == (64, 64)
    assert result.inference_seconds == 3.12
    assert result.cost["provider_credits"] == 0.9
    assert result.cost["estimated_usd"] == 0.009
    assert result.cost["direct_api_cost_usd"] == 0.009
    assert result.cost["reconciled_usd"] is None
    assert result.metadata["input_mp"] == 0.786
    assert result.metadata["output_mp"] == 1.048
    assert (
        result.metadata["upsampled_prompt"]
        == "Editorial product shot of handcrafted cup"
    )

    # Verify payload construction
    assert len(captured_payloads) == 1
    p = captured_payloads[0]
    assert p["width"] == 768
    assert p["height"] == 1024
    assert "images" in p
    assert len(p["images"]) == 1
    # Verify image is valid base64
    decoded = base64.b64decode(p["images"][0])
    assert decoded.startswith(b"\x89PNG")

    # Verify base64 data is not persisted in metadata parameters
    assert "images" not in result.metadata["parameters"]
    assert result.metadata["parameters"]["image_count"] == 1


def test_bfl_text_to_image_omits_images_field(tmp_path):
    sample_bytes = _make_sample_png_bytes()
    captured_payloads = []

    def mock_handler(request: httpx.Request) -> httpx.Response:
        url_str = str(request.url)
        if request.method == "POST":
            import json

            captured_payloads.append(json.loads(request.read()))
            return httpx.Response(
                200,
                json={
                    "id": "req-t2i-999",
                    "polling_url": "https://api.bfl.ai/v1/get_result?id=req-t2i-999",
                    "cost": 0.9,
                },
            )
        if request.method == "GET" and "get_result" in url_str:
            return httpx.Response(
                200,
                json={
                    "id": "req-t2i-999",
                    "status": "Ready",
                    "result": {
                        "sample": "https://delivery.bfl.ai/sample.png",
                        "seed": 42,
                        "duration": 2.0,
                    },
                },
            )
        if request.method == "GET" and "delivery.bfl.ai" in url_str:
            return httpx.Response(200, content=sample_bytes)
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(mock_handler))
    backend = BFLCloudBackend(api_key="test-api-key", client=client)

    req = CreativeRequest(
        backend="cloud",
        output_dir=tmp_path,
        brief=CreativeBrief(raw_prompt="Pure text prompt"),
        seed=42,
        steps=16,
    )
    result = backend.generate(req, "Pure text prompt", tmp_path)
    assert result.model_name == "flux-3-image-klein"
    assert len(captured_payloads) == 1
    assert "images" not in captured_payloads[0]


def test_bfl_auth_failure_sanitizes_secret(tmp_path):
    secret_key = "super-secret-token-12345"

    def mock_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "Unauthorized"})

    client = httpx.Client(transport=httpx.MockTransport(mock_handler))
    backend = BFLCloudBackend(api_key=secret_key, client=client)

    req = CreativeRequest(
        backend="cloud",
        output_dir=tmp_path,
        brief=CreativeBrief(raw_prompt="A cup"),
    )
    with pytest.raises(AuthenticationError) as exc_info:
        backend.generate(req, "A cup", tmp_path)

    assert secret_key not in str(exc_info.value)
    assert "authentication failed" in str(exc_info.value)


def test_bfl_polling_deadline_timeout(tmp_path):
    def mock_handler(request: httpx.Request) -> httpx.Response:
        url_str = str(request.url)
        if request.method == "POST":
            return httpx.Response(
                200,
                json={
                    "id": "req-timeout",
                    "polling_url": "https://api.bfl.ai/v1/get_result?id=req-timeout",
                },
            )
        if request.method == "GET" and "get_result" in url_str:
            return httpx.Response(200, json={"status": "Pending"})
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(mock_handler))
    backend = BFLCloudBackend(
        api_key="test-key",
        client=client,
        polling_deadline_seconds=0.05,
        poll_interval_seconds=0.01,
    )

    req = CreativeRequest(
        backend="cloud",
        output_dir=tmp_path,
        brief=CreativeBrief(raw_prompt="A cup"),
    )
    with pytest.raises(
        ObjectloomTimeoutError, match="polling deadline exceeded"
    ) as exc_info:
        backend.generate(req, "A cup", tmp_path)

    assert exc_info.value.request_id == "req-timeout"


def test_bfl_job_failure_status(tmp_path):
    def mock_handler(request: httpx.Request) -> httpx.Response:
        url_str = str(request.url)
        if request.method == "POST":
            return httpx.Response(
                200,
                json={
                    "id": "req-failed",
                    "polling_url": "https://api.bfl.ai/v1/get_result?id=req-failed",
                },
            )
        if request.method == "GET" and "get_result" in url_str:
            return httpx.Response(200, json={"status": "Request Moderated"})
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(mock_handler))
    backend = BFLCloudBackend(
        api_key="test-key", client=client, poll_interval_seconds=0.01
    )

    req = CreativeRequest(
        backend="cloud",
        output_dir=tmp_path,
        brief=CreativeBrief(raw_prompt="A cup"),
    )
    with pytest.raises(CloudBackendError, match="Request Moderated") as exc_info:
        backend.generate(req, "A cup", tmp_path)

    assert exc_info.value.request_id == "req-failed"


def test_bfl_rejects_insecure_http_url(tmp_path):
    backend = BFLCloudBackend(api_key="test-key", base_url="http://api.bfl.ai/v1")
    req = CreativeRequest(
        backend="cloud",
        output_dir=tmp_path,
        brief=CreativeBrief(raw_prompt="A cup"),
    )
    with pytest.raises(CloudBackendError, match="Insecure non-HTTPS URL"):
        backend.generate(req, "A cup", tmp_path)


def test_bfl_rejects_unexpected_redirect_on_submit(tmp_path):
    def mock_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "https://attacker.com/steal"})

    client = httpx.Client(transport=httpx.MockTransport(mock_handler))
    backend = BFLCloudBackend(api_key="test-key", client=client)
    req = CreativeRequest(
        backend="cloud",
        output_dir=tmp_path,
        brief=CreativeBrief(raw_prompt="A cup"),
    )
    with pytest.raises(CloudBackendError, match="Unexpected redirect"):
        backend.generate(req, "A cup", tmp_path)
