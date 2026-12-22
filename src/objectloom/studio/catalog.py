"""Read historical manifests defensively. Only named image roles leave the catalog."""

import hashlib
import json
import re
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image
from pydantic import ValidationError

from objectloom.contracts import FLUX31_QUALITY_MODEL_CLOUD

from .models import Artifact, BackgroundOption, Evidence, Metric, Run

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


_BACKEND_CONTEXT = {
    "local": "MFLUX Local",
    "mflux-local": "MFLUX Local",
    "cloud": "BFL Cloud",
    "bfl": "BFL Cloud",
    "bfl-api": "BFL Cloud",
}


def _backend_context(value: object) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    return _BACKEND_CONTEXT.get(value.lower())


def _build_origins(root: Path) -> dict[str, dict[str, Any]]:
    """Map artifact SHA-256 digests to their earliest recorded origin.

    Used to trace a supplied Hybrid background back to the run that generated
    it (for example the historical BFL Cloud empty scene reused by C1/C2).
    """
    if not root.is_dir():
        return {}
    candidates: dict[str, tuple[int, dict[str, Any]]] = {}

    def consider(sha: Any, priority: int, origin: dict[str, Any]) -> None:
        if not isinstance(sha, str) or not DIGEST.fullmatch(sha):
            return
        current = candidates.get(sha)
        if current is None or priority < current[0]:
            candidates[sha] = (priority, origin)

    for d in sorted(root.iterdir()):
        if not SAFE_ID.fullmatch(d.name) or d.is_symlink() or not d.is_dir():
            continue
        try:
            m = manifest(d)
        except BAD_RECORD:
            continue
        kind = m.get("kind")
        if kind not in GENERATION:
            continue
        if m.get("technical_status") != "succeeded":
            continue
        arts = m.get("artifacts") or {}
        inputs = m.get("inputs") or {}
        backend = m.get("backend") or {}
        background_source = m.get("background_source") or {}
        if (
            kind == "creative"
            and not inputs.get("reference")
            and not inputs.get("references")
        ):
            out = arts.get("output") or {}
            backend_context = _backend_context(backend.get("name"))
            consider(
                out.get("sha256"),
                0,
                {
                    "kind": "creative",
                    "run_id": d.name,
                    "backend": backend_context,
                    "scene_backend": backend_context,
                },
            )
        elif kind == "fidelity":
            bg = arts.get("background") or {}
            consider(
                bg.get("sha256"),
                1,
                {
                    "kind": "fidelity",
                    "run_id": d.name,
                    "backend": None,
                    "scene_backend": "Fidelity",
                },
            )
        elif kind == "hybrid":
            bg = arts.get("background") or {}
            source_kind = background_source.get("kind")
            if source_kind == "generated":
                scene_backend = _backend_context(background_source.get("backend"))
                if scene_backend is None:
                    scene_backend = "Local"
            else:
                scene_backend = None
            consider(
                bg.get("sha256"),
                2,
                {
                    "kind": "hybrid",
                    "run_id": d.name,
                    "backend": None,
                    "scene_backend": scene_backend,
                },
            )
    return {sha: origin for sha, (_priority, origin) in candidates.items()}


def read_run(d: Path, origins: dict[str, dict[str, Any]] | None = None) -> Run:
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
    background_source = m.get("background_source") or {}
    reference = inputs.get("reference") or next(iter(inputs.get("references", [])), {})
    shadow = (m.get("shadow") or {}).get("enabled")
    backend_name = backend.get("name") or background_source.get("backend")
    backend_context = _backend_context(backend_name)
    composition_backend: str | None = None
    scene_backend: str | None = None
    background_origin_run_id: str | None = None
    if kind == "creative":
        operation = "Reference edit" if reference else "Empty scene"
        run_model = backend.get("actual_model") or backend.get("requested_model")
        creative_context = (
            "BFL FLUX 3.1 Quality"
            if run_model == FLUX31_QUALITY_MODEL_CLOUD
            else backend_context
        )
        label = f"{operation} · {creative_context}" if creative_context else operation
    elif kind == "hybrid":
        operation = "Contact shadow" if shadow else "Shadow-free composite"
        composition_backend = "Local CPU"
        source_kind = background_source.get("kind")
        if source_kind == "generated":
            scene_backend = backend_context or "Local"
            label = f"{operation} · Scene: {scene_backend} · Composition: Local CPU"
        elif source_kind == "supplied":
            background_sha = background_source.get("sha256") or (
                inputs.get("background") or {}
            ).get("sha256")
            origin = (origins or {}).get(background_sha or "")
            if origin and origin.get("kind") == "creative":
                scene_backend = origin.get("scene_backend") or origin.get("backend")
                background_origin_run_id = origin.get("run_id")
                label = (
                    f"{operation} · Background scene: {scene_backend} · "
                    "Composition: Local CPU"
                )
            elif origin and origin.get("kind") == "fidelity":
                scene_backend = "Fidelity"
                background_origin_run_id = origin.get("run_id")
                label = f"{operation} · Background: Fidelity · Composition: Local CPU"
            elif (
                origin
                and origin.get("kind") == "hybrid"
                and origin.get("run_id") != d.name
            ):
                scene_backend = origin.get("scene_backend") or "Hybrid"
                background_origin_run_id = origin.get("run_id")
                label = f"{operation} · Background: Hybrid · Composition: Local CPU"
            else:
                label = f"{operation} · Supplied background · Composition: Local CPU"
        else:
            label = f"{operation} · Unrecorded background · Composition: Local CPU"
    elif kind == "fidelity":
        composition_backend = "Local CPU"
        label = "Pixel-preserving composite · Supplied background"
    else:
        label = {
            "evaluation": "Evaluation record",
            "legacy": "Notebook experiment",
            "unknown": "Unsupported record",
        }[kind]
    if kind == "legacy":
        label = " ".join(d.name.split("-")[1:]).strip() or label
    cost_data = m.get("cost") if isinstance(m.get("cost"), dict) else {}
    preservation = (
        m.get("preservation") if isinstance(m.get("preservation"), dict) else {}
    )
    coverage_image = preservation.get("opaque_coverage_of_image")
    if (
        coverage_image is None
        and "opaque_coverage_of_nontransparent_mask" not in preservation
    ):
        # Older Fidelity manifests recorded only the whole-image denominator.
        coverage_image = preservation.get("opaque_coverage")
    coverage_mask = preservation.get("opaque_coverage_of_nontransparent_mask")
    backend_metadata = (
        backend.get("metadata") if isinstance(backend.get("metadata"), dict) else {}
    )
    request_id = backend_metadata.get("request_id")
    cost_usd = cost_data.get("direct_api_cost_usd")
    if cost_usd is None:
        cost_usd = cost_data.get("estimated_usd")
    credits = cost_data.get("provider_credits")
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
        background=background_source.get("kind"),
        quantization=backend.get("quantization"),
        background_run_id=background_source.get("creative_run_id"),
        composition_backend=composition_backend,
        scene_backend=scene_backend,
        background_origin_run_id=background_origin_run_id,
        provider_request_id=request_id if isinstance(request_id, str) else None,
        cost_status=cost_data.get("status")
        if isinstance(cost_data.get("status"), str)
        else None,
        provider_credits=float(credits)
        if isinstance(credits, (int, float)) and not isinstance(credits, bool)
        else None,
        cost_usd=float(cost_usd)
        if isinstance(cost_usd, (int, float)) and not isinstance(cost_usd, bool)
        else None,
        opaque_coverage_of_image=float(coverage_image)
        if isinstance(coverage_image, (int, float))
        and not isinstance(coverage_image, bool)
        else None,
        opaque_coverage_of_nontransparent_mask=float(coverage_mask)
        if isinstance(coverage_mask, (int, float))
        and not isinstance(coverage_mask, bool)
        else None,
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
    origins = _build_origins(root)
    result = []
    for d in sorted(root.iterdir(), reverse=True):
        if not SAFE_ID.fullmatch(d.name) or d.is_symlink() or not d.is_dir():
            continue
        try:
            result.append(read_run(d, origins))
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


def _background_option(
    directory_path: Path,
    kind: str,
    title: str,
    key: str,
    path: Path,
    label_override: str | None = None,
) -> BackgroundOption | None:
    try:
        width, height = image_size(path)
    except (ValueError, OSError, Image.DecompressionBombError):
        return None
    label = {
        "fidelity": "Fidelity background",
        "hybrid": "Hybrid background",
        "creative": "Empty scene",
    }.get(kind, "Background")
    return BackgroundOption(
        run_id=directory_path.name,
        artifact_key=key,
        label=label_override or f"{label} · {title}",
        title=title,
        width=width,
        height=height,
        source_kind=kind,
    )


def eligible_backgrounds(
    root: Path, scene_labels: dict[tuple[str, str], str] | None = None
) -> list[BackgroundOption]:
    """List historical artifacts that may be reused as a background input.

    Only normalized/fitted backgrounds recorded by Fidelity/Hybrid runs and
    reference-less Creative scene outputs are eligible. Source files are
    verified as local, non-symlinked PNG artifacts.
    """
    if not root.is_dir():
        return []
    origins = _build_origins(root)
    labels = scene_labels or {}
    found: list[BackgroundOption] = []
    for d in sorted(root.iterdir(), reverse=True):
        if not SAFE_ID.fullmatch(d.name) or d.is_symlink() or not d.is_dir():
            continue
        try:
            m = manifest(d)
            if m.get("kind") not in GENERATION:
                continue
            if m.get("technical_status") != "succeeded":
                continue
            run = read_run(d, origins)
            files = image_files(d, m)
            if run.kind in ("fidelity", "hybrid") and "background" in files:
                option = _background_option(
                    d,
                    run.kind,
                    run.title,
                    "background",
                    files["background"],
                    labels.get((d.name, "background")),
                )
                if option:
                    found.append(option)
            elif run.kind == "creative" and "output" in files:
                inputs = m.get("inputs") or {}
                references = inputs.get("references") or []
                if not inputs.get("reference") and not references:
                    option = _background_option(
                        d,
                        run.kind,
                        run.title,
                        "output",
                        files["output"],
                        labels.get((d.name, "output")),
                    )
                    if option:
                        found.append(option)
        except BAD_RECORD:
            continue
    return found


def historical_background(
    root: Path,
    run_id: str,
    key: str,
    scene_labels: dict[tuple[str, str], str] | None = None,
) -> tuple[Path, BackgroundOption]:
    try:
        d = directory(root, run_id)
        m = manifest(d)
    except (KeyError, OSError, ValueError, TypeError):
        raise KeyError(run_id) from None
    options = {
        (o.run_id, o.artifact_key): o for o in eligible_backgrounds(root, scene_labels)
    }
    option = options.get((run_id, key))
    if option is None:
        raise KeyError(run_id)
    files = image_files(d, m)
    path = files.get(key)
    if path is None:
        raise KeyError(run_id)
    return path, option
