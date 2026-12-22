"""Base protocol and execution contracts for creative inference backends."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from PIL import Image

from objectloom.contracts import BackendCapabilities, CreativeRequest


@dataclass(frozen=True)
class BackendExecutionResult:
    """Output from an executed creative backend generation."""

    image: Image.Image
    model_name: str
    init_seconds: float
    inference_seconds: float
    cost: Mapping[str, Any]
    metadata: Mapping[str, Any] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()
    original_bytes: bytes | None = None
    original_format: str | None = None


class CreativeBackend(Protocol):
    """Protocol for creative inference backends."""

    def get_capabilities(self) -> BackendCapabilities: ...

    def generate(
        self,
        request: CreativeRequest,
        effective_prompt: str,
        run_dir: Path,
    ) -> BackendExecutionResult: ...
