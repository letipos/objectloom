from __future__ import annotations

import json
import subprocess
import sys

import numpy as np
import pytest
from helpers import StubSegmenter, noise_rgb, save_rgb

import objectloom
from objectloom import cli, pipeline, segmentation


@pytest.fixture
def paths(tmp_path):
    return (
        save_rgb(tmp_path / "ref.png", noise_rgb(1)),
        save_rgb(tmp_path / "bg.png", noise_rgb(2)),
        tmp_path / "runs",
    )


def _argv(paths, *extra):
    ref, bg, out = paths
    return [
        "fidelity",
        "--reference",
        str(ref),
        "--background",
        str(bg),
        "--output-dir",
        str(out),
        *extra,
    ]


def _runs(paths):
    return sorted(paths[2].iterdir()) if paths[2].exists() else []


def test_cli_success_with_mocked_segmentation(paths, capsys):
    assert cli.main(_argv(paths), segmenter=StubSegmenter()) == 0
    out = capsys.readouterr().out
    assert "opaque_max_channel_error: 0" in out
    assert "opaque_rgb_mismatch_pixels: 0" in out
    assert "identity_review_status: not_reviewed" in out
    (run,) = _runs(paths)
    manifest = json.loads((run / "manifest.json").read_text())
    assert manifest["technical_status"] == "succeeded"
    assert run.name in out


def test_cli_threshold_options_are_forwarded(paths):
    assert (
        cli.main(_argv(paths, "--opaque-threshold", "255"), segmenter=StubSegmenter())
        == 0
    )
    manifest = json.loads((_runs(paths)[0] / "manifest.json").read_text())
    assert manifest["policies"]["alpha"]["opaque_threshold"] == 255
    assert manifest["alpha"]["changed_pixels"] == 0


def test_cli_missing_reference_exits_nonzero_and_records_failure(paths, capsys):
    paths[0].unlink()
    assert cli.main(_argv(paths), segmenter=StubSegmenter()) == 1
    err = capsys.readouterr().err
    assert "FAILED [invalid_input]" in err
    (run,) = _runs(paths)
    assert (
        json.loads((run / "manifest.json").read_text())["technical_status"] == "failed"
    )


def test_cli_invalid_threshold_exits_nonzero_without_creating_a_run(paths, capsys):
    assert (
        cli.main(_argv(paths, "--opaque-threshold", "0"), segmenter=StubSegmenter())
        == 1
    )
    assert "FAILED [invalid_input]" in capsys.readouterr().err
    assert _runs(paths) == []


def test_cli_degenerate_mask_exits_nonzero(paths, capsys):
    empty = StubSegmenter(np.zeros((48, 64), np.uint8))
    assert cli.main(_argv(paths), segmenter=empty) == 1
    assert "FAILED [invalid_mask]" in capsys.readouterr().err


def test_cli_preservation_failure_exits_nonzero(paths, monkeypatch, capsys):
    real = pipeline.composite_rgb_alpha

    def corrupting(fg, bg, alpha):
        out = real(fg, bg, alpha).copy()
        y, x = np.argwhere(alpha == 255)[0]
        out[y, x, 0] ^= 1
        return out

    monkeypatch.setattr(pipeline, "composite_rgb_alpha", corrupting)
    assert cli.main(_argv(paths), segmenter=StubSegmenter()) == 1
    assert "FAILED [preservation_failed]" in capsys.readouterr().err
    (run,) = _runs(paths)
    assert (
        json.loads((run / "manifest.json").read_text())["technical_status"] == "failed"
    )


def test_cli_with_default_segmenter_fails_without_a_cached_model_and_without_downloads(
    paths, monkeypatch, capsys
):
    monkeypatch.setattr(segmentation, "_rembg_cached_model", lambda: None)
    assert cli.main(_argv(paths)) == 1
    assert "FAILED [model_unavailable]" in capsys.readouterr().err


def test_cli_usage_errors_exit_with_status_two(paths):
    with pytest.raises(SystemExit) as info:
        cli.main(["fidelity", "--reference", str(paths[0])])
    assert info.value.code == 2
    with pytest.raises(SystemExit) as info:
        cli.main([])
    assert info.value.code == 2


def test_console_entry_point_delegates_to_the_cli(paths):
    with pytest.raises(SystemExit) as info:
        objectloom.main(["fidelity", "--help"])
    assert info.value.code == 0


def test_module_invocation_help_works():
    result = subprocess.run(
        [sys.executable, "-m", "objectloom.cli", "fidelity", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "--reference" in result.stdout and "--opaque-threshold" in result.stdout


def test_cli_missing_vision_dependency_gives_actionable_guidance(
    paths, monkeypatch, capsys
):
    monkeypatch.setitem(sys.modules, "rembg", None)  # simulates a missing vision group
    assert cli.main(_argv(paths)) == 1
    err = capsys.readouterr().err
    assert "FAILED [missing_dependency]" in err
    assert "uv sync --locked --inexact --group vision" in err
    assert "never downloads" in err
    (run,) = _runs(paths)
    manifest = json.loads((run / "manifest.json").read_text())
    assert manifest["technical_status"] == "failed"
    assert manifest["failure"]["code"] == "missing_dependency"
    assert manifest["failure"]["stage"] == "segmentation"
    assert str(paths[2].parent) not in json.dumps(manifest)
