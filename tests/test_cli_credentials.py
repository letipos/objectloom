"""Explicit CLI-only credential loading (offline, synthetic values only)."""

from __future__ import annotations

import os

import pytest
from helpers import StubCreativeBackend

from objectloom import cli

DECOY_KEY = "decoy-bfl-key-NOT-A-REAL-CREDENTIAL"
DECOY_OPT_IN = "OBJECTLOOM_STUDIO_ALLOW_CLOUD"


@pytest.fixture
def clean_env(monkeypatch, tmp_path):
    # setenv + delenv registers the variable so any later direct os.environ
    # write by the code under test is undone when the test ends.
    for name in ("BFL_API_KEY", DECOY_OPT_IN):
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def write_env(directory, text):
    (directory / ".env").write_text(text, encoding="utf-8")


def test_loader_imports_only_the_bfl_key(clean_env):
    write_env(clean_env, f"BFL_API_KEY={DECOY_KEY}\n{DECOY_OPT_IN}=1\nOTHER=value\n")
    cli.load_cli_credentials()
    assert os.environ["BFL_API_KEY"] == DECOY_KEY
    assert DECOY_OPT_IN not in os.environ
    assert "OTHER" not in os.environ


def test_loader_never_overrides_the_process_environment(clean_env, monkeypatch):
    write_env(clean_env, f"BFL_API_KEY={DECOY_KEY}\n")
    monkeypatch.setenv("BFL_API_KEY", "explicit-process-key")
    cli.load_cli_credentials()
    assert os.environ["BFL_API_KEY"] == "explicit-process-key"


def test_loader_without_env_file_is_a_no_op(clean_env):
    cli.load_cli_credentials()
    assert "BFL_API_KEY" not in os.environ


def test_loader_searches_parent_directories_of_the_working_directory(
    clean_env, monkeypatch
):
    write_env(clean_env, f"BFL_API_KEY={DECOY_KEY}\n")
    nested = clean_env / "a" / "b"
    nested.mkdir(parents=True)
    monkeypatch.chdir(nested)
    cli.load_cli_credentials()
    assert os.environ["BFL_API_KEY"] == DECOY_KEY


def test_cloud_cli_run_loads_credentials_explicitly(clean_env, monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(cli, "load_cli_credentials", lambda: calls.append(1))
    argv = [
        "creative",
        "--backend",
        "cloud",
        "--prompt",
        "Ceramic cup",
        "--output-dir",
        str(clean_env / "runs"),
    ]
    # No key anywhere -> authentication failure without any network access.
    assert cli.main(argv) == 1
    assert calls == [1]
    assert "FAILED [authentication_failed]" in capsys.readouterr().err


def test_local_or_injected_backend_never_loads_credentials(clean_env, monkeypatch):
    def forbidden():
        raise AssertionError("credentials must not be loaded")

    monkeypatch.setattr(cli, "load_cli_credentials", forbidden)
    argv = [
        "creative",
        "--backend",
        "local",
        "--prompt",
        "Minimal scene",
        "--output-dir",
        str(clean_env / "runs"),
    ]
    assert cli.main(argv, creative_backend=StubCreativeBackend()) == 0
    # An injected backend also skips loading for a cloud-labelled request.
    argv[2] = "cloud"
    argv[-1] = str(clean_env / "runs2")
    assert cli.main(argv, creative_backend=StubCreativeBackend()) == 0


def test_fidelity_command_never_loads_credentials(clean_env, monkeypatch):
    def forbidden():
        raise AssertionError("credentials must not be loaded")

    monkeypatch.setattr(cli, "load_cli_credentials", forbidden)
    # Missing inputs fail validation, but must not touch credentials.
    argv = [
        "fidelity",
        "--reference",
        str(clean_env / "missing.png"),
        "--background",
        str(clean_env / "missing_bg.png"),
        "--output-dir",
        str(clean_env / "runs"),
    ]
    assert cli.main(argv) == 1
