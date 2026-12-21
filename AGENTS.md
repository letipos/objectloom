# AGENTS.md — Objectloom Engine & Studio Developer Guide

## 1. Project Purpose & Core Invariant

Objectloom is an identity-preserving visual engineering engine designed for commercial product photography and catalog generation.

### The Fidelity Invariant (M1)
When operating in **Fidelity Mode** or composite evaluation:
- All source reference pixels with effective alpha $\alpha == 255$ (opaque foreground) **MUST be preserved with exact RGB values (0 mismatch, $\Delta = 0$)** in the composite artifact.
- Creative background replacement, relighting, and shadow simulation must never alter or resample the core product pixels.

---

## 2. Engine Architecture & Modes

Objectloom is built as a modular monolith in Python 3.13 (`src/objectloom/`).

```
src/objectloom/
├── cli.py                  # fidelity, creative, hybrid, evaluate
├── contracts.py            # Engine requests, results and errors
├── pipeline.py             # Fidelity orchestration
├── creative_pipeline.py    # Creative orchestration
├── hybrid_pipeline.py      # Scene generation and exact composition
├── backends/               # base, bfl and mflux
├── imaging.py, compose.py  # Normalization, background fit, alpha composition
├── studio/                 # M5.4 local FastAPI adapter, supervised jobs and evaluation workspace
├── segmentation.py         # Cached BiRefNet via CPU rembg
├── shadow.py, verify.py    # Contact shadows and post-save pixel verification
├── runstore.py             # Exclusive artifacts and atomic manifests
└── evaluation/             # Contracts, annotations, metrics, review and evaluator
```

### Modes Overview:
1. **Fidelity Mode (`fidelity`)**: Deterministic pixel-preserving background replacement.
2. **Creative Mode (`creative`)**: Generative text-to-image and reference-guided diffusion using official BFL Cloud API or local MFLUX Q4/Q8/BF16 models.
3. **Hybrid Mode (`hybrid`)**: Combines generative scene generation with automated product cutout segmentation and exact opaque pixel insertion.
4. **Evaluation Engine (`evaluate`)**: Rigorous, provenance-aware benchmark assessing color drift ($\Delta E_{00}$), texture degradation (gradient RMS), geometry deformation (IoU), and human identity acceptance.

---

## 3. Environment & Development Commands

### Tooling
- **Python**: `>=3.13`
- **Package Manager**: `uv`
- **Linter / Formatter**: `ruff`
- **Test Runner**: `pytest`

### Essential Offline Commands
```bash
# Sync environment
uv sync --locked --inexact --group dev --group studio

# Run the offline engine and Studio test suites
uv run --locked --no-sync pytest tests studio/tests

# Lint and format checks
uv run --locked --no-sync ruff check src tests studio/tests
uv run --locked --no-sync ruff format --check src tests studio/tests

# Lockfile verification
uv lock --check
```

### CLI Invocations
```bash
# Fidelity Run
uv run --locked --no-sync python -m objectloom.cli fidelity \
  --reference PATH_TO_PRODUCT_PHOTO \
  --background PATH_TO_BACKGROUND \
  --output-dir runs

# Creative Run (real local inference, requires cached weights)
uv run --locked --no-sync python -m objectloom.cli creative \
  --reference PATH_TO_PRODUCT_PHOTO \
  --backend local \
  --prompt "Minimalist studio podium" \
  --output-dir runs

# Hybrid Run
uv run --locked --no-sync python -m objectloom.cli hybrid \
  --reference PATH_TO_PRODUCT_PHOTO \
  --backend local \
  --scene-prompt "Marble countertop with morning sun" \
  --output-dir runs

# Evaluation Run
uv run --locked --no-sync python -m objectloom.cli evaluate \
  --candidate-run "runs/RUN_ID" \
  --reference PATH_TO_PRODUCT_PHOTO \
  --annotations PATH_TO_ANNOTATIONS_JSON \
  --output-dir runs
```

---

## 4. Evaluation Semantics & Conventions (M4 Rules)

When inspecting, generating, or benchmarking evaluation runs:
1. **Opaque RGB Invariant**: Exact pixel equality is tested against effective foreground mask with $\alpha == 255$.
2. **Annotation Provenance**: The evaluator validates supplied digests and dimensions. Historical bindings can be partial. Distinguish metric provenance from candidate identity.
3. **Mask Control Status**:
   - `shared_mask_control`: Candidate mask derived directly from engine composite mask (not an independent geometry measurement).
   - `approved`: Annotation approval recorded in the source. Inspect how the mask was derived.
   - `draft` / `not comparable`: Unverified or viewpoint-incompatible annotations.
4. **Review Status**:
   - Draft reviews (`unacceptable_identity_change: null`) are explicitly reported as `NOT REVIEWED`.
   - Never mark unreviewed generative runs as passing identity review.
5. **Rejection Handling**: Out-of-bounds patches or masks with zero foreground pixels reject cleanly with informative errors without crashing.

---

## 5. Security & Artifact Constraints

1. **Credentials**: Never log, store, or commit API keys (`BFL_API_KEY`). Use environment variables or secure credential loaders.
2. **Studio**: Serve only allowlisted images from the local run root. Keep provider clients, raw manifests, logs, credentials and model loading out of the web process. See README for the locked Studio install and localhost launch.
3. **Offline Baseline**: Automated tests and CI pipelines must **NEVER** trigger paid cloud API calls or automatic model downloads. Use mocked backends.
4. **Git Hygiene**:
   - Do **NOT** commit runs (`runs/`), review archives (`docs/*.tar.gz`), private product assets, or untracked notebooks.
   - Commit only source code, unit/integration tests, documentation, and approved reference metadata in `data/`.

---

## 6. Milestone Status & Handover for M5 (Objectloom Studio)

- **M1 (Fidelity Engine)**: Accepted & verified.
- **M2 (Creative Mode)**: Accepted & verified.
- **M3 (Hybrid Mode)**: Accepted & verified.
- **M4 (Evaluation Engine)**: Accepted & verified.
- **M5 (Objectloom Studio)**: **M5.5 final integration — controlled cloud execution and branding.**
  - **M5.1**: Read-only archive/evidence browser, visually accepted.
  - **M5.2**: New Generation workspace for Fidelity, Creative and Hybrid modes with uploads, ordered references, historical backgrounds, structured/raw briefs, advanced contract-driven parameters, Hybrid shadow controls and preserved drafts.
  - **M5.3**: Supervised isolated worker subprocess; one active job, bounded atomic FIFO queue, idempotent submissions, cancellation, timeout, sanitized errors, orphan-process recovery and parent/child provenance. Cross-process locks enforce exclusive execution ownership across multiple Studio server instances. No fabricated percentage progress. Local inference only; cloud rejected server-side; uploads bounded (25 MiB / 12 MP per input; 100 MiB / 48 MP aggregate per job); WebP validation; credential-free worker environment and test-only worker plugin gating; Q8 validated default, BF16 marked unverified; Hybrid labels distinguish composition from scene-generation backend.
  - **M5.4**: Interactive Evidence workspace: candidate/reference provenance binding, normalized image-specific annotations (silhouettes, optional holes, corresponding material regions, draft/approved state), safe Studio API over existing `evaluate_run` through the supervised job queue, detailed metric/applicability/overlay display without combined identity score, and explicit candidate-bound human review persistence producing new append-only evaluation records. Pilot outputs remain explicitly unreviewed. Committed as `d6eff33`.
  - **M5.5**: Controlled BFL Cloud execution for Creative and generated-scene Hybrid: disabled by default; explicit server opt-in (`OBJECTLOOM_STUDIO_ALLOW_CLOUD=1`) plus server-side `BFL_API_KEY`; credentials isolated to authorized cloud workers; disclosure of Creative reference transmission; engine-standard estimate before submission; explicit per-job cost authorization (estimate-based authorization threshold, not a provider-enforced spending cap); no silent fallback or automatic retries; provider-reported cost and request provenance retained without double counting Hybrid child generation. The Field brand assets are integrated; they are excluded from the Apache-2.0 license and carry no trademark clearance (see `assets/brand/README.md`). Accepted and included in the M5 closure commit after one live BFL acceptance job succeeded (`0.9` credits / `USD 0.009` measured; `identity_review_status: not_reviewed`; no evaluation fabricated). The first public developer preview (`0.1.0a1`) is released under Apache-2.0 (see `LICENSE`, `THIRD_PARTY_NOTICES.md`).
  - **Constraint**: **Do not rewrite, break, or mutate existing M1–M4 engine contracts or CLI interfaces.** Consume the engine via typed Python contracts or CLI invocations.
