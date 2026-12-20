# Objectloom Studio — M5.2 Local Generation Workflow

M5.1 (read-only archive and evidence workspaces) is preserved. M5.2 extends the
same FastAPI adapter and React/Vite interface with a local-only generation
workflow without changing M1–M4 engine contracts or manifests.

## Workspaces

- **Studio**: inspect historical run artifacts and provenance; exposes Compare
  and Evidence actions and a New generation entry point.
- **New Generation**: configure Fidelity, Creative or Hybrid runs.
  - Upload references in order, preview them and move/remove entries.
  - Structured creative brief or verbatim raw prompt.
  - Fidelity/Hybrid background upload or eligible historical background reuse.
  - Context-dependent backend/model/quantization/seed/steps/dimensions and
    alpha-threshold controls in collapsed **Advanced parameters**.
  - Hybrid contact-shadow controls and shadow geometry details.
  - Advanced quantization selector marks Q8 as validated default and BF16 as
    unverified; Q8 remains the default.
  - Drafts persist in local storage across navigation, reloads, failures and
    cancellations.
- **Compare**, **Gallery**, **Evidence**: unchanged semantics; newly completed
  runs appear in Studio, Compare, Gallery and Evidence.

Historical run labels expose operation plus background or backend context and
distinguish composition from scene generation (for example
`Reference edit · MFLUX Local`, `Empty scene · BFL Cloud`,
`Contact shadow · Background scene: BFL Cloud · Composition: Local CPU` for
the historical C1/C2 runs that reuse a BFL Cloud scene, and
`Contact shadow · Scene: MFLUX Local · Composition: Local CPU` for generated
Hybrid runs). Eligible historical background labels carry the same provenance.

## Local API additions

| Endpoint | Purpose |
| --- | --- |
| `GET /api/v1/capabilities` | Engine-contract capability descriptor; cloud backend marked disabled |
| `GET /api/v1/backgrounds` | Eligible historical background artifacts |
| `POST /api/v1/uploads?kind=&filename=` | Bounded raw image upload (`20 MB`, `50 MP`, PNG/JPEG/WebP) |
| `GET /api/v1/uploads/{id}` | Safe serving of uploaded image data |
| `POST /api/v1/generations` | Validate and enqueue a generation (`Idempotency-Key` supported) |
| `GET /api/v1/jobs` / `GET /api/v1/jobs/{id}` | Job status, summary, actual elapsed time, provenance |
| `POST /api/v1/jobs/{id}/cancel` | Cancel queued or running job |

Existing read-only endpoints are unchanged. `GET /api/v1/runs` now includes
optional `quantization` and `background_run_id` fields.

## Supervised job execution

- The web process never runs inference or instantiates provider clients.
- One supervisor thread owns a bounded FIFO queue and spawns one isolated worker
  subprocess (`python -m objectloom.studio.worker`) at a time.
- Job state is persisted with atomic JSON replacement under the Studio state
  root (`OBJECTLOOM_STATE`, default `runs/.studio`). The queue and active run
  survive page navigation; on process restart, queued jobs resume and
  interrupted running jobs are marked failed with `interrupted`.
- Worker processes run in a new session so cancellation/timeout kill the entire
  process group, receive a minimal credential-free environment with offline
  Hugging Face flags, and load no `.env` file.
- Execution ownership is protected by an advisory `supervisor.lock`; standby
  server instances observe shared job state and can take over after the owner
  exits. All job mutations are serialized by `state.lock`.
- On startup/recovery, orphaned running workers and their descendants are
  terminated and waited on before any new inference job starts.
- The deterministic test fixture backend is only loaded when the worker
  receives both the test plugin path and the explicit test-mode acknowledgement
  set by `create_app(worker_plugin=...)`; normal production configuration sets
  neither and inherited parent environment variables are stripped.
- Duplicate submissions with the same `Idempotency-Key` return the existing
  job; a different payload with the same key returns `409`.
- Worker logs remain local and are never served; API errors use sanitized
  codes/messages and no filesystem paths.
- Hybrid generated scenes record the parent Hybrid run and child Creative
  background run in job state and manifests (`background_source.creative_run_id`).

## Security and policy

- Bind/access is restricted to loopback clients; mutating requests reject
  cross-origin `Origin` headers; host allowlist remains active.
- Uploads validate format, decoded pixels, size, mode normalization and safe
  contained storage; uploaded and historical files are served only by ID/key.
  Limits are 25 MiB and 12 MP per input (PNG/JPEG/WebP; animated and
  alpha/unsupported modes rejected) and 100 MiB / 48 MP aggregate per job.
- Cloud inference is disabled server-side for Creative and Hybrid (including
  nested scene generation) with `403 cloud_disabled`; historical cloud runs
  remain readable in Studio/Gallery/Compare/Evidence.
- No generation progress percentage is computed or displayed.

## Testing

- `uv run --locked --no-sync pytest tests` — original engine regression suite.
- `uv run --locked --no-sync pytest studio/tests` — adapter, validation,
  security, job lifecycle and all three modes using the injected deterministic
  test backend (`studio/tests/fake_worker_plugin.py`).
- `npm --prefix studio/web run e2e` — Playwright browser workflows against the
  built frontend and the same test backend; screenshots are written to
  `studio/web/screenshots/`.


## M5.4 Interactive Evaluation Workspace

The Evidence workspace now integrates the M4 evaluator without reimplementing
metrics in TypeScript:

- `GET /api/v1/runs/{run_id}/evaluation-context` resolves a successful candidate
  output and its normalized reference artifact(s), original upload metadata,
  existing evidence, image-specific annotations and effective-mask availability.
- `GET/POST/PUT/DELETE /api/v1/annotations` manages safely ID'd annotation drafts
  and explicitly approved records bound to exact candidate/reference hashes,
  dimensions and run ID. Existing bindings are immutable; another image requires
  a new annotation record.
- `POST /api/v1/evaluations` validates bindings and optional explicit human
  review, then executes the existing `evaluate_run` entry point inside the
  isolated supervised evaluation worker. Evaluation records remain append-only.
- `GET /api/v1/evaluations/{evaluation_id}` returns safe evaluation details
  (metrics with definitions/applicability/limitations, annotation snapshot,
  preservation invariant, overlays and human-review validity).
- Annotation geometry limits: up to 128 outer vertices, 8 holes of up to 64
  vertices, 12 named material regions; normalized coordinates in `[0,1]` are
  validated and rendered via the existing M4 polygon mask renderer. Fidelity and
  Hybrid evaluations without regions use the effective engine mask as a
  `shared_mask_control`, not an independent geometry measurement.
- Human review records are always created as new candidate-bound evaluation
  records with `review_type: human_expert`, server timestamp and hashes. Reviewer
  identity is required, failure reason is required for unacceptable identity
  change, nullable decisions stay unreviewed, and missing feature ratings default
  to `unreviewed`. AI observations and fixture reviews never count as human
  assessments.

M5.4 offline pilot artifacts (ignored local archive `runs-smoke-m5.3/`):
- Creative `20261220T124754991289Z-2ce8aa6c-creative` evaluated as
  `20261220T162000695352Z-03c29dd6-evaluation` with new draft annotation
  `19215e0a508a447a8dd207ff14153a17` (3 regions, CIEDE2000/texture draft metrics,
  human review null).
- Fidelity `20261220T124933169665Z-6849c213-fidelity` evaluated as
  `20261220T162001637809Z-ac4ac2e3-evaluation` (verified preservation 461,525
  opaque pixels / 0 mismatches; shared-mask control; region metrics unavailable;
  human review null).
- Hybrid `20261220T124942329851Z-7d53ca8b-hybrid` evaluated as
  `20261220T162002807049Z-0d6348ee-evaluation` (same verified preservation and
  shared-mask control; human review null).
