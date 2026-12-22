"""M6.2 native FLUX 3.1 Image Quality cloud adapter tests (mocked provider)."""

from __future__ import annotations

import io
import json
import struct
import zlib
from pathlib import Path

import httpx
import pytest
from PIL import Image

from objectloom.backends.bfl_flux31 import (
    STATE_FILE_NAME,
    BFLFlux31QualityBackend,
    flux31_quality_pricing,
    validate_bfl_polling_url,
)
from objectloom.contracts import (
    AuthenticationError,
    CloudBackendError,
    CreativeBrief,
    CreativeRequest,
    ObjectloomTimeoutError,
    UnsupportedParameterError,
)
from objectloom.creative_pipeline import run_creative


def _png_with_c2pa(width: int = 768, height: int = 1024) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), (120, 140, 160)).save(buf, format="PNG")
    base = buf.getvalue()
    # Insert a synthetic Content Credentials-like PNG chunk before IEND.
    chunk_type = b"caBX"
    payload = b'{"c2pa":"synthetic-test-manifest"}'
    chunk = (
        struct.pack(">I", len(payload))
        + chunk_type
        + payload
        + struct.pack(">I", zlib.crc32(chunk_type + payload) & 0xFFFFFFFF)
    )
    iend = base.rfind(b"IEND") - 4
    return base[:iend] + chunk + base[iend:]


def _request(tmp_path: Path, **overrides) -> CreativeRequest:
    ref = tmp_path / "reference.png"
    if not ref.exists():
        ref.write_bytes(_png_with_c2pa(64, 64).replace(b"caBX", b"tEXt"))
    defaults = {
        "backend": "cloud",
        "output_dir": tmp_path / "runs",
        "brief": CreativeBrief(raw_prompt="Editorial scene on warm limestone"),
        "reference": ref,
        "model": "flux-3.1-image",
        "seed": 999,
        "steps": 99,
        "width": 1000,
        "height": 1300,
    }
    defaults.update(overrides)
    return CreativeRequest(**defaults)


def test_flux31_capabilities_and_pricing_tiers():
    backend = BFLFlux31QualityBackend(api_key="test-key")
    caps = backend.get_capabilities()
    assert caps.supported_models == ("flux-3.1-image",)
    assert caps.supports_reference_edit is True
    assert caps.supports_text_to_image is False
    model_cap = caps.model_capabilities[0]
    assert model_cap.modes == ("creative",)
    assert model_cap.operations == ("reference_edit",)
    assert model_cap.supports_seed is False
    assert model_cap.supports_steps is False
    assert model_cap.supports_guidance is False
    assert model_cap.supports_mask is False
    assert model_cap.dimension_multiple_of is None
    assert flux31_quality_pricing(768, 1024)["tier"] == "1K"
    assert flux31_quality_pricing(768, 1024)["list_usd"] == 0.03
    assert flux31_quality_pricing(1000, 1300)["tier"] == "1.5K"
    assert flux31_quality_pricing(1000, 1300)["list_usd"] == 0.042
    assert flux31_quality_pricing(2048, 2048)["tier"] == "2K"


def test_flux31_parameter_validation(tmp_path):
    backend = BFLFlux31QualityBackend(api_key="test-key")
    with pytest.raises(UnsupportedParameterError, match="at least one reference"):
        backend.generate(
            _request(tmp_path, reference=None, references=()), "x", tmp_path
        )
    with pytest.raises(UnsupportedParameterError, match="quantization"):
        backend.generate(_request(tmp_path, quantization="q8"), "x", tmp_path)
    with pytest.raises(UnsupportedParameterError, match="only model"):
        backend.generate(_request(tmp_path, model="flux-3-image-klein"), "x", tmp_path)
    with pytest.raises(UnsupportedParameterError, match=">= 177"):
        backend.generate(_request(tmp_path, width=176, height=1024), "x", tmp_path)
    with pytest.raises(UnsupportedParameterError, match="output area"):
        backend.generate(_request(tmp_path, width=177, height=177), "x", tmp_path)
    with pytest.raises(UnsupportedParameterError, match="aspect ratio"):
        backend.generate(_request(tmp_path, width=4096, height=177), "x", tmp_path)
    with pytest.raises(AuthenticationError, match="API key"):
        BFLFlux31QualityBackend(api_key=None).generate(
            _request(tmp_path), "x", tmp_path
        )


def test_flux31_success_preserves_payload_bytes_credentials_and_provenance(tmp_path):
    output_bytes = _png_with_c2pa(1000, 1300)
    posts = []
    poll_count = {"n": 0}
    run_dir = tmp_path / "run"
    run_dir.mkdir()

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if request.method == "POST":
            assert url == "https://api.bfl.ai/v1/flux-3.1-image"
            assert request.headers.get("x-key") == "test-secret-key"
            # Intent must be durably written before the billable network call.
            intent = json.loads((run_dir / STATE_FILE_NAME).read_text())
            assert intent["status"] == "submitting"
            assert intent["submission"] is None
            body = json.loads(request.read())
            posts.append(body)
            return httpx.Response(
                200,
                json={
                    "id": "req-flux31-1",
                    "polling_url": "https://api.us10.bfl.ai/v1/task/req-flux31-1",
                    "cost": 3.15,
                    "input_mp": 0.75,
                    "output_mp": 1.24,
                },
            )
        if request.method == "GET" and "api.us10.bfl.ai" in url:
            assert request.headers.get("x-key") == "test-secret-key"
            # Validated submission response must be persisted before polling.
            if poll_count["n"] == 0:
                persisted = json.loads((run_dir / STATE_FILE_NAME).read_text())
                assert persisted["status"] == "submitted"
                assert persisted["submission"]["polling_url"] == url
            poll_count["n"] += 1
            if poll_count["n"] == 1:
                return httpx.Response(200, json={"status": "Pending"})
            if poll_count["n"] == 2:
                return httpx.Response(200, json={"status": "Reasoning"})
            if poll_count["n"] == 3:
                return httpx.Response(200, json={"status": "Generating"})
            return httpx.Response(
                200,
                json={
                    "status": "Ready",
                    "result": {
                        "sample": "https://delivery.us10.bfl.ai/signed/temporary?token=secret",
                        "duration": 4.2,
                        "seed": 123456,
                        "upsampled_prompt": "Provider-upsampled scene",
                    },
                },
            )
        if request.method == "GET" and "delivery.us10.bfl.ai" in url:
            assert "x-key" not in request.headers
            return httpx.Response(200, content=output_bytes)
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    backend = BFLFlux31QualityBackend(
        api_key="test-secret-key",
        client=client,
        poll_interval_seconds=0.001,
    )
    prompt = "Editorial scene on warm limestone"
    result = backend.generate(_request(tmp_path), prompt, run_dir)

    assert result.model_name == "flux-3.1-image"
    assert result.original_bytes == output_bytes
    assert result.original_format == "PNG"
    assert result.image.size == (1000, 1300)
    assert len(posts) == 1
    payload = posts[0]
    assert set(payload) == {
        "prompt",
        "images",
        "width",
        "height",
        "mode",
        "output_format",
        "grounding",
    }
    assert "seed" not in payload
    assert "steps" not in payload
    assert "guidance" not in payload
    assert payload["mode"] == "quality"
    assert payload["output_format"] == "png"
    assert payload["grounding"] == "off"
    assert payload["width"] == 1000 and payload["height"] == 1300
    assert len(payload["images"]) == 1

    meta = result.metadata
    assert meta["adapter"] == "bfl-flux31-quality"
    assert meta["backend"] == "bfl-api"
    assert meta["request_id"] == "req-flux31-1"
    assert meta["polling_host"] == "api.us10.bfl.ai"
    assert meta["sample_host"] == "delivery.us10.bfl.ai"
    assert meta["effective_seed"] is None
    assert meta["effective_steps"] is None
    assert meta["omitted_unsupported_controls"] == ["seed", "steps", "guidance"]
    assert meta["requested_parameters"]["seed"] == 999
    assert meta["requested_parameters"]["steps"] == 99
    assert meta["effective_parameters"]["seed_sent"] is False
    assert meta["effective_parameters"]["steps_sent"] is False
    assert meta["effective_parameters"]["guidance_sent"] is False
    assert meta["content_credentials"]["provider_original_bytes_preserved"] is True
    assert meta["content_credentials"]["content_credentials_marker_present"] is True
    assert meta["content_credentials"]["inspection_level"] == (
        "structural_png_chunk_presence_only"
    )
    assert meta["content_credentials"]["cryptographic_validation_performed"] is False
    assert "caBX" in meta["content_credentials"]["chunk_types"]
    assert meta["submission_state"]["polling_url_persisted_before_polling"] is True
    assert meta["submission_state"]["polling_url_excluded_from_manifest"] is True
    assert meta["submission_state"]["provider_exactly_once_guarantee"] is False
    assert meta["lineage"]["reference_count"] == 1
    assert meta["lineage"]["provider_request_id"] == "req-flux31-1"
    serialized = json.dumps(meta)
    assert "temporary?token=secret" not in serialized
    assert "api.us10.bfl.ai/v1/task" not in serialized
    assert "test-secret-key" not in serialized
    assert result.cost["status"] == "measured"
    assert result.cost["provider_credits"] == 3.15
    assert result.cost["direct_api_cost_usd"] == 0.0315
    assert result.cost["pricing_tier"] == "1.5K"

    state_path = run_dir / STATE_FILE_NAME
    assert state_path.is_file()
    assert (state_path.stat().st_mode & 0o777) == 0o600
    state = json.loads(state_path.read_text())
    assert state["status"] == "ready"
    assert state["submission"]["polling_host"] == "api.us10.bfl.ai"
    assert "test-secret-key" not in state_path.read_text()
    assert (
        state["output_sha256"] == meta["content_credentials"]["original_bytes_sha256"]
    )


def test_creative_pipeline_preserves_provider_original_bytes(tmp_path):
    output_bytes = _png_with_c2pa(768, 1024)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(
                200,
                json={
                    "id": "req-pipe-1",
                    "polling_url": "https://api.bfl.ai/v1/task/req-pipe-1",
                    "cost": 2.25,
                },
            )
        if "api.bfl.ai" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "status": "Ready",
                    "result": {
                        "sample": "https://delivery.bfl.ai/signed/image.png?sig=hidden",
                        "duration": 2.1,
                        "seed": 7,
                    },
                },
            )
        if "delivery.bfl.ai" in str(request.url):
            return httpx.Response(200, content=output_bytes)
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    backend = BFLFlux31QualityBackend(api_key="test-key", client=client)
    ref = tmp_path / "ref.png"
    ref.write_bytes(_png_with_c2pa(64, 64).replace(b"caBX", b"tEXt"))
    req = CreativeRequest(
        backend="cloud",
        output_dir=tmp_path / "runs",
        brief=CreativeBrief(raw_prompt="Reference edit scene"),
        reference=ref,
        model="flux-3.1-image",
        seed=42,
        steps=16,
        width=768,
        height=1024,
    )
    result = run_creative(req, backend=backend)
    assert result.output_path.read_bytes() == output_bytes
    manifest = json.loads(result.manifest_path.read_text())
    assert (
        manifest["artifacts"]["output"]["sha256"]
        == __import__("hashlib").sha256(output_bytes).hexdigest()
    )
    assert manifest["artifacts"]["output"]["provider_original_bytes_preserved"] is True
    assert manifest["backend"]["seed"] is None
    assert manifest["backend"]["steps"] is None
    assert manifest["backend"]["requested_seed"] == 42
    assert manifest["backend"]["requested_steps"] == 16
    assert manifest["requested_parameters"]["seed"] == 42
    assert manifest["effective_parameters"]["seed_sent"] is False
    assert manifest["lineage"]["provider_request_id"] == "req-pipe-1"
    assert "sig=hidden" not in result.manifest_path.read_text()
    assert "test-key" not in result.manifest_path.read_text()


def test_restart_resumes_persisted_polling_without_duplicate_post(tmp_path):
    output_bytes = _png_with_c2pa(768, 1024)
    posts = {"n": 0}
    ready = {"value": False}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            posts["n"] += 1
            return httpx.Response(
                200,
                json={
                    "id": "req-restart-1",
                    "polling_url": "https://api.bfl.ai/v1/task/req-restart-1",
                    "cost": 2.25,
                },
            )
        if "api.bfl.ai" in str(request.url):
            if not ready["value"]:
                return httpx.Response(200, json={"status": "Pending"})
            return httpx.Response(
                200,
                json={
                    "status": "Ready",
                    "result": {
                        "sample": "https://delivery.bfl.ai/image.png",
                        "duration": 2.0,
                    },
                },
            )
        if "delivery.bfl.ai" in str(request.url):
            return httpx.Response(200, content=output_bytes)
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    first = BFLFlux31QualityBackend(
        api_key="test-key",
        client=client,
        poll_interval_seconds=0.001,
        polling_deadline_seconds=0.02,
    )
    with pytest.raises(ObjectloomTimeoutError, match="polling deadline"):
        first.generate(_request(tmp_path), "prompt", run_dir)
    assert posts["n"] == 1
    state = json.loads((run_dir / STATE_FILE_NAME).read_text())
    assert state["status"] == "submitted"
    assert state["submission"]["polling_url"] == (
        "https://api.bfl.ai/v1/task/req-restart-1"
    )

    ready["value"] = True
    second = BFLFlux31QualityBackend(
        api_key="test-key",
        client=client,
        poll_interval_seconds=0.001,
        polling_deadline_seconds=2.0,
    )
    result = second.generate(_request(tmp_path), "prompt", run_dir)
    assert posts["n"] == 1
    assert result.original_bytes == output_bytes
    assert result.metadata["request_id"] == "req-restart-1"
    assert json.loads((run_dir / STATE_FILE_NAME).read_text())["status"] == "ready"


def test_transport_failure_never_resubmits_and_persists_uncertain_state(tmp_path):
    posts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            posts["n"] += 1
            raise httpx.ReadTimeout("timed out after potentially sending")
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    backend = BFLFlux31QualityBackend(api_key="test-key", client=client)
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    with pytest.raises(ObjectloomTimeoutError):
        backend.generate(_request(tmp_path), "prompt", run_dir)
    state = json.loads((run_dir / STATE_FILE_NAME).read_text())
    assert state["status"] == "submission_uncertain"
    assert state["submission"] is None

    with pytest.raises(CloudBackendError, match="refusing an automatic duplicate"):
        backend.generate(_request(tmp_path), "prompt", run_dir)
    assert posts["n"] == 1


def test_untrusted_polling_url_is_persisted_as_unpollable_and_not_retried(tmp_path):
    posts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            posts["n"] += 1
            return httpx.Response(
                200,
                json={
                    "id": "req-bad-poll",
                    "polling_url": "https://attacker.example/poll",
                    "cost": 2.25,
                },
            )
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    backend = BFLFlux31QualityBackend(api_key="test-key", client=client)
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    with pytest.raises(CloudBackendError, match="untrusted polling URL") as exc_info:
        backend.generate(_request(tmp_path), "prompt", run_dir)
    assert exc_info.value.request_id == "req-bad-poll"
    state = json.loads((run_dir / STATE_FILE_NAME).read_text())
    assert state["status"] == "unpollable"
    assert state["submission"]["polling_url"] is None
    with pytest.raises(CloudBackendError, match="refusing an automatic duplicate"):
        backend.generate(_request(tmp_path), "prompt", run_dir)
    assert posts["n"] == 1


def test_polling_url_validation_and_mismatched_resume_request(tmp_path):
    assert validate_bfl_polling_url("https://api.us10.bfl.ai/v1/task/x")
    for bad in (
        "http://api.bfl.ai/v1/task/x",
        "https://evilbfl.ai/v1/task/x",
        "https://api.bfl.ai.evil.example/v1/task/x",
        "https://user:pw@api.bfl.ai/v1/task/x",
        "https://api.bfl.ai:8443/v1/task/x",
    ):
        with pytest.raises(CloudBackendError):
            validate_bfl_polling_url(bad)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(
                200,
                json={
                    "id": "req-1",
                    "polling_url": "https://api.bfl.ai/v1/task/req-1",
                },
            )
        return httpx.Response(200, json={"status": "Pending"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / STATE_FILE_NAME).write_text(
        json.dumps(
            {
                "schema": "objectloom.provider_submission.v1",
                "status": "submitted",
                "request_fingerprint": "f" * 64,
                "submission": {
                    "id": "other",
                    "polling_url": "https://api.bfl.ai/v1/task/other",
                },
            }
        )
    )
    backend = BFLFlux31QualityBackend(api_key="test-key", client=client)
    with pytest.raises(CloudBackendError, match="different request"):
        backend.generate(_request(tmp_path), "prompt", run_dir)


def test_terminal_provider_status_fails_without_second_submission(tmp_path):
    posts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            posts["n"] += 1
            return httpx.Response(
                200,
                json={
                    "id": "req-moderated",
                    "polling_url": "https://api.bfl.ai/v1/task/req-moderated",
                    "cost": 2.25,
                },
            )
        if "api.bfl.ai" in str(request.url):
            return httpx.Response(200, json={"status": "Request Moderated"})
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    backend = BFLFlux31QualityBackend(api_key="test-key", client=client)
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    with pytest.raises(CloudBackendError, match="Request Moderated") as exc_info:
        backend.generate(_request(tmp_path), "prompt", run_dir)
    assert exc_info.value.request_id == "req-moderated"
    assert posts["n"] == 1
    state = json.loads((run_dir / STATE_FILE_NAME).read_text())
    assert state["status"] == "submitted"
    assert state["last_provider_status"] == "Request Moderated"
    with pytest.raises(CloudBackendError, match="Request Moderated"):
        backend.generate(_request(tmp_path), "prompt", run_dir)
    assert posts["n"] == 1


def test_submit_base_url_must_be_official_bfl_host(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    backend = BFLFlux31QualityBackend(
        api_key="test-key",
        base_url="https://api.example.com/v1",
        client=client,
    )
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    with pytest.raises(CloudBackendError, match="trusted official BFL API host"):
        backend.generate(_request(tmp_path), "prompt", run_dir)
    state = json.loads((run_dir / STATE_FILE_NAME).read_text())
    assert state["status"] == "submitting"


def test_result_download_rejects_redirects_and_untrusted_ports(tmp_path):
    output_bytes = _png_with_c2pa(768, 1024)
    posts = {"n": 0}
    downloads = {"n": 0}
    sample_url = {"value": "https://delivery.bfl.ai/signed/image.png?sig=hidden"}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            posts["n"] += 1
            return httpx.Response(
                200,
                json={
                    "id": "req-download-check",
                    "polling_url": "https://api.bfl.ai/v1/task/req-download-check",
                    "cost": 3.0,
                },
            )
        if request.url.host == "api.bfl.ai":
            return httpx.Response(
                200,
                json={
                    "status": "Ready",
                    "result": {"sample": sample_url["value"], "duration": 1.0},
                },
            )
        downloads["n"] += 1
        if request.url.host == "delivery.bfl.ai":
            return httpx.Response(
                302,
                headers={"Location": "https://attacker.example/stolen"},
            )
        return httpx.Response(200, content=output_bytes)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    backend = BFLFlux31QualityBackend(api_key="test-key", client=client)
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    with pytest.raises(
        CloudBackendError, match="Unexpected redirect on result download"
    ):
        backend.generate(_request(tmp_path), "prompt", run_dir)
    assert posts["n"] == 1
    assert downloads["n"] == 1
    state = json.loads((run_dir / STATE_FILE_NAME).read_text())
    assert state["status"] == "submitted"
    assert "sig=hidden" not in json.dumps(state)

    sample_url["value"] = "https://delivery.bfl.ai:8443/signed/image.png"
    with pytest.raises(CloudBackendError, match="unsupported port"):
        backend.generate(_request(tmp_path), "prompt", run_dir)
    assert posts["n"] == 1


def test_submission_auth_failure_is_persisted_as_uncertain_without_resubmission(
    tmp_path,
):
    posts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        posts["n"] += 1
        return httpx.Response(401, json={"detail": "invalid key"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    backend = BFLFlux31QualityBackend(api_key="bad-key", client=client)
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    with pytest.raises(AuthenticationError):
        backend.generate(_request(tmp_path), "prompt", run_dir)
    state = json.loads((run_dir / STATE_FILE_NAME).read_text())
    assert state["status"] == "submission_uncertain"
    assert state["last_error"] == "submission_authentication_error"
    with pytest.raises(CloudBackendError, match="refusing an automatic duplicate"):
        backend.generate(_request(tmp_path), "prompt", run_dir)
    assert posts["n"] == 1
