"""Browser-facing projections of local records."""

from typing import Literal

from pydantic import BaseModel, Field

Kind = Literal["creative", "hybrid", "fidelity", "evaluation", "legacy", "unknown"]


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
