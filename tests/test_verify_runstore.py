from __future__ import annotations

import hashlib
import json
import os

import numpy as np
import pytest
from helpers import make_alpha, noise_rgb
from PIL import Image

from objectloom import runstore
from objectloom.contracts import PreservationError, PreservationReport
from objectloom.runstore import (
    RunStoreError,
    create_run_dir,
    make_run_id,
    save_png_exclusive,
    sha256_file,
    utc_now,
    write_json_atomic,
)
from objectloom.verify import (
    decode_png_rgb,
    measure_preservation,
    require_preserved,
)


def test_png_round_trip_is_lossless(tmp_path):
    array = noise_rgb(21)
    save_png_exclusive(Image.fromarray(array), tmp_path / "x.png")
    assert np.array_equal(decode_png_rgb(tmp_path / "x.png"), array)


def test_decode_rejects_non_rgb_png_and_corrupt_file(tmp_path):
    Image.new("RGBA", (4, 4)).save(tmp_path / "rgba.png")
    with pytest.raises(PreservationError):
        decode_png_rgb(tmp_path / "rgba.png")
    (tmp_path / "bad.png").write_bytes(b"nope")
    with pytest.raises(PreservationError):
        decode_png_rgb(tmp_path / "bad.png")


def _report(output, fg, bg, alpha):
    return measure_preservation(fg, bg, output, alpha)


def test_measure_preservation_is_clean_for_exact_output():
    fg, bg, alpha = noise_rgb(1), noise_rgb(2), make_alpha()
    output = np.where(
        (alpha == 255)[..., None], fg, np.where((alpha == 0)[..., None], bg, 7)
    )
    report = _report(output.astype(np.uint8), fg, bg, alpha)
    assert report.opaque_pixels == int((alpha == 255).sum()) > 0
    assert report.opaque_mismatch_pixels == 0
    assert report.opaque_max_channel_error == 0
    assert report.transparent_mismatch_pixels == 0
    assert 0 < report.opaque_coverage < 1
    nonzero = int((alpha > 0).sum())
    assert report.opaque_coverage == report.opaque_pixels / alpha.size
    assert (
        report.opaque_coverage_of_nontransparent_mask == report.opaque_pixels / nonzero
    )
    assert report.opaque_coverage < report.opaque_coverage_of_nontransparent_mask < 1
    assert report.as_dict()["opaque_coverage_of_image"] == report.opaque_coverage
    assert report.as_dict()["opaque_coverage"] == report.opaque_coverage
    require_preserved(report)


def test_single_channel_off_by_one_in_opaque_region_is_detected():
    fg, bg, alpha = noise_rgb(1), noise_rgb(2), make_alpha()
    output = np.where((alpha == 255)[..., None], fg, bg).astype(np.uint8)
    y, x = np.argwhere(alpha == 255)[0]
    output[y, x, 1] = (int(output[y, x, 1]) + 1) % 256
    report = _report(output, fg, bg, alpha)
    assert report.opaque_mismatch_pixels == 1
    assert report.opaque_max_channel_error in (1, 255)
    with pytest.raises(PreservationError, match="opaque RGB mismatch"):
        require_preserved(report)


def test_transparent_region_mismatch_fails_validation():
    fg, bg, alpha = noise_rgb(1), noise_rgb(2), make_alpha()
    output = np.where((alpha == 255)[..., None], fg, bg).astype(np.uint8)
    y, x = np.argwhere(alpha == 0)[0]
    output[y, x] = 255 - output[y, x]
    with pytest.raises(PreservationError, match="transparent-region"):
        require_preserved(_report(output, fg, bg, alpha))


def test_empty_opaque_region_fails_validation():
    fg, bg = noise_rgb(1), noise_rgb(2)
    alpha = np.zeros(fg.shape[:2], np.uint8)
    with pytest.raises(PreservationError, match="empty"):
        require_preserved(_report(bg, fg, bg, alpha))


def test_nontransparent_coverage_is_none_when_alpha_is_all_zero():
    fg, bg = noise_rgb(1), noise_rgb(2)
    report = _report(bg, fg, bg, np.zeros(fg.shape[:2], np.uint8))
    assert report.opaque_coverage_of_nontransparent_mask is None
    assert report.as_dict()["opaque_coverage_of_nontransparent_mask"] is None


def test_preservation_report_serialises():
    report = PreservationReport(1, 0.5, 0, 0, 1, 0, 0)
    assert report.as_dict()["opaque_rgb_mismatch_pixels"] == 0


# ---- run store -------------------------------------------------------------------------------


def test_run_ids_are_unique_even_for_identical_timestamps():
    now = utc_now()
    assert len({make_run_id(now) for _ in range(2000)}) == 2000


def test_create_run_dir_never_reuses_directories(tmp_path):
    now = utc_now()
    dirs = {create_run_dir(tmp_path / "runs", now)[1] for _ in range(25)}
    assert len(dirs) == 25
    assert all(d.is_dir() for d in dirs)


def test_create_run_dir_does_not_reuse_existing_directory_on_collision(
    tmp_path, monkeypatch
):
    base = tmp_path / "runs"
    base.mkdir()
    (base / "fixed").mkdir()
    (base / "fixed" / "keep.txt").write_text("precious")
    monkeypatch.setattr(runstore, "make_run_id", lambda now, label="fidelity": "fixed")
    with pytest.raises(RunStoreError, match="unique"):
        create_run_dir(base)
    assert (base / "fixed" / "keep.txt").read_text() == "precious"


def test_save_png_exclusive_refuses_to_overwrite(tmp_path):
    save_png_exclusive(Image.fromarray(noise_rgb(1)), tmp_path / "a.png")
    before = sha256_file(tmp_path / "a.png")
    with pytest.raises(RunStoreError, match="overwrite"):
        save_png_exclusive(Image.fromarray(noise_rgb(2)), tmp_path / "a.png")
    assert sha256_file(tmp_path / "a.png") == before


def test_sha256_file(tmp_path):
    (tmp_path / "f").write_bytes(b"abc")
    assert sha256_file(tmp_path / "f") == hashlib.sha256(b"abc").hexdigest()


def test_write_json_atomic_replaces_content_and_leaves_no_temp_files(tmp_path):
    target = tmp_path / "manifest.json"
    write_json_atomic(target, {"a": 1})
    write_json_atomic(target, {"a": 2, "ü": "ü"})
    assert json.loads(target.read_text(encoding="utf-8")) == {"a": 2, "ü": "ü"}
    assert [p.name for p in tmp_path.iterdir()] == ["manifest.json"]


def test_failed_json_write_keeps_previous_manifest_intact(tmp_path, monkeypatch):
    target = tmp_path / "manifest.json"
    write_json_atomic(target, {"ok": True})
    with pytest.raises(ValueError, match="Out of range float"):
        write_json_atomic(
            target, {"bad": float("nan")}
        )  # strict JSON, rejected before writing
    assert json.loads(target.read_text()) == {"ok": True}

    def boom(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError, match="disk full"):
        write_json_atomic(target, {"ok": False})
    monkeypatch.undo()
    assert json.loads(target.read_text()) == {"ok": True}
    assert [p.name for p in tmp_path.iterdir()] == ["manifest.json"]
