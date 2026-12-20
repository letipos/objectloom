"""Bounded local upload storage with defensive containment checks."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from io import BytesIO
from pathlib import Path

from PIL import Image

from objectloom.imaging import load_normalized_rgb
from objectloom.runstore import utc_now, write_json_atomic

from .capabilities import MAX_IMAGE_PIXELS, MAX_UPLOAD_BYTES
from .errors import StudioError
from .models import UploadInfo

UPLOAD_ID = re.compile(r"[a-f0-9]{32}")
UPLOAD_KIND = re.compile(r"(reference|background)")
_FORMATS = {
    "PNG": ("png", "image/png"),
    "JPEG": ("jpg", "image/jpeg"),
    "WEBP": ("webp", "image/webp"),
}


def sanitize_display_name(name: str | None) -> str:
    clean = (name or "").replace("\\", "/").split("/")[-1]
    clean = "".join(ch for ch in clean if 32 <= ord(ch) < 127).strip()
    clean = clean.lstrip(".")
    if not clean:
        clean = "upload"
    return clean[:120]


def _contained(base: Path, path: Path) -> bool:
    try:
        path.resolve().relative_to(base.resolve())
    except (OSError, ValueError):
        return False
    return True


def _local_file(directory: Path, name: str) -> Path | None:
    path = directory / name
    if path.is_symlink() or not path.is_file() or not _contained(directory, path):
        return None
    return path


class UploadStore:
    def __init__(self, state_root: Path) -> None:
        self.state_root = Path(state_root)
        self.root = self.state_root / "uploads"

    def _meta_path(self, upload_id: str) -> Path:
        if not UPLOAD_ID.fullmatch(upload_id):
            raise StudioError("invalid_input", "Upload identifier is invalid.", 400)
        path = _local_file(self.root, f"{upload_id}.json")
        if path is None:
            raise StudioError("not_found", "Uploaded image is unavailable.", 404)
        return path

    def _read_meta(self, upload_id: str) -> dict:
        meta_path = self._meta_path(upload_id)
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            raise StudioError(
                "not_found", "Uploaded image is unavailable.", 404
            ) from None
        if (
            not isinstance(meta, dict)
            or meta.get("id") != upload_id
            or not UPLOAD_KIND.fullmatch(str(meta.get("kind")))
            or not isinstance(meta.get("file"), str)
            or "/" in meta["file"]
            or "\\" in meta["file"]
        ):
            raise StudioError("not_found", "Uploaded image is unavailable.", 404)
        return meta

    def _data_path(self, meta: dict) -> Path:
        path = _local_file(self.root, meta["file"])
        if path is None:
            raise StudioError("not_found", "Uploaded image is unavailable.", 404)
        return path

    def save(self, kind: str, display_name: str | None, data: bytes) -> UploadInfo:
        if kind not in ("reference", "background"):
            raise StudioError(
                "invalid_input",
                "Upload kind must be reference or background.",
                400,
            )
        if not data:
            raise StudioError("invalid_input", "Uploaded file is empty.", 400)
        if len(data) > MAX_UPLOAD_BYTES:
            raise StudioError(
                "upload_too_large",
                f"Uploaded image exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MiB limit.",
                413,
            )
        try:
            with Image.open(BytesIO(data)) as img:
                fmt = img.format
                width, height = img.size
                animated = bool(getattr(img, "is_animated", False))
        except Exception:  # noqa: BLE001
            raise StudioError(
                "invalid_upload", "Uploaded file is not a supported image.", 400
            ) from None
        if animated:
            raise StudioError(
                "invalid_upload", "Animated images are not supported.", 400
            )
        if fmt not in _FORMATS:
            raise StudioError(
                "invalid_upload",
                "Uploaded image must be PNG, JPEG or WebP.",
                400,
            )
        if width < 1 or height < 1 or width * height > MAX_IMAGE_PIXELS:
            raise StudioError(
                "invalid_upload",
                "Uploaded image dimensions are outside the allowed range.",
                400,
            )

        self.root.mkdir(parents=True, exist_ok=True)
        upload_id = os.urandom(16).hex()
        extension, media_type = _FORMATS[fmt]
        fd, temp_name = tempfile.mkstemp(
            prefix=f".{upload_id}.", suffix=".tmp", dir=self.root
        )
        os.close(fd)
        temp_path = Path(temp_name)
        try:
            temp_path.write_bytes(data)
            # Reuse the engine normalizer/validator so the upload accepted here
            # is also acceptable to the inference pipeline.
            try:
                loaded = load_normalized_rgb(
                    temp_path,
                    role="reference" if kind == "reference" else "background",
                    max_pixels=MAX_IMAGE_PIXELS,
                )
            except Exception as exc:  # noqa: BLE001
                message = str(exc)
                if (
                    "not supported" not in message
                    and "cannot be decoded" not in message
                ):
                    message = "Uploaded image cannot be decoded or is not supported."
                raise StudioError("invalid_upload", message, 400) from None
            final_name = f"{upload_id}.{extension}"
            final_path = self.root / final_name
            if final_path.exists():
                raise StudioError("invalid_upload", "Upload could not be stored.", 400)
            os.replace(temp_path, final_path)
            meta = {
                "id": upload_id,
                "kind": kind,
                "display_name": sanitize_display_name(display_name),
                "width": loaded.size[0],
                "height": loaded.size[1],
                "size_bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "media_type": media_type,
                "file": final_name,
                "created_at": utc_now().isoformat(),
            }
            write_json_atomic(self.root / f"{upload_id}.json", meta)
        finally:
            try:
                temp_path.unlink()
            except FileNotFoundError:
                pass
        return UploadInfo(
            id=meta["id"],
            kind=meta["kind"],
            display_name=meta["display_name"],
            width=meta["width"],
            height=meta["height"],
            size_bytes=meta["size_bytes"],
            sha256=meta["sha256"],
            media_type=meta["media_type"],
        )

    def get(
        self, upload_id: str, expected_kind: str | None = None
    ) -> tuple[dict, Path]:
        meta = self._read_meta(upload_id)
        if expected_kind is not None and meta["kind"] != expected_kind:
            raise StudioError(
                "invalid_input",
                "Uploaded image is not valid for this input role.",
                400,
            )
        return meta, self._data_path(meta)

    def public(self, upload_id: str) -> UploadInfo:
        meta, _ = self.get(upload_id)
        return UploadInfo(
            id=meta["id"],
            kind=meta["kind"],
            display_name=meta["display_name"],
            width=meta["width"],
            height=meta["height"],
            size_bytes=meta["size_bytes"],
            sha256=meta["sha256"],
            media_type=meta["media_type"],
        )

    def serve_path(self, upload_id: str) -> tuple[Path, str]:
        meta, path = self.get(upload_id)
        media_type = meta.get("media_type")
        if media_type not in ("image/png", "image/jpeg", "image/webp"):
            raise StudioError("not_found", "Image unavailable.", 404)
        return path, media_type

    def stage(
        self,
        upload_id: str,
        expected_kind: str,
        destination: Path,
        filename: str | None = None,
    ) -> tuple[Path, dict]:
        meta, source = self.get(upload_id, expected_kind)
        destination.mkdir(parents=True, exist_ok=True)
        name = sanitize_display_name(filename or meta["display_name"])
        target = destination / name
        if target.exists() or target.is_symlink():
            raise StudioError("invalid_input", "Uploaded file name conflict.", 400)
        shutil.copyfile(source, target)
        return target, meta
