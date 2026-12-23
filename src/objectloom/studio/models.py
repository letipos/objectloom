"""Browser-facing projections of local records."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Kind = Literal["creative", "hybrid", "fidelity", "evaluation", "legacy", "unknown"]
Mode = Literal["fidelity", "creative", "hybrid"]
JobMode = Literal["fidelity", "creative", "hybrid", "evaluation"]
JobStatus = Literal["queued", "running", "succeeded", "failed", "cancelled"]
AnnotationStatus = Literal["draft", "approved"]
SceneMode = Literal["style_consistent", "scene_guided", "scene_locked"]
CollectionCandidateStatus = Literal[
    "pending", "queued", "running", "succeeded", "failed", "cancelled"
]
CollectionStatus = Literal[
    "queued", "running", "succeeded", "partial", "failed", "cancelled"
]
CollectionDecision = Literal["approved", "rejected"]


class Artifact(BaseModel):
    key: str
    width: int
    height: int


class Run(BaseModel):
    id: str
    kind: Kind
    title: str
    status: str
    started: str | None = None
    backend: str | None = None
    model: str | None = None
    seed: int | None = None
    steps: int | None = None
    seconds: float | None = None
    reference_name: str | None = None
    prompt: str | None = None
    shadow: bool | None = None
    background: str | None = None
    quantization: str | None = None
    background_run_id: str | None = None
    composition_backend: str | None = None
    scene_backend: str | None = None
    background_origin_run_id: str | None = None
    provider_request_id: str | None = None
    cost_status: str | None = None
    provider_credits: float | None = None
    cost_usd: float | None = None
    opaque_coverage_of_image: float | None = None
    opaque_coverage_of_nontransparent_mask: float | None = None
    artifacts: list[Artifact] = Field(default_factory=list)


class Metric(BaseModel):
    name: str
    value: float | None
    unit: str | None = None
    method: str
    status: str
    limitation: str | None = None
    definition: str | None = None
    applicability: str | None = None
    details: dict[str, Any] | None = None


class Evidence(BaseModel):
    id: str
    candidate_id: str
    candidate_hash: str | None
    reference_hash: str | None
    binding: Literal["matched", "unavailable", "mismatch"]
    annotations: Literal["bound", "partial", "mismatch", "missing"]
    patches: str
    preservation: Literal["verified", "failed", "unavailable"]
    opaque_pixels: int | None
    mismatches: int | None
    definition: str | None
    review: Literal["unreviewed", "accepted", "rejected"]
    reviewer: str | None
    reason: str | None
    metrics: list[Metric]
    overlays: list[str]


class BackgroundOption(BaseModel):
    run_id: str
    artifact_key: str
    label: str
    title: str
    width: int
    height: int
    source_kind: str


class UploadNormalizationInfo(BaseModel):
    applied: bool
    resized: bool
    exif_transposed: bool
    original_width: int
    original_height: int
    oriented_width: int
    oriented_height: int
    normalized_width: int
    normalized_height: int
    scale: float
    resampling: str | None = None
    exif_orientation: int | None = None
    source_mode: str
    color_policy: str
    output_media_type: str
    max_source_pixels: int
    max_working_pixels: int
    max_dimension: int


class UploadInfo(BaseModel):
    id: str
    kind: Literal["reference", "background"]
    display_name: str
    width: int
    height: int
    size_bytes: int
    sha256: str
    media_type: str
    original_width: int = 0
    original_height: int = 0
    normalized_width: int = 0
    normalized_height: int = 0
    original_sha256: str = ""
    normalized_sha256: str = ""
    original_size_bytes: int = 0
    normalized_size_bytes: int = 0
    normalized_media_type: str = ""
    normalized_display_name: str = ""
    normalization: UploadNormalizationInfo | None = None


class PricingTier(BaseModel):
    tier: str
    max_output_pixels: int
    credits: float
    usd: float
    currency: str = "USD"


class CloudPricing(BaseModel):
    provider: str
    model: str
    estimated_credits_per_image: float
    estimated_usd_per_image: float
    currency: str = "USD"
    basis: str
    pricing_tiers: list[PricingTier] = Field(default_factory=list)


class CloudModelCapability(BaseModel):
    model: str
    label: str
    modes: list[str] = Field(default_factory=lambda: ["creative"])
    operations: list[str] = Field(default_factory=list)
    supports_text_to_image: bool = True
    supports_reference_edit: bool = False
    supports_mask: bool = False
    max_reference_images: int = 0
    supports_seed: bool = False
    supports_steps: bool = False
    supports_guidance: bool = False
    supports_quantization: bool = False
    min_width: int | None = None
    max_width: int | None = None
    min_height: int | None = None
    max_height: int | None = None
    min_pixels: int | None = None
    max_pixels: int | None = None
    max_aspect_ratio: float | None = None
    dimension_multiple_of: int | None = None
    output_formats: list[str] = Field(default_factory=lambda: ["png"])
    pricing: CloudPricing | None = None
    pricing_tiers: list[PricingTier] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class BackendCapabilityInfo(BaseModel):
    id: str
    label: str
    enabled: bool
    reason: str | None = None
    supported_models: list[str] = Field(default_factory=list)
    supports_text_to_image: bool = True
    supports_reference_edit: bool = False
    max_reference_images: int = 0
    supported_quantizations: list[str] = Field(default_factory=list)
    verified_quantizations: list[str] = Field(default_factory=list)
    unverified_quantizations: list[str] = Field(default_factory=list)
    default_quantization: str | None = None
    default_model: str = ""
    default_steps: int = 16
    default_dimensions: list[int] = Field(default_factory=lambda: [1024, 1024])
    requires_dimensions_multiple_of: int = 16
    pricing: CloudPricing | None = None
    disclosure: str | None = None
    model_capabilities: list[CloudModelCapability] = Field(default_factory=list)


class RuntimeStatus(BaseModel):
    """Authoritative runtime readiness for honest Studio indicators/preflight."""

    fixture_mode: bool = False
    environment: Literal["fixture", "virtualenv", "system"] = "system"
    python_version: str = ""
    local_available: bool = False
    local_reason: str | None = None
    local_components: dict[str, bool] = Field(default_factory=dict)
    cloud_opt_in: bool = False
    cloud_credentials_available: bool = False
    cloud_enabled: bool = False
    cloud_status: Literal[
        "disabled_by_default", "missing_credentials", "enabled", "no_models"
    ] = "disabled_by_default"
    cloud_reason: str | None = None
    cloud_models_available: bool = False


class Capabilities(BaseModel):
    modes: list[Mode]
    backends: list[BackendCapabilityInfo]
    default_mode: Mode = "creative"
    max_reference_images: int
    max_upload_bytes: int
    max_image_pixels: int
    max_source_image_pixels: int = 64_000_000
    max_job_input_bytes: int
    max_job_input_pixels: int
    min_dimension: int
    max_dimension: int
    dimension_multiple: int
    upload_media_types: list[str]
    shadow_defaults: dict[str, Any]
    alpha_defaults: dict[str, int]
    fixture_mode: bool = False
    runtime_status: RuntimeStatus | None = None


class BriefInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scene: str = Field(default="", max_length=2000)
    surface: str = Field(default="", max_length=2000)
    lighting: str = Field(default="", max_length=2000)
    composition: str = Field(default="", max_length=2000)
    mood: str = Field(default="", max_length=2000)
    raw_prompt: str | None = Field(default=None, max_length=6000)


class SceneOnlyPromptInput(BaseModel):
    """Explicit product-free empty-scene description (M6.2 contract)."""

    model_config = ConfigDict(extra="forbid")

    contract: Literal["objectloom.scene_only_brief.v1"] = (
        "objectloom.scene_only_brief.v1"
    )
    scene: str = Field(default="", max_length=2000)
    surface: str = Field(default="", max_length=2000)
    lighting: str = Field(default="", max_length=2000)
    composition: str = Field(default="", max_length=2000)
    mood: str = Field(default="", max_length=2000)
    raw_prompt: str | None = Field(default=None, max_length=6000)


class ShadowInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    opacity: float = Field(default=0.5, ge=0.0, le=1.0)
    offset_x: int = Field(default=0, ge=-4096, le=4096)
    offset_y: int = Field(default=8, ge=-4096, le=4096)
    spread: float = Field(default=0.85, gt=0.0, le=20.0)
    softness: float = Field(default=24.0, ge=0.0, le=1000.0)


class SupportAnchorInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    y: int = Field(ge=0, le=100000)
    x: int = Field(ge=0, le=100000)
    width: int = Field(gt=0, le=100000)


class AlphaPolicyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    opaque_threshold: int = Field(default=250, ge=1, le=255)
    transparent_threshold: int = Field(default=0, ge=0, le=254)


class HistoricalBackgroundInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(min_length=1, max_length=200)
    artifact_key: str = Field(min_length=1, max_length=64)


class CloudCostAuthorization(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: Literal["bfl"]
    acknowledged: bool = False
    estimated_credits: float = Field(ge=0)
    estimated_usd: float = Field(ge=0)
    max_authorized_usd: float = Field(ge=0)
    reference_transfer_acknowledged: bool = False


class SceneModeSupport(BaseModel):
    mode: SceneMode
    label: str
    supported: bool
    reason: str | None = None


class GeneratedSceneProvenance(BaseModel):
    """Provenance for a privately generated scene-library photograph."""

    generation_id: str | None = None
    run_id: str
    artifact_key: str = "output"
    seed: int | None = None
    steps: int | None = None
    width: int | None = None
    height: int | None = None
    model: str | None = None
    quantization: str | None = None
    prompt_sha256: str | None = None
    generated_at: str | None = None
    visibility: str = "private_review_pending_publication_rights_review"


class ScenePreset(BaseModel):
    id: str
    version: str
    name: str
    tagline: str
    description: str
    material: str = ""
    atmosphere: str = ""
    lighting: str = ""
    shadow_direction: str = ""
    preview_image: str = ""
    preview_kind: Literal["procedural_illustration", "generated_photograph"] = (
        "procedural_illustration"
    )
    preview_note: str = (
        "Original procedural illustration of scene direction; not a fixed background."
    )
    generated_scene: GeneratedSceneProvenance | None = None
    custom: bool = False
    default_mode: SceneMode = "style_consistent"
    prompt: BriefInput
    compiled_prompt: str = ""
    scene_only_prompt: SceneOnlyPromptInput = Field(
        default_factory=SceneOnlyPromptInput
    )
    scene_only_compiled_prompt: str = ""
    modes: list[SceneModeSupport]


class MethodOption(BaseModel):
    id: str
    label: str
    description: str
    mode: Mode
    backend: str
    model: str | None = None
    quantization: str | None = None
    enabled: bool
    reason: str | None = None
    max_candidates: int = 4
    scene_modes: list[SceneMode]
    requires_background: bool = False
    requires_reference_transfer_authorization: bool = False
    requires_cost_authorization: bool = False
    pricing: CloudPricing | None = None
    deterministic: bool = False
    supports_seed: bool = True
    supports_steps: bool = True
    supports_guidance: bool = False


class CollectionMethodSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    method_id: str = Field(min_length=1, max_length=64)
    candidate_count: int = Field(ge=1, le=8)


class CollectionSceneInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scene_id: str = Field(min_length=1, max_length=80)
    mode: SceneMode = "style_consistent"
    custom_prompt: BriefInput | None = None
    scene_only_prompt: SceneOnlyPromptInput | None = None


class CollectionAdvancedInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    seed: int = Field(default=42, ge=0, le=9_007_199_254_740_991)
    steps: int = Field(default=16, ge=1, le=100)
    width: int = Field(default=768, ge=16, le=4096)
    height: int = Field(default=1024, ge=16, le=4096)
    quantization: Literal["q8", "q4", "bf16"] = "q8"
    shadow: ShadowInput = Field(default_factory=ShadowInput)
    alpha_policy: AlphaPolicyInput = Field(default_factory=AlphaPolicyInput)


class CollectionCloudAuthorization(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: Literal["bfl"]
    acknowledged: bool = False
    max_authorized_usd: float = Field(ge=0)
    reference_transfer_acknowledged: bool = False


class PromptLineageEntry(BaseModel):
    effective_prompt: str
    original_prompt: str = ""
    modified: bool = False
    sha256: str = ""


class PromptLineage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contract: Literal["objectloom.prompt_lineage.v1"] = "objectloom.prompt_lineage.v1"
    original_preset_id: str
    original_preset_version: str
    prompt_source: Literal["preset_default", "preset_edited", "custom"]
    creative_prompt: PromptLineageEntry
    scene_only_prompt: PromptLineageEntry


class CollectionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=120)
    reference_upload_id: str = Field(min_length=1, max_length=64)
    scene: CollectionSceneInput
    methods: list[CollectionMethodSelection] = Field(min_length=1, max_length=8)
    advanced: CollectionAdvancedInput = Field(default_factory=CollectionAdvancedInput)
    background_upload_id: str | None = Field(default=None, max_length=64)
    historical_background: HistoricalBackgroundInput | None = None
    cloud_cost_authorization: CollectionCloudAuthorization | None = None
    expected_plan_hash: str | None = Field(default=None, min_length=64, max_length=64)


class ReviewChecklist(BaseModel):
    """Optional qualitative human observations (never scientific scores)."""

    model_config = ConfigDict(extra="forbid")

    shape_and_proportions: Literal["consistent", "concern"] | None = None
    color_and_material_appearance: Literal["consistent", "concern"] | None = None
    distinctive_surface_details: Literal["consistent", "concern"] | None = None
    missing_or_additional_components: Literal["consistent", "concern"] | None = None


class CollectionDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: CollectionDecision
    reviewer: str = Field(min_length=1, max_length=120)
    reason: str = Field(default="", max_length=2000)
    review_checklist: ReviewChecklist | None = None


class CollectionRegenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_candidate_sha256: str | None = Field(
        default=None, min_length=64, max_length=64
    )
    cloud_cost_authorization: CollectionCloudAuthorization | None = None


class CollectionExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_snapshot_hash: str | None = Field(
        default=None, min_length=64, max_length=64
    )


class ExportExclusion(BaseModel):
    candidate_id: str
    label: str
    status: str
    reason_code: str
    reason: str


class ExportCandidateSummary(BaseModel):
    candidate_id: str
    label: str
    export_file: str
    method_id: str
    method_label: str
    mode: Mode
    backend: str
    model: str | None = None
    output_width: int
    output_height: int
    output_bytes: int
    output_sha256: str
    decision_id: str
    reviewer: str
    approved_at: str


class CollectionExportPlan(BaseModel):
    schema_version: Literal["objectloom.export.plan.v1"] = "objectloom.export.plan.v1"
    collection_id: str
    collection_name: str
    snapshot_hash: str
    eligible_count: int
    excluded_count: int
    estimated_image_payload_bytes: int
    max_image_payload_bytes: int
    can_export: bool
    eligible: list[ExportCandidateSummary] = Field(default_factory=list)
    exclusions: list[ExportExclusion] = Field(default_factory=list)
    state: str
    disclaimer: str
    generated_at: str


class GenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Mode
    reference_upload_ids: list[str] = Field(default_factory=list, max_length=10)
    brief: BriefInput = Field(default_factory=BriefInput)
    scene_only_brief: SceneOnlyPromptInput | None = None
    backend: str | None = Field(default=None, max_length=64)
    model: str | None = Field(default=None, max_length=256)
    quantization: str | None = Field(default=None, max_length=32)
    seed: int = Field(default=42, ge=0, le=9_007_199_254_740_991)
    steps: int = Field(default=16, ge=1, le=100)
    width: int = Field(default=1024, ge=16, le=4096)
    height: int = Field(default=1024, ge=16, le=4096)
    background_upload_id: str | None = None
    historical_background: HistoricalBackgroundInput | None = None
    shadow: ShadowInput = Field(default_factory=ShadowInput)
    support_anchor: SupportAnchorInput | None = None
    alpha_policy: AlphaPolicyInput = Field(default_factory=AlphaPolicyInput)
    cloud_cost_authorization: CloudCostAuthorization | None = None
    prompt_lineage: PromptLineage | None = None


class JobError(BaseModel):
    code: str
    message: str


class JobSummary(BaseModel):
    mode: JobMode
    backend: str | None = None
    model: str | None = None
    quantization: str | None = None
    seed: int | None = None
    steps: int | None = None
    width: int | None = None
    height: int | None = None
    prompt: str | None = None
    reference_names: list[str] = Field(default_factory=list)
    background: str | None = None
    shadow_enabled: bool | None = None
    candidate_run_id: str | None = None


class JobCost(BaseModel):
    provider: str | None = None
    status: str | None = None
    estimated_credits: float | None = None
    estimated_usd: float | None = None
    max_authorized_usd: float | None = None
    reference_transfer_acknowledged: bool | None = None
    actual_provider_credits: float | None = None
    actual_cost_usd: float | None = None
    reconciled_usd: float | None = None
    currency: str | None = None
    provider_request_id: str | None = None
    provider_backend: str | None = None


class GenerationJob(BaseModel):
    id: str
    status: JobStatus
    mode: JobMode
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None
    elapsed_seconds: float | None = None
    queue_position: int | None = None
    run_id: str | None = None
    background_run_id: str | None = None
    evaluation_id: str | None = None
    error: JobError | None = None
    cost: JobCost | None = None
    summary: JobSummary


class CollectionReferenceInfo(BaseModel):
    upload_id: str
    display_name: str
    width: int
    height: int
    size_bytes: int
    sha256: str
    original_width: int = 0
    original_height: int = 0
    normalized_width: int = 0
    normalized_height: int = 0
    original_sha256: str = ""
    normalized_sha256: str = ""
    original_size_bytes: int = 0
    normalized_size_bytes: int = 0
    normalization: UploadNormalizationInfo | None = None


class BackgroundFitInfo(BaseModel):
    policy: Literal["unchanged_matching_dimensions", "cover_crop"]
    source_size: list[int]
    target_size: list[int]
    resized: bool
    stretched: bool = False
    alignment: str | None = None
    interpolation: str | None = None
    retained_source_area_fraction: float = 1.0
    cropped_source_area_fraction: float = 0.0
    note: str = ""


class CollectionBackgroundInfo(BaseModel):
    kind: Literal["upload", "archive"]
    label: str
    width: int
    height: int
    sha256: str
    fit_preview: BackgroundFitInfo | None = None


class CollectionSceneSnapshot(BaseModel):
    id: str
    version: str
    name: str
    tagline: str
    mode: SceneMode
    custom: bool
    prompt: BriefInput
    compiled_prompt: str
    original_compiled_prompt: str = ""
    creative_prompt_modified: bool = False
    scene_only_prompt: SceneOnlyPromptInput = Field(
        default_factory=SceneOnlyPromptInput
    )
    scene_only_compiled_prompt: str = ""
    original_scene_only_compiled_prompt: str = ""
    scene_only_prompt_modified: bool = False
    prompt_source: Literal["preset_default", "preset_edited", "custom"] = (
        "preset_default"
    )


class CollectionCandidatePlanItem(BaseModel):
    id: str
    position: int
    label: str
    method_id: str
    method_label: str
    mode: Mode
    backend: str
    model: str | None = None
    quantization: str | None = None
    seed: int | None = None
    steps: int | None = None
    width: int | None = None
    height: int | None = None
    scene_id: str
    scene_name: str
    scene_version: str
    scene_mode: SceneMode
    estimated_credits: float = 0.0
    estimated_usd: float = 0.0
    requires_reference_transfer: bool = False
    deterministic: bool = False


class CollectionCandidate(CollectionCandidatePlanItem):
    origin: Literal["planned", "regenerated"] = "planned"
    regenerated_from: str | None = None
    status: CollectionCandidateStatus = "pending"
    job_id: str | None = None
    run_id: str | None = None
    output_sha256: str | None = None
    output_width: int | None = None
    output_height: int | None = None
    error: JobError | None = None
    cost: JobCost | None = None
    started_at: str | None = None
    finished_at: str | None = None


class CollectionDecisionRecord(BaseModel):
    id: str
    collection_id: str
    candidate_id: str
    candidate_run_id: str
    candidate_sha256: str
    decision: CollectionDecision
    reviewer: str
    reason: str = ""
    review_checklist: ReviewChecklist = Field(default_factory=ReviewChecklist)
    created_at: str
    scope: Literal["collection_identity_review"] = "collection_identity_review"
    commercial_publication_approval: Literal[False] = False


class CollectionEvent(BaseModel):
    seq: int
    at: str
    type: str
    candidate_id: str | None = None
    message: str = ""


class CollectionPlan(BaseModel):
    plan_hash: str
    name: str = "Untitled collection"
    reference: CollectionReferenceInfo
    scene: CollectionSceneSnapshot
    background: CollectionBackgroundInfo | None = None
    methods: list[CollectionMethodSelection]
    candidates: list[CollectionCandidatePlanItem]
    candidate_count: int
    estimated_credits: float = 0.0
    estimated_usd: float = 0.0
    cloud_authorization_required: bool = False
    reference_transfer_required: bool = False
    warnings: list[str] = Field(default_factory=list)


class Collection(BaseModel):
    id: str
    name: str = "Untitled collection"
    status: CollectionStatus
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None
    plan: CollectionPlan
    cloud_authorization: CollectionCloudAuthorization | None = None
    candidates: list[CollectionCandidate]
    decisions: list[CollectionDecisionRecord] = Field(default_factory=list)
    events: list[CollectionEvent] = Field(default_factory=list)
    current_candidate_id: str | None = None


class PolygonGeometry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outer: list[list[float]]
    holes: list[list[list[float]]] = Field(default_factory=list)


class PatchPair(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reference: list[float]
    candidate: list[float]


class AnnotationDraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_run_id: str = Field(min_length=1, max_length=200)
    reference_artifact_key: str = Field(min_length=1, max_length=64)
    reference_sha256: str = Field(min_length=64, max_length=64)
    reference_size: list[int] = Field(min_length=2, max_length=2)
    candidate_sha256: str = Field(min_length=64, max_length=64)
    candidate_size: list[int] = Field(min_length=2, max_length=2)
    status: AnnotationStatus = "draft"
    same_viewpoint: bool = True
    reference_polygon: PolygonGeometry | None = None
    candidate_polygon: PolygonGeometry | None = None
    patches: dict[str, PatchPair] = Field(default_factory=dict)


class AnnotationRecord(BaseModel):
    id: str
    candidate_run_id: str
    reference_artifact_key: str
    reference_sha256: str
    reference_size: list[int]
    candidate_sha256: str
    candidate_size: list[int]
    status: AnnotationStatus
    same_viewpoint: bool
    reference_polygon: PolygonGeometry | None = None
    candidate_polygon: PolygonGeometry | None = None
    patches: dict[str, PatchPair] = Field(default_factory=dict)
    feature_checklist: list[str] = Field(default_factory=list)
    created_at: str
    updated_at: str


class ReferenceOption(BaseModel):
    artifact_key: str
    artifact_file_name: str
    artifact_sha256: str
    width: int
    height: int
    source: Literal["normalized_artifact"] = "normalized_artifact"
    original_input_file_name: str | None = None
    original_input_sha256: str | None = None
    original_size: list[int] | None = None
    original_mode: str | None = None
    supported: bool = True
    unsupported_reason: str | None = None


class CandidateOutput(BaseModel):
    artifact_key: str
    file_name: str
    sha256: str
    width: int
    height: int


class EvaluationContext(BaseModel):
    run_id: str
    kind: Kind
    title: str
    status: str
    output: CandidateOutput
    references: list[ReferenceOption] = Field(default_factory=list)
    evaluations: list[Evidence] = Field(default_factory=list)
    annotations: list[AnnotationRecord] = Field(default_factory=list)
    feature_checklist: list[str] = Field(default_factory=list)
    effective_mask_available: bool = False
    mask_control_note: str | None = None
    has_reference: bool = True
    reference_note: str | None = None


class FeatureRatingInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["unreviewed", "observed", "missing", "changed", "uncertain"] = (
        "unreviewed"
    )
    evidence: str = Field(default="", max_length=500)


class HumanReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rater_id: str = Field(min_length=1, max_length=120)
    geometry: int | None = Field(default=None, ge=1, le=5)
    color: int | None = Field(default=None, ge=1, le=5)
    texture: int | None = Field(default=None, ge=1, le=5)
    distinctive_details: int | None = Field(default=None, ge=1, le=5)
    creative_adherence: int | None = Field(default=None, ge=1, le=5)
    photorealism: int | None = Field(default=None, ge=1, le=5)
    unacceptable_identity_change: bool | None = None
    identity_failure_reason: str = Field(default="", max_length=2000)
    feature_ratings: dict[str, FeatureRatingInput] = Field(default_factory=dict)
    notes: str = Field(default="", max_length=4000)


class EvaluationJobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_run_id: str = Field(min_length=1, max_length=200)
    reference_artifact_key: str = Field(min_length=1, max_length=64)
    reference_sha256: str = Field(min_length=64, max_length=64)
    candidate_sha256: str = Field(min_length=64, max_length=64)
    annotation_id: str | None = None
    human_review: HumanReviewInput | None = None


class HumanReviewRecord(BaseModel):
    rater_id: str | None = None
    timestamp_utc: str | None = None
    review_type: str | None = None
    candidate_sha256: str | None = None
    candidate_run_id: str | None = None
    geometry: int | None = None
    color: int | None = None
    texture: int | None = None
    distinctive_details: int | None = None
    creative_adherence: int | None = None
    photorealism: int | None = None
    unacceptable_identity_change: bool | None = None
    identity_failure_reason: str | None = None
    feature_ratings: dict[str, dict[str, str]] = Field(default_factory=dict)
    notes: str | None = None


class EvaluationAnnotationSnapshot(BaseModel):
    annotation_id: str | None = None
    mask_status: str | None = None
    patches_status: str | None = None
    same_viewpoint: bool | None = None
    reference_sha256: str | None = None
    reference_size: list[int] | None = None
    candidate_sha256: str | None = None
    candidate_size: list[int] | None = None
    candidate_run_id: str | None = None
    reference_polygon: dict[str, Any] | None = None
    candidate_polygon: dict[str, Any] | None = None
    patches: dict[str, Any] = Field(default_factory=dict)
    feature_checklist: list[str] = Field(default_factory=list)


class EvaluationImageInfo(BaseModel):
    run_id: str | None = None
    kind: str | None = None
    file_name: str | None = None
    sha256: str | None = None
    size: list[int] | None = None
    original_mode: str | None = None
    color_policy: str | None = None


class EvaluationDetail(BaseModel):
    id: str
    status: str
    started_at: str | None = None
    finished_at: str | None = None
    candidate: EvaluationImageInfo
    reference: EvaluationImageInfo
    annotations: EvaluationAnnotationSnapshot | None = None
    metrics: list[Metric] = Field(default_factory=list)
    human_review: HumanReviewRecord | None = None
    human_review_valid: bool = False
    verified_preservation: dict[str, Any] | None = None
    binding: Literal["matched", "unavailable", "mismatch"] = "unavailable"
    annotations_binding: Literal["bound", "partial", "mismatch", "missing"] = "missing"
    overlays: list[str] = Field(default_factory=list)
