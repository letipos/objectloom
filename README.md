<p align="center">
  <img src="assets/brand/social/github-banner.svg" alt="Objectloom — Same object. Infinite contexts." width="100%">
</p>

Objectloom is an independent, personal research project on identity-preserving visual engineering for product photography. It is not affiliated with Black Forest Labs or any other vendor.

Objectloom includes [Fidelity](docs/M1_FIDELITY.md) for exact opaque-pixel composition, [Creative](docs/M2_CREATIVE.md) for local or cloud generation, and [Hybrid](docs/M3_HYBRID.md) for deterministic product placement and contact shadows. The [evaluation engine](docs/M4_EVALUATION.md) records preservation, exploratory measurements and human assessments separately. Objectloom Studio browses the local run archive.

## Local Studio

From the repository root, install the locked application packages and build the interface once:

```bash
uv sync --locked --inexact --group studio --group dev
npm --prefix studio/web ci
npm --prefix studio/web run build
```

Launch the local Studio from the repository root:

```bash
uv run --locked --no-sync uvicorn objectloom.studio.api:app --host 127.0.0.1 --port 8765
```

Open [local Studio](http://127.0.0.1:8765). The built UI and API share one loopback-only origin. Studio reads existing top-level run directories under `runs/`; local Studio state (uploads, jobs, worker logs) is stored in `runs/.studio/` unless `OBJECTLOOM_STATE` is set. Use `OBJECTLOOM_RUNS` to point at a separate local archive. Historical run directories and manifests are only read, never rewritten.

The **Studio** workspace inspects historical runs; **New Generation** configures new Fidelity, Creative or Hybrid runs without changing historical records. The generation workspace supports uploads and previews, ordered reference selection for Creative mode, structured or raw creative briefs, historical background selection, context-dependent model/quantization/dimensions/seed/steps controls in collapsed advanced parameters, and Hybrid contact-shadow controls. Drafts are preserved locally across failures, cancellations and reloads.

Generation runs in a supervised isolated worker subprocess, one active job at a time with a bounded FIFO queue. Job records are persisted atomically, submissions support `Idempotency-Key`, cancellation and timeouts stop the worker process group, elapsed time is measured from real timestamps (no synthetic percentage progress), and interrupted jobs are recovered on startup. Cross-process file locks make execution ownership exclusive across multiple Studio server instances. Local workers receive a credential-free environment with offline Hugging Face flags, and the deterministic test backend requires an explicit test-only acknowledgement that normal configurations never set.

**Controlled BFL Cloud execution (disabled by default):** Creative and generated-scene Hybrid runs may use the existing BFL adapter only when the Studio server is explicitly opted in with `OBJECTLOOM_STUDIO_ALLOW_CLOUD=1` and `BFL_API_KEY` is present in the server environment. Credentials are passed only to an authorized cloud worker, never to local workers or the browser. The UI discloses that Creative reference images are transmitted to BFL, shows the engine-standard estimate (0.9 credits ≈ USD 0.009 per BFL image), and requires explicit per-job cost authorization (including an estimate-based USD authorization threshold that is not a provider-enforced spending cap, and reference-transfer acknowledgement where applicable). There is no silent fallback to local inference and no automatic retry of potentially billable submissions. Provider-reported credits/USD and request provenance are retained in manifests and job records; Hybrid parent/child provenance records the single BFL image cost once, not double counted. Historical cloud runs remain browsable. Uploads are limited to 25 MiB and 12 MP per input, with aggregate limits of 100 MiB and 48 MP per job, in PNG, JPEG or WebP (non-animated, engine-compatible modes), and only allowlisted image artifacts are served. Local Q8 is the validated default; BF16 is labeled unverified in the interface and capability descriptor. Historical Hybrid labels distinguish the local CPU composition backend from the originating scene-generation backend (for example the BFL Cloud scene reused by the historical C1/C2 runs).

The **Evidence** workspace is also the interactive evaluation environment. It selects a successful candidate generation run and its normalized reference artifact (distinguishing it from the original uploaded bytes), binds annotations to exact image hashes/dimensions/run ID, provides a side-by-side annotation workspace (normalized silhouette polygons with optional holes and named rectangular material regions, zoom/pan, draft vs approved status), runs the existing M4 evaluator through the supervised job queue, displays verified preservation, shared-mask controls, exploratory geometry/color/texture metrics with explicit applicability and limitations, diagnostic overlays, and records explicit human reviews as new append-only candidate-bound evaluation records. Annotations and human-review drafts persist locally; unreviewed fields are never prepopulated or treated as human assessments. Multi-reference candidates are listed but marked unsupported where the current M4 provenance contract only accepts the primary reference artifact.

For frontend development run `npm --prefix studio/web run dev` alongside the API. Regenerate the API types after schema changes with `npm --prefix studio/web run api:types`. Run the original engine tests with `uv run --locked --no-sync pytest tests`, the Studio adapter/integration tests with `uv run --locked --no-sync pytest studio/tests`, and the browser workflow tests with `npm --prefix studio/web run e2e` (deterministic test-fixture backend only; no real inference or model downloads). Browser screenshots from the fixture workflow are written to `studio/web/screenshots/`; local real-pilot outputs/screenshots remain ignored for preview preparation. The production build currently emits a non-blocking Vite bundle-size advisory (`>500 kB` chunk); the build still succeeds.

**Milestone status:** M1–M5 are accepted and verified, including one live BFL Cloud acceptance job (`0.9` credits / `USD 0.009` measured; `identity_review_status: not_reviewed`). See [`docs/M5_STUDIO.md`](docs/M5_STUDIO.md) for the M5 record and [`ROADMAP.md`](ROADMAP.md) for remaining portfolio-release tasks. Public release preparation has not started.

## Fidelity Mode

Replaces the background of an existing product photograph. Nothing is generated: the product's original,
orientation- and sRGB-normalized RGB pixels are kept **exactly** wherever the effective alpha is 255, and the
background pixels exactly wherever it is 0. Partially transparent pixels are blended with documented integer rounding.

Pipeline: load and normalize → BiRefNet-general segmentation (CPU, via rembg) → alpha policy → composition →
lossless PNGs → decode the saved PNG and verify the pixels → `manifest.json`. A run only counts as successful if the
opaque region is non-empty and has zero RGB mismatches; otherwise it fails and the CLI exits with status 1.

Each run gets a unique directory under `runs/` containing `reference.png`, `background.png`, `mask_raw.png`,
`mask_effective.png`, `output.png` and `manifest.json` (hashes, policies, versions, mask statistics, timings,
preservation metrics). Every run has `identity_review_status: not_reviewed`.

## Reproduction

Requires Python 3.13 and [uv](https://docs.astral.sh/uv/).

```bash
# offline tests and checks (no model, no network, no private data)
uv lock --check
uv run --locked --no-sync pytest -q
uv run --locked --no-sync ruff check src tests
uv run --locked --no-sync ruff format --check src tests

# Fidelity run
uv run --locked --no-sync python -m objectloom.cli fidelity \
  --reference PATH_TO_PRODUCT_PHOTO --background PATH_TO_BACKGROUND --output-dir runs
```

Options: `--opaque-threshold` (default 250, provisional; 255 disables snapping), `--transparent-threshold` (default 0),
`--max-pixels`. Exit status 0 = verified success, 1 = failed run or invalid input, 2 = usage error.

### Fresh environment

Segmentation needs two things that Objectloom never does for you:

1. **Packages** – `uv sync --locked --inexact --group vision` installs `rembg[cpu]==2.0.94` and `onnxruntime`
   (`--inexact` keeps other installed groups). Without them the run fails with `missing_dependency`.
2. **Model file** – `birefnet-general.onnx` must already be in rembg's cache (default `~/.rembg/models/birefnet-general/`).
   Objectloom verifies its MD5 and refuses to download or re-fetch it (`model_unavailable`).

Details, design decisions and measured results: [`docs/M1_FIDELITY.md`](docs/M1_FIDELITY.md).

## Fidelity limitations

- Pixel preservation is not evidence of a correct segmentation or of product identity. A wrong mask preserves the wrong
  pixels perfectly. No visual identity validation has been performed.
- The alpha threshold of 250 is a provisional engineering policy: BiRefNet's soft alpha rarely reaches exactly 255.
  On the teapot test, 95.7 % of non-transparent mask pixels were below 255 before snapping.
- No relighting, shadows, color matching, matting or edge decontamination; baked-in lighting stays as photographed.
- CPU only; images above `--max-pixels` are rejected; rembg is pinned and its internals must be revalidated on upgrade.
- Inputs and run outputs may be private and are git-ignored (`data/`, `runs/`); model weights are not tracked.

## Repository layout

`src/objectloom/` engine · `tests/` offline tests · `docs/` documentation · `notebooks/` research notebooks
(kept locally and not committed; only two helper modules are tracked; not part of the package) · `data/`, `runs/` local and ignored.
