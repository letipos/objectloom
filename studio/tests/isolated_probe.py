"""TEST FIXTURE ONLY — child-process probe for the credential-isolation tests.

Runs in a clean interpreter so that import-time side effects (such as an implicit
``.env`` load) are observable. It receives only synthetic values and reports
booleans exclusively: no credential value is ever printed.

Usage: isolated_probe.py SCENARIO PROJECT_DIR PLUGIN DECOY_KEY
Scenarios: ``import`` (imports only) and ``job`` (imports plus fixture jobs).
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from io import BytesIO
from pathlib import Path

CLOUD_OPT_IN = "OBJECTLOOM_STUDIO_ALLOW_CLOUD"


def _png() -> bytes:
    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (64, 64), (180, 180, 180)).save(buf, format="PNG")
    return buf.getvalue()


def _call(app, method, path, *, json_body=None, params=None, content=None):
    import httpx

    async def fetch():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as client:
            return await client.request(
                method, path, json=json_body, params=params, content=content
            )

    return asyncio.run(fetch())


def _wait(app, job_id, timeout=30.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = _call(app, "GET", f"/api/v1/jobs/{job_id}").json()
        if job["status"] in ("succeeded", "failed", "cancelled"):
            return job
        time.sleep(0.05)
    raise RuntimeError("job did not finish")


def _creative(ref_id, backend, **extra):
    body = {
        "mode": "creative",
        "reference_upload_ids": [ref_id],
        "brief": {"scene": f"{backend} probe scene"},
        "backend": backend,
        "seed": 5,
        "steps": 2,
        "width": 64,
        "height": 64,
    }
    if backend == "cloud":
        body["cloud_cost_authorization"] = {
            "provider": "bfl",
            "acknowledged": True,
            "estimated_credits": 0.9,
            "estimated_usd": 0.009,
            "max_authorized_usd": 0.01,
            "reference_transfer_acknowledged": True,
        }
    body.update(extra)
    return body


def main() -> None:
    scenario = sys.argv[1]
    project = Path(sys.argv[2]).resolve()
    plugin = Path(sys.argv[3])
    decoy = sys.argv[4]

    import objectloom
    import objectloom.backends.bfl
    import objectloom.cli
    import objectloom.creative_pipeline

    after_engine_key = "BFL_API_KEY" in os.environ
    after_engine_opt_in = CLOUD_OPT_IN in os.environ

    os.environ.setdefault("OBJECTLOOM_RUNS", str(project / "probe-runs"))
    os.environ.setdefault("OBJECTLOOM_STATE", str(project / "probe-state"))
    import objectloom.studio.api as studio_api
    from objectloom.studio.capabilities import (
        cloud_credential_available,
        cloud_opt_in_enabled,
        studio_capabilities,
    )
    from objectloom.studio.jobs import worker_environment

    report: dict[str, object] = {
        "uses_project_copy": str(project) in str(Path(objectloom.__file__).resolve()),
        "key_present_after_engine_import": after_engine_key,
        "opt_in_present_after_engine_import": after_engine_opt_in,
        "key_present_after_studio_import": "BFL_API_KEY" in os.environ,
        "key_is_decoy": os.environ.get("BFL_API_KEY") == decoy,
        "opt_in_present_after_studio_import": CLOUD_OPT_IN in os.environ,
        "opt_in_enabled": cloud_opt_in_enabled(),
        "credential_available": cloud_credential_available(),
        "default_cloud_enabled": next(
            b.enabled for b in studio_capabilities().backends if b.id == "cloud"
        ),
    }

    if scenario == "job":
        runs = project / "job-runs"
        runs.mkdir()
        app = studio_api.create_app(
            runs, worker_plugin=plugin, state_root=project / "job-state"
        )
        caps = _call(app, "GET", "/api/v1/capabilities").json()
        report["app_cloud_enabled"] = next(
            b["enabled"] for b in caps["backends"] if b["id"] == "cloud"
        )
        upload = _call(
            app,
            "POST",
            "/api/v1/uploads",
            params={"kind": "reference", "filename": "reference.png"},
            content=_png(),
        ).json()

        cloud = _call(
            app,
            "POST",
            "/api/v1/generations",
            json_body=_creative(upload["id"], "cloud"),
        )
        report["cloud_submit_status"] = cloud.status_code
        if cloud.status_code == 201:
            job = _wait(app, cloud.json()["id"])
            manifest = json.loads(
                (runs / job["run_id"] / "manifest.json").read_text(encoding="utf-8")
            )
            report["cloud_job_status"] = job["status"]
            report["cloud_worker_key_present"] = manifest["backend"]["metadata"][
                "bfl_key_present"
            ]
        else:
            report["cloud_error_code"] = cloud.json()["detail"]["code"]

        local = _call(
            app,
            "POST",
            "/api/v1/generations",
            json_body=_creative(upload["id"], "local"),
        )
        report["local_submit_status"] = local.status_code
        local_job = _wait(app, local.json()["id"])
        local_manifest = json.loads(
            (runs / local_job["run_id"] / "manifest.json").read_text(encoding="utf-8")
        )
        report["local_job_status"] = local_job["status"]
        report["local_worker_key_present"] = local_manifest["backend"]["metadata"][
            "bfl_key_present"
        ]

        local_env = worker_environment(
            state_root=project, worker_plugin=None, cloud_authorized=False
        )
        cloud_env = worker_environment(
            state_root=project, worker_plugin=None, cloud_authorized=True
        )
        report["local_env_has_key"] = "BFL_API_KEY" in local_env
        report["local_env_has_opt_in"] = CLOUD_OPT_IN in local_env
        report["cloud_env_has_key"] = "BFL_API_KEY" in cloud_env
        report["cloud_env_key_is_decoy"] = cloud_env.get("BFL_API_KEY") == decoy
        report["cloud_env_has_opt_in"] = CLOUD_OPT_IN in cloud_env

    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
