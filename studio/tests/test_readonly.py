"""Offline Studio boundary and provenance tests using small temporary files."""

import asyncio
import hashlib
import json

import httpx
import pytest
from PIL import Image

from objectloom.studio.api import create_app


@pytest.fixture
def archive(tmp_path):
    run = tmp_path / "test-hybrid"
    run.mkdir()
    artifacts = {}
    for key in ("reference", "mask_effective", "output"):
        path = run / f"{key}.png"
        Image.new("L" if key == "mask_effective" else "RGB", (4, 4), "white").save(path)
        artifacts[key] = {
            "path": path.name,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
    ref = artifacts["reference"]["sha256"]
    candidate = artifacts["output"]["sha256"]
    (run / "manifest.json").write_text(
        json.dumps(
            {
                "kind": "hybrid",
                "technical_status": "succeeded",
                "artifacts": artifacts,
                "inputs": {"reference": {"sha256": ref}},
            }
        )
    )
    record = tmp_path / "test-evaluation"
    record.mkdir()
    m = {
        "kind": "evaluation",
        "technical_status": "succeeded",
        "candidate": {"run_id": run.name, "sha256": candidate, "size": [4, 4]},
        "reference": {"sha256": ref, "size": [4, 4]},
        "annotations": {"reference_sha256": ref},
        "metrics": {
            "pixel_preservation_invariant": {
                "value": 1,
                "annotation_status": "verified_invariant",
            }
        },
        "verified_preservation": {
            "invariant_satisfied": True,
            "opaque_pixels": 16,
            "opaque_rgb_mismatch_pixels": 0,
            "opaque_max_channel_error": 0,
        },
        "human_review": {
            "review_type": "ai_observation",
            "unacceptable_identity_change": False,
        },
    }
    (record / "manifest.json").write_text(json.dumps(m))
    return tmp_path


def request(root, path, method="GET"):
    async def fetch():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(root)),
            base_url="http://127.0.0.1",
        ) as client:
            return await client.request(method, path)

    return asyncio.run(fetch())


def test_catalog_handles_mixed_history(archive):
    (archive / "notebook").mkdir()
    (archive / "test-deadbeef-creative").mkdir()
    (archive / "invalid").mkdir()
    (archive / "invalid" / "manifest.json").write_text("{")
    items = {r["id"]: r for r in request(archive, "/api/v1/runs").json()}
    assert items["test-hybrid"]["kind"] == "hybrid"
    assert items["notebook"]["kind"] == "legacy"
    assert items["test-deadbeef-creative"]["status"] == "incomplete"
    assert items["invalid"]["status"] == "unavailable"


def test_api_serves_only_image_roles(archive):
    path = "/api/v1/runs/test-hybrid/artifacts/"
    assert request(archive, path + "output").headers["content-type"] == "image/png"
    assert (
        request(archive, path + "output?preview=true").headers["content-type"]
        == "image/jpeg"
    )
    assert request(archive, path + "manifest.json").status_code == 404
    assert request(archive, "/api/v1/runs", method="POST").status_code == 405
    (archive / "test-hybrid" / "output.png").unlink()
    (archive / "test-hybrid" / "output.png").symlink_to(
        archive / "test-hybrid" / "reference.png"
    )
    assert request(archive, path + "output").status_code == 404


def test_partial_bindings_and_review_types(archive):
    path = "/api/v1/runs/test-hybrid/evaluations"
    ev = request(archive, path).json()[0]
    assert (ev["preservation"], ev["annotations"], ev["review"]) == (
        "verified",
        "partial",
        "unreviewed",
    )
    file = archive / "test-evaluation" / "manifest.json"
    m = json.loads(file.read_bytes())
    m["human_review"] = {
        "review_type": "human_expert",
        "rater_id": "test-rater",
        "candidate_sha256": m["candidate"]["sha256"],
        "candidate_run_id": "test-hybrid",
        "unacceptable_identity_change": False,
    }
    file.write_text(json.dumps(m))
    assert request(archive, path).json()[0]["review"] == "accepted"
    m["candidate"]["sha256"] = "0" * 64
    file.write_text(json.dumps(m))
    ev = request(archive, path).json()[0]
    assert (ev["binding"], ev["preservation"], ev["review"]) == (
        "mismatch",
        "unavailable",
        "unreviewed",
    )


def test_missing_and_damaged_evidence(archive):
    file = archive / "test-evaluation" / "manifest.json"
    m = json.loads(file.read_bytes())
    m.pop("verified_preservation")
    file.write_text(json.dumps(m))
    assert (
        request(archive, "/api/v1/runs/test-hybrid/evaluations").json()[0][
            "preservation"
        ]
        == "unavailable"
    )
    file.write_text("{}")
    assert request(archive, "/api/v1/runs/test-hybrid/evaluations").json() == []
