"""Local MFLUX Inference Adapter.

Reuses verified MFLUX 0.24.0 interfaces for FLUX 3 Image Klein.
Supports text-to-image and reference-based editing with cached Q8/Q4/BF16 models.
Enforces offline execution without unapproved model downloads.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from PIL import Image

from objectloom.backends.base import BackendExecutionResult
from objectloom.contracts import (
    DEFAULT_CREATIVE_MODEL_LOCAL,
    BackendCapabilities,
    CreativeRequest,
    LocalBackendError,
    MissingDependencyError,
    ModelUnavailableError,
    ObjectloomTimeoutError,
    UnsupportedParameterError,
)

MFLUX_MODEL_Q8 = DEFAULT_CREATIVE_MODEL_LOCAL
MFLUX_MODEL_Q4 = "mflux-community/flux-3-image-klein-mflux-q4"
MFLUX_MODEL_BF16 = "mflux-community/flux-3-image-klein-mflux-bf16"

MFLUX_QUANTIZATION_MAP = {
    "q8": MFLUX_MODEL_Q8,
    "8": MFLUX_MODEL_Q8,
    "q4": MFLUX_MODEL_Q4,
    "4": MFLUX_MODEL_Q4,
    "bf16": MFLUX_MODEL_BF16,
}

MFLUX_SUPPORTED_MODELS = (
    MFLUX_MODEL_Q8,
    MFLUX_MODEL_Q4,
    MFLUX_MODEL_BF16,
)


def _find_mflux_cli(name: str) -> Path | None:
    """Find MFLUX CLI executable in python environment bin or system PATH."""
    venv_bin = Path(sys.executable).parent / name
    if venv_bin.is_file() and os.access(venv_bin, os.X_OK):
        return venv_bin
    found = shutil.which(name)
    return Path(found) if found else None


def _is_hf_model_cached(model_id: str) -> bool:
    """Check if model checkpoint snapshot exists and contains valid weight files.

    Checks direct paths, HUGGINGFACE_HUB_CACHE, HF_HOME, and default cache directories.
    Requires at least one valid model weight file (.safetensors, .gguf, .bin) in the snapshot.
    """
    direct_path = Path(model_id)
    if direct_path.is_dir():
        return any(
            f.is_file() and f.suffix in (".safetensors", ".gguf", ".bin")
            for f in direct_path.rglob("*")
        )

    # Resolve HF hub cache directory respecting supported environment variables
    if os.environ.get("HUGGINGFACE_HUB_CACHE"):
        hf_hub = Path(os.environ["HUGGINGFACE_HUB_CACHE"])
    elif os.environ.get("HF_HOME"):
        hf_hub = Path(os.environ["HF_HOME"]) / "hub"
    else:
        hf_hub = Path.home() / ".cache" / "huggingface" / "hub"

    cache_repo = "models--" + model_id.replace("/", "--")
    repo_dir = hf_hub / cache_repo
    snapshots_dir = repo_dir / "snapshots"
    if not snapshots_dir.is_dir():
        return False

    # A snapshot directory alone is insufficient: must verify actual weight files exist
    for snap in snapshots_dir.iterdir():
        if snap.is_dir():
            has_weights = any(
                f.is_file() and f.suffix in (".safetensors", ".gguf", ".bin")
                for f in snap.rglob("*")
            )
            if has_weights:
                return True
    return False


class MFLUXLocalBackend:
    """Adapter for local Apple Silicon MFLUX 0.24.0 inference."""

    def __init__(
        self,
        cli_path: Path | None = None,
        edit_cli_path: Path | None = None,
        strict_cached_only: bool = True,
        timeout_seconds: float = 300.0,
    ) -> None:
        self.cli_path = cli_path
        self.edit_cli_path = edit_cli_path
        self.strict_cached_only = strict_cached_only
        self.timeout_seconds = timeout_seconds

    def get_capabilities(self) -> BackendCapabilities:
        return BackendCapabilities(
            backend_name="mflux-local",
            supported_models=MFLUX_SUPPORTED_MODELS,
            supports_text_to_image=True,
            supports_reference_edit=True,
            max_reference_images=10,
            supported_quantizations=("q8", "q4", "bf16"),
            default_model=MFLUX_MODEL_Q8,
            default_steps=16,
            default_dimensions=(1024, 1024),
            requires_dimensions_multiple_of=16,
        )

    def _resolve_model(self, request: CreativeRequest) -> str:
        if request.quantization and request.model:
            q_key = request.quantization.lower().strip()
            if q_key not in MFLUX_QUANTIZATION_MAP:
                raise UnsupportedParameterError(
                    f"Unsupported quantization '{request.quantization}'; "
                    f"supported: {tuple(MFLUX_QUANTIZATION_MAP.keys())}"
                )
            mapped_model = MFLUX_QUANTIZATION_MAP[q_key]
            if request.model != mapped_model:
                raise UnsupportedParameterError(
                    f"Conflicting model '{request.model}' and quantization '{request.quantization}' specified"
                )
            return mapped_model
        if request.quantization:
            q_key = request.quantization.lower().strip()
            if q_key not in MFLUX_QUANTIZATION_MAP:
                raise UnsupportedParameterError(
                    f"Unsupported quantization '{request.quantization}'; "
                    f"supported: {tuple(MFLUX_QUANTIZATION_MAP.keys())}"
                )
            return MFLUX_QUANTIZATION_MAP[q_key]
        if request.model:
            if request.model not in MFLUX_SUPPORTED_MODELS:
                raise UnsupportedParameterError(
                    f"Unsupported model '{request.model}'; supported: {MFLUX_SUPPORTED_MODELS}"
                )
            return request.model
        return MFLUX_MODEL_Q8

    def generate(
        self,
        request: CreativeRequest,
        effective_prompt: str,
        run_dir: Path,
    ) -> BackendExecutionResult:
        """Run local MFLUX inference via verified subprocess CLI."""
        model = self._resolve_model(request)

        # Validate dimensions
        if request.width % 16 != 0 or request.height % 16 != 0:
            raise UnsupportedParameterError(
                f"MFLUX requires width ({request.width}) and height ({request.height}) "
                "to be multiples of 16"
            )

        refs = [Path(p).resolve() for p in request.references]
        if len(refs) > 10:
            raise UnsupportedParameterError(
                f"MFLUX edit supports at most 10 reference images (got {len(refs)})"
            )
        for r in refs:
            if not r.is_file():
                raise UnsupportedParameterError(
                    f"Reference image '{r.name}' does not exist"
                )

        # Locate appropriate CLI
        is_edit = bool(refs)
        cli_name = "mflux-generate-flux3-edit" if is_edit else "mflux-generate-flux3"
        cli = (self.edit_cli_path if is_edit else self.cli_path) or _find_mflux_cli(
            cli_name
        )
        if cli is None or not cli.exists():
            raise MissingDependencyError(
                f"MFLUX CLI tool '{cli_name}' not found. "
                "Install the local dependency group: uv sync --group local"
            )

        # Validate offline cache availability
        if self.strict_cached_only and not _is_hf_model_cached(model):
            raise ModelUnavailableError(
                f"MFLUX model checkpoint '{model}' is not cached locally "
                "and automatic downloads are prohibited in offline mode"
            )

        prompt_file = run_dir / "prompt.txt"
        prompt_file.write_text(effective_prompt, encoding="utf-8")

        temp_output = run_dir / ".generated_mflux.png"
        args = [
            str(cli),
            "--model",
            model,
            "--base-model",
            "flux3-image-klein",
            "--prompt-file",
            str(prompt_file.resolve()),
            "--seed",
            str(request.seed),
            "--steps",
            str(request.steps),
            "--width",
            str(request.width),
            "--height",
            str(request.height),
            "--make-conf",
            "--output",
            str(temp_output.resolve()),
        ]
        if refs:
            args += ["--image-paths", *[str(p) for p in refs]]

        log_path = run_dir / "mflux_inference.log"
        t_start = time.perf_counter()

        # Enforce offline execution at runtime environment level (F02)
        env = os.environ.copy()
        if self.strict_cached_only:
            env["HF_HUB_OFFLINE"] = "1"
            env["TRANSFORMERS_OFFLINE"] = "1"
            env["HF_HUB_DISABLE_TELEMETRY"] = "1"
            env["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"

        try:
            with log_path.open("w", encoding="utf-8") as log:
                proc = subprocess.Popen(
                    args, stdout=log, stderr=subprocess.STDOUT, text=True, env=env
                )
                try:
                    code = proc.wait(timeout=self.timeout_seconds)
                except subprocess.TimeoutExpired as exc:
                    proc.terminate()
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
                    raise ObjectloomTimeoutError(
                        f"Local MFLUX inference timed out after {self.timeout_seconds}s"
                    ) from exc
                except BaseException:
                    proc.terminate()
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
                    raise
        except OSError as exc:
            raise LocalBackendError(
                f"Failed to start MFLUX subprocess: {type(exc).__name__}"
            ) from exc

        total_runtime = time.perf_counter() - t_start

        if code != 0:
            # F04: Do not leak raw subprocess log snippets or exception text
            raise LocalBackendError(
                f"MFLUX inference process failed with exit code {code}"
            )

        if not temp_output.is_file():
            raise LocalBackendError(
                f"MFLUX completed with status 0 but output image not found at {temp_output}"
            )

        log_text = log_path.read_text(errors="replace") if log_path.exists() else ""
        if self.strict_cached_only and "Downloading model from HuggingFace" in log_text:
            raise LocalBackendError(
                "MFLUX attempted an unapproved HuggingFace model download during offline run"
            )

        try:
            with Image.open(temp_output) as img:
                image = img.convert("RGB")
        except Exception as exc:
            raise LocalBackendError("MFLUX generated invalid image file") from exc

        # Read generation metadata sidecar
        sidecar = temp_output.with_suffix(".metadata.json")
        generation_seconds: float | None = None
        sidecar_meta: dict[str, Any] = {}
        if sidecar.exists():
            try:
                sidecar_meta = json.loads(sidecar.read_text(encoding="utf-8"))
                generation_seconds = sidecar_meta.get("generation_time_seconds")
            except (OSError, json.JSONDecodeError):
                sidecar_meta = {}
            try:
                sidecar.unlink()
            except OSError:
                pass

        if temp_output.exists():
            try:
                temp_output.unlink()
            except OSError:
                pass

        inference_seconds = (
            float(generation_seconds)
            if generation_seconds is not None
            else total_runtime
        )
        init_seconds = max(0.0, total_runtime - inference_seconds)

        peak_memory_gb: float | None = None
        peak_match = re.findall(r"Peak MLX memory:\s*([\d.]+)\s*GB", log_text)
        if peak_match:
            try:
                peak_memory_gb = float(peak_match[-1])
            except ValueError:
                pass

        cost_info = {
            "status": "measured",
            "provider_credits": None,
            "direct_api_cost_usd": 0.0,
            "economic_cost_usd": None,
            "estimated_usd": 0.0,
            "reconciled_usd": None,
            "currency": "USD",
            "note": (
                "Local inference incurs zero direct API cost; local hardware, "
                "electricity and depreciation (economic cost) are unmetered."
            ),
        }

        backend_metadata = {
            "backend": "mflux-local",
            "model": model,
            "base_model": "flux3-image-klein",
            "quantization": request.quantization,
            "is_reference_edit": is_edit,
            "reference_count": len(refs),
            "reported_precision": sidecar_meta.get("precision", "mlx.core.bfloat16"),
            "reported_quantize": sidecar_meta.get("quantize"),
            "reported_steps": sidecar_meta.get("steps", request.steps),
            "reported_seed": sidecar_meta.get("seed", request.seed),
            "peak_mlx_memory_gb": peak_memory_gb,
            "total_system_memory_gb": None,
            "total_process_seconds": round(total_runtime, 3),
            "model_initialization_seconds": round(init_seconds, 3),
            "generation_seconds": round(inference_seconds, 3),
            "provider_reported_duration_seconds": None,
        }

        return BackendExecutionResult(
            image=image,
            model_name=model,
            init_seconds=round(init_seconds, 3),
            inference_seconds=round(inference_seconds, 3),
            cost=cost_info,
            metadata=backend_metadata,
            warnings=(),
        )
