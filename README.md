<h1 align="center">Objectloom</h1>
<p align="center"><strong>Same object. Infinite contexts.</strong></p>
<p align="center">An evidence-driven visual AI engine for controllable product photography.</p>
<p align="center"><code>Developer preview · version 0.2.0a1 · Release candidate</code></p>
<p align="center">
  <a href="#workflow">Workflow</a> ·
  <a href="#three-execution-approaches">Approaches</a> ·
  <a href="#studio-next">Studio</a> ·
  <a href="#real-world-case-study">Case study</a> ·
  <a href="#engineering-evidence">Evidence</a> ·
  <a href="#quickstart">Quickstart</a>
</p>

![Objectloom Studio displaying a real locally generated product photograph and its inference parameters](docs/assets/studio.png)

*Earlier approved Studio pilot capture of a single-product local inference run; no mock generation results.*

> **Developer preview.** Objectloom is an independent engineering project, not a production-ready photography service. Exact pixel preservation is a narrowly defined, mask-relative invariant, not a guarantee of complete semantic product identity. Generative outputs and exploratory metrics require human review.

## What Objectloom is

A product photograph carries the object's shape, glaze, texture, proportions and small manufacturing details. Generative models can place that object in a beautiful new context while also quietly changing what it is. Objectloom makes that trade-off explicit and inspectable.

Objectloom combines local and cloud visual foundation models, deterministic image processing, versioned photography scenes, scientific evidence and human-controlled output in one local-first application. You bring a product reference, choose a scene, choose an execution approach and model, generate candidates, compare them against the original, inspect the evidence that actually applies, record an explicit human decision and export only approved results.

**Objectloom — An evidence-driven visual AI engine for controllable product photography. Same object. Infinite contexts.**

## Workflow

**Reference → Scene → Model Selection → Generate → Compare → Evaluate → Approve → Export**

1. **Reference:** upload a real product photograph by file picker or drag-and-drop. The original upload is preserved byte-identically; a bounded working copy is normalized safely (EXIF orientation, ICC conversion, size and decoded-pixel limits).
2. **Scene:** choose a reusable, versioned photography scene preset — including **Quiet Craft — Natural Canvas V3.1** (the default for new collections) — or author a custom scene. Creative and Hybrid scene-only prompts are independently editable per collection, and Reset to preset restores the exact versioned prompt.
3. **Model selection:** pick Creative or Hybrid methods with capability-aware local, cloud or deterministic rows. Cloud execution is disabled by default and requires explicit server opt-in, per-collection cost authorization and, for reference editing, explicit product-reference transfer acknowledgment.
4. **Generate:** inspect an immutable, hash-bound plan preview, then run a sequential supervised collection job. Failures are preserved honestly; there is no silent fallback or automatic paid retry.
5. **Compare:** a comparison-first Review workspace with synchronized zoom/pan, candidate filmstrip and keyboard navigation.
6. **Evaluate:** inspect applicable scientific evidence and exploratory proxies. Exact opaque-pixel preservation is reported separately from geometry, colour and texture proxies; no calibrated aggregate identity score is computed.
7. **Approve:** record a hash-bound, append-only human decision with reviewer and optional reason, plus an optional qualitative observation checklist that is never presented as a scientific score.
8. **Export:** create an approved-only ZIP containing byte-identical approved candidate PNGs, sanitized provenance and evidence, review decisions, `SHA256SUMS` and a manifest. Export performs no inference or provider communication and excludes reference photos, credentials, signed URLs and private operational state.

## Three execution approaches

| Approach | What it does | Guarantee | Limitation |
| --- | --- | --- | --- |
| **Creative** | Generative reference editing or scene-direction generation with local MFLUX/FLUX 3 Image Klein or Black Forest Labs FLUX cloud models (including native **FLUX 3.1 Image Quality**). | Highest creative freedom; outputs are recorded with model, prompt, parameters and provider provenance. | Product appearance may drift; no identity guarantee. Reference images are sent to the cloud provider for Creative cloud methods after explicit authorization. |
| **Fidelity** | Deterministic segmentation, explicit alpha policy and exact opaque-pixel compositing onto a supplied or archived background. | Opaque (`alpha == 255`) source pixels are preserved exactly in the saved composite, verified after save. | Mask-relative only: a wrong segmentation preserves the wrong pixels perfectly. No relighting, viewpoint change or edge decontamination. |
| **Hybrid** | Generate an empty scene (local or cloud) or reuse a locked background, then deterministically composite the original foreground with a heuristic contact shadow. | Preserves opaque product pixels exactly while allowing scene variation; scene-only prompts never receive the product reference. | Lighting, placement and perspective remain constrained; a generated "empty" scene can still contain unwanted objects (FC-01). Prompt wording does not guarantee an empty scene. |

Style-consistent generation reuses a scene's prompt direction and may vary geometry. Scene-locked methods reuse an exact background artifact, preserve that artifact's original scene version and prompt provenance, and are not modified by generative prompt edits; any fitting or cropping is recorded.

## Reusable scene presets and Natural Canvas V3.1

Scene definitions are immutable and versioned. **Quiet Craft — Natural Canvas V3.1** is the default Quiet Craft preset for new collections and refines the earlier direction: warm directional sunlight from the upper left with more pronounced natural shadows, a smoothly stretched warm ivory cotton canvas with fine woven texture, and reduced visual prominence of fabric wrinkles compared with V3. The Creative / style-consistent prompt and the independent Hybrid scene-only prompt are stored verbatim and recorded in immutable plans and candidate provenance.

**Historical versions are preserved.** Quiet Craft — Natural Canvas V2 and all existing collections, immutable plans and historical prompts remain unchanged. The private V2 generated scene preview keeps its actual V2 provenance and is not relabelled as a V3.1 render; V3.1 shows the existing approved public procedural fallback labelled as an illustrative visual reference, not a verified V3.1 output. See [Scene presets](docs/SCENE_PRESETS.md) and [Scene asset inventory](docs/SCENE_ASSET_INVENTORY.md).

## Studio Next

**Objectloom Studio** is a React/TypeScript workspace backed by FastAPI and the same Python engine used by the CLI, with **Create**, **Collections**, **Review** and **Lab** navigation.

- **Create:** photography-first collection builder with drag-and-drop or picker ingestion, non-cropping reference preview, photographic Scene Library, editable Creative and separate Hybrid scene-only prompts, Creative/Hybrid model-selection tabs with compact Local / Cloud / Deterministic rows, persistent cross-tab selection summary, accurate runtime status, explicit cloud cost/reference-transfer authorization and immutable plan preview.
- **Collections:** persistent named collections, immutable plans, candidate lineage, retry/regeneration as new candidates, honest partial-failure handling and a compact approved-only export panel.
- **Review:** comparison-first review, synchronized zoom/pan, candidate filmstrip and keyboard navigation, scientific evidence separation, optional qualitative checklist, hash-bound append-only approve/reject decisions and export.
- **Lab:** existing M4 evidence workspace with image-bound annotations, diagnostic overlays and human review records, plus legacy generation/evaluation tools.
- **Export:** read-only export plan with eligible/excluded candidates and reasons, snapshot-hash concurrency protection, safe ZIP entry names, path/symlink/archive-limit protections, byte-identical PNG originals, preserved Content Credentials chunks where present (structural presence only, **not** cryptographic validation), sanitized provenance and no source photographs or credentials.

**Local and cloud models:** local MFLUX/FLUX 3 Image Klein Q8 on Apple Silicon; Black Forest Labs cloud Creative reference editing including **FLUX 3.1 Image Quality**; deterministic Fidelity and Hybrid locked-background composition. Cloud is off by default and never authorizes paid inference or reference transfer by itself.

**Runtime integrity:** Studio indicators derive from authoritative `/api/v1/capabilities` state. Local runtime preflight checks the actual worker interpreter environment for MFLUX tools, cached Q8 weights and vision dependencies/BiRefNet, reports missing components actionably before planning and rechecks before candidate execution. Workers run isolated; local workers do not receive cloud credentials. Studio is loopback-only local software.

![Compare workspace showing the original ceramic reference next to a real local FLUX reference edit](docs/assets/compare.png)

*Compare an original photograph with its generated result. A successful generation is not the same as a successful identity review.*

## Real-world case study

> **Beyond pixel preservation — Objectloom × Pottery Posner.** A real-world exploratory study across five handmade ceramic products, comparing local compositing and generation with a separate frontier-model research comparator. 86 product outputs, 36 exact protected-region checks and two concrete failure classes showing why pixel equality alone is insufficient for product identity. [Read the case study](docs/case-studies/pottery-posner/README.md).

The case study and the retained [failure-case documentation](docs/M6_FAILURE_CASES.md) document why segmentation contamination, outside-mask duplication and empty-scene contamination (FC-01) require honest reporting rather than an aggregate identity score.

## Engineering evidence

### Historical real inference observations

These are recorded observations from earlier owner-authorized acceptance runs on the Apple Silicon development machine, not new benchmark results and not re-executed by automated tests:

| Real run | Recorded observation |
| --- | --- |
| Local Creative — FLUX 3 Image Klein Q8 | 768 × 1024 · seed 42 · 16 steps · 239.06 s recorded runtime · 22.63 GB recorded peak MLX allocation |
| Cloud Creative — FLUX 3.1 Quality | 768 × 1024 · 8.71 s recorded runtime · USD 0.0225 recorded provider spend · one paid submission · provider-original PNG preserved · structural `caBX` Content Credentials presence verified (not cryptographic validation) |
| Scene-locked Hybrid | 3005 × 3992 · existing background artifact reused · 11.01 s recorded runtime · 2,242,160 protected opaque pixels · zero RGB mismatches · maximum channel error zero |

Real inference was exercised manually with explicit authorization. The complete Studio Next workflow — review checklist, failed-candidate retry, approved-only export, runtime indicators, security/export edge cases and browser acceptance — is verified with a model-free fixture worker and mocked provider/network tests. Automated tests make no paid calls, no model downloads and no real local inference.

### Single-product pilot engineering evidence

| Observed pilot result | Measurement |
| --- | ---: |
| Exact opaque RGB preservation in tested composites | **461,525 / 461,525 pixels** |
| Opaque RGB mismatches | **0** |
| Opaque coverage of the nontransparent effective mask | **94.56%** |
| Opaque coverage of the entire reference image | 20.19% |
| Local Creative repeat with the same tested configuration | Byte-identical PNG (SHA-256 match) |
| Offline verification (release candidate) | 354 Python tests passed (1 optional private-data test skipped); 23 Playwright browser tests passed |

The pixel counts apply to a 1134 × 2016 normalized reference and its effective alpha mask (the Fidelity and Hybrid pilot runs shown above give identical counts). They do **not** establish segmentation correctness, preservation of partially transparent boundaries, or overall product identity. The repeat observation is specific to one tested configuration, not a general determinism guarantee. Exact protected-pixel preservation does not prove complete semantic identity or the absence of additional objects outside the protected region.

<details>
<summary>Single-product pilot timings and costs</summary>

The local pilot ran on an Apple Silicon MacBook Pro (M5 Max, 36 GB unified memory). Values are engine wall-clock times recorded in each run manifest for one run each; they are not a benchmark distribution and exclude browser and queue overhead.

| Pilot run | Engine wall clock | Output size | Direct API spend |
| --- | ---: | --- | ---: |
| Fidelity (BiRefNet + CPU) | 7.65 s | 1134 × 2016 | $0 |
| Creative (FLUX Q8, reference edit) | 96.16 s | 768 × 1024 | $0 |
| Hybrid (integrated: local scene generation, segmentation, shadow, composition, verification) | 22.575 s | 1134 × 2016 | $0 |

The Hybrid wall clock includes the empty-scene generation child run (576 × 1024, seed 42, 16 steps). Recorded stages: scene generation 15.353 s, segmentation 6.551 s, shadow synthesis 0.291 s, composition 0.135 s and verification 0.119 s (plus 0.117 s loading the reference). The scene generation child must not be added again. Runs differ in dimensions, conditioning and work performed, so they are not a controlled speed comparison. A separate live BFL Studio acceptance job recorded 0.9 credits (USD 0.009 in its run record); this is a historical observation, not a current price quote. Local electricity and hardware costs are excluded.

</details>

### Evidence, not an identity score

![Evidence workspace showing reference and Hybrid output, verified opaque preservation and shared-mask controls](docs/assets/evidence.png)

The evaluation engine separates three kinds of evidence:

| Evidence class | Interpretation |
| --- | --- |
| **Verified invariants** | Decode the saved PNG and compare its RGB channels with the normalized reference wherever effective `alpha == 255`. Zero mismatches is a deterministic check. |
| **Exploratory proxies** | Silhouette IoU and aspect-ratio error, material-region CIEDE2000, and texture-gradient descriptors. Applicability, region provenance and limitations are retained. Shared-mask IoU is a consistency control, not an independent shape measurement. |
| **Human review** | Separate ratings for geometry, colour, texture, detail and creative adherence, plus a critical identity-change decision. No automatic positive ratings or composite identity score. |

Studio annotations are tied to exact reference and candidate hashes and dimensions. Missing or unavailable metrics remain explicitly unavailable rather than zero. Pilot outputs are **not reviewed** for product identity unless an explicit human decision exists. The exploratory measurements have not been calibrated against a multi-product ground truth.

## Architecture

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

The engine owns image normalization, segmentation, prompt compilation, inference, composition and numerical verification. Studio owns interaction, safe artifact access, immutable collection plans, human review records and supervised job orchestration. Local execution uses a single-active-worker policy with a bounded queue, process-group cancellation and persisted job state. No database or distributed infrastructure is required. See [M6 final workflow](docs/M6_FINAL_WORKFLOW.md) for architecture, export and security contracts.

**Stack:** Python 3.13 · NumPy · Pillow · BiRefNet · ONNX Runtime · FLUX 3 Image Klein · MFLUX · MLX · FastAPI · React · TypeScript · Vite · Tailwind · Playwright.

## Quickstart

**Prerequisites:** Python 3.13, [uv](https://docs.astral.sh/uv/), Node.js and npm (verified with Node.js 24; Node is needed only for Studio). Local inference has been exercised only on macOS/Apple Silicon.

From the repository root:

```bash
uv sync --locked --inexact --group studio --group dev
npm --prefix studio/web ci
npm --prefix studio/web run build
uv run --locked --no-sync uvicorn objectloom.studio.api:app --host 127.0.0.1 --port 8765
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). This starts Studio without provisioning model weights or invoking inference. A fresh checkout contains no private run archive; bring your own reference images and compatible models. Launch from the repository root so the built interface in `studio/web/dist` is found, and rebuild the frontend after source changes before judging the live UI.

| To run | Additional setup |
| --- | --- |
| Fidelity / Hybrid composition | Install the `vision` group and provision the cached BiRefNet ONNX model. |
| Local Creative / generated Hybrid scenes | Install the `local` group on supported Apple Silicon hardware and provision MFLUX weights. |
| Cloud Creative / generated Hybrid scenes | Explicitly opt the server in and configure a BFL API key server-side. Hybrid composition still requires the vision prerequisites. |

See the [installation, troubleshooting and backend guide](docs/QUICKSTART.md) for model provisioning, existing-environment startup, runtime troubleshooting, CLI usage, cloud configuration and test commands.

> **Local-first, not a hosted service.** Studio has no authentication and is intended for loopback use only. Never expose it directly on a public interface. Cloud execution is off by default; enabling it requires explicit server configuration and per-job estimated-cost authorization. That authorization is not a guaranteed provider-enforced spending cap. Cloud Creative sends reference images to the provider after explicit authorization; cloud Hybrid sends the scene prompt, not the original product image. No automatic paid retry or silent fallback is performed.

## Known limitations and scientific integrity

- **No calibrated aggregate identity score.** Exact opaque-pixel preservation is a mask-relative invariant, not proof of segmentation correctness, complete semantic product identity or absence of additional objects outside the protected region. Segmentation contamination, outside-region duplication and empty-scene contamination (FC-01) remain documented failure classes ([M6 failure cases](docs/M6_FAILURE_CASES.md)).
- **No automated semantic failure detection.** Automated tests and proxies do not detect whether a generative edit changed the product outside the protected region. Human whole-image review remains required.
- **No complete semantic product identity guarantee.** Creative generation may reinterpret product appearance even when prompts ask for preservation.
- **Scene-only prompts reduce contamination risk but cannot guarantee an empty scene.** The scene-only compilation contract never sends product descriptions or reference images to empty-scene generation; prompt wording still does not guarantee emptiness or exact product identity.
- **Content Credentials reporting is structural PNG chunk presence only.** Cryptographic signature or trust-chain validation is not performed. Provider exactly-once execution is not claimed; uncertain submission outcomes require explicit reconciliation.
- **Local and hardware limits.** Fidelity and Hybrid apply no relighting, colour matching, matting or edge decontamination; contact shadows are heuristic. Segmentation runs on CPU. Local generation is validated only for Q8 on Apple Silicon; BF16 is unverified.
- **Evidence scope.** Exploratory metrics are uncalibrated and the published evidence covers a single product. The default alpha snapping threshold of 250 is a provisional engineering policy; partially transparent pixels are blended, not preserved.
- **Cloud and export.** Cloud is disabled by default; enabling capability never authorizes a particular paid submission or reference transfer. Estimated authorization is not a provider-enforced spending cap. FLUX 3.1 support is Creative reference editing only (no masked edit, bounding boxes or webhooks). Approved-only export is identity-review scoped and does not authorize commercial publication, trademark clearance or rights clearance.
- **Distribution and deployment.** Private locally generated scene photographs remain pending publication-rights review and are not committed to the public repository ([Scene asset inventory](docs/SCENE_ASSET_INVENTORY.md)). Studio remains local loopback-only software with no authentication; it is not a hosted multi-user service. General production readiness is not claimed.

## Development and research

| Area | Details |
| --- | --- |
| Scene presets, versions and prompt contracts | [Scene presets](docs/SCENE_PRESETS.md) · [Scene asset inventory](docs/SCENE_ASSET_INVENTORY.md) |
| Final M6/Studio Next workflow, review, export and security | [M6 final workflow](docs/M6_FINAL_WORKFLOW.md) · [Failure cases](docs/M6_FAILURE_CASES.md) |
| Segmentation and exact composition | [M1 · Fidelity](docs/M1_FIDELITY.md) |
| Local and cloud generative adapters | [M2 · Creative](docs/M2_CREATIVE.md) |
| Empty-scene synthesis and contact shadows | [M3 · Hybrid](docs/M3_HYBRID.md) |
| Provenance-aware evaluation | [M4 · Evaluation](docs/M4_EVALUATION.md) · [Evaluation framework](docs/EVALUATION_FRAMEWORK.md) |
| Interactive local-first application | [M5 · Studio](docs/M5_STUDIO.md) |
| Real-world case study | [Beyond pixel preservation — Objectloom × Pottery Posner](docs/case-studies/pottery-posner/README.md) |
| Future directions | [Roadmap](ROADMAP.md) |

The source lives in `src/objectloom/`, the web client in `studio/web/`, engine tests in `tests/`, and Studio integration tests in `studio/tests/`. Model weights, private research notebooks, references, runtime state and full run archives are not distributed.

### Future research (not shipped)

The first developer preview (`0.1.0a1`) established the engineering foundation. This release candidate (`v0.2.0-alpha.1`) delivers the Studio Next product workflow, reusable scene presets and approved-only export. Planned research still includes multiple products, calibrated identity proxies, controlled backend/quantization comparisons, automated semantic failure detection, independent segmentation research, adaptive placement, masked edit and controlled relighting. None of these are claimed as implemented.

## License and acknowledgments

Objectloom's original source code and documentation are licensed under the [Apache License, Version 2.0](LICENSE) (Copyright 2026 Leonard Posner). The license covers only that original material. It does **not** cover:

- **Brand assets** in `assets/brand/` and **example and case-study media** (photographs, generated outputs, screenshots and original PNG artifacts) in `docs/assets/` and `docs/case-studies/pottery-posner/assets/`. They are published to document the project; no license to reuse them elsewhere is granted, except what the GitHub Terms of Service allow for viewing and forking. AI-generated images are also subject to the terms of the model or service that produced them; see [`docs/assets/PROVENANCE.md`](docs/assets/PROVENANCE.md), [`docs/case-studies/pottery-posner/PROVENANCE.md`](docs/case-studies/pottery-posner/PROVENANCE.md) and the [public asset inventory](docs/SCENE_ASSET_INVENTORY.md).
- **Model weights and provider services** (FLUX 3 Image Klein, FLUX 3.1 Image Quality, BiRefNet, the Black Forest Labs API). None are distributed; each has its own license or terms, listed in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).
- **Third-party software** installed by your package manager, which keeps its own license.
- **Names and logos.** "Objectloom" and "The Field" are unregistered names used by the author. The Apache-2.0 license grants no trademark rights, and no trademark clearance is claimed.

Objectloom integrates technologies from Black Forest Labs, the MFLUX community, Apple MLX, BiRefNet and rembg. The local FLUX 3 Image Klein weights are governed by the FLUX Kommunity License, not the Objectloom source-code license. No model weights or provider credentials are bundled.

Objectloom is an independent personal engineering project by Leonard Posner. It is not affiliated with or endorsed by Black Forest Labs or any other vendor.

<p align="center"><strong>Same object. Infinite contexts.</strong></p>
