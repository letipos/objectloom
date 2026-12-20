"""Read historical manifests defensively. Only named image roles leave the catalog."""

import hashlib
import json
import re
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image
from pydantic import ValidationError

from .models import Artifact, Evidence, Metric, Run

GENERATION = {"creative", "hybrid", "fidelity"}
ROLE = re.compile(
    r"(reference(?:_[0-9])?|background(?:_shadowed)?|mask_raw|mask_effective|shadow_mask|output)"
)
OVERLAYS = ("diagnostic_overlay_reference", "diagnostic_overlay_candidate")
SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,199}")
DIGEST = re.compile(r"[a-f0-9]{64}")


def directory(root: Path, name: str) -> Path:
    if not SAFE_ID.fullmatch(name):
        raise KeyError(name)
    path = root / name
    if path.is_symlink() or not path.is_dir():
        raise KeyError(name)
    return path


def local_file(directory: Path, name: str) -> Path | None:
    path = directory / name
    if path.is_symlink() or not path.is_file():
        return None
    return path


def manifest(directory: Path) -> dict:
    file = local_file(directory, "manifest.json")
    if file is None:
        return {}
    if file.stat().st_size > 2_000_000:
        raise ValueError("manifest too large")
    obj = json.loads(file.read_bytes())
    if not isinstance(obj, dict):
        raise TypeError("invalid manifest")
    return obj


def image_files(d: Path, m: dict) -> dict[str, Path]:
    kind = m.get("kind")
    if kind in GENERATION:
        keys = [
            k
            for k, v in m.get("artifacts", {}).items()
            if ROLE.fullmatch(k) and isinstance(v, dict) and v.get("path") == f"{k}.png"
        ]
    elif kind == "evaluation":
        keys = OVERLAYS
    elif not m:
        keys = ("image", "comparison", "reference")
    else:
        keys = ()
    return {k: file for k in keys if (file := local_file(d, f"{k}.png"))}


def image_size(path: Path) -> tuple[int, int]:
    with Image.open(path, formats=("PNG",)) as img:
        if img.width * img.height > 50_000_000:
            raise ValueError("image too large")
        return img.size


def thumbnail(path: Path) -> bytes:
    image_size(path)
    with Image.open(path, formats=("PNG",)) as img:
        img.thumbnail((480, 480), Image.Resampling.LANCZOS)
        buf = BytesIO()
        img.convert("RGB").save(buf, "JPEG", quality=86)
        return buf.getvalue()


def read_run(d: Path) -> Run:
    m = manifest(d)
    engine_id = re.search(
        r"-[a-f0-9]{8}-(?:creative|hybrid|evaluation|fidelity)$", d.name
    )
    if not m and engine_id:
        return Run(
            id=d.name, kind="unknown", title="Incomplete run", status="incomplete"
        )
    kind = m.get("kind", "legacy" if not (d / "manifest.json").exists() else "unknown")
    if kind not in GENERATION | {"evaluation", "legacy"}:
        kind = "unknown"
    backend = m.get("backend") or {}
    inputs = m.get("inputs") or {}
    reference = inputs.get("reference") or next(iter(inputs.get("references", [])), {})
    shadow = (m.get("shadow") or {}).get("enabled")
    label = {
        "fidelity": "Pixel-preserving composite",
        "hybrid": "Contact shadow" if shadow else "Shadow-free composite",
        "creative": "Reference edit" if reference else "Empty scene",
        "evaluation": "Evaluation record",
        "legacy": "Notebook experiment",
        "unknown": "Unsupported record",
    }[kind]
    if kind == "legacy":
        label = " ".join(d.name.split("-")[1:]).strip() or label
    arts = []
    for key, path in image_files(d, m).items():
        try:
            w, h = image_size(path)
        except (ValueError, OSError, Image.DecompressionBombError):
            continue
        arts.append(Artifact(key=key, width=w, height=h))
    return Run(
        id=d.name,
        kind=kind,
        title=label,
        status=m.get("technical_status", "unrecorded"),
        started=(m.get("timestamps") or {}).get("started_at_utc"),
        backend=backend.get("name"),
        model=backend.get("actual_model"),
        steps=backend.get("steps"),
        seed=backend.get("seed"),
        reference_name=reference.get("file_name"),
        shadow=shadow,
        background=(m.get("background_source") or {}).get("kind"),
        seconds=(m.get("timings_seconds") or {}).get("total_wall_clock"),
        prompt=(m.get("prompt") or {}).get("effective"),
        artifacts=arts,
    )


BAD_RECORD = (
    ValueError,
    TypeError,
    KeyError,
    AttributeError,
    OSError,
    ValidationError,
    Image.DecompressionBombError,
)


def catalog(root: Path) -> list[Run]:
    if not root.is_dir():
        return []
    result = []
    for d in sorted(root.iterdir(), reverse=True):
        if not SAFE_ID.fullmatch(d.name) or d.is_symlink() or not d.is_dir():
            continue
        try:
            result.append(read_run(d))
        except BAD_RECORD:
            result.append(
                Run(
                    id=d.name,
                    kind="unknown",
                    title="Unreadable record",
                    status="unavailable",
                )
            )
    return result


def verified_file(path: Path | None, recorded: Any) -> bool:
    if not path or not isinstance(recorded, str) or not DIGEST.fullmatch(recorded):
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == recorded


def evidence(d: Path, candidate: Path, source: dict) -> Evidence:
    m = manifest(d)
    c, r = m["candidate"], m["reference"]
    if m["kind"] != "evaluation" or c["run_id"] != candidate.name:
        raise KeyError(d.name)
    files = image_files(candidate, source)
    arts = source.get("artifacts", {})
    ref_key = "reference" if "reference" in files else "reference_0"
    ref_input = source.get("inputs", {}).get("reference") or next(
        iter(source.get("inputs", {}).get("references", [])), {}
    )
    actual = arts.get("output", {}).get("sha256")
    ref_art_hash = arts.get(ref_key, {}).get("sha256")
    c_hash, r_hash = c.get("sha256"), r.get("sha256")
    binding = "unavailable"
    if c_hash and r_hash and actual and ref_art_hash:
        matches = (
            c_hash == actual
            and r_hash in (ref_input.get("sha256"), ref_art_hash)
            and verified_file(files.get("output"), actual)
            and verified_file(files.get(ref_key), ref_art_hash)
        )
        binding = "matched" if matches else "mismatch"
    a = m.get("annotations") or {}
    pairs = [
        (a.get("candidate_sha256"), c_hash),
        (a.get("reference_sha256"), r_hash),
        (a.get("candidate_size"), c.get("size")),
        (a.get("reference_size"), r.get("size")),
    ]
    checks = [x == y for x, y in pairs if x is not None]
    annotations = "bound" if len(checks) == 4 else "partial" if checks else "missing"
    if False in checks or a.get("candidate_run_id") not in (None, candidate.name):
        annotations = "mismatch"
    inv = m.get("verified_preservation") or {}
    met = m.get("metrics") or {}
    recorded = met.get("pixel_preservation_invariant") or {}
    pixels, errors = inv.get("opaque_pixels"), inv.get("opaque_rgb_mismatch_pixels")
    status = "unavailable"
    if (
        binding == "matched"
        and source.get("kind") in {"fidelity", "hybrid"}
        and source.get("technical_status") == m.get("technical_status") == "succeeded"
        and verified_file(
            files.get("mask_effective"), arts.get("mask_effective", {}).get("sha256")
        )
        and type(pixels) is int
        and pixels > 0
        and type(errors) is int
        and recorded.get("annotation_status") == "verified_invariant"
    ):
        if (
            inv.get("invariant_satisfied") is True
            and errors == inv.get("opaque_max_channel_error") == 0
            and recorded.get("value") == 1
        ):
            status = "verified"
        elif inv.get("invariant_satisfied") is False:
            status = "failed"
    h = m.get("human_review") or {}
    verdict = h.get("unacceptable_identity_change")
    human = (
        binding == "matched"
        and m.get("technical_status") == "succeeded"
        and h.get("review_type") == "human_expert"
        and h.get("candidate_run_id") == candidate.name
        and h.get("candidate_sha256") == actual
        and h.get("rater_id") not in (None, "", "unassigned")
        and type(verdict) is bool
        and (not verdict or bool(h.get("identity_failure_reason")))
    )
    metrics = [
        Metric(
            name=k,
            value=v.get("value"),
            status=v.get("annotation_status", "unknown"),
            method=v.get("method", "unknown"),
            unit=v.get("unit"),
            limitation=v.get("limitations"),
        )
        for k, v in met.items()
        if isinstance(v, dict) and k != "pixel_preservation_invariant"
    ]
    return Evidence(
        id=d.name,
        candidate_id=candidate.name,
        candidate_hash=c_hash,
        reference_hash=r_hash,
        binding=binding,
        annotations=annotations,
        patches=a.get("patches_status", "missing"),
        preservation=status,
        opaque_pixels=pixels,
        mismatches=errors,
        definition=recorded.get("definition"),
        review=("rejected" if verdict else "accepted") if human else "unreviewed",
        reviewer=h.get("rater_id") if human else None,
        reason=h.get("identity_failure_reason") if human else None,
        metrics=metrics,
        overlays=list(image_files(d, m)),
    )
