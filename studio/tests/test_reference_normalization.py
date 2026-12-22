"""Offline M6.1.1 high-resolution upload normalization and provenance tests."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from PIL import Image, ImageCms

from objectloom.studio import uploads as uploads_module
from objectloom.studio.api import create_app
from objectloom.studio.uploads import UploadStore

PLUGIN = Path(__file__).parent / "fake_worker_plugin.py"


def call(
    app,
    method: str,
    path: str,
    *,
    json_body=None,
    content=None,
    headers=None,
    params=None,
):
    async def fetch():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as client:
            return await client.request(
                method,
                path,
                json=json_body,
                content=content,
                headers=headers,
                params=params,
            )

    return asyncio.run(fetch())


@pytest.fixture
def app_factory(tmp_path):
    created = []

    def factory(*, allow_cloud: bool = False):
        runs = tmp_path / "runs"
        runs.mkdir(exist_ok=True)
        app = create_app(
            runs,
            worker_plugin=PLUGIN,
            state_root=tmp_path / "state",
            allow_cloud=allow_cloud,
            job_timeout_seconds=20.0,
            max_queue=4,
        )
        created.append(app)
        return app

    yield factory
    for app in created:
        try:
            app.state.collections.close()
        finally:
            app.state.supervisor.close()


def upload(app, kind: str, filename: str, data: bytes):
    return call(
        app,
        "POST",
        "/api/v1/uploads",
        params={"kind": kind, "filename": filename},
        content=data,
        headers={"Content-Type": "application/octet-stream"},
    )


def wait_job(app, job_id: str, timeout: float = 20.0):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        response = call(app, "GET", f"/api/v1/jobs/{job_id}")
        assert response.status_code == 200
        last = response.json()
        if last["status"] in ("succeeded", "failed", "cancelled"):
            return last
        time.sleep(0.05)
    raise AssertionError(f"job did not finish: {last}")


def wait_collection(app, collection_id: str, timeout: float = 25.0):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        response = call(app, "GET", f"/api/v1/collections/{collection_id}")
        assert response.status_code == 200
        last = response.json()
        if last["status"] in ("succeeded", "partial", "failed", "cancelled"):
            return last
        time.sleep(0.05)
    raise AssertionError(f"collection did not finish: {last}")


def jpeg_bytes(
    width: int, height: int, *, orientation: int | None = None, icc: bool = False
):
    buf = BytesIO()
    image = Image.new("RGB", (width, height), (180, 140, 110))
    if width > 4 and height > 4:
        image.putpixel((0, 0), (20, 40, 60))
    kwargs = {"format": "JPEG", "quality": 72}
    exif = Image.Exif()
    if orientation is not None:
        exif[0x0112] = orientation
        kwargs["exif"] = exif
    if icc:
        profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        kwargs["icc_profile"] = profile
    image.save(buf, **kwargs)
    return buf.getvalue()


def test_high_res_reference_normalized_original_preserved_and_plan_records_provenance(
    app_factory, tmp_path
):
    app = app_factory()
    # 30 MP source is larger than the 12 MP working limit but below the 64 MP
    # decoded-pixel safety ceiling. Keeping test data smaller than the private
    # 50 MP originals still exercises the same resizing branch.
    original = jpeg_bytes(5000, 6000, icc=True)
    response = upload(app, "reference", "high-res-phone.jpg", original)
    assert response.status_code == 201, response.text
    info = response.json()
    assert info["display_name"] == "high-res-phone.jpg"
    assert info["original_width"] == 5000 and info["original_height"] == 6000
    assert info["normalized_width"] * info["normalized_height"] <= 12_000_000
    assert max(info["normalized_width"], info["normalized_height"]) <= 4096
    assert (
        abs(
            info["normalized_width"] / info["normalized_height"]
            - info["original_width"] / info["original_height"]
        )
        < 0.01
    )
    assert info["original_sha256"] == hashlib.sha256(original).hexdigest()
    assert info["sha256"] == info["original_sha256"]
    assert info["normalized_sha256"] != info["original_sha256"]
    assert info["normalization"]["applied"] is True
    assert info["normalization"]["resized"] is True
    assert info["normalization"]["resampling"] == "LANCZOS"
    assert info["normalization"]["color_policy"] == "embedded_icc_converted_to_srgb"
    assert info["normalization"]["max_source_pixels"] == 64_000_000
    assert info["normalization"]["max_working_pixels"] == 12_000_000
    assert info["normalization"]["max_dimension"] == 4096
    assert info["normalized_media_type"] == "image/png"
    assert info["normalized_display_name"] == "high-res-phone_normalized.png"

    # Original bytes remain unchanged locally.
    store = app.state.uploads
    original_path = store.original_path(info["id"])
    working_path, media_type = store.serve_path(info["id"])
    assert original_path.read_bytes() == original
    assert working_path != original_path
    assert media_type == "image/png"
    assert (
        hashlib.sha256(working_path.read_bytes()).hexdigest()
        == info["normalized_sha256"]
    )
    with Image.open(working_path) as normalized:
        assert normalized.size == (
            info["normalized_width"],
            info["normalized_height"],
        )
        assert normalized.mode == "RGB"
        assert not normalized.info.get("icc_profile")
        assert not normalized.getexif().get(0x0112)
    served = call(app, "GET", f"/api/v1/uploads/{info['id']}")
    assert served.status_code == 200
    assert served.headers["content-type"] == "image/png"

    plan_body = {
        "reference_upload_id": info["id"],
        "scene": {"scene_id": "quiet-gallery", "mode": "style_consistent"},
        "methods": [{"method_id": "creative_local", "candidate_count": 1}],
        "advanced": {
            "seed": 42,
            "steps": 2,
            "width": 128,
            "height": 160,
            "quantization": "q8",
        },
    }
    plan_response = call(app, "POST", "/api/v1/collections/plan", json_body=plan_body)
    assert plan_response.status_code == 200, plan_response.text
    plan = plan_response.json()
    ref = plan["reference"]
    assert ref["width"] == info["normalized_width"]
    assert ref["height"] == info["normalized_height"]
    assert ref["original_width"] == 5000 and ref["original_height"] == 6000
    assert ref["sha256"] == info["normalized_sha256"] != info["original_sha256"]
    assert ref["original_sha256"] == info["original_sha256"]
    assert ref["normalization"]["normalized_width"] == info["normalized_width"]
    assert any(
        "exact-pixel preservation checks are relative to the normalized working reference"
        in warning
        for warning in plan["warnings"]
    )

    plan_body["expected_plan_hash"] = plan["plan_hash"]
    created = call(app, "POST", "/api/v1/collections", json_body=plan_body)
    assert created.status_code == 201, created.text
    final = wait_collection(app, created.json()["id"])
    assert final["status"] == "succeeded"
    candidate = final["candidates"][0]
    assert candidate["status"] == "succeeded"
    manifest_path = (
        Path(app.state.supervisor.runs_root) / candidate["run_id"] / "manifest.json"
    )
    manifest = json.loads(manifest_path.read_text())
    assert manifest["inputs"]["reference"]["sha256"] == info["normalized_sha256"]
    assert manifest["inputs"]["reference"]["normalized_size"] == [
        info["normalized_width"],
        info["normalized_height"],
    ]
    assert manifest["artifacts"]["reference"]["sha256"] == info["normalized_sha256"]
    assert (
        manifest["inputs"]["reference"]["file_name"] == "high-res-phone_normalized.png"
    )


def test_exif_orientation_icc_aspect_and_no_unnecessary_upscale(tmp_path):
    store = UploadStore(tmp_path)
    oriented = jpeg_bytes(400, 300, orientation=6, icc=True)
    info = store.save("reference", "oriented-phone.jpg", oriented)
    assert info.original_width == 400 and info.original_height == 300
    assert info.normalized_width == 300 and info.normalized_height == 400
    assert info.normalization.exif_transposed is True
    assert info.normalization.exif_orientation == 6
    assert info.normalization.resized is False
    assert info.normalization.color_policy == "embedded_icc_converted_to_srgb"
    assert info.normalization.applied is True
    assert info.original_sha256 == hashlib.sha256(oriented).hexdigest()
    working_path, media_type = store.serve_path(info.id)
    assert media_type == "image/png"
    with Image.open(working_path) as working:
        assert working.size == (300, 400)
        assert not working.getexif().get(0x0112)
    assert store.original_path(info.id).read_bytes() == oriented

    # Already-compliant small image is not upscaled and keeps byte-identical working copy.
    small_buf = BytesIO()
    Image.new("RGB", (96, 128), (90, 100, 110)).save(small_buf, format="PNG")
    small = small_buf.getvalue()
    small_info = store.save("reference", "small.png", small)
    assert small_info.normalization.applied is False
    assert small_info.normalization.resized is False
    assert small_info.normalized_width == 96 and small_info.normalized_height == 128
    assert small_info.original_sha256 == small_info.normalized_sha256
    assert store.original_path(small_info.id).read_bytes() == small
    assert store.serve_path(small_info.id)[0].read_bytes() == small


def test_panorama_max_dimension_and_source_safety_limits(tmp_path, monkeypatch):
    store = UploadStore(tmp_path)
    buf = BytesIO()
    Image.new("RGB", (5000, 1000), (130, 140, 120)).save(buf, format="PNG")
    info = store.save("reference", "panorama.png", buf.getvalue())
    assert max(info.normalized_width, info.normalized_height) == 4096
    assert info.normalized_width * info.normalized_height <= 12_000_000
    assert info.normalization.resized is True
    assert abs(info.normalized_width / info.normalized_height - 5.0) < 0.02

    monkeypatch.setattr(uploads_module, "MAX_SOURCE_IMAGE_PIXELS", 1000)
    with pytest.raises(Exception) as exc:
        store.save("reference", "too-many-pixels.png", buf.getvalue())
    assert "decoded-pixel safety limit" in str(exc.value)
    assert Image.MAX_IMAGE_PIXELS is not None


def test_normalized_reference_is_used_for_exact_pixel_claims(app_factory, monkeypatch):
    monkeypatch.setattr(uploads_module, "MAX_IMAGE_PIXELS", 1000)
    app = app_factory()
    ref_png = BytesIO()
    Image.new("RGB", (64, 64), (200, 180, 160)).save(ref_png, format="PNG")
    ref_response = upload(app, "reference", "ref.png", ref_png.getvalue())
    assert ref_response.status_code == 201
    ref = ref_response.json()
    assert ref["original_width"] == 64 and ref["normalized_width"] < 64
    bg_response = upload(app, "background", "bg.png", ref_png.getvalue())
    assert bg_response.status_code == 201
    bg = bg_response.json()
    response = call(
        app,
        "POST",
        "/api/v1/generations",
        json_body={
            "mode": "fidelity",
            "reference_upload_ids": [ref["id"]],
            "background_upload_id": bg["id"],
        },
    )
    assert response.status_code == 201, response.text
    job = wait_job(app, response.json()["id"])
    assert job["status"] == "succeeded", job
    manifest = json.loads(
        (
            Path(app.state.supervisor.runs_root) / job["run_id"] / "manifest.json"
        ).read_text()
    )
    assert manifest["inputs"]["reference"]["sha256"] == ref["normalized_sha256"]
    assert manifest["inputs"]["reference"]["normalized_size"] == [
        ref["normalized_width"],
        ref["normalized_height"],
    ]
    assert manifest["preservation"]["invariant_satisfied"] is True
    assert manifest["preservation"]["opaque_rgb_mismatch_pixels"] == 0


def test_cloud_reference_transfer_requires_authorization_and_uses_normalized_copy(
    app_factory, monkeypatch
):
    monkeypatch.setenv("BFL_API_KEY", "fixture-cloud-key")
    monkeypatch.setattr(uploads_module, "MAX_IMAGE_PIXELS", 1000)
    app = app_factory(allow_cloud=True)
    original = jpeg_bytes(64, 80)
    response = upload(app, "reference", "phone.jpg", original)
    assert response.status_code == 201
    info = response.json()
    assert info["normalized_sha256"] != info["original_sha256"]
    body = {
        "reference_upload_id": info["id"],
        "scene": {"scene_id": "quiet-gallery", "mode": "style_consistent"},
        "methods": [{"method_id": "creative_cloud", "candidate_count": 1}],
        "advanced": {
            "seed": 42,
            "steps": 2,
            "width": 64,
            "height": 64,
            "quantization": "q8",
        },
    }
    plan_response = call(app, "POST", "/api/v1/collections/plan", json_body=body)
    assert plan_response.status_code == 200, plan_response.text
    plan = plan_response.json()
    assert plan["cloud_authorization_required"] is True
    assert plan["reference_transfer_required"] is True
    no_auth = call(app, "POST", "/api/v1/collections", json_body=body)
    assert no_auth.status_code == 400
    assert no_auth.json()["detail"]["code"] == "cost_authorization_required"
    no_transfer = {
        **body,
        "cloud_cost_authorization": {
            "provider": "bfl",
            "acknowledged": True,
            "max_authorized_usd": 0.009,
            "reference_transfer_acknowledged": False,
        },
    }
    missing_transfer = call(app, "POST", "/api/v1/collections", json_body=no_transfer)
    assert missing_transfer.status_code == 400
    assert (
        missing_transfer.json()["detail"]["code"]
        == "reference_transfer_not_acknowledged"
    )
    authorized = {
        **body,
        "expected_plan_hash": plan["plan_hash"],
        "cloud_cost_authorization": {
            "provider": "bfl",
            "acknowledged": True,
            "max_authorized_usd": 0.009,
            "reference_transfer_acknowledged": True,
        },
    }
    created = call(app, "POST", "/api/v1/collections", json_body=authorized)
    assert created.status_code == 201, created.text
    final = wait_collection(app, created.json()["id"])
    assert final["status"] == "succeeded", final
    run_id = final["candidates"][0]["run_id"]
    manifest = json.loads(
        (Path(app.state.supervisor.runs_root) / run_id / "manifest.json").read_text()
    )
    assert manifest["inputs"]["reference"]["sha256"] == info["normalized_sha256"]
    assert manifest["artifacts"]["reference"]["sha256"] == info["normalized_sha256"]
    assert manifest["backend"]["metadata"]["reference_count"] == 1


@pytest.mark.skipif(
    not os.environ.get("OBJECTLOOM_PRIVATE_POTTERY_DIR"),
    reason="set OBJECTLOOM_PRIVATE_POTTERY_DIR to run private 50 MP smartphone photo check",
)
def test_private_pottery_high_resolution_smartphone_originals(tmp_path):
    private_dir = Path(os.environ["OBJECTLOOM_PRIVATE_POTTERY_DIR"])
    files = sorted(private_dir.glob("*.jpg"))
    assert files, "no private JPEG originals found"
    store = UploadStore(tmp_path)
    for path in files:
        raw = path.read_bytes()
        info = store.save("reference", path.name, raw)
        assert info.original_width == 6144 and info.original_height == 8160
        assert info.normalized_width * info.normalized_height <= 12_000_000
        assert max(info.normalized_width, info.normalized_height) <= 4096
        assert (
            abs(
                info.normalized_width / info.normalized_height
                - info.original_width / info.original_height
            )
            < 0.01
        )
        assert info.original_sha256 == hashlib.sha256(raw).hexdigest()
        assert info.normalization.applied is True
        assert info.normalization.resized is True
        assert info.normalization.resampling == "LANCZOS"
        assert info.normalization.color_policy == "embedded_icc_converted_to_srgb"
        assert store.original_path(info.id).read_bytes() == raw
        assert hashlib.sha256(
            store.serve_path(info.id)[0].read_bytes()
        ).hexdigest() == (info.normalized_sha256)
