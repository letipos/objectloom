<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/logo/lockup-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/brand/logo/lockup-light.svg">
    <img src="assets/brand/logo/lockup-light.svg" alt="Objectloom Studio" width="360">
  </picture>
</p>
<p align="center"><strong>Same object. Infinite contexts.</strong></p>
<p align="center">An evidence-driven visual AI engine for controllable product photography.</p>
<p align="center"><code>Developer preview · version 0.2.0a1 · Release candidate</code></p>
<p align="center">
  <a href="#product-photography-with-control">Product</a> ·
  <a href="#workflow">Workflow</a> ·
  <a href="#studio">Studio</a> ·
  <a href="#three-approaches">Approaches</a> ·
  <a href="#real-world-case-study">Case study</a> ·
  <a href="#quickstart">Quickstart</a>
</p>

## Product photography, with control

**Objectloom** is a local-first visual AI engine and Studio for controllable product photography. It combines local and cloud visual foundation models, versioned photography scenes, deterministic image processing, inspectable evidence and human-controlled output in one workflow.

**Reference → Scene → Generate → Compare → Evaluate → Approve → Export**

Bring a real product reference, define a reusable photographic scene, choose local or cloud intelligence, generate candidates, compare them against the original, inspect the evidence that actually applies, record an explicit human decision and export only approved results.

![Earlier approved Objectloom Studio pilot capture showing a real locally generated product photograph and its inference parameters](docs/assets/studio.png)

*Earlier approved Studio pilot capture (M5.5 interface) of a single-product local inference run; no mock generation results. Current Studio Next workflow and screenshots are part of the pending portfolio review.*

## Workflow

1. **Reference.** Upload a real product photograph by file picker or drag-and-drop. Original upload bytes are preserved; a bounded working copy is normalized safely (EXIF orientation, embedded ICC to sRGB, size and decoded-pixel limits).
2. **Scene.** Choose a versioned photography preset — **Quiet Craft — Natural Canvas V3.1** is the default for new collections — or author a custom scene. Creative and independent Hybrid scene-only prompts are editable per collection; **Reset to preset** restores exact versioned text.
3. **Generate.** Select capability-aware Creative or Hybrid methods across compact **Local / Cloud / Deterministic** rows, inspect an immutable hash-bound plan preview and run a sequential supervised collection job. Cloud is off by default and requires server opt-in, per-collection cost authorization and, for reference editing, product-reference transfer acknowledgment. No silent fallback or automatic paid retry.
4. **Compare.** Comparison-first Review with synchronized zoom/pan, candidate filmstrip and keyboard navigation.
5. **Evaluate.** Inspect exact preservation evidence only where it genuinely applies, alongside exploratory proxies with applicability and limitations. No calibrated aggregate identity score is computed.
6. **Approve.** Record hash-bound, append-only human decisions with reviewer and optional reason, plus an optional qualitative checklist that is not a scientific score. Failed or corrupted outputs cannot be approved; regenerated candidates start Unreviewed.
7. **Export.** Produce an approved-only ZIP with byte-identical approved PNGs, sanitized provenance/evidence, review decisions, manifest and `SHA256SUMS`. Export triggers no inference or provider calls and excludes source photographs, credentials, signed URLs and private operational state.

## Studio

**Objectloom Studio** is a React/TypeScript workspace backed by FastAPI and the same Python engine as the CLI, with **Create**, **Collections**, **Review** and **Lab** navigation.

- **Create:** photography-first collection builder, non-cropping reference preview, versioned photographic Scene Library, editable Creative and separate Hybrid scene-only prompts, Creative/Hybrid model-selection tabs, persistent cross-tab selection summary, authoritative runtime status and explicit cloud authorization.
- **Collections:** persistent named collections, immutable plans, candidate lineage, retry/regeneration as new candidates, honest partial-failure handling and compact approved-only export panel.
- **Review:** comparison workspace with scientific evidence separation, optional qualitative checklist, hash-bound append-only decisions and approved-only export.
- **Local and cloud execution:** local MFLUX/FLUX 3 Image Klein Q8 on Apple Silicon; Black Forest Labs cloud Creative reference editing including native **FLUX 3.1 Image Quality**; deterministic Fidelity and Hybrid locked-background composition. Local workers never receive cloud credentials. Studio is loopback-only local software.
- **Runtime integrity:** local preflight checks the actual worker interpreter for MFLUX tools, cached Q8 weights and vision dependencies/BiRefNet, reports missing components actionably before planning and rechecks before candidate execution.

![Compare workspace showing the original ceramic reference next to a real local FLUX reference edit](docs/assets/compare.png)

*Compare an original photograph with its generated result. A successful generation is not the same as a successful identity review.*

## Three approaches, three guarantees

| Approach | What it does | Guarantee | Limitation |
| --- | --- | --- | --- |
| **Creative** | Generative reference editing with local MFLUX/FLUX 3 Image Klein or Black Forest Labs cloud models, including FLUX 3.1 Image Quality. | Highest creative freedom; model, prompt, parameters and provider provenance recorded. | Product appearance may drift; no identity guarantee. Cloud Creative sends references only after explicit authorization. |
| **Fidelity** | Deterministic BiRefNet segmentation, explicit alpha policy and exact opaque-pixel compositing onto a supplied or archived background. | Opaque (`alpha == 255`) source pixels are preserved exactly in the saved composite, verified after save. | Mask-relative only: a wrong mask preserves the wrong pixels perfectly. No relighting, viewpoint change or edge decontamination. |
| **Hybrid** | Generate an empty scene or reuse a locked background, then deterministically composite the original foreground with a heuristic contact shadow. | Preserves opaque product pixels exactly while allowing scene variation; scene-only prompts receive no product reference. | Lighting, placement and perspective remain constrained; a generated “empty” scene can contain unwanted objects (FC-01). Prompts cannot guarantee emptiness. |

Style-consistent generation shares prompt direction and may vary geometry; scene-locked execution reuses an exact background artifact, preserves its original scene version and prompt provenance and records any fitting/cropping. Scene presets are immutable and versioned; historical V2 plans and prompts remain unchanged. See [Scene presets](docs/SCENE_PRESETS.md).

## Evidence-driven evaluation and human review

![Evidence workspace showing reference and Hybrid output, verified opaque preservation and shared-mask controls](docs/assets/evidence.png)

Objectloom separates three kinds of evidence:

| Evidence class | Interpretation |
| --- | --- |
| **Verified invariants** | Decode the saved PNG and compare RGB channels with the normalized reference wherever effective `alpha == 255`. Zero mismatches is a deterministic, mask-relative check. |
| **Exploratory proxies** | Silhouette IoU/aspect ratio, material-region CIEDE2000 and texture-gradient descriptors, with applicability, provenance and limitations retained. Shared-mask IoU is a consistency control, not an independent shape measurement. |
| **Human review** | Explicit ratings and decisions, hash-bound to reference and candidate artifacts. No automatic positive ratings and no combined identity score. |

Exact opaque-pixel preservation is **not** proof of segmentation correctness, complete semantic product identity or absence of additional objects outside the protected region. Documented failure classes remain: segmentation contamination, outside-mask duplication and empty-scene contamination (FC-01). Content Credentials reporting is structural PNG chunk presence only (`caBX`), not cryptographic C2PA validation. Provider exactly-once execution is not claimed. See [M6 final workflow](docs/M6_FINAL_WORKFLOW.md) and [retained failure cases](docs/M6_FAILURE_CASES.md).

## Real-world case study

> **Beyond Pixel Preservation — An Objectloom × Pottery Posner case study in controllable product photography.** A real-world exploratory study across five handmade ceramic products comparing local compositing and generation with a frontier-model research comparator: 86 product outputs, 36 exact protected-region checks and documented failure classes showing why pixel equality alone is insufficient for product identity. [Read the case study](docs/case-studies/pottery-posner/README.md).

The case study and its historical experiment results and media notices are preserved unchanged.

## Engineering evidence

### Historical real inference observations

Owner-authorized acceptance runs on the development Apple Silicon machine; recorded observations, not new benchmark results and not re-executed by automated tests:

| Real run | Recorded observation |
| --- | --- |
| Local Creative — FLUX 3 Image Klein Q8 | 768 × 1024 · seed 42 · 16 steps · 239.06 s recorded runtime · 22.63 GB recorded peak MLX allocation |
| Cloud Creative — FLUX 3.1 Quality | 768 × 1024 · 8.71 s recorded runtime · USD 0.0225 measured provider spend · one paid submission · provider-original PNG preserved · structural `caBX` present (not cryptographic validation) |
| Scene-locked Hybrid | 3005 × 3992 · existing background artifact reused · 11.01 s recorded runtime · 2,242,160 protected opaque pixels · zero RGB mismatches · maximum channel error zero |

The complete Studio Next workflow is verified model-free with deterministic fixture workers and mocked provider/network tests: **354 Python tests passed** (1 optional private-data test skipped), **23 Playwright browser tests passed**, Ruff lint/format, lockfile check, frontend typecheck/lint/build, wheel/sdist inspection, isolated clean wheel install/startup and privacy scans passed. Automated tests make no paid calls, no model downloads and no real inference.

### Single-product pilot engineering evidence

| Observed pilot result | Measurement |
| --- | ---: |
| Exact opaque RGB preservation in tested composites | **461,525 / 461,525 pixels** |
| Opaque RGB mismatches | **0** |
| Opaque coverage of the nontransparent effective mask | **94.56%** |
| Opaque coverage of the entire reference image | 20.19% |
| Local Creative repeat with the same tested configuration | Byte-identical PNG (SHA-256 match) |

These counts apply to a 1134 × 2016 normalized reference and its effective alpha mask. They do not establish segmentation correctness, preservation of partially transparent boundaries, or overall product identity.

## Quickstart

**Prerequisites:** Python 3.13, [uv](https://docs.astral.sh/uv/), Node.js and npm (verified with Node.js 24; Node only needed for Studio). Local inference has been exercised only on macOS/Apple Silicon.

```bash
uv sync --locked --inexact --group studio --group dev
npm --prefix studio/web ci
npm --prefix studio/web run build
uv run --locked --no-sync uvicorn objectloom.studio.api:app --host 127.0.0.1 --port 8765
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). A fresh checkout contains no private run archive; bring your own reference images and models. Launch from the repository root so the built interface in `studio/web/dist` is found. See the [installation, troubleshooting and backend guide](docs/QUICKSTART.md) for model provisioning, existing-environment startup, CLI usage, cloud configuration and test commands.

> **Local-first, not a hosted service.** Studio has no authentication and is for loopback use only. Never expose it publicly. Cloud is off by default; enabling it requires explicit server configuration and per-job estimated-cost authorization (not a provider-enforced spending cap). Cloud Creative sends references only after explicit authorization; cloud Hybrid sends only the scene prompt. No automatic paid retry or silent fallback.

## Architecture and developer documentation

```mermaid
flowchart TD
    UI["Objectloom Studio · React / TypeScript"] --> API["Local FastAPI · typed API"]
    API --> Jobs["Bounded queue · supervised worker"]
    CLI["Python CLI"] --> Engine
    Jobs --> Engine
    subgraph Core["Objectloom Engine"]
        Engine["Mode-specific requests"] --> F["Fidelity · segment + composite"]
        Engine --> C["Creative · generation / editing"]
        Engine --> H["Hybrid · empty scene + composite"]
        F --> V["BiRefNet · alpha policy · NumPy / Pillow"]
        H --> V
        C --> G["Generative adapters"]
        H --> G
        G --> L["Local · MFLUX / MLX"]
        G --> B["Cloud · BFL API · opt-in"]
    end
    F --> R["Run artifacts · PNG / JSON / SHA-256"]
    C --> R
    H --> R
    R --> E["Evaluation · invariants / proxies / human review"]
    E --> A["Append-only evaluation records"]
    R --> API
    A --> API
```

**Stack:** Python 3.13 · NumPy · Pillow · BiRefNet · ONNX Runtime · FLUX 3 Image Klein · MFLUX · MLX · FastAPI · React · TypeScript · Vite · Tailwind · Playwright.

| Area | Details |
| --- | --- |
| Scene presets and asset inventory | [Scene presets](docs/SCENE_PRESETS.md) · [Scene asset inventory](docs/SCENE_ASSET_INVENTORY.md) |
| Studio Next workflow, review, export and security | [M6 final workflow](docs/M6_FINAL_WORKFLOW.md) · [Failure cases](docs/M6_FAILURE_CASES.md) |
| Engine modes | [Fidelity](docs/M1_FIDELITY.md) · [Creative](docs/M2_CREATIVE.md) · [Hybrid](docs/M3_HYBRID.md) |
| Evidence | [Evaluation](docs/M4_EVALUATION.md) · [Evaluation framework](docs/EVALUATION_FRAMEWORK.md) |
| Studio and roadmap | [M5 Studio](docs/M5_STUDIO.md) · [Roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md) |
| Case study | [Beyond Pixel Preservation — Objectloom × Pottery Posner](docs/case-studies/pottery-posner/README.md) |

The source lives in `src/objectloom/`, the web client in `studio/web/`, engine tests in `tests/`, and Studio integration tests in `studio/tests/`. Model weights, private research notebooks, private references, runtime state and full run archives are not distributed.

## Honest limitations and scientific integrity

- **No calibrated aggregate identity score** and **no automated semantic failure detection** are implemented. Exact opaque-pixel preservation is a mask-relative invariant, not proof of segmentation correctness, complete semantic product identity or absence of additional objects outside the protected region.
- **Prompts cannot guarantee an empty scene or exact product identity.** Scene-only contracts reduce contamination risk; FC-01 remains a documented failure case.
- **Content Credentials** are reported as structural PNG chunk presence only; cryptographic signature/trust validation is not performed. Provider exactly-once execution is not claimed.
- **Local inference** is validated only for Q8 on Apple Silicon; BF16 is unverified. Fidelity/Hybrid add no relighting, colour matching, matting or edge decontamination; contact shadows are heuristic.
- **Exploratory evidence is uncalibrated** and the published pilot evidence covers a single product. Partially transparent pixels are blended, not preserved.
- **Cloud and export:** cloud is off by default; per-job authorization is estimate-based, not a provider-enforced cap. FLUX 3.1 support is Creative reference editing only (no masked edit, bounding boxes or webhooks). Approved export is identity-review scoped and does not authorize commercial publication, trademark clearance or rights clearance.
- **Deployment:** Studio is loopback-only local software, not a hosted multi-user service; general production readiness and external commercial adoption are not claimed.
- **Future research (not shipped):** calibrated identity proxies, automated semantic failure detection, independent segmentation research, adaptive placement, masked edit and controlled relighting.

## License, media rights and acknowledgments

Objectloom's original source code and documentation are licensed under the [Apache License, Version 2.0](LICENSE) (Copyright 2026 Leonard Posner). The license does **not** cover:

- **Brand assets** in `assets/brand/`, example media in `docs/assets/` and case-study media in `docs/case-studies/pottery-posner/assets/`. They are published to document the project; no license to reuse them elsewhere is granted beyond what the GitHub Terms of Service allow for viewing and forking. AI-generated images are also subject to the terms of the model or service that produced them; see the provenance notices in [Scene asset inventory](docs/SCENE_ASSET_INVENTORY.md) and the case-study provenance files.
- **Model weights and provider services** (FLUX 3 Image Klein, FLUX 3.1 Image Quality, BiRefNet, Black Forest Labs API). None are distributed; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
- **Third-party software** installed by your package manager, which keeps its own license.
- **Names and logos.** “Objectloom” and “The Field” are unregistered names used by the author. Apache-2.0 grants no trademark rights; no trademark clearance is claimed.

Objectloom integrates technologies from Black Forest Labs, the MFLUX community, Apple MLX, BiRefNet and rembg. Local FLUX 3 Image Klein weights are governed by the FLUX Kommunity License, not the Apache-2.0 license. No model weights or provider credentials are bundled.

Objectloom is an independent personal engineering project by Leonard Posner. It is not affiliated with or endorsed by Black Forest Labs or any other vendor.

<p align="center"><strong>Same object. Infinite contexts.</strong></p>
