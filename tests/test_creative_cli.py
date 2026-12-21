from __future__ import annotations

import json
import subprocess
import sys

import pytest
from helpers import StubCreativeBackend, StubSegmenter, noise_rgb, save_rgb

from objectloom import cli


@pytest.fixture
def ref_path(tmp_path):
    return save_rgb(tmp_path / "reference.png", noise_rgb(1))


def test_creative_cli_text_to_image_success(tmp_path, capsys):
    stub_backend = StubCreativeBackend(model_name="stub-flux-q8")
    out_dir = tmp_path / "runs"
    argv = [
        "creative",
        "--backend",
        "local",
        "--prompt",
        "Minimalist editorial studio scene",
        "--output-dir",
        str(out_dir),
        "--seed",
        "42",
        "--steps",
        "16",
    ]
    exit_code = cli.main(argv, creative_backend=stub_backend)
    assert exit_code == 0

    captured = capsys.readouterr().out
    assert "backend: local" in captured
    assert "model: stub-flux-q8" in captured
    assert "effective_prompt: Minimalist editorial studio scene" in captured
    assert "identity_review_status: not_reviewed" in captured

    runs = list(out_dir.iterdir())
    assert len(runs) == 1
    manifest = json.loads((runs[0] / "manifest.json").read_text())
    assert manifest["technical_status"] == "succeeded"
    assert manifest["kind"] == "creative"


def test_creative_cli_with_brief_components(tmp_path, capsys):
    stub_backend = StubCreativeBackend()
    out_dir = tmp_path / "runs"
    argv = [
        "creative",
        "--backend",
        "local",
        "--scene",
        "Warm studio setting",
        "--surface",
        "limestone pedestal",
        "--lighting",
        "morning sun",
        "--output-dir",
        str(out_dir),
    ]
    assert cli.main(argv, creative_backend=stub_backend) == 0
    captured = capsys.readouterr().out
    assert (
        "effective_prompt: Warm studio setting. limestone pedestal. morning sun."
        in captured
    )


def test_creative_cli_reference_editing(ref_path, tmp_path, capsys):
    stub_backend = StubCreativeBackend()
    out_dir = tmp_path / "runs"
    argv = [
        "creative",
        "--backend",
        "local",
        "--reference",
        str(ref_path),
        "--prompt",
        "Editorial product shot on sandstone pedestal",
        "--output-dir",
        str(out_dir),
    ]
    assert cli.main(argv, creative_backend=stub_backend) == 0
    runs = list(out_dir.iterdir())
    assert (runs[0] / "reference.png").is_file()
    assert (runs[0] / "output.png").is_file()


def test_creative_cli_failure_exits_with_status_one(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("BFL_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("objectloom.cli.load_cli_credentials", lambda: None)
    argv = [
        "creative",
        "--backend",
        "cloud",
        "--prompt",
        "Ceramic cup",
        "--output-dir",
        str(tmp_path / "runs"),
    ]
    # No API key set in clean environment -> authentication_failed
    assert cli.main(argv) == 1
    err = capsys.readouterr().err
    assert "FAILED [authentication_failed]" in err
    assert "BFL_API_KEY" in err


def test_creative_cli_usage_error_exits_status_two():
    with pytest.raises(SystemExit) as exc_info:
        cli.main(["creative", "--backend", "unknown-backend"])
    assert exc_info.value.code == 2


def test_fidelity_cli_regression_unaffected(tmp_path, capsys):
    ref = save_rgb(tmp_path / "ref.png", noise_rgb(1))
    bg = save_rgb(tmp_path / "bg.png", noise_rgb(2))
    out_dir = tmp_path / "runs"

    argv = [
        "fidelity",
        "--reference",
        str(ref),
        "--background",
        str(bg),
        "--output-dir",
        str(out_dir),
    ]
    assert cli.main(argv, segmenter=StubSegmenter()) == 0
    out = capsys.readouterr().out
    assert "opaque_max_channel_error: 0" in out
    assert "opaque_rgb_mismatch_pixels: 0" in out


def test_module_invocation_creative_help():
    res = subprocess.run(
        [sys.executable, "-m", "objectloom.cli", "creative", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0
    assert "--backend" in res.stdout
    assert "--reference" in res.stdout
    assert "--prompt" in res.stdout
    assert "--quantization" in res.stdout
