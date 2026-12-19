from __future__ import annotations

import json
import subprocess
import sys

import pytest
from helpers import StubCreativeBackend, StubSegmenter, noise_rgb, save_rgb

from objectloom import cli


@pytest.fixture
def sample_paths(tmp_path):
    ref = save_rgb(tmp_path / "reference.png", noise_rgb(1))
    bg = save_rgb(tmp_path / "background.png", noise_rgb(2))
    return ref, bg


def test_hybrid_cli_supplied_background_success(sample_paths, tmp_path, capsys):
    ref_path, bg_path = sample_paths
    stub_segmenter = StubSegmenter()
    out_dir = tmp_path / "runs"

    argv = [
        "hybrid",
        "--reference",
        str(ref_path),
        "--background",
        str(bg_path),
        "--output-dir",
        str(out_dir),
        "--shadow-opacity",
        "0.6",
    ]
    exit_code = cli.main(argv, segmenter=stub_segmenter)
    assert exit_code == 0

    captured = capsys.readouterr().out
    assert "opaque_max_channel_error: 0" in captured
    assert "transparent_max_channel_error: 0" in captured
    assert "shadow_applied: True" in captured
    assert "identity_review_status: not_reviewed" in captured

    runs = list(out_dir.iterdir())
    assert len(runs) == 1
    assert "-hybrid" in runs[0].name
    manifest = json.loads((runs[0] / "manifest.json").read_text())
    assert manifest["technical_status"] == "succeeded"
    assert manifest["kind"] == "hybrid"


def test_hybrid_cli_generated_background_success(sample_paths, tmp_path, capsys):
    ref_path, _ = sample_paths
    stub_segmenter = StubSegmenter()
    stub_creative = StubCreativeBackend(model_name="mock-flux-scene")
    out_dir = tmp_path / "runs"

    argv = [
        "hybrid",
        "--reference",
        str(ref_path),
        "--scene-prompt",
        "Limestone pedestal in daylight",
        "--backend",
        "cloud",
        "--output-dir",
        str(out_dir),
    ]
    exit_code = cli.main(argv, segmenter=stub_segmenter, creative_backend=stub_creative)
    assert exit_code == 0

    captured = capsys.readouterr().out
    assert "background_run_id:" in captured
    assert "opaque_max_channel_error: 0" in captured


def test_hybrid_cli_no_shadow_flag(sample_paths, tmp_path, capsys):
    ref_path, bg_path = sample_paths
    stub_segmenter = StubSegmenter()
    out_dir = tmp_path / "runs"

    argv = [
        "hybrid",
        "--reference",
        str(ref_path),
        "--background",
        str(bg_path),
        "--no-shadow",
        "--output-dir",
        str(out_dir),
    ]
    exit_code = cli.main(argv, segmenter=stub_segmenter)
    assert exit_code == 0

    captured = capsys.readouterr().out
    assert "shadow_applied: False" in captured


def test_hybrid_cli_failure_exits_status_one(sample_paths, tmp_path, capsys):
    ref_path, bg_path = sample_paths
    out_dir = tmp_path / "runs"

    # Both background and scene-prompt given -> InvalidInputError
    argv = [
        "hybrid",
        "--reference",
        str(ref_path),
        "--background",
        str(bg_path),
        "--scene-prompt",
        "Pedestal",
        "--output-dir",
        str(out_dir),
    ]
    exit_code = cli.main(argv, segmenter=StubSegmenter())
    assert exit_code == 1
    err = capsys.readouterr().err
    assert "FAILED [invalid_input]" in err


def test_hybrid_cli_incomplete_manual_anchor_override_rejected(
    sample_paths, tmp_path, capsys
):
    ref_path, bg_path = sample_paths
    out_dir = tmp_path / "runs"

    # Only --anchor-y given, missing --anchor-x and --anchor-width
    argv = [
        "hybrid",
        "--reference",
        str(ref_path),
        "--background",
        str(bg_path),
        "--anchor-y",
        "100",
        "--output-dir",
        str(out_dir),
    ]
    exit_code = cli.main(argv, segmenter=StubSegmenter())
    assert exit_code == 1
    err = capsys.readouterr().err
    assert "Incomplete manual support anchor override" in err


def test_hybrid_cli_usage_error_exits_status_two():
    with pytest.raises(SystemExit) as exc_info:
        cli.main(["hybrid"])  # missing --reference
    assert exc_info.value.code == 2


def test_hybrid_cli_help():
    res = subprocess.run(
        [sys.executable, "-m", "objectloom.cli", "hybrid", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0
    assert "--reference" in res.stdout
    assert "--background" in res.stdout
    assert "--scene-prompt" in res.stdout
    assert "--shadow-opacity" in res.stdout
    assert "--no-shadow" in res.stdout


def test_fidelity_and_creative_cli_regression_unaffected(sample_paths, tmp_path):
    ref_path, bg_path = sample_paths
    stub_segmenter = StubSegmenter()
    stub_creative = StubCreativeBackend()

    # Fidelity
    f_exit = cli.main(
        [
            "fidelity",
            "--reference",
            str(ref_path),
            "--background",
            str(bg_path),
            "--output-dir",
            str(tmp_path / "f_runs"),
        ],
        segmenter=stub_segmenter,
    )
    assert f_exit == 0

    # Creative
    c_exit = cli.main(
        [
            "creative",
            "--prompt",
            "Studio scene",
            "--backend",
            "local",
            "--output-dir",
            str(tmp_path / "c_runs"),
        ],
        creative_backend=stub_creative,
    )
    assert c_exit == 0
