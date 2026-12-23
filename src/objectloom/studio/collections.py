"""Minimal persistent collection/batch orchestration for the M6.1 preview.

A collection owns an immutable generation plan (stored atomically as JSON) and
executes its candidates sequentially through the existing supervised job queue.
No database or additional service is introduced. Each candidate becomes an
independent supervised job/run; regeneration appends a new candidate and never
overwrites an existing one. Review decisions are append-only records bound to
the immutable candidate artifact hash and are explicitly identity-review-only,
not commercial publication approval.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any

from objectloom.contracts import (
    FLUX31_QUALITY_MODEL_CLOUD,
    CreativeBrief,
    InvalidInputError,
    SceneOnlyBrief,
)
from objectloom.imaging import BACKGROUND_ALIGNMENT, BACKGROUND_INTERPOLATION
from objectloom.runstore import sha256_file, utc_now, write_json_atomic

from . import catalog
from .capabilities import (
    CLOUD_PROVIDER,
    cloud_estimate_for_model,
    cloud_model_supports_seed,
    cloud_model_supports_steps,
)
from .errors import StudioError
from .export import build_export_package, build_export_plan
from .jobs import IDEMPOTENCY_KEY, JobSupervisor, build_job_spec
from .models import (
    BackgroundFitInfo,
    BriefInput,
    CloudCostAuthorization,
    Collection,
    CollectionBackgroundInfo,
    CollectionCandidate,
    CollectionCandidatePlanItem,
    CollectionCloudAuthorization,
    CollectionCreateRequest,
    CollectionDecisionRecord,
    CollectionDecisionRequest,
    CollectionEvent,
    CollectionExportPlan,
    CollectionExportRequest,
    CollectionMethodSelection,
    CollectionPlan,
    CollectionReferenceInfo,
    CollectionRegenerateRequest,
    CollectionSceneSnapshot,
    GenerationJob,
    GenerationRequest,
    PromptLineage,
    PromptLineageEntry,
    ReviewChecklist,
    SceneModeSupport,
    SceneOnlyPromptInput,
)
from .scenes import SCENE_MODE_LABELS, available_methods, get_scene
from .uploads import UploadStore

COLLECTION_ID = re.compile(r"[a-f0-9]{32}")
CANDIDATE_ID = re.compile(r"c[0-9]{2,4}")
MAX_COLLECTION_CANDIDATES = 12
TERMINAL_COLLECTION = {"succeeded", "partial", "failed", "cancelled"}
MAX_SCENE_PROMPT_CHARS = 6000


def _now() -> str:
    return utc_now().isoformat()


def _canonical_hash(payload: Any) -> str:
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _brief_has_content(brief: BriefInput) -> bool:
    if brief.raw_prompt is not None and brief.raw_prompt.strip():
        return True
    return any(
        bool(getattr(brief, name).strip())
        for name in ("scene", "surface", "lighting", "composition", "mood")
    )


def _compile_brief(brief: BriefInput) -> str:
    try:
        return CreativeBrief(
            scene=brief.scene,
            surface=brief.surface,
            lighting=brief.lighting,
            composition=brief.composition,
            mood=brief.mood,
            raw_prompt=brief.raw_prompt,
        ).compile_prompt()
    except InvalidInputError as exc:
        raise StudioError("invalid_input", str(exc), 400) from None


def _compile_scene_only(brief: SceneOnlyPromptInput) -> str:
    try:
        return SceneOnlyBrief(
            scene=brief.scene,
            surface=brief.surface,
            lighting=brief.lighting,
            composition=brief.composition,
            mood=brief.mood,
            raw_prompt=brief.raw_prompt,
        ).compile_prompt()
    except InvalidInputError as exc:
        raise StudioError("invalid_input", str(exc), 400) from None


def _prompt_lineage_for_scene(snapshot: CollectionSceneSnapshot) -> PromptLineage:
    def entry(effective: str, original: str, modified: bool) -> PromptLineageEntry:
        return PromptLineageEntry(
            effective_prompt=effective,
            original_prompt=original,
            modified=modified,
            sha256=hashlib.sha256(effective.encode("utf-8")).hexdigest(),
        )

    return PromptLineage(
        original_preset_id=snapshot.id,
        original_preset_version=snapshot.version,
        prompt_source=snapshot.prompt_source,
        creative_prompt=entry(
            snapshot.compiled_prompt,
            snapshot.original_compiled_prompt,
            snapshot.creative_prompt_modified,
        ),
        scene_only_prompt=entry(
            snapshot.scene_only_compiled_prompt,
            snapshot.original_scene_only_compiled_prompt,
            snapshot.scene_only_prompt_modified,
        ),
    )


def _fit_preview(
    source_width: int, source_height: int, target_width: int, target_height: int
) -> BackgroundFitInfo:
    """Preview the centered cover-crop fit used by Fidelity/Hybrid."""
    if source_width == target_width and source_height == target_height:
        return BackgroundFitInfo(
            policy="unchanged_matching_dimensions",
            source_size=[source_width, source_height],
            target_size=[target_width, target_height],
            resized=False,
            stretched=False,
            retained_source_area_fraction=1.0,
            cropped_source_area_fraction=0.0,
            note="Background dimensions match the working reference canvas; pixels are used unchanged.",
        )
    source_aspect = source_width / source_height
    target_aspect = target_width / target_height
    retained = min(source_aspect / target_aspect, target_aspect / source_aspect, 1.0)
    cropped = max(0.0, 1.0 - retained)
    return BackgroundFitInfo(
        policy="cover_crop",
        source_size=[source_width, source_height],
        target_size=[target_width, target_height],
        resized=True,
        stretched=False,
        alignment=BACKGROUND_ALIGNMENT,
        interpolation=BACKGROUND_INTERPOLATION,
        retained_source_area_fraction=round(retained, 6),
        cropped_source_area_fraction=round(cropped, 6),
        note=(
            "Centered cover-crop to the working reference canvas; aspect ratio "
            "is preserved and the source is never stretched. "
            f"{cropped * 100:.2f}% of source area is cropped."
        ),
    )


def _mode_label(mode: str) -> str:
    return SCENE_MODE_LABELS.get(mode, mode)


class CollectionManager:
    def __init__(
        self,
        runs_root: Path,
        state_root: Path,
        supervisor: JobSupervisor,
        uploads: UploadStore,
        *,
        poll_interval: float = 0.08,
        scene_labels: dict[tuple[str, str], str] | None = None,
    ) -> None:
        self.runs_root = Path(runs_root).resolve()
        self.state_root = Path(state_root).resolve()
        self.supervisor = supervisor
        self.uploads = uploads
        self.scene_labels = scene_labels or {}
        self.root = self.state_root / "collections"
        self.idempotency_root = self.root / "idempotency"
        self.poll_interval = poll_interval
        self._lock = threading.RLock()
        self._condition = threading.Condition(self._lock)
        self._stop = threading.Event()
        self._started = False
        self._start_lock = threading.Lock()
        self._records: dict[str, dict[str, Any]] = {}
        self._thread: threading.Thread | None = None

    # ----- lifecycle and persistence -----------------------------------
    def _ensure_dirs(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.idempotency_root.mkdir(parents=True, exist_ok=True)

    def _record_path(self, collection_id: str) -> Path:
        if not COLLECTION_ID.fullmatch(collection_id):
            raise StudioError("not_found", "Collection unavailable.", 404)
        return self.root / f"{collection_id}.json"

    def _load_records(self) -> dict[str, dict[str, Any]]:
        records: dict[str, dict[str, Any]] = {}
        if not self.root.is_dir():
            return records
        for path in sorted(self.root.iterdir()):
            if path.suffix != ".json" or path.is_symlink() or not path.is_file():
                continue
            collection_id = path.stem
            if not COLLECTION_ID.fullmatch(collection_id):
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError):
                continue
            if isinstance(data, dict) and data.get("id") == collection_id:
                records[collection_id] = data
        return records

    def _save(self, record: dict[str, Any]) -> None:
        write_json_atomic(self._record_path(record["id"]), record)

    def ensure_started(self) -> None:
        if self._started:
            return
        with self._start_lock:
            if self._started:
                return
            self._ensure_dirs()
            with self._lock:
                self._records = self._load_records()
            self._started = True
            self._thread = threading.Thread(
                target=self._run,
                name="objectloom-collection-supervisor",
                daemon=True,
            )
            self._thread.start()

    def close(self) -> None:
        self._stop.set()
        with self._condition:
            self._condition.notify_all()
        if (
            self._thread is not None
            and self._thread.is_alive()
            and threading.current_thread() is not self._thread
        ):
            self._thread.join(timeout=3.0)

    def _append_event(
        self,
        record: dict[str, Any],
        event_type: str,
        *,
        candidate_id: str | None = None,
        message: str = "",
    ) -> None:
        events = record.setdefault("events", [])
        events.append(
            CollectionEvent(
                seq=len(events) + 1,
                at=_now(),
                type=event_type,
                candidate_id=candidate_id,
                message=message,
            ).model_dump(mode="json")
        )

    def _public(self, record: dict[str, Any]) -> Collection:
        active = next(
            (
                candidate
                for candidate in record.get("candidates", [])
                if candidate.get("status") in ("queued", "running")
            ),
            None,
        )
        payload = {
            key: copy.deepcopy(record.get(key))
            for key in (
                "id",
                "name",
                "status",
                "created_at",
                "started_at",
                "finished_at",
                "plan",
                "cloud_authorization",
                "candidates",
                "decisions",
                "events",
            )
        }
        if not payload.get("name"):
            payload["name"] = (record.get("plan") or {}).get(
                "name"
            ) or "Untitled collection"
        payload["candidates"] = payload.get("candidates") or []
        payload["decisions"] = payload.get("decisions") or []
        payload["events"] = payload.get("events") or []
        payload["current_candidate_id"] = active.get("id") if active else None
        try:
            return Collection.model_validate(payload)
        except Exception as exc:
            raise StudioError(
                "not_found", "Collection record is unreadable.", 404
            ) from exc

    def _reload_locked(self) -> None:
        disk = self._load_records()
        # Keep in-memory records current; disk is the durable source of truth.
        for collection_id, record in disk.items():
            self._records[collection_id] = record
        for collection_id in list(self._records):
            if collection_id not in disk:
                self._records.pop(collection_id, None)

    # ----- plan validation and immutable plan construction -------------
    def _resolve_scene(
        self, request: CollectionCreateRequest
    ) -> tuple[CollectionSceneSnapshot, list[SceneModeSupport]]:
        scene_input = request.scene
        preset = get_scene(scene_input.scene_id)
        if preset is None:
            raise StudioError("invalid_input", "Unknown photography scene preset.", 400)
        support = next((s for s in preset.modes if s.mode == scene_input.mode), None)
        if support is None or not support.supported:
            raise StudioError(
                "unsupported_scene_mode",
                support.reason
                if support and support.reason
                else (
                    f"Scene mode {scene_input.mode} is not supported for this preview."
                ),
                400,
            )
        original_creative = preset.compiled_prompt
        original_scene_only = preset.scene_only_compiled_prompt
        creative_modified = False
        scene_only_modified = False
        if preset.custom:
            if scene_input.custom_prompt is None or not _brief_has_content(
                scene_input.custom_prompt
            ):
                raise StudioError(
                    "invalid_input",
                    "Custom Scene requires a non-empty scene prompt.",
                    400,
                )
            prompt = scene_input.custom_prompt
            compiled = _compile_brief(prompt)
            if not compiled:
                raise StudioError(
                    "invalid_input", "Custom Scene prompt cannot be empty.", 400
                )
            if len(compiled) > MAX_SCENE_PROMPT_CHARS:
                raise StudioError(
                    "invalid_input",
                    f"Custom Scene prompt must be at most {MAX_SCENE_PROMPT_CHARS} characters.",
                    400,
                )
            scene_only_prompt = (
                scene_input.scene_only_prompt
                if scene_input.scene_only_prompt is not None
                else SceneOnlyPromptInput()
            )
            scene_only_compiled = ""
            prompt_source = "custom"
        else:
            prompt = preset.prompt
            compiled = preset.compiled_prompt
            if scene_input.custom_prompt is not None:
                if not _brief_has_content(scene_input.custom_prompt):
                    raise StudioError(
                        "invalid_input",
                        "Edited Creative / style-consistent prompt cannot be empty.",
                        400,
                    )
                candidate_compiled = _compile_brief(scene_input.custom_prompt)
                if not candidate_compiled:
                    raise StudioError(
                        "invalid_input",
                        "Edited Creative / style-consistent prompt cannot be empty.",
                        400,
                    )
                if len(candidate_compiled) > MAX_SCENE_PROMPT_CHARS:
                    raise StudioError(
                        "invalid_input",
                        f"Scene prompt must be at most {MAX_SCENE_PROMPT_CHARS} characters.",
                        400,
                    )
                if candidate_compiled != preset.compiled_prompt:
                    prompt = scene_input.custom_prompt
                    compiled = candidate_compiled
                    creative_modified = True
            scene_only_prompt = preset.scene_only_prompt
            scene_only_compiled = preset.scene_only_compiled_prompt
            if scene_input.scene_only_prompt is not None:
                if not _brief_has_content(scene_input.scene_only_prompt):
                    raise StudioError(
                        "invalid_input",
                        "Edited Hybrid scene-only prompt cannot be empty.",
                        400,
                    )
                candidate_scene_only = _compile_scene_only(
                    scene_input.scene_only_prompt
                )
                if not candidate_scene_only:
                    raise StudioError(
                        "invalid_input",
                        "Edited Hybrid scene-only prompt cannot be empty.",
                        400,
                    )
                if len(candidate_scene_only) > MAX_SCENE_PROMPT_CHARS:
                    raise StudioError(
                        "invalid_input",
                        "Hybrid scene-only prompt must be at most "
                        f"{MAX_SCENE_PROMPT_CHARS} characters.",
                        400,
                    )
                if candidate_scene_only != preset.scene_only_compiled_prompt:
                    scene_only_prompt = scene_input.scene_only_prompt
                    scene_only_compiled = candidate_scene_only
                    scene_only_modified = True
            prompt_source = (
                "preset_edited"
                if (creative_modified or scene_only_modified)
                else "preset_default"
            )
        if any(
            bool(getattr(scene_only_prompt, name).strip())
            for name in ("scene", "surface", "lighting", "composition", "mood")
        ) or (
            scene_only_prompt.raw_prompt is not None
            and scene_only_prompt.raw_prompt.strip()
        ):
            scene_only_compiled = _compile_scene_only(scene_only_prompt)
            if len(scene_only_compiled) > MAX_SCENE_PROMPT_CHARS:
                raise StudioError(
                    "invalid_input",
                    "Hybrid scene-only prompt must be at most "
                    f"{MAX_SCENE_PROMPT_CHARS} characters.",
                    400,
                )
        snapshot = CollectionSceneSnapshot(
            id=preset.id,
            version=preset.version,
            name=preset.name,
            tagline=preset.tagline,
            mode=scene_input.mode,
            custom=preset.custom,
            prompt=prompt,
            compiled_prompt=compiled,
            original_compiled_prompt=original_creative,
            creative_prompt_modified=creative_modified,
            scene_only_prompt=scene_only_prompt,
            scene_only_compiled_prompt=scene_only_compiled,
            original_scene_only_compiled_prompt=original_scene_only,
            scene_only_prompt_modified=scene_only_modified,
            prompt_source=prompt_source,
        )
        return snapshot, preset.modes

    def _resolve_background(
        self,
        request: CollectionCreateRequest,
        scene_mode: str,
        target_width: int = 0,
        target_height: int = 0,
    ) -> tuple[CollectionBackgroundInfo | None, dict[str, Any]]:
        has_upload = request.background_upload_id is not None
        has_archive = request.historical_background is not None
        if has_upload and has_archive:
            raise StudioError(
                "invalid_input", "Specify only one background source.", 400
            )
        if scene_mode == "scene_locked":
            if not has_upload and not has_archive:
                raise StudioError(
                    "invalid_input",
                    "Scene-locked mode requires a supplied or archived background artifact.",
                    400,
                )
            if has_upload:
                assert request.background_upload_id is not None
                meta, _path = self.uploads.get(
                    request.background_upload_id, "background"
                )
                info = CollectionBackgroundInfo(
                    kind="upload",
                    label=meta["display_name"],
                    width=int(meta["width"]),
                    height=int(meta["height"]),
                    sha256=meta["sha256"],
                    fit_preview=_fit_preview(
                        int(meta["width"]),
                        int(meta["height"]),
                        target_width or int(meta["width"]),
                        target_height or int(meta["height"]),
                    )
                    if target_width and target_height
                    else None,
                )
                return info, {"background_upload_id": request.background_upload_id}
            selected = request.historical_background
            assert selected is not None
            try:
                path, option = catalog.historical_background(
                    self.runs_root,
                    selected.run_id,
                    selected.artifact_key,
                    self.scene_labels,
                )
            except KeyError:
                raise StudioError(
                    "invalid_input",
                    "Selected historical background is unavailable.",
                    400,
                ) from None
            info = CollectionBackgroundInfo(
                kind="archive",
                label=option.label,
                width=option.width,
                height=option.height,
                sha256=sha256_file(path),
                fit_preview=_fit_preview(
                    option.width,
                    option.height,
                    target_width or option.width,
                    target_height or option.height,
                )
                if target_width and target_height
                else None,
            )
            return info, {
                "historical_background": {
                    "run_id": selected.run_id,
                    "artifact_key": selected.artifact_key,
                }
            }
        if has_upload or has_archive:
            raise StudioError(
                "invalid_input",
                "Background selection is only valid in scene-locked mode.",
                400,
            )
        return None, {}

    def _validate_cloud_auth(
        self,
        auth: CollectionCloudAuthorization | None,
        *,
        total_usd: float,
        requires_reference_transfer: bool,
    ) -> CollectionCloudAuthorization:
        if auth is None:
            raise StudioError(
                "cost_authorization_required",
                "Explicit collection cloud cost authorization is required before submission.",
                400,
            )
        if auth.provider != CLOUD_PROVIDER:
            raise StudioError(
                "invalid_input", "Cloud cost authorization provider must be bfl.", 400
            )
        if not auth.acknowledged:
            raise StudioError(
                "cost_authorization_required",
                "Authorize the estimated cloud cost for this collection before submission.",
                400,
            )
        if auth.max_authorized_usd + 1e-9 < total_usd:
            raise StudioError(
                "cost_authorization_mismatch",
                f"Authorized cloud budget does not cover the collection estimate of USD {total_usd:.4f}.",
                409,
            )
        if requires_reference_transfer and not auth.reference_transfer_acknowledged:
            raise StudioError(
                "reference_transfer_not_acknowledged",
                "Acknowledge that Creative cloud candidates transmit the product reference to BFL.",
                400,
            )
        return auth

    def _validate_request(
        self, generation: GenerationRequest
    ) -> tuple[dict[str, Any], Any]:
        with tempfile.TemporaryDirectory(prefix="objectloom-collection-plan-") as td:
            return build_job_spec(
                generation,
                self.uploads,
                self.runs_root,
                Path(td),
                "0" * 32,
                self.supervisor.allow_cloud,
                fixture_mode=self.supervisor.worker_plugin is not None,
            )

    def _build_plan(
        self, request: CollectionCreateRequest, *, preview: bool
    ) -> tuple[CollectionPlan, dict[str, dict[str, Any]]]:
        _meta, _ref_path = self.uploads.get(request.reference_upload_id, "reference")
        info = self.uploads.public(request.reference_upload_id)
        reference = CollectionReferenceInfo(
            upload_id=info.id,
            display_name=info.display_name,
            width=info.normalized_width,
            height=info.normalized_height,
            size_bytes=info.original_size_bytes,
            sha256=info.normalized_sha256,
            original_width=info.original_width,
            original_height=info.original_height,
            normalized_width=info.normalized_width,
            normalized_height=info.normalized_height,
            original_sha256=info.original_sha256,
            normalized_sha256=info.normalized_sha256,
            original_size_bytes=info.original_size_bytes,
            normalized_size_bytes=info.normalized_size_bytes,
            normalization=info.normalization,
        )
        scene_snapshot, _modes = self._resolve_scene(request)
        prompt_lineage = _prompt_lineage_for_scene(scene_snapshot)
        background_info, background_request = self._resolve_background(
            request,
            scene_snapshot.mode,
            target_width=reference.width,
            target_height=reference.height,
        )
        methods_by_id = {
            method.id: method
            for method in available_methods(
                self.supervisor.allow_cloud,
                fixture_mode=self.supervisor.worker_plugin is not None,
            )
        }
        seen: set[str] = set()
        total_candidates = sum(m.candidate_count for m in request.methods)
        if total_candidates > MAX_COLLECTION_CANDIDATES:
            raise StudioError(
                "invalid_input",
                f"A collection may contain at most {MAX_COLLECTION_CANDIDATES} candidates.",
                400,
            )
        selections: list[tuple[CollectionMethodSelection, Any]] = []
        for selection in request.methods:
            if selection.method_id in seen:
                raise StudioError(
                    "invalid_input", "Duplicate method selections are not allowed.", 400
                )
            seen.add(selection.method_id)
            method = methods_by_id.get(selection.method_id)
            if method is None:
                raise StudioError("invalid_input", "Unknown generation method.", 400)
            if not method.enabled:
                raise StudioError(
                    "method_unavailable",
                    method.reason or "Selected method is unavailable.",
                    400,
                )
            if scene_snapshot.mode not in method.scene_modes:
                raise StudioError(
                    "invalid_input",
                    f"{method.label} is not compatible with {_mode_label(scene_snapshot.mode)} mode.",
                    400,
                )
            if selection.candidate_count > method.max_candidates:
                raise StudioError(
                    "invalid_input",
                    f"{method.label} supports at most {method.max_candidates} candidate(s).",
                    400,
                )
            if method.requires_background and background_info is None:
                raise StudioError(
                    "invalid_input",
                    f"{method.label} requires a scene-locked background artifact.",
                    400,
                )
            selections.append((selection, method))

        advanced = request.advanced
        cloud_methods = [m for _s, m in selections if m.requires_cost_authorization]
        price_estimates: dict[str, dict[str, Any]] = {}
        for selection, method in selections:
            if method.requires_cost_authorization:
                price_estimates[method.id] = cloud_estimate_for_model(
                    method.model, advanced.width, advanced.height
                )
        total_credits = float(
            sum(
                float(price_estimates[method.id]["credits"]) * selection.candidate_count
                for selection, method in selections
                if method.requires_cost_authorization
            )
        )
        total_usd = round(
            float(
                sum(
                    float(price_estimates[method.id]["usd"]) * selection.candidate_count
                    for selection, method in selections
                    if method.requires_cost_authorization
                )
            ),
            6,
        )
        requires_reference_transfer = any(
            m.requires_reference_transfer_authorization for _s, m in selections
        )
        cloud_authorization_required = bool(cloud_methods)
        validated_auth: CollectionCloudAuthorization | None = None
        if not preview and cloud_authorization_required:
            validated_auth = self._validate_cloud_auth(
                request.cloud_cost_authorization,
                total_usd=total_usd,
                requires_reference_transfer=requires_reference_transfer,
            )

        planned_items: list[CollectionCandidatePlanItem] = []
        requests: dict[str, dict[str, Any]] = {}
        position = 0
        for selection, method in selections:
            for index in range(selection.candidate_count):
                position += 1
                candidate_id = f"c{position:02d}"
                seed = advanced.seed + index
                if method.requires_background:
                    brief = BriefInput()
                    scene_only_brief: SceneOnlyPromptInput | None = None
                elif method.mode == "hybrid":
                    brief = BriefInput()
                    if not scene_snapshot.scene_only_compiled_prompt:
                        raise StudioError(
                            "invalid_input",
                            "Hybrid generated scenes require an explicit scene-only "
                            "prompt for Custom Scene preset. Provide scene_only_prompt; "
                            "creative/product prompts are not accepted (FC-01).",
                            400,
                        )
                    scene_only_brief = scene_snapshot.scene_only_prompt
                else:
                    brief = scene_snapshot.prompt
                    scene_only_brief = None
                cloud_auth: CloudCostAuthorization | None = None
                estimate = price_estimates.get(method.id)
                if method.requires_cost_authorization:
                    assert method.pricing is not None
                    assert estimate is not None
                    if preview:
                        # Preview validates engine contracts without requiring
                        # final cost authorization; creation re-validates with
                        # the owner's explicit authorization.
                        reference_ack = method.requires_reference_transfer_authorization
                        auth_acknowledged = True
                    else:
                        assert validated_auth is not None
                        reference_ack = method.requires_reference_transfer_authorization
                        auth_acknowledged = True
                    cloud_auth = CloudCostAuthorization(
                        provider="bfl",
                        acknowledged=auth_acknowledged,
                        estimated_credits=float(estimate["credits"]),
                        estimated_usd=float(estimate["usd"]),
                        max_authorized_usd=float(estimate["usd"]),
                        reference_transfer_acknowledged=reference_ack,
                    )
                generation = GenerationRequest(
                    mode=method.mode,
                    reference_upload_ids=[request.reference_upload_id],
                    brief=brief,
                    scene_only_brief=scene_only_brief,
                    backend=method.backend if method.mode != "fidelity" else None,
                    model=method.model if method.backend == "cloud" else None,
                    quantization=(
                        advanced.quantization
                        if method.backend == "local" and not method.requires_background
                        else None
                    ),
                    seed=seed,
                    steps=advanced.steps,
                    width=advanced.width,
                    height=advanced.height,
                    background_upload_id=background_request.get("background_upload_id")
                    if method.requires_background
                    else None,
                    historical_background=background_request.get(
                        "historical_background"
                    )
                    if method.requires_background
                    else None,
                    shadow=advanced.shadow,
                    alpha_policy=advanced.alpha_policy,
                    cloud_cost_authorization=cloud_auth,
                    prompt_lineage=prompt_lineage,
                )
                _spec, summary = self._validate_request(generation)
                estimated_credits = (
                    float(estimate["credits"]) if estimate is not None else 0.0
                )
                estimated_usd = float(estimate["usd"]) if estimate is not None else 0.0
                model_seed = (
                    summary.seed
                    if summary.seed is not None
                    else (None if not cloud_model_supports_seed(method.model) else seed)
                )
                model_steps = (
                    summary.steps
                    if summary.steps is not None
                    else (
                        None
                        if not cloud_model_supports_steps(method.model)
                        else advanced.steps
                    )
                )
                item = CollectionCandidatePlanItem(
                    id=candidate_id,
                    position=position,
                    label=f"{method.label} · {index + 1:02d}",
                    method_id=method.id,
                    method_label=method.label,
                    mode=method.mode,
                    backend=summary.backend or method.backend,
                    model=summary.model,
                    quantization=summary.quantization,
                    seed=model_seed,
                    steps=model_steps,
                    width=summary.width,
                    height=summary.height,
                    scene_id=scene_snapshot.id,
                    scene_name=scene_snapshot.name,
                    scene_version=scene_snapshot.version,
                    scene_mode=scene_snapshot.mode,
                    estimated_credits=float(estimated_credits),
                    estimated_usd=float(estimated_usd),
                    requires_reference_transfer=bool(
                        method.requires_reference_transfer_authorization
                    ),
                    deterministic=bool(method.deterministic),
                )
                planned_items.append(item)
                requests[candidate_id] = generation.model_dump(mode="json")

        warnings: list[str] = []
        if reference.normalization is not None and reference.normalization.applied:
            warnings.append(
                "Reference normalized from original "
                f"{reference.original_width} × {reference.original_height} to working "
                f"{reference.normalized_width} × {reference.normalized_height}; "
                "exact-pixel preservation checks are relative to the normalized "
                "working reference."
            )
        if scene_snapshot.prompt_source == "preset_edited":
            edited = []
            if scene_snapshot.creative_prompt_modified:
                edited.append("Creative")
            if scene_snapshot.scene_only_prompt_modified:
                edited.append("Hybrid scene-only")
            warnings.append(
                "Per-collection scene prompt edited (" + " and ".join(edited) + "); "
                f"original preset {scene_snapshot.id} v{scene_snapshot.version} is preserved, "
                "and effective prompts/overrides are included in the immutable plan hash."
            )
        if scene_snapshot.mode == "scene_locked":
            warnings.append(
                "Scene-locked mode reuses the exact selected background artifact; identical background pixels across generative methods are not promised."
            )
            if scene_snapshot.prompt_source == "preset_edited":
                warnings.append(
                    "Scene-locked background artifact is not modified by generative prompt edits; editing prompts does not modify or regenerate the locked background."
                )
        if cloud_authorization_required:
            warnings.append(
                "Cloud candidates require explicit per-collection cost authorization and are never retried automatically or replaced by a local fallback."
            )
        if any(method.model == FLUX31_QUALITY_MODEL_CLOUD for _s, method in selections):
            warnings.append(
                "FLUX 3.1 Image Quality supports Creative reference editing only with no seed, steps or guidance controls; estimates use the conservative output tier list price and provider-reported cost is recorded separately."
            )
        if scene_snapshot.mode == "scene_locked" and background_info is not None:
            fit = background_info.fit_preview
            if fit is not None:
                warnings.append(
                    "Scene-locked background fit: "
                    + (
                        "dimensions match the working reference canvas; pixels are used unchanged."
                        if fit.policy == "unchanged_matching_dimensions"
                        else f"centered cover-crop {fit.source_size[0]}x{fit.source_size[1]} -> {fit.target_size[0]}x{fit.target_size[1]}, cropping {fit.cropped_source_area_fraction * 100:.2f}% of source area (no stretching)."
                    )
                )
        if any(item.deterministic for item in planned_items):
            warnings.append(
                "Fidelity and locked-background Hybrid are deterministic composites and are limited to one candidate per method."
            )
        if len(selections) > 1 or any(
            item.mode in ("creative", "hybrid") and not item.deterministic
            for item in planned_items
        ):
            warnings.append(
                "Creative and composite methods carry different preservation guarantees and may differ in framing or resolution; do not treat them as a controlled single-variable comparison."
            )
        methods = [
            CollectionMethodSelection(
                method_id=s.method_id, candidate_count=s.candidate_count
            )
            for s in request.methods
        ]
        effective_name = (request.name or "").strip()[:120] or "Untitled collection"
        hash_payload = {
            "name": effective_name,
            "reference": reference.model_dump(mode="json"),
            "scene": scene_snapshot.model_dump(mode="json"),
            "background": background_info.model_dump(mode="json")
            if background_info
            else None,
            "methods": [m.model_dump(mode="json") for m in methods],
            "advanced": advanced.model_dump(mode="json"),
            "candidates": [item.model_dump(mode="json") for item in planned_items],
        }
        plan = CollectionPlan(
            plan_hash=_canonical_hash(hash_payload),
            name=effective_name,
            reference=reference,
            scene=scene_snapshot,
            background=background_info,
            methods=methods,
            candidates=planned_items,
            candidate_count=len(planned_items),
            estimated_credits=round(total_credits, 6),
            estimated_usd=total_usd,
            cloud_authorization_required=cloud_authorization_required,
            reference_transfer_required=requires_reference_transfer,
            warnings=warnings,
        )
        return plan, requests

    def preview_plan(self, request: CollectionCreateRequest) -> CollectionPlan:
        plan, _requests = self._build_plan(request, preview=True)
        return plan

    # ----- public collection operations --------------------------------
    def create(
        self, request: CollectionCreateRequest, idempotency_key: str | None = None
    ) -> tuple[Collection, bool]:
        if idempotency_key is not None and not IDEMPOTENCY_KEY.fullmatch(
            idempotency_key
        ):
            raise StudioError(
                "invalid_input",
                "Idempotency-Key must be 1-200 printable characters.",
                400,
            )
        self.ensure_started()
        plan, requests = self._build_plan(request, preview=False)
        if request.expected_plan_hash and request.expected_plan_hash != plan.plan_hash:
            raise StudioError(
                "plan_changed",
                "The inspected generation plan no longer matches the current plan. Refresh the plan before generating.",
                409,
            )
        payload_hash = _canonical_hash(request.model_dump(mode="json"))
        with self._lock:
            self._reload_locked()
            idem_path = (
                self.idempotency_root
                / f"{hashlib.sha256(idempotency_key.encode('utf-8')).hexdigest()}.json"
                if idempotency_key is not None
                else None
            )
            if idem_path is not None and idem_path.is_file():
                try:
                    stored = json.loads(idem_path.read_text(encoding="utf-8"))
                except (OSError, ValueError, TypeError):
                    stored = {}
                if stored.get("payload_hash") != payload_hash:
                    raise StudioError(
                        "conflict",
                        "Idempotency-Key was already used with a different collection request.",
                        409,
                    )
                existing = self._records.get(stored.get("collection_id", ""))
                if existing is None:
                    raise StudioError("not_found", "Collection unavailable.", 404)
                return self._public(existing), False
            now = _now()
            collection_id = uuid.uuid4().hex
            record: dict[str, Any] = {
                "id": collection_id,
                "name": plan.name,
                "status": "queued",
                "created_at": now,
                "started_at": None,
                "finished_at": None,
                "plan": plan.model_dump(mode="json"),
                "cloud_authorization": request.cloud_cost_authorization.model_dump(
                    mode="json"
                )
                if request.cloud_cost_authorization is not None
                else None,
                "requests": requests,
                "candidates": [
                    CollectionCandidate(
                        **item.model_dump(mode="json"),
                        origin="planned",
                        status="pending",
                    ).model_dump(mode="json")
                    for item in plan.candidates
                ],
                "decisions": [],
                "events": [],
            }
            self._append_event(record, "collection_created", message=plan.plan_hash)
            self._records[collection_id] = record
            self._save(record)
            if idem_path is not None:
                self.idempotency_root.mkdir(parents=True, exist_ok=True)
                write_json_atomic(
                    idem_path,
                    {
                        "payload_hash": payload_hash,
                        "collection_id": collection_id,
                        "created_at": now,
                    },
                )
            self._condition.notify_all()
            return self._public(record), True

    def list_collections(self) -> list[Collection]:
        self.ensure_started()
        with self._lock:
            self._reload_locked()
            ordered = sorted(
                self._records.values(),
                key=lambda item: (item["created_at"], item["id"]),
                reverse=True,
            )
            return [self._public(record) for record in ordered]

    def get(self, collection_id: str) -> Collection:
        self.ensure_started()
        with self._lock:
            self._reload_locked()
            record = self._records.get(collection_id)
            if record is None:
                raise StudioError("not_found", "Collection unavailable.", 404)
            return self._public(record)

    def _run_output_info(
        self, run_id: str
    ) -> tuple[str | None, int | None, int | None]:
        try:
            run_dir = catalog.directory(self.runs_root, run_id)
            manifest = catalog.manifest(run_dir)
            output = (manifest.get("artifacts") or {}).get("output") or {}
            path = catalog.local_file(run_dir, "output.png")
            if path is None:
                return None, None, None
            actual = sha256_file(path)
            recorded = output.get("sha256")
            if isinstance(recorded, str) and recorded and recorded != actual:
                return None, None, None
            width, height = catalog.image_size(path)
            return actual, width, height
        except Exception:  # noqa: BLE001
            return None, None, None

    def _apply_job_to_candidate(
        self, candidate: dict[str, Any], job: GenerationJob
    ) -> bool:
        changed = False
        old_status = candidate.get("status")
        if job.status == "queued":
            if old_status != "queued":
                candidate["status"] = "queued"
                changed = True
        elif job.status == "running":
            if old_status != "running" or candidate.get("started_at") != job.started_at:
                candidate["status"] = "running"
                candidate["started_at"] = job.started_at
                changed = True
        elif job.status == "succeeded":
            if old_status != "succeeded":
                candidate["status"] = "succeeded"
                candidate["run_id"] = job.run_id
                candidate["error"] = None
                candidate["started_at"] = job.started_at or candidate.get("started_at")
                candidate["finished_at"] = job.finished_at
                if job.cost is not None:
                    candidate["cost"] = job.cost.model_dump(mode="json")
                sha, width, height = (
                    self._run_output_info(job.run_id)
                    if job.run_id
                    else (None, None, None)
                )
                candidate["output_sha256"] = sha
                candidate["output_width"] = width
                candidate["output_height"] = height
                changed = True
        elif job.status == "failed":
            if old_status != "failed":
                candidate["status"] = "failed"
                candidate["error"] = (
                    job.error.model_dump(mode="json")
                    if job.error is not None
                    else {"code": "generation_failed", "message": "Generation failed."}
                )
                candidate["started_at"] = job.started_at or candidate.get("started_at")
                candidate["finished_at"] = job.finished_at
                if job.cost is not None:
                    candidate["cost"] = job.cost.model_dump(mode="json")
                changed = True
        elif job.status == "cancelled" and old_status != "cancelled":
            candidate["status"] = "cancelled"
            candidate["error"] = (
                job.error.model_dump(mode="json")
                if job.error is not None
                else {"code": "cancelled", "message": "Generation was cancelled."}
            )
            candidate["finished_at"] = job.finished_at
            if job.cost is not None:
                candidate["cost"] = job.cost.model_dump(mode="json")
            changed = True
        return changed

    def _advance_locked(self, record: dict[str, Any]) -> bool:
        changed = False
        now = _now()
        # Reconcile active child jobs first.
        for candidate in record.get("candidates", []):
            if candidate.get("status") not in ("queued", "running"):
                continue
            job_id = candidate.get("job_id")
            if not job_id:
                candidate["status"] = "failed"
                candidate["error"] = {
                    "code": "interrupted",
                    "message": "Candidate lost its job reference before completion.",
                }
                candidate["finished_at"] = now
                self._append_event(
                    record,
                    "candidate_failed",
                    candidate_id=candidate.get("id"),
                    message="interrupted",
                )
                changed = True
                continue
            try:
                job = self.supervisor.get(job_id)
            except StudioError as exc:
                if exc.code == "not_found":
                    candidate["status"] = "failed"
                    candidate["error"] = {
                        "code": "interrupted",
                        "message": "Child job record was lost before completion.",
                    }
                    candidate["finished_at"] = now
                    self._append_event(
                        record,
                        "candidate_failed",
                        candidate_id=candidate.get("id"),
                        message="interrupted",
                    )
                    changed = True
                continue
            old_status = candidate.get("status")
            if self._apply_job_to_candidate(candidate, job):
                changed = True
                new_status = candidate.get("status")
                if new_status == "running" and old_status != "running":
                    self._append_event(
                        record,
                        "candidate_started",
                        candidate_id=candidate.get("id"),
                        message=job.id,
                    )
                elif new_status == "succeeded":
                    self._append_event(
                        record,
                        "candidate_succeeded",
                        candidate_id=candidate.get("id"),
                        message=job.run_id or "",
                    )
                elif new_status == "failed":
                    error = candidate.get("error") or {}
                    self._append_event(
                        record,
                        "candidate_failed",
                        candidate_id=candidate.get("id"),
                        message=str(error.get("message", "Generation failed."))[:240],
                    )
                elif new_status == "cancelled":
                    self._append_event(
                        record,
                        "candidate_cancelled",
                        candidate_id=candidate.get("id"),
                    )
            if candidate.get("status") in ("queued", "running"):
                if record.get("status") == "queued":
                    record["status"] = "running"
                    changed = True
                if record.get("started_at") is None:
                    record["started_at"] = job.started_at or job.created_at
                    changed = True

        # Sequential execution: one active child job per collection.
        active = any(
            c.get("status") in ("queued", "running")
            for c in record.get("candidates", [])
        )
        if not active and record.get("status") not in TERMINAL_COLLECTION:
            pending = sorted(
                (
                    c
                    for c in record.get("candidates", [])
                    if c.get("status") == "pending"
                ),
                key=lambda c: c.get("position", 0),
            )
            if pending:
                candidate = pending[0]
                candidate_id = candidate["id"]
                request_data = record.get("requests", {}).get(candidate_id)
                if not isinstance(request_data, dict):
                    candidate["status"] = "failed"
                    candidate["error"] = {
                        "code": "invalid_configuration",
                        "message": "Stored candidate request is unavailable.",
                    }
                    candidate["finished_at"] = now
                    self._append_event(
                        record,
                        "candidate_failed",
                        candidate_id=candidate_id,
                        message="invalid_configuration",
                    )
                    changed = True
                else:
                    try:
                        generation = GenerationRequest.model_validate(request_data)
                        job, _created = self.supervisor.submit(
                            generation,
                            idempotency_key=f"objectloom-collection:{record['id']}:{candidate_id}",
                        )
                    except StudioError as exc:
                        if exc.code == "queue_full":
                            return changed
                        candidate["status"] = "failed"
                        candidate["error"] = {
                            "code": exc.code,
                            "message": exc.message,
                        }
                        candidate["finished_at"] = now
                        self._append_event(
                            record,
                            "candidate_failed",
                            candidate_id=candidate_id,
                            message=exc.message[:240],
                        )
                        changed = True
                    else:
                        candidate["job_id"] = job.id
                        candidate["status"] = (
                            job.status
                            if job.status in ("queued", "running")
                            else "queued"
                        )
                        candidate["error"] = None
                        record["status"] = "running"
                        if record.get("started_at") is None:
                            record["started_at"] = job.started_at or job.created_at
                        self._append_event(
                            record,
                            "candidate_queued",
                            candidate_id=candidate_id,
                            message=job.id,
                        )
                        changed = True

        # Finalize when no pending or active candidates remain.
        if record.get("status") not in TERMINAL_COLLECTION:
            statuses = [c.get("status") for c in record.get("candidates", [])]
            if statuses and all(
                status not in ("pending", "queued", "running") for status in statuses
            ):
                succeeded = sum(1 for status in statuses if status == "succeeded")
                failed = sum(1 for status in statuses if status == "failed")
                cancelled = sum(1 for status in statuses if status == "cancelled")
                if succeeded == len(statuses):
                    final_status = "succeeded"
                elif succeeded > 0:
                    final_status = "partial"
                else:
                    final_status = "failed"
                record["status"] = final_status
                record["finished_at"] = now
                self._append_event(
                    record,
                    f"collection_{final_status}",
                    message=(
                        f"{succeeded} succeeded, {failed} failed, {cancelled} cancelled"
                    ),
                )
                changed = True
        return changed

    def _run(self) -> None:
        self.ensure_started()
        while not self._stop.is_set():
            changed_any = False
            with self._lock:
                if not self._records:
                    self._records = self._load_records()
                else:
                    self._reload_locked()
                for record in list(self._records.values()):
                    if record.get("status") in TERMINAL_COLLECTION:
                        continue
                    try:
                        changed = self._advance_locked(record)
                    except Exception:  # noqa: BLE001
                        changed = False
                    if changed:
                        self._save(record)
                        changed_any = True
            if not changed_any:
                with self._condition:
                    self._condition.wait(timeout=self.poll_interval)

    def cancel(self, collection_id: str) -> Collection:
        self.ensure_started()
        with self._lock:
            self._reload_locked()
            record = self._records.get(collection_id)
            if record is None:
                raise StudioError("not_found", "Collection unavailable.", 404)
            if record.get("status") in TERMINAL_COLLECTION:
                return self._public(record)
            now = _now()
            active = next(
                (
                    candidate
                    for candidate in record.get("candidates", [])
                    if candidate.get("status") in ("queued", "running")
                    and candidate.get("job_id")
                ),
                None,
            )
            for candidate in record.get("candidates", []):
                if candidate.get("status") == "pending":
                    candidate["status"] = "cancelled"
                    candidate["error"] = {
                        "code": "cancelled",
                        "message": "Collection was cancelled before this candidate started.",
                    }
                    candidate["finished_at"] = now
                    self._append_event(
                        record,
                        "candidate_cancelled",
                        candidate_id=candidate.get("id"),
                        message="Collection cancelled before start.",
                    )
            if active is not None:
                job_id = active["job_id"]
                try:
                    job = self.supervisor.cancel(job_id)
                except StudioError:
                    job = None
                if job is not None:
                    if self._apply_job_to_candidate(active, job):
                        new_status = active.get("status")
                        if new_status == "succeeded":
                            self._append_event(
                                record,
                                "candidate_succeeded",
                                candidate_id=active.get("id"),
                                message=job.run_id or "",
                            )
                        elif new_status == "failed":
                            error = active.get("error") or {}
                            self._append_event(
                                record,
                                "candidate_failed",
                                candidate_id=active.get("id"),
                                message=str(error.get("message", "Generation failed."))[
                                    :240
                                ],
                            )
                        elif new_status == "cancelled":
                            self._append_event(
                                record,
                                "candidate_cancelled",
                                candidate_id=active.get("id"),
                            )
                else:
                    active["status"] = "cancelled"
                    active["error"] = {
                        "code": "cancelled",
                        "message": "Generation was cancelled.",
                    }
                    active["finished_at"] = now
                    self._append_event(
                        record,
                        "candidate_cancelled",
                        candidate_id=active.get("id"),
                    )
            else:
                for candidate in record.get("candidates", []):
                    if candidate.get("status") in ("queued", "running"):
                        candidate["status"] = "cancelled"
                        candidate["error"] = {
                            "code": "cancelled",
                            "message": "Generation was cancelled.",
                        }
                        candidate["finished_at"] = now
                        self._append_event(
                            record,
                            "candidate_cancelled",
                            candidate_id=candidate.get("id"),
                        )
            record["status"] = "cancelled"
            record["finished_at"] = now
            self._append_event(record, "collection_cancelled")
            self._save(record)
            self._condition.notify_all()
            return self._public(record)

    def decision(
        self,
        collection_id: str,
        candidate_id: str,
        request: CollectionDecisionRequest,
    ) -> Collection:
        self.ensure_started()
        with self._lock:
            self._reload_locked()
            record = self._records.get(collection_id)
            if record is None:
                raise StudioError("not_found", "Collection unavailable.", 404)
            if not CANDIDATE_ID.fullmatch(candidate_id):
                raise StudioError(
                    "invalid_input", "Candidate identifier is invalid.", 400
                )
            candidate = next(
                (
                    item
                    for item in record.get("candidates", [])
                    if item.get("id") == candidate_id
                ),
                None,
            )
            if candidate is None:
                raise StudioError("not_found", "Candidate unavailable.", 404)
            if candidate.get("status") != "succeeded" or not candidate.get("run_id"):
                raise StudioError(
                    "candidate_unavailable",
                    "Only a succeeded candidate with an immutable artifact can receive a review decision.",
                    400,
                )
            reviewer = request.reviewer.strip()
            if not reviewer or reviewer.lower() == "unassigned":
                raise StudioError(
                    "invalid_input",
                    "Reviewer identity is required for an explicit review decision.",
                    400,
                )
            reason = request.reason.strip()
            if request.decision == "rejected" and not reason:
                raise StudioError(
                    "invalid_input",
                    "A rejection reason is required.",
                    400,
                )
            if request.decision == "rejected" and len(reason) < 3:
                raise StudioError(
                    "invalid_input",
                    "A meaningful rejection reason is required.",
                    400,
                )
            run_id = candidate["run_id"]
            actual_sha, _width, _height = self._run_output_info(run_id)
            if not actual_sha:
                raise StudioError(
                    "candidate_unavailable",
                    "Candidate output artifact failed hash verification.",
                    409,
                )
            recorded_sha = candidate.get("output_sha256")
            if recorded_sha and recorded_sha != actual_sha:
                raise StudioError(
                    "candidate_changed",
                    "Candidate artifact hash no longer matches the recorded candidate.",
                    409,
                )
            if not recorded_sha:
                candidate["output_sha256"] = actual_sha
            decision = CollectionDecisionRecord(
                id=uuid.uuid4().hex,
                collection_id=collection_id,
                candidate_id=candidate_id,
                candidate_run_id=run_id,
                candidate_sha256=actual_sha,
                decision=request.decision,
                reviewer=reviewer,
                reason=reason,
                review_checklist=request.review_checklist or ReviewChecklist(),
                created_at=_now(),
                scope="collection_identity_review",
                commercial_publication_approval=False,
            )
            record.setdefault("decisions", []).append(decision.model_dump(mode="json"))
            self._append_event(
                record,
                f"review_{request.decision}",
                candidate_id=candidate_id,
                message=reason[:240],
            )
            self._save(record)
            return self._public(record)

    def regenerate(
        self,
        collection_id: str,
        candidate_id: str,
        request: CollectionRegenerateRequest,
    ) -> Collection:
        self.ensure_started()
        with self._lock:
            self._reload_locked()
            record = self._records.get(collection_id)
            if record is None:
                raise StudioError("not_found", "Collection unavailable.", 404)
            if not CANDIDATE_ID.fullmatch(candidate_id):
                raise StudioError(
                    "invalid_input", "Candidate identifier is invalid.", 400
                )
            candidate = next(
                (
                    item
                    for item in record.get("candidates", [])
                    if item.get("id") == candidate_id
                ),
                None,
            )
            if candidate is None:
                raise StudioError("not_found", "Candidate unavailable.", 404)
            if candidate.get("status") in ("pending", "queued", "running"):
                raise StudioError(
                    "candidate_active",
                    "Wait for the candidate to finish before regenerating it.",
                    409,
                )
            if candidate.get("deterministic"):
                raise StudioError(
                    "deterministic_candidate",
                    "Deterministic composite candidates cannot be regenerated as different outputs.",
                    400,
                )
            if (
                request.expected_candidate_sha256
                and candidate.get("output_sha256")
                and request.expected_candidate_sha256 != candidate["output_sha256"]
            ):
                raise StudioError(
                    "candidate_changed",
                    "Candidate hash does not match the inspected candidate.",
                    409,
                )
            original_request = record.get("requests", {}).get(candidate_id)
            if not isinstance(original_request, dict):
                raise StudioError(
                    "invalid_configuration",
                    "Stored candidate request is unavailable.",
                    400,
                )
            method = next(
                (
                    m
                    for m in available_methods(
                        self.supervisor.allow_cloud,
                        fixture_mode=self.supervisor.worker_plugin is not None,
                    )
                    if m.id == candidate["method_id"]
                ),
                None,
            )
            if method is None or not method.enabled:
                raise StudioError(
                    "method_unavailable",
                    method.reason
                    if method and method.reason
                    else "Selected method is unavailable.",
                    400,
                )
            data = copy.deepcopy(original_request)
            new_position = (
                max(int(c.get("position", 0)) for c in record.get("candidates", [])) + 1
            )
            if new_position > MAX_COLLECTION_CANDIDATES:
                raise StudioError(
                    "invalid_input",
                    f"A collection may contain at most {MAX_COLLECTION_CANDIDATES} candidates including regenerations.",
                    400,
                )
            new_id = f"c{new_position:02d}"
            while any(c.get("id") == new_id for c in record.get("candidates", [])):
                new_position += 1
                new_id = f"c{new_position:02d}"
            max_seed = max(
                int(c.get("seed") or 0) for c in record.get("candidates", [])
            )
            new_seed = max_seed + 1
            data["seed"] = new_seed
            regen_estimate = (
                cloud_estimate_for_model(
                    method.model,
                    int(data.get("width") or 0),
                    int(data.get("height") or 0),
                )
                if method.requires_cost_authorization
                else None
            )
            if method.requires_cost_authorization:
                assert method.pricing is not None
                assert regen_estimate is not None
                auth = self._validate_cloud_auth(
                    request.cloud_cost_authorization,
                    total_usd=float(regen_estimate["usd"]),
                    requires_reference_transfer=method.requires_reference_transfer_authorization,
                )
                assert auth is not None
                data["cloud_cost_authorization"] = CloudCostAuthorization(
                    provider="bfl",
                    acknowledged=True,
                    estimated_credits=float(regen_estimate["credits"]),
                    estimated_usd=float(regen_estimate["usd"]),
                    max_authorized_usd=float(regen_estimate["usd"]),
                    reference_transfer_acknowledged=method.requires_reference_transfer_authorization,
                ).model_dump(mode="json")
            generation = GenerationRequest.model_validate(data)
            _spec, summary = self._validate_request(generation)
            item = CollectionCandidatePlanItem(
                id=new_id,
                position=new_position,
                label=f"{method.label} · {new_position:02d}",
                method_id=method.id,
                method_label=method.label,
                mode=method.mode,
                backend=summary.backend or method.backend,
                model=summary.model,
                quantization=summary.quantization,
                seed=(
                    summary.seed
                    if summary.seed is not None
                    else (
                        None
                        if not cloud_model_supports_seed(method.model)
                        else new_seed
                    )
                ),
                steps=(
                    summary.steps
                    if summary.steps is not None
                    else (
                        None
                        if not cloud_model_supports_steps(method.model)
                        else int(data.get("steps") or 16)
                    )
                ),
                width=summary.width,
                height=summary.height,
                scene_id=candidate["scene_id"],
                scene_name=candidate["scene_name"],
                scene_version=candidate["scene_version"],
                scene_mode=candidate["scene_mode"],
                estimated_credits=float(regen_estimate["credits"])
                if regen_estimate is not None
                else 0.0,
                estimated_usd=float(regen_estimate["usd"])
                if regen_estimate is not None
                else 0.0,
                requires_reference_transfer=bool(
                    method.requires_reference_transfer_authorization
                ),
                deterministic=bool(method.deterministic),
            )
            new_candidate = CollectionCandidate(
                **item.model_dump(mode="json"),
                origin="regenerated",
                regenerated_from=candidate_id,
                status="pending",
            )
            record.setdefault("requests", {})[new_id] = generation.model_dump(
                mode="json"
            )
            record.setdefault("candidates", []).append(
                new_candidate.model_dump(mode="json")
            )
            self._append_event(
                record,
                "candidate_regenerated",
                candidate_id=new_id,
                message=f"New candidate from {candidate_id}; original candidate preserved.",
            )
            if record.get("status") in TERMINAL_COLLECTION:
                record["status"] = "queued"
                record["finished_at"] = None
            self._save(record)
            self._condition.notify_all()
            return self._public(record)

    def export_plan(self, collection_id: str) -> CollectionExportPlan:
        """Read-only approved-only export eligibility snapshot."""
        self.ensure_started()
        with self._lock:
            self._reload_locked()
            record = self._records.get(collection_id)
            if record is None:
                raise StudioError("not_found", "Collection unavailable.", 404)
            snapshot = copy.deepcopy(record)
        return build_export_plan(snapshot, self.runs_root)

    def export_package(
        self, collection_id: str, request: CollectionExportRequest | None = None
    ) -> tuple[Path, dict[str, Any]]:
        """Build an approved-only ZIP from one frozen collection snapshot."""
        self.ensure_started()
        with self._lock:
            self._reload_locked()
            record = self._records.get(collection_id)
            if record is None:
                raise StudioError("not_found", "Collection unavailable.", 404)
            snapshot = copy.deepcopy(record)
        expected = request.expected_snapshot_hash if request is not None else None
        return build_export_package(
            snapshot,
            self.runs_root,
            self.state_root,
            expected_snapshot_hash=expected,
        )
