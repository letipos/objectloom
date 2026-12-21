"""Prerelease versions stay aligned across the Python and web packages."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PEP440_PRERELEASE = re.compile(r"^(\d+\.\d+\.\d+)(a|b|rc)(\d+)$")
SEMVER_LABEL = {"a": "alpha", "b": "beta", "rc": "rc"}


def pep440_to_semver(version: str) -> str:
    match = PEP440_PRERELEASE.match(version)
    assert match, f"not a PEP 440 prerelease: {version}"
    base, kind, number = match.groups()
    return f"{base}-{SEMVER_LABEL[kind]}.{number}"


def python_version() -> str:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return data["project"]["version"]


def test_python_package_is_the_first_alpha():
    assert python_version() == "0.1.0a1"


def test_web_package_matches_python_version():
    expected = pep440_to_semver(python_version())
    package = json.loads((ROOT / "studio/web/package.json").read_text("utf-8"))
    lock = json.loads((ROOT / "studio/web/package-lock.json").read_text("utf-8"))
    assert package["version"] == expected == "0.1.0-alpha.1"
    assert lock["version"] == expected
    assert lock["packages"][""]["version"] == expected


def test_uv_lock_records_the_package_version():
    data = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    root = next(p for p in data["package"] if p["name"] == "objectloom")
    assert root["version"] == python_version()
