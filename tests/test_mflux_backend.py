from __future__ import annotations

import json
from pathlib import Path

import pytest
from helpers import noise_rgb, save_rgb
from PIL import Image

from objectloom.backends.mflux import (
    MFLUX_MODEL_BF16,
    MFLUX_MODEL_Q4,
    MFLUX_MODEL_Q8,
    MFLUXLocalBackend,
)
from objectloom.contracts import (
    CreativeBrief,
    CreativeRequest,
    LocalBackendError,
    MissingDependencyError,
    ModelUnavailableError,
    UnsupportedParameterError,
)


def test_mflux_quantization_resolution():
    backend = MFLUXLocalBackend()
    req_q8 = CreativeRequest(
        backend="local",
        output_dir=Path("runs"),
        brief=CreativeBrief(raw_prompt="test"),
        quantization="q8",
    )
    assert backend._resolve_model(req_q8) == MFLUX_MODEL_Q8

    req_q4 = CreativeRequest(
        backend="local",
        output_dir=Path("runs"),
        brief=CreativeBrief(raw_prompt="test"),
        quantization="q4",
    )
    assert backend._resolve_model(req_q4) == MFLUX_MODEL_Q4

    req_bf16 = CreativeRequest(
        backend="local",
        output_dir=Path("runs"),
        brief=CreativeBrief(raw_prompt="test"),
        quantization="bf16",
    )
    assert backend._resolve_model(req_bf16) == MFLUX_MODEL_BF16

    req_invalid = CreativeRequest(
        backend="local",
        output_dir=Path("runs"),
        brief=CreativeBrief(raw_prompt="test"),
        quantization="int2",
    )
    with pytest.raises(UnsupportedParameterError, match="Unsupported quantization"):
        backend._resolve_model(req_invalid)

    req_conflict = CreativeRequest(
        backend="local",
        output_dir=Path("runs"),
        brief=CreativeBrief(raw_prompt="test"),
        model=MFLUX_MODEL_Q4,
        quantization="q8",
    )
    with pytest.raises(UnsupportedParameterError, match="Conflicting model"):
        backend._resolve_model(req_conflict)


def test_mflux_rejects_non_multiple_of_16_dimensions():
    backend = MFLUXLocalBackend()
    req = CreativeRequest(
        backend="local",
        output_dir=Path("runs"),
        brief=CreativeBrief(raw_prompt="test"),
        width=1000,
        height=1000,
    )
    with pytest.raises(UnsupportedParameterError, match="multiples of 16"):
        backend.generate(req, "test", Path("runs"))


def test_mflux_rejects_more_than_ten_references(tmp_path):
    backend = MFLUXLocalBackend()
    fake_refs = [save_rgb(tmp_path / f"ref_{i}.png", noise_rgb(i)) for i in range(11)]
    req = CreativeRequest(
        backend="local",
        output_dir=tmp_path,
        brief=CreativeBrief(raw_prompt="test"),
        references=tuple(fake_refs),
    )
    with pytest.raises(UnsupportedParameterError, match="at most 10 reference images"):
        backend.generate(req, "test", tmp_path)


def test_mflux_missing_cli_raises_missing_dependency(tmp_path, monkeypatch):
    monkeypatch.setattr("objectloom.backends.mflux._find_mflux_cli", lambda _name: None)
    backend = MFLUXLocalBackend(cli_path=None, strict_cached_only=False)
    req = CreativeRequest(
        backend="local",
        output_dir=tmp_path,
        brief=CreativeBrief(raw_prompt="test"),
    )
    with pytest.raises(MissingDependencyError, match="MFLUX CLI tool"):
        backend.generate(req, "test", tmp_path)


def test_mflux_uncached_model_raises_model_unavailable(tmp_path, monkeypatch):
    fake_cli = tmp_path / "mflux-generate-flux3"
    fake_cli.write_text("#!/bin/sh\nexit 0\n")
    fake_cli.chmod(0o755)

    monkeypatch.setattr(
        "objectloom.backends.mflux._is_hf_model_cached", lambda _id: False
    )

    backend = MFLUXLocalBackend(cli_path=fake_cli, strict_cached_only=True)
    req = CreativeRequest(
        backend="local",
        output_dir=tmp_path,
        brief=CreativeBrief(raw_prompt="test"),
        model="mflux-community/flux-3-image-klein-mflux-q8",
    )
    with pytest.raises(ModelUnavailableError, match="not cached locally"):
        backend.generate(req, "test", tmp_path)


def test_mflux_successful_mocked_execution(tmp_path, monkeypatch):
    fake_cli = tmp_path / "mflux-generate-flux3"
    fake_cli.write_text("#!/bin/sh\nexit 0\n")
    fake_cli.chmod(0o755)

    monkeypatch.setattr(
        "objectloom.backends.mflux._is_hf_model_cached", lambda _id: True
    )

    captured_commands = []
    captured_envs = []

    class MockPopen:
        def __init__(self, args, stdout=None, stderr=None, text=True, env=None):
            captured_commands.append(list(args))
            captured_envs.append(env or {})
            out_file = Path(args[args.index("--output") + 1])
            Image.fromarray(noise_rgb(42, (64, 64))).save(out_file)
            sidecar = out_file.with_suffix(".metadata.json")
            sidecar.write_text(
                json.dumps(
                    {
                        "generation_time_seconds": 1.45,
                        "quantize": 8,
                        "precision": "mlx.core.bfloat16",
                        "steps": 16,
                        "seed": 42,
                    }
                )
            )
            if stdout:
                stdout.write(
                    "Model loaded in 0.5s\nGenerating image...\nPeak MLX memory: 12.4 GB\n"
                )
                stdout.flush()

        def wait(self, timeout=None):
            return 0

    monkeypatch.setattr("subprocess.Popen", MockPopen)

    backend = MFLUXLocalBackend(cli_path=fake_cli, strict_cached_only=True)
    req = CreativeRequest(
        backend="local",
        output_dir=tmp_path,
        brief=CreativeBrief(raw_prompt="Studio ceramic teapot"),
        seed=42,
        steps=16,
        width=512,
        height=512,
    )
    result = backend.generate(req, "Studio ceramic teapot", tmp_path)

    assert result.model_name == MFLUX_MODEL_Q8
    assert result.image.size == (64, 64)
    assert result.inference_seconds == 1.45
    assert result.cost["direct_api_cost_usd"] == 0.0
    assert result.cost["provider_credits"] is None
    assert result.metadata["peak_mlx_memory_gb"] == 12.4
    assert result.metadata["total_system_memory_gb"] is None
    assert result.metadata["reported_quantize"] == 8
    assert len(captured_commands) == 1
    assert "--prompt-file" in captured_commands[0]
    assert captured_envs[0]["HF_HUB_OFFLINE"] == "1"
    assert captured_envs[0]["TRANSFORMERS_OFFLINE"] == "1"


def test_mflux_reference_edit_uses_edit_cli(tmp_path, monkeypatch):
    fake_edit_cli = tmp_path / "mflux-generate-flux3-edit"
    fake_edit_cli.write_text("#!/bin/sh\nexit 0\n")
    fake_edit_cli.chmod(0o755)

    ref_path = save_rgb(tmp_path / "ref.png", noise_rgb(1))

    monkeypatch.setattr(
        "objectloom.backends.mflux._is_hf_model_cached", lambda _id: True
    )

    captured_args = []

    class MockPopen:
        def __init__(self, args, stdout=None, stderr=None, text=True, env=None):
            captured_args.append(list(args))
            out_file = Path(args[args.index("--output") + 1])
            Image.fromarray(noise_rgb(42, (64, 64))).save(out_file)

        def wait(self, timeout=None):
            return 0

    monkeypatch.setattr("subprocess.Popen", MockPopen)

    backend = MFLUXLocalBackend(edit_cli_path=fake_edit_cli, strict_cached_only=True)
    req = CreativeRequest(
        backend="local",
        output_dir=tmp_path,
        brief=CreativeBrief(raw_prompt="Studio scene"),
        reference=ref_path,
        width=512,
        height=512,
    )
    result = backend.generate(req, "Studio scene", tmp_path)
    assert result.metadata["is_reference_edit"] is True
    assert "--image-paths" in captured_args[0]


def test_mflux_process_failure_raises_local_backend_error(tmp_path, monkeypatch):
    fake_cli = tmp_path / "mflux-generate-flux3"
    fake_cli.write_text("#!/bin/sh\nexit 1\n")
    fake_cli.chmod(0o755)

    monkeypatch.setattr(
        "objectloom.backends.mflux._is_hf_model_cached", lambda _id: True
    )

    class MockPopen:
        def __init__(self, args, stdout=None, stderr=None, text=True, env=None):
            if stdout:
                stdout.write(
                    "Fatal MLX error: out of memory at line 42 with traceback\n"
                )

        def wait(self, timeout=None):
            return 1

    monkeypatch.setattr("subprocess.Popen", MockPopen)

    backend = MFLUXLocalBackend(cli_path=fake_cli, strict_cached_only=True)
    req = CreativeRequest(
        backend="local",
        output_dir=tmp_path,
        brief=CreativeBrief(raw_prompt="Studio scene"),
        width=512,
        height=512,
    )
    with pytest.raises(LocalBackendError) as exc_info:
        backend.generate(req, "Studio scene", tmp_path)

    assert "exit code 1" in str(exc_info.value)
    # Ensure raw stderr/traceback is NOT leaked into the error message (F04)
    assert "Fatal MLX error" not in str(exc_info.value)


def test_mflux_subprocess_timeout(tmp_path, monkeypatch):
    import subprocess

    fake_cli = tmp_path / "mflux-generate-flux3"
    fake_cli.write_text("#!/bin/sh\nexit 0\n")
    fake_cli.chmod(0o755)

    monkeypatch.setattr(
        "objectloom.backends.mflux._is_hf_model_cached", lambda _id: True
    )

    terminated = []

    class HangingPopen:
        def __init__(self, args, stdout=None, stderr=None, text=True, env=None):
            pass

        def wait(self, timeout=None):
            if timeout:
                raise subprocess.TimeoutExpired(cmd="mflux", timeout=timeout)
            return 0

        def terminate(self):
            terminated.append("terminated")

        def kill(self):
            terminated.append("killed")

    monkeypatch.setattr("subprocess.Popen", HangingPopen)

    from objectloom.contracts import ObjectloomTimeoutError

    backend = MFLUXLocalBackend(
        cli_path=fake_cli, strict_cached_only=True, timeout_seconds=0.1
    )
    req = CreativeRequest(
        backend="local",
        output_dir=tmp_path,
        brief=CreativeBrief(raw_prompt="Studio scene"),
        width=512,
        height=512,
    )
    with pytest.raises(ObjectloomTimeoutError, match="timed out"):
        backend.generate(req, "Studio scene", tmp_path)

    assert "terminated" in terminated


def test_is_hf_model_cached_validates_weight_files(tmp_path, monkeypatch):
    from objectloom.backends.mflux import _is_hf_model_cached

    monkeypatch.setenv("HUGGINGFACE_HUB_CACHE", str(tmp_path / "hub"))

    model_id = "test-org/test-model"
    repo_dir = tmp_path / "hub" / "models--test-org--test-model" / "snapshots" / "snap1"
    repo_dir.mkdir(parents=True)

    # Empty snapshot directory -> should return False (F02)
    assert _is_hf_model_cached(model_id) is False

    # Snapshot with only text files -> should return False
    (repo_dir / "README.md").write_text("hello")
    assert _is_hf_model_cached(model_id) is False

    # Snapshot with safetensors weight file -> should return True
    (repo_dir / "model.safetensors").write_bytes(b"\x00" * 100)
    assert _is_hf_model_cached(model_id) is True
