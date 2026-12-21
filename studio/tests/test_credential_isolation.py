"""Credential-isolation regression tests (offline, synthetic credentials only).

Every scenario runs in a child interpreter against a *copy* of the engine source
placed next to a synthetic ``.env`` that holds a decoy ``BFL_API_KEY`` and
``OBJECTLOOM_STUDIO_ALLOW_CLOUD=1``. The previous implicit ``load_dotenv()`` in the
BFL adapter walked up from the source file and would have picked this file up on
import. No real credential is read, printed or used; the probe reports booleans.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PROBE = Path(__file__).with_name("isolated_probe.py")
PLUGIN = Path(__file__).with_name("fake_worker_plugin.py")

DECOY_KEY = "decoy-bfl-key-0000-NOT-A-REAL-CREDENTIAL"
EXPLICIT_KEY = "explicit-process-key-1111-NOT-A-REAL-CREDENTIAL"
OPT_IN = "OBJECTLOOM_STUDIO_ALLOW_CLOUD"
SECRET_MARKERS = ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL")


@pytest.fixture
def decoy_project(tmp_path):
    project = tmp_path / "project"
    shutil.copytree(
        REPO / "src", project / "src", ignore=shutil.ignore_patterns("__pycache__")
    )
    (project / ".env").write_text(
        f"BFL_API_KEY={DECOY_KEY}\n{OPT_IN}=1\n", encoding="utf-8"
    )
    return project


def child_environment(project: Path, **explicit: str) -> dict[str, str]:
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("OBJECTLOOM_", "BFL_"))
        and key != "PYTHONPATH"
        and not any(marker in key.upper() for marker in SECRET_MARKERS)
    }
    env["PYTHONPATH"] = str(project / "src")
    env["HF_HUB_OFFLINE"] = "1"
    env["TRANSFORMERS_OFFLINE"] = "1"
    env.update(explicit)
    return env


def run_probe(project: Path, scenario: str, **explicit: str) -> tuple[dict, str]:
    result = subprocess.run(
        [sys.executable, str(PROBE), scenario, str(project), str(PLUGIN), DECOY_KEY],
        cwd=project,
        env=child_environment(project, **explicit),
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output.replace(DECOY_KEY, "<decoy>")
    for secret in (DECOY_KEY, EXPLICIT_KEY):
        assert secret not in output
    return json.loads(result.stdout.strip().splitlines()[-1]), output


def assert_no_secret_in_generated_state(project: Path):
    """Run directories, job records, uploads and logs never contain a credential."""
    scanned = 0
    for name in ("job-runs", "job-state", "probe-runs", "probe-state"):
        root = project / name
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if path.is_file():
                data = path.read_bytes()
                assert DECOY_KEY.encode() not in data, path.name
                assert EXPLICIT_KEY.encode() not in data, path.name
                scanned += 1
    return scanned


def test_imports_never_load_dotenv_credentials_or_cloud_authorization(decoy_project):
    report, _ = run_probe(decoy_project, "import")
    assert report["uses_project_copy"] is True  # the decoy .env is above the source
    assert report["key_present_after_engine_import"] is False
    assert report["opt_in_present_after_engine_import"] is False
    assert report["key_present_after_studio_import"] is False
    assert report["key_is_decoy"] is False
    assert report["opt_in_present_after_studio_import"] is False
    assert report["opt_in_enabled"] is False
    assert report["credential_available"] is False
    assert report["default_cloud_enabled"] is False


def test_cloud_stays_disabled_without_explicit_process_environment(decoy_project):
    report, _ = run_probe(decoy_project, "job")
    assert report["app_cloud_enabled"] is False
    assert report["cloud_submit_status"] == 403
    assert report["cloud_error_code"] == "cloud_disabled"
    # Local generation is unaffected and never sees a credential.
    assert report["local_submit_status"] == 201
    assert report["local_job_status"] == "succeeded"
    assert report["local_worker_key_present"] is False
    assert report["local_env_has_key"] is False
    assert report["local_env_has_opt_in"] is False
    assert report["cloud_env_has_key"] is False
    assert assert_no_secret_in_generated_state(decoy_project) > 0


def test_opt_in_alone_does_not_enable_cloud_or_use_dotenv_key(decoy_project):
    report, _ = run_probe(decoy_project, "job", **{OPT_IN: "1"})
    assert report["opt_in_enabled"] is True
    assert report["credential_available"] is False
    assert report["key_is_decoy"] is False
    assert report["app_cloud_enabled"] is False
    assert report["cloud_submit_status"] == 503
    assert report["cloud_error_code"] == "cloud_unavailable"
    assert report["cloud_env_has_key"] is False


def test_explicit_process_environment_authorizes_cloud_with_mocked_provider(
    decoy_project,
):
    report, _ = run_probe(
        decoy_project, "job", BFL_API_KEY=EXPLICIT_KEY, **{OPT_IN: "1"}
    )
    # The process environment, not the decoy file, supplies the credential.
    assert report["key_is_decoy"] is False
    assert report["opt_in_enabled"] is True
    assert report["credential_available"] is True
    assert report["app_cloud_enabled"] is True
    assert report["cloud_submit_status"] == 201
    assert report["cloud_job_status"] == "succeeded"
    assert report["cloud_worker_key_present"] is True
    assert report["cloud_env_has_key"] is True
    assert report["cloud_env_key_is_decoy"] is False
    # Local workers on the same opted-in server never receive cloud credentials.
    assert report["local_submit_status"] == 201
    assert report["local_job_status"] == "succeeded"
    assert report["local_worker_key_present"] is False
    assert report["local_env_has_key"] is False
    assert report["local_env_has_opt_in"] is False
    assert report["cloud_env_has_opt_in"] is False
    assert assert_no_secret_in_generated_state(decoy_project) > 0
