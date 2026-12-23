"""Filesystem run storage: unique run directories, exclusive PNG writes,
atomic JSON writes, content hashing.

Adapted from ``notebooks/_objectloom_lab.py`` (``new_run``, ``write_json``,
``digest``) with a random suffix, exclusive file creation and atomic replace.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from PIL import Image

from objectloom.contracts import ObjectloomError

_MAX_DIR_ATTEMPTS = 8


class RunStoreError(ObjectloomError):
    code = "run_store_error"


def utc_now() -> datetime:
    return datetime.now(UTC)


def make_run_id(now: datetime, label: str = "fidelity") -> str:
    """Timestamp (microseconds, UTC) + 8 random hex chars + label."""
    return f"{now:%Y%m%dT%H%M%S%fZ}-{uuid.uuid4().hex[:8]}-{label}"


def create_run_dir(
    base: Path, now: datetime | None = None, label: str = "fidelity"
) -> tuple[str, Path]:
    """Create ``base/<run_id>`` with ``exist_ok=False``; never reuse a directory."""
    base = Path(base)
    try:
        base.mkdir(parents=True, exist_ok=True)
    except OSError:
        raise RunStoreError("output directory cannot be created") from None
    for _ in range(_MAX_DIR_ATTEMPTS):
        run_id = make_run_id(now or utc_now(), label=label)
        run_dir = base / run_id
        try:
            run_dir.mkdir(exist_ok=False)
        except FileExistsError:
            continue
        except OSError:
            raise RunStoreError("run directory cannot be created") from None
        return run_id, run_dir
    raise RunStoreError("could not allocate a unique run directory")


def sha256_file(path: Path) -> str:
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def save_png_exclusive(image: Image.Image, path: Path) -> None:
    """Write a lossless PNG; fails if ``path`` already exists."""
    try:
        with Path(path).open("xb") as handle:
            image.save(handle, format="PNG")
    except FileExistsError:
        raise RunStoreError("refusing to overwrite an existing artifact") from None
    except OSError:
        raise RunStoreError("artifact cannot be written") from None


def save_bytes_exclusive(data: bytes, path: Path) -> None:
    """Write exact bytes without re-encoding; fails if ``path`` exists."""
    try:
        with Path(path).open("xb") as handle:
            handle.write(data)
    except FileExistsError:
        raise RunStoreError("refusing to overwrite an existing artifact") from None
    except OSError:
        raise RunStoreError("artifact cannot be written") from None


def write_json_atomic(path: Path, data: Any) -> None:
    """Serialise strictly (no NaN/Infinity), fsync a temp file in the target
    directory and ``os.replace`` it into place."""
    path = Path(path)
    payload = json.dumps(
        data, indent=2, ensure_ascii=False, allow_nan=False, sort_keys=False
    )
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass
        raise
