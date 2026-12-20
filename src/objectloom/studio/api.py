"""Local read-only API and bundled application. Launch from the project root."""

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .catalog import (
    BAD_RECORD,
    SAFE_ID,
    catalog,
    directory,
    evidence,
    image_files,
    image_size,
    manifest,
    thumbnail,
)
from .models import Evidence, Run


def create_app(runs_root: Path, web_dist: Path | None = None) -> FastAPI:
    app = FastAPI(
        title="Objectloom Studio", version="0.1.0", docs_url=None, redoc_url=None
    )
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "[::1]"]
    )

    @app.middleware("http")
    async def local_headers(request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
        )
        return response

    @app.get("/api/v1/runs")
    def list_runs() -> list[Run]:
        return catalog(runs_root)

    @app.get(
        "/api/v1/runs/{run_id}/artifacts/{key}",
        response_class=Response,
        responses={
            200: {
                "content": {
                    media: {"schema": {"type": "string", "format": "binary"}}
                    for media in ("image/png", "image/jpeg")
                }
            }
        },
    )
    def artifact(run_id: str, key: str, preview: bool = False):
        try:
            d = directory(runs_root, run_id)
            path = image_files(d, manifest(d))[key]
            if preview:
                return Response(thumbnail(path), media_type="image/jpeg")
            image_size(path)
            return FileResponse(path, media_type="image/png")
        except BAD_RECORD:
            raise HTTPException(404, "Image unavailable") from None

    @app.get("/api/v1/runs/{run_id}/evaluations")
    def evaluations(run_id: str) -> list[Evidence]:
        try:
            target = directory(runs_root, run_id)
            source = manifest(target)
        except BAD_RECORD:
            raise HTTPException(404, "Run unavailable") from None
        items = []
        for d in sorted(runs_root.iterdir(), reverse=True):
            if d.is_symlink() or not d.is_dir() or not SAFE_ID.fullmatch(d.name):
                continue
            try:
                if manifest(d).get("candidate", {}).get("run_id") == run_id:
                    items.append(evidence(d, target, source))
            except BAD_RECORD:
                continue
        return items

    if web_dist and web_dist.is_dir():
        app.mount("/", StaticFiles(directory=web_dist, html=True), name="web")
    return app


app = create_app(
    Path(os.getenv("OBJECTLOOM_RUNS", "runs")).resolve(), Path("studio/web/dist")
)
