"""Bounded local upload storage with safe high-resolution normalization."""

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

from objectloom.runstore import utc_now, write_json_atomic

from .capabilities import (
    MAX_DIMENSION,
    MAX_IMAGE_PIXELS,
    MAX_SOURCE_IMAGE_PIXELS,
    MAX_UPLOAD_BYTES,
)
from .errors import StudioError
from .models import UploadInfo, UploadNormalizationInfo
from .normalization import normalize_upload_image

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
    if not isinstance(name, str) or not name or "/" in name or "\\" in name:
        return None
    path = directory / name
    if path.is_symlink() or not path.is_file() or not _contained(directory, path):
        return None
    return path


def _fallback_normalization(meta: dict) -> UploadNormalizationInfo:
    width = int(meta.get("width", 0))
    height = int(meta.get("height", 0))
    return UploadNormalizationInfo(
        applied=False,
        resized=False,
        exif_transposed=False,
        original_width=int(meta.get("original_width", width)),
        original_height=int(meta.get("original_height", height)),
        oriented_width=int(meta.get("normalized_width", width)),
        oriented_height=int(meta.get("normalized_height", height)),
        normalized_width=int(meta.get("normalized_width", width)),
        normalized_height=int(meta.get("normalized_height", height)),
        scale=1.0,
        resampling=None,
        exif_orientation=None,
        source_mode=str(meta.get("normalized_source_mode", "RGB")),
        color_policy=str(meta.get("normalized_color_policy", "no_icc_assumed_srgb")),
        output_media_type=str(meta.get("media_type", "image/png")),
        max_source_pixels=MAX_SOURCE_IMAGE_PIXELS,
        max_working_pixels=MAX_IMAGE_PIXELS,
        max_dimension=MAX_DIMENSION,
    )


def _public_info(meta: dict) -> UploadInfo:
    width = int(meta["width"])
    height = int(meta["height"])
    original_width = int(meta.get("original_width", width))
    original_height = int(meta.get("original_height", height))
    original_sha = str(meta.get("original_sha256", meta["sha256"]))
    normalized_sha = str(meta.get("normalized_sha256", meta["sha256"]))
    raw_norm = meta.get("normalization")
    if isinstance(raw_norm, dict):
        normalization = UploadNormalizationInfo.model_validate(raw_norm)
    else:
        normalization = _fallback_normalization(meta)
    return UploadInfo(
        id=meta["id"],
        kind=meta["kind"],
        display_name=meta["display_name"],
        width=width,
        height=height,
        size_bytes=int(meta["size_bytes"]),
        sha256=str(meta["sha256"]),
        media_type=str(meta["media_type"]),
        original_width=original_width,
        original_height=original_height,
        normalized_width=int(meta.get("normalized_width", width)),
        normalized_height=int(meta.get("normalized_height", height)),
        original_sha256=original_sha,
        normalized_sha256=normalized_sha,
        original_size_bytes=int(meta.get("original_size_bytes", meta["size_bytes"])),
        normalized_size_bytes=int(
            meta.get("normalized_size_bytes", meta["size_bytes"])
        ),
        normalized_media_type=str(
            meta.get("normalized_media_type", meta["media_type"])
        ),
        normalized_display_name=str(
            meta.get("normalized_display_name", meta["display_name"])
        ),
        normalization=normalization,
    )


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
            or not isinstance(meta.get("original_file", meta["file"]), str)
        ):
            raise StudioError("not_found", "Uploaded image is unavailable.", 404)
        return meta

    def _paths(self, meta: dict) -> tuple[Path, Path]:
        working = _local_file(self.root, meta["file"])
        original = _local_file(self.root, meta.get("original_file", meta["file"]))
        if working is None or original is None:
            raise StudioError("not_found", "Uploaded image is unavailable.", 404)
        return working, original

    def _data_path(self, meta: dict) -> Path:
        return self._paths(meta)[0]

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
        if width < 1 or height < 1:
            raise StudioError(
                "invalid_upload",
                "Uploaded image dimensions are outside the allowed range.",
                400,
            )
        if width * height > MAX_SOURCE_IMAGE_PIXELS:
            raise StudioError(
                "invalid_upload",
                "Uploaded image exceeds the "
                f"{MAX_SOURCE_IMAGE_PIXELS // 1_000_000} MP decoded-pixel safety limit.",
                400,
            )

        display_name = sanitize_display_name(display_name)
        self.root.mkdir(parents=True, exist_ok=True)
        upload_id = os.urandom(16).hex()
        extension, media_type = _FORMATS[fmt]
        fd, temp_original_name = tempfile.mkstemp(
            prefix=f".{upload_id}.original.", suffix=".tmp", dir=self.root
        )
        os.close(fd)
        temp_original = Path(temp_original_name)
        temp_working: Path | None = None
        try:
            temp_original.write_bytes(data)
            try:
                normalized = normalize_upload_image(
                    temp_original,
                    role="reference" if kind == "reference" else "background",
                    display_name=display_name,
                    media_type=media_type,
                    max_source_pixels=MAX_SOURCE_IMAGE_PIXELS,
                    max_working_pixels=MAX_IMAGE_PIXELS,
                    max_dimension=MAX_DIMENSION,
                )
            except StudioError:
                raise
            except Exception:  # noqa: BLE001
                raise StudioError(
                    "invalid_upload",
                    "Uploaded image cannot be decoded or is not supported.",
                    400,
                ) from None

            if normalized.working_png_bytes is None:
                final_original_name = f"{upload_id}.{extension}"
                final_working_name = final_original_name
                working_bytes = data
            else:
                final_original_name = f"{upload_id}.original.{extension}"
                final_working_name = f"{upload_id}.normalized.png"
                working_bytes = normalized.working_png_bytes
                fd, temp_working_name = tempfile.mkstemp(
                    prefix=f".{upload_id}.working.", suffix=".tmp", dir=self.root
                )
                os.close(fd)
                temp_working = Path(temp_working_name)
                temp_working.write_bytes(working_bytes)

            final_original = self.root / final_original_name
            final_working = self.root / final_working_name
            if final_original.exists() or final_working.exists():
                raise StudioError("invalid_upload", "Upload could not be stored.", 400)
            os.replace(temp_original, final_original)
            if temp_working is not None:
                os.replace(temp_working, final_working)
            original_sha = hashlib.sha256(data).hexdigest()
            normalized_sha = hashlib.sha256(working_bytes).hexdigest()
            meta = {
                "schema_version": 2,
                "id": upload_id,
                "kind": kind,
                "display_name": display_name,
                "width": normalized.normalized_width,
                "height": normalized.normalized_height,
                "size_bytes": len(data),
                "sha256": original_sha,
                "media_type": media_type,
                "file": final_working_name,
                "original_file": final_original_name,
                "original_width": normalized.normalization["original_width"],
                "original_height": normalized.normalization["original_height"],
                "normalized_width": normalized.normalized_width,
                "normalized_height": normalized.normalized_height,
                "original_sha256": original_sha,
                "normalized_sha256": normalized_sha,
                "original_size_bytes": len(data),
                "normalized_size_bytes": len(working_bytes),
                "normalized_media_type": normalized.normalized_media_type,
                "normalized_display_name": normalized.normalized_display_name,
                "normalization": normalized.normalization,
                "created_at": utc_now().isoformat(),
            }
            write_json_atomic(self.root / f"{upload_id}.json", meta)
        finally:
            for extra in (temp_original, temp_working):
                if extra is None:
                    continue
                try:
                    extra.unlink()
                except FileNotFoundError:
                    pass
        return _public_info(meta)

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
        working, _original = self._paths(meta)
        return meta, working

    def original_path(self, upload_id: str) -> Path:
        meta = self._read_meta(upload_id)
        _working, original = self._paths(meta)
        return original

    def public(self, upload_id: str) -> UploadInfo:
        meta = self._read_meta(upload_id)
        return _public_info(meta)

    def serve_path(self, upload_id: str) -> tuple[Path, str]:
        meta, working = self.get(upload_id)
        media_type = meta.get("normalized_media_type") or meta.get("media_type")
        if media_type not in ("image/png", "image/jpeg", "image/webp"):
            raise StudioError("not_found", "Image unavailable.", 404)
        return working, media_type

    def stage(
        self,
        upload_id: str,
        expected_kind: str,
        destination: Path,
        filename: str | None = None,
    ) -> tuple[Path, dict]:
        meta, source = self.get(upload_id, expected_kind)
        destination.mkdir(parents=True, exist_ok=True)
        name = sanitize_display_name(
            filename or meta.get("normalized_display_name") or meta["display_name"]
        )
        target = destination / name
        if target.exists() or target.is_symlink():
            raise StudioError("invalid_input", "Uploaded file name conflict.", 400)
        shutil.copyfile(source, target)
        return target, meta
