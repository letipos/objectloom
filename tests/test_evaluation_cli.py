from __future__ import annotations

import json
import subprocess
import sys

import numpy as np
from helpers import noise_rgb, save_rgb
from PIL import Image

from objectloom import cli
from objectloom.runstore import sha256_file


def test_evaluate_cli_export_templates(capsys):
    assert cli.main(["evaluate", "--export-template", "annotations"]) == 0
    out = capsys.readouterr().out
    data = json.loads(out)
    assert "annotations" in data
    assert "patches" in data

    assert cli.main(["evaluate", "--export-template", "review"]) == 0
    out_rev = capsys.readouterr().out
    rev_data = json.loads(out_rev)
    assert "geometry" in rev_data
    assert "unacceptable_identity_change" in rev_data


def test_evaluate_cli_success(tmp_path, capsys):
    ref_path = save_rgb(tmp_path / "reference.png", noise_rgb(1))

    cand_dir = tmp_path / "candidate_run"
    cand_dir.mkdir()
    out_path = save_rgb(cand_dir / "output.png", noise_rgb(1))

    mask_arr = np.zeros((48, 48), dtype=np.uint8)
    mask_arr[10:35, 10:35] = 255
    Image.fromarray(mask_arr, mode="L").save(cand_dir / "mask_effective.png")

    cand_manifest = {
        "schema_version": 1,
        "kind": "fidelity",
        "run_id": "test-fidelity-run",
        "technical_status": "succeeded",
        "inputs": {"reference": {"sha256": sha256_file(ref_path)}},
        "artifacts": {
            "output": {
                "path": "output.png",
                "sha256": sha256_file(out_path),
            }
        },
    }
    (cand_dir / "manifest.json").write_text(json.dumps(cand_manifest))

    out_eval = tmp_path / "eval_runs"

    argv = [
        "evaluate",
        "--reference",
        str(ref_path),
        "--candidate-run",
        str(cand_dir),
        "--output-dir",
        str(out_eval),
    ]

    exit_code = cli.main(argv)
    assert exit_code == 0

    captured = capsys.readouterr().out
    assert "evaluation_id:" in captured
    assert "metric_frame_iou: 1.0000" in captured
    assert "metric_bbox_normalized_iou: 1.0000" in captured


def test_evaluate_cli_usage_error_exits_status_two():
    assert cli.main(["evaluate"]) == 2  # missing --reference


def test_evaluate_cli_help():
    res = subprocess.run(
        [sys.executable, "-m", "objectloom.cli", "evaluate", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0
    assert "--reference" in res.stdout
    assert "--candidate-run" in res.stdout
    assert "--export-template" in res.stdout
