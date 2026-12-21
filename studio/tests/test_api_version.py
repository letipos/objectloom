"""The Studio API reports the installed package version."""

from __future__ import annotations

from importlib import metadata

from objectloom.studio.api import create_app


def test_api_version_is_derived_from_package_metadata(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    app = create_app(runs, state_root=tmp_path / "state")
    assert app.version == metadata.version("objectloom")
    assert app.openapi()["info"]["version"] == app.version
