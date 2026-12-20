"""Browser-facing projections of local records."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Kind = Literal["creative", "hybrid", "fidelity", "evaluation", "legacy", "unknown"]
Mode = Literal["fidelity", "creative", "hybrid"]
JobStatus = Literal["queued", "running", "succeeded", "failed", "cancelled"]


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
    artifacts: list[Artifact] = Field(default_factory=list)


class Metric(BaseModel):
    name: str
    value: float | None
    unit: str | None = None
    method: str
    status: str
    limitation: str | None = None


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


class UploadInfo(BaseModel):
    id: str
    kind: Literal["reference", "background"]
    display_name: str
    width: int
    height: int
    size_bytes: int
    sha256: str
    media_type: str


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


class Capabilities(BaseModel):
    modes: list[Mode]
    backends: list[BackendCapabilityInfo]
    default_mode: Mode = "creative"
    max_reference_images: int
    max_upload_bytes: int
    max_image_pixels: int
    max_job_input_bytes: int
    max_job_input_pixels: int
    min_dimension: int
    max_dimension: int
    dimension_multiple: int
    upload_media_types: list[str]
    shadow_defaults: dict[str, Any]
    alpha_defaults: dict[str, int]


class BriefInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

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


class GenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Mode
    reference_upload_ids: list[str] = Field(default_factory=list, max_length=10)
    brief: BriefInput = Field(default_factory=BriefInput)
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


class JobError(BaseModel):
    code: str
    message: str


class JobSummary(BaseModel):
    mode: Mode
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


class GenerationJob(BaseModel):
    id: str
    status: JobStatus
    mode: Mode
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None
    elapsed_seconds: float | None = None
    queue_position: int | None = None
    run_id: str | None = None
    background_run_id: str | None = None
    error: JobError | None = None
    summary: JobSummary
