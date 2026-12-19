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
├── cli.py                  # Single entrypoint CLI (fidelity, creative, hybrid, evaluate)
├── contracts.py            # Core engine contracts & error taxonomy
├── imaging.py              # Pixel-level compositing, normalization & hashing
├── pipeline.py             # M1 Fidelity Engine pipeline
├── runstore.py             # Atomic manifest & artifact persistence
├── segmentation.py         # Alpha extraction (rembg / manual / cached)
├── shadow.py               # Contact shadow modeling & blending
├── creative/               # M2 Generative Pipeline
│   ├── bfl.py              # Black Forest Labs (BFL) Cloud API adapter
│   ├── contracts.py        # CreativeBrief, CreativeRequest, CreativeResult
│   ├── mflux.py            # Local Apple Silicon MFLUX 0.24.0 adapter
│   └── pipeline.py         # Creative inference orchestration
├── hybrid/                 # M3 Dual-Inference Composite Pipeline
│   ├── compositing.py      # Layered blending & foreground insertion
│   ├── contracts.py        # HybridBrief, HybridRequest, HybridResult
│   └── pipeline.py         # Generation + segmentation + compositing workflow
└── evaluation/             # M4 Provenance-Aware Evaluation Engine
    ├── annotations.py      # Bounded polygon masks & color/texture patch loader
    ├── color.py            # Foreground-filtered CIEDE2000 ΔE₀₀ color metric
    ├── contracts.py        # EvaluationConfig, EvaluationResult, Annotations, Review
    ├── controls.py         # Invariant & shared-mask sanity checks
    ├── engine.py           # Evaluation pipeline & diagnostic overlay generator
    ├── geometry.py         # Isotropic/anisotropic mask IoU & aspect error
    ├── human.py            # Blank-template human review ingest & status tracker
    └── texture.py          # Foreground-filtered gradient RMS texture proxy
```

### Modes Overview:
1. **Fidelity Mode (`fidelity`)**: Deterministic pixel-preserving background replacement and contact shadow synthesis.
2. **Creative Mode (`creative`)**: Generative text-to-image and reference-guided diffusion using official BFL Cloud API or local MFLUX Q4/Q8 models.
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
uv sync

# Run complete test suite (232+ tests, runs offline in < 2s)
uv run pytest

# Lint and format checks
uv run ruff check src tests
uv run ruff format --check src tests

# Lockfile verification
uv lock --check
```

### CLI Invocations
```bash
# Fidelity Run
uv run python -m objectloom.cli fidelity \
  --reference data/references/my-cup.jpg \
  --background-color "#F5F5F0" \
  --output-dir runs

# Creative Run (Mocked / Offline)
uv run python -m objectloom.cli creative \
  --reference data/references/my-cup.jpg \
  --backend local \
  --prompt "Minimalist studio podium" \
  --output-dir runs

# Hybrid Run
uv run python -m objectloom.cli hybrid \
  --reference data/references/my-cup.jpg \
  --backend local \
  --prompt "Marble countertop with morning sun" \
  --output-dir runs

# Evaluation Run
uv run python -m objectloom.cli evaluate \
  --candidate runs/<run_id>/output.png \
  --reference data/references/my-cup.jpg \
  --annotations data/annotations/teapot_fixed_viewpoint.json \
  --output-dir runs
```

---

## 4. Evaluation Semantics & Conventions (M4 Rules)

When inspecting, generating, or benchmarking evaluation runs:
1. **Opaque RGB Invariant**: Exact pixel equality is tested against effective foreground mask with $\alpha == 255$.
2. **Annotation Provenance**: All annotations bind strictly to candidate image dimensions and SHA-256 digests (`reference_sha256`, `candidate_sha256`). Mismatched hashes invalidate the metrics.
3. **Mask Control Status**:
   - `shared_mask_control`: Candidate mask derived directly from engine composite mask (not an independent geometry measurement).
   - `approved`: Independent, human-verified ground-truth mask.
   - `draft` / `not comparable`: Unverified or viewpoint-incompatible annotations.
4. **Review Status**:
   - Draft reviews (`unacceptable_identity_change: null`) are explicitly reported as `NOT REVIEWED`.
   - Never mark unreviewed generative runs as passing identity review.
5. **Rejection Handling**: Out-of-bounds patches or masks with zero foreground pixels reject cleanly with informative errors without crashing.

---

## 5. Security & Artifact Constraints

1. **Credentials**: Never log, store, or commit API keys (`BFL_API_KEY`). Use environment variables or secure credential loaders.
2. **Offline Baseline**: Automated tests and CI pipelines must **NEVER** trigger paid cloud API calls or automatic model downloads. Use mocked backends.
3. **Git Hygiene**:
   - Do **NOT** commit runs (`runs/`), review archives (`docs/*.tar.gz`), private product assets, or untracked notebooks.
   - Commit only source code, unit/integration tests, documentation, and approved reference metadata in `data/`.

---

## 6. Milestone Status & Handover for M5 (Objectloom Studio)

- **M1 (Fidelity Engine)**: Accepted & verified.
- **M2 (Creative Mode)**: Accepted & verified.
- **M3 (Hybrid Mode)**: Accepted & verified.
- **M4 (Evaluation Engine)**: Accepted & verified.
- **M5 (Objectloom Studio)**: **Next Milestone.**
  - **Objective**: Build an interactive studio interface (web/local UI) on top of the established engine.
  - **Constraint**: **Do not rewrite, break, or mutate existing M1–M4 engine contracts or CLI interfaces.** Consume the engine via typed Python contracts or CLI invocations.
