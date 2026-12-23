"""Local Studio API and bundled application. Launch from the project root."""

import ipaddress
import os
from contextlib import asynccontextmanager
from importlib import metadata
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .capabilities import MAX_UPLOAD_BYTES, studio_capabilities
from .catalog import (
    BAD_RECORD,
    SAFE_ID,
    catalog,
    directory,
    eligible_backgrounds,
    evidence,
    image_files,
    image_size,
    manifest,
    thumbnail,
)
from .collections import CollectionManager
from .errors import StudioError
from .evaluation import (
    AnnotationStore,
    evaluation_detail,
    resolve_candidate_snapshot,
)
from .jobs import JobSupervisor
from .models import (
    AnnotationDraftRequest,
    AnnotationRecord,
    BackgroundOption,
    Capabilities,
    Collection,
    CollectionCreateRequest,
    CollectionDecisionRequest,
    CollectionExportPlan,
    CollectionExportRequest,
    CollectionPlan,
    CollectionRegenerateRequest,
    EvaluationContext,
    EvaluationDetail,
    EvaluationJobRequest,
    Evidence,
    GenerationJob,
    GenerationRequest,
    MethodOption,
    Run,
    ScenePreset,
    UploadInfo,
)
from .scenes import available_methods, load_scene_library, scene_presets
from .uploads import UploadStore


def _security_headers(response: Response) -> Response:
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "connect-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
    )
    return response


def _package_version() -> str:
    """Studio API version: the installed ``objectloom`` distribution version."""
    try:
        return metadata.version("objectloom")
    except metadata.PackageNotFoundError:
        return "0+unknown"


def _is_loopback_host(host: str | None) -> bool:
    if not host:
        return False
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def create_app(
    runs_root: Path,
    web_dist: Path | None = None,
    *,
    state_root: Path | None = None,
    worker_plugin: Path | None = None,
    allow_cloud: bool | None = None,
    job_timeout_seconds: float = 900.0,
    max_queue: int = 4,
) -> FastAPI:
    runs_root = Path(runs_root).resolve()
    state_root = (
        Path(state_root).resolve()
        if state_root is not None
        else (runs_root / ".studio").resolve()
    )
    uploads = UploadStore(state_root)
    annotations = AnnotationStore(state_root)
    supervisor = JobSupervisor(
        runs_root,
        state_root,
        worker_plugin=worker_plugin,
        allow_cloud=allow_cloud,
        timeout_seconds=job_timeout_seconds,
        max_queue=max_queue,
    )
    scene_assets = load_scene_library(state_root, runs_root)
    scene_labels: dict[tuple[str, str], str] = {}
    for preset in scene_presets(scene_assets):
        if preset.generated_scene is not None:
            scene_labels[
                (
                    preset.generated_scene.run_id,
                    preset.generated_scene.artifact_key,
                )
            ] = f"Scene library · {preset.name} (v{preset.version})"
    collections = CollectionManager(
        runs_root, state_root, supervisor, uploads, scene_labels=scene_labels
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        supervisor.ensure_started()
        collections.ensure_started()
        try:
            yield
        finally:
            collections.close()
            supervisor.close()

    app = FastAPI(
        title="Objectloom Studio",
        version=_package_version(),
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.supervisor = supervisor
    app.state.uploads = uploads
    app.state.annotations = annotations
    app.state.collections = collections
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "[::1]"]
    )

    @app.exception_handler(StudioError)
    async def studio_error_handler(_request: Request, exc: StudioError):
        response = JSONResponse(
            status_code=exc.status_code,
            content={"detail": {"code": exc.code, "message": exc.message}},
        )
        return _security_headers(response)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_request: Request, exc: RequestValidationError):
        fields = [".".join(str(part) for part in item["loc"]) for item in exc.errors()]
        response = JSONResponse(
            status_code=422,
            content={
                "detail": {
                    "code": "invalid_parameters",
                    "message": "Invalid request parameters.",
                    "fields": fields[:12],
                }
            },
        )
        return _security_headers(response)

    @app.middleware("http")
    async def local_headers(request: Request, call_next):
        client_host = request.client.host if request.client else None
        if not _is_loopback_host(client_host):
            response = JSONResponse(
                status_code=403,
                content={
                    "detail": {
                        "code": "loopback_required",
                        "message": "Objectloom Studio only accepts local loopback connections.",
                    }
                },
            )
            return _security_headers(response)
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            origin = request.headers.get("origin")
            if origin:
                host = request.headers.get("host", "")
                parsed = urlsplit(origin)
                if (
                    parsed.scheme not in ("http", "https")
                    or parsed.netloc != host
                    or not _is_loopback_host(parsed.hostname)
                ):
                    response = JSONResponse(
                        status_code=403,
                        content={
                            "detail": {
                                "code": "origin_rejected",
                                "message": "Cross-origin requests are not allowed.",
                            }
                        },
                    )
                    return _security_headers(response)
        response = await call_next(request)
        return _security_headers(response)

    @app.get("/api/v1/runs")
    def list_runs() -> list[Run]:
        return catalog(runs_root)

    @app.get("/api/v1/capabilities")
    def capabilities() -> Capabilities:
        return studio_capabilities(
            supervisor.allow_cloud,
            fixture_mode=supervisor.worker_plugin is not None,
        )

    @app.get("/api/v1/backgrounds")
    def backgrounds() -> list[BackgroundOption]:
        return eligible_backgrounds(runs_root, scene_labels)

    @app.get("/api/v1/scenes", response_model=list[ScenePreset])
    def scenes() -> list[ScenePreset]:
        return scene_presets(scene_assets)

    @app.get("/api/v1/methods", response_model=list[MethodOption])
    def methods() -> list[MethodOption]:
        return available_methods(
            supervisor.allow_cloud,
            fixture_mode=supervisor.worker_plugin is not None,
        )

    @app.post("/api/v1/collections/plan", response_model=CollectionPlan)
    async def collection_plan(request: CollectionCreateRequest) -> CollectionPlan:
        return await run_in_threadpool(collections.preview_plan, request)

    @app.post("/api/v1/collections", response_model=Collection, status_code=201)
    async def create_collection(
        request: CollectionCreateRequest,
        response: Response,
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> Collection:
        collection, created = await run_in_threadpool(
            collections.create, request, idempotency_key
        )
        response.status_code = 201 if created else 200
        return collection

    @app.get("/api/v1/collections", response_model=list[Collection])
    def list_collections() -> list[Collection]:
        return collections.list_collections()

    @app.get("/api/v1/collections/{collection_id}", response_model=Collection)
    def get_collection(collection_id: str) -> Collection:
        return collections.get(collection_id)

    @app.post("/api/v1/collections/{collection_id}/cancel", response_model=Collection)
    async def cancel_collection(collection_id: str) -> Collection:
        return await run_in_threadpool(collections.cancel, collection_id)

    @app.post(
        "/api/v1/collections/{collection_id}/candidates/{candidate_id}/decision",
        response_model=Collection,
    )
    async def collection_decision(
        collection_id: str,
        candidate_id: str,
        request: CollectionDecisionRequest,
    ) -> Collection:
        return await run_in_threadpool(
            collections.decision, collection_id, candidate_id, request
        )

    @app.post(
        "/api/v1/collections/{collection_id}/candidates/{candidate_id}/regenerate",
        response_model=Collection,
    )
    async def collection_regenerate(
        collection_id: str,
        candidate_id: str,
        request: CollectionRegenerateRequest | None = None,
    ) -> Collection:
        return await run_in_threadpool(
            collections.regenerate,
            collection_id,
            candidate_id,
            request or CollectionRegenerateRequest(),
        )

    @app.get(
        "/api/v1/collections/{collection_id}/export/plan",
        response_model=CollectionExportPlan,
    )
    def collection_export_plan(collection_id: str) -> CollectionExportPlan:
        return collections.export_plan(collection_id)

    @app.post("/api/v1/collections/{collection_id}/export")
    async def collection_export(
        collection_id: str,
        request: CollectionExportRequest | None = None,
    ) -> FileResponse:
        path, meta = await run_in_threadpool(
            collections.export_package,
            collection_id,
            request or CollectionExportRequest(),
        )
        return FileResponse(
            path,
            media_type="application/zip",
            filename=meta["filename"],
            headers={
                "Cache-Control": "no-store",
                "X-Objectloom-Export-Schema": meta["schema_version"],
                "X-Objectloom-Export-SHA256": meta["archive_sha256"],
                "X-Objectloom-Export-Eligible": str(meta["eligible_count"]),
            },
            background=BackgroundTask(path.unlink, missing_ok=True),
        )

    @app.post("/api/v1/uploads", response_model=UploadInfo, status_code=201)
    async def upload(
        request: Request, kind: str = "reference", filename: str | None = None
    ) -> UploadInfo:
        length = request.headers.get("content-length")
        if length is not None:
            try:
                declared = int(length)
            except ValueError:
                raise StudioError(
                    "invalid_input", "Invalid Content-Length header.", 400
                ) from None
            if declared > MAX_UPLOAD_BYTES:
                raise StudioError(
                    "upload_too_large",
                    f"Uploaded image exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MiB limit.",
                    413,
                )
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > MAX_UPLOAD_BYTES:
                raise StudioError(
                    "upload_too_large",
                    f"Uploaded image exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MiB limit.",
                    413,
                )
        return await run_in_threadpool(uploads.save, kind, filename, bytes(data))

    @app.get("/api/v1/uploads/{upload_id}")
    def uploaded_image(upload_id: str):
        try:
            path, media_type = uploads.serve_path(upload_id)
        except StudioError as exc:
            raise HTTPException(404, "Image unavailable") from exc
        return FileResponse(
            path,
            media_type=media_type,
            headers={"Cache-Control": "no-store"},
        )

    @app.get(
        "/api/v1/runs/{run_id}/evaluation-context",
        response_model=EvaluationContext,
    )
    def evaluation_context(run_id: str) -> EvaluationContext:
        return resolve_candidate_snapshot(runs_root, state_root, run_id).context

    @app.get("/api/v1/evaluations/{evaluation_id}", response_model=EvaluationDetail)
    def get_evaluation(evaluation_id: str) -> EvaluationDetail:
        try:
            return evaluation_detail(runs_root, evaluation_id)
        except BAD_RECORD:
            raise HTTPException(404, "Evaluation unavailable") from None

    @app.get(
        "/api/v1/runs/{run_id}/annotations",
        response_model=list[AnnotationRecord],
    )
    def list_annotations(run_id: str) -> list[AnnotationRecord]:
        if not SAFE_ID.fullmatch(run_id):
            raise StudioError("invalid_input", "Run identifier is invalid.", 400)
        return annotations.list_for_run(run_id)

    @app.post("/api/v1/annotations", response_model=AnnotationRecord, status_code=201)
    def create_annotation(request: AnnotationDraftRequest) -> AnnotationRecord:
        return annotations.create(request, runs_root)

    @app.put(
        "/api/v1/annotations/{annotation_id}",
        response_model=AnnotationRecord,
    )
    def update_annotation(
        annotation_id: str, request: AnnotationDraftRequest
    ) -> AnnotationRecord:
        return annotations.update(annotation_id, request, runs_root)

    @app.delete("/api/v1/annotations/{annotation_id}", status_code=204)
    def delete_annotation(annotation_id: str) -> Response:
        annotations.delete(annotation_id)
        return Response(status_code=204)

    @app.post("/api/v1/evaluations", response_model=GenerationJob, status_code=201)
    async def evaluate(
        request: EvaluationJobRequest,
        response: Response,
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> GenerationJob:
        job, created = await run_in_threadpool(
            supervisor.submit_evaluation, request, idempotency_key
        )
        response.status_code = 201 if created else 200
        return job

    @app.post("/api/v1/generations", response_model=GenerationJob, status_code=201)
    async def generate(
        request: GenerationRequest,
        response: Response,
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> GenerationJob:
        job, created = await run_in_threadpool(
            supervisor.submit, request, idempotency_key
        )
        response.status_code = 201 if created else 200
        return job

    @app.get("/api/v1/jobs", response_model=list[GenerationJob])
    def list_jobs() -> list[GenerationJob]:
        return supervisor.list_jobs()

    @app.get("/api/v1/jobs/{job_id}", response_model=GenerationJob)
    def get_job(job_id: str) -> GenerationJob:
        return supervisor.get(job_id)

    @app.post("/api/v1/jobs/{job_id}/cancel", response_model=GenerationJob)
    async def cancel_job(job_id: str) -> GenerationJob:
        return await run_in_threadpool(supervisor.cancel, job_id)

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


_global_runs = Path(os.getenv("OBJECTLOOM_RUNS", "runs")).resolve()
_global_state = Path(
    os.getenv("OBJECTLOOM_STATE", str(_global_runs / ".studio"))
).resolve()
app = create_app(
    _global_runs,
    Path("studio/web/dist"),
    state_root=_global_state,
)
