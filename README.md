<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/logo/lockup-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/brand/logo/lockup-light.svg">
    <img src="assets/brand/logo/lockup-light.svg" alt="Objectloom Studio" width="360">
  </picture>
</p>
<p align="center"><strong>Same object. Infinite contexts.</strong></p>
<p align="center">An evidence-driven visual AI engine for controllable product photography.</p>
<p align="center"><code>Developer preview · version 0.2.0a1</code></p>
<p align="center">
  <a href="#one-object-three-contexts">Three contexts</a> ·
  <a href="#studio-next">Studio</a> ·
  <a href="#workflow">Workflow</a> ·
  <a href="#three-approaches">Approaches</a> ·
  <a href="#real-world-case-study">Case study</a> ·
  <a href="#quickstart">Quickstart</a>
</p>

## One object. Three contexts.

| Quiet Craft — Natural Canvas V3.1 | Quiet Gallery | Sculptural Editorial |
| :---: | :---: | :---: |
| <img src="assets/showcase/signature-collection/cup.png" alt="Generated product-photography candidate: hand-painted yellow ceramic cup with blue interior, red handle and ornamental heart border on warm ivory canvas" width="260"> | <img src="assets/showcase/one-object-three-contexts/cup-quiet-gallery.png" alt="Generated product-photography candidate: the same hand-painted ceramic cup on a warm limestone surface in a quiet gallery setting with diffused daylight" width="260"> | <img src="assets/showcase/one-object-three-contexts/cup-sculptural-editorial.png" alt="Generated product-photography candidate: the same hand-painted ceramic cup on dark charcoal stone against a deep graphite background with sculptural light" width="260"> |

**Same object. Infinite contexts.** One hand-painted ceramic cup from the same normalized reference, generated with **FLUX 3.1 Image Quality** Creative reference editing (768 × 1024 PNG) across three versioned scene directions: Quiet Craft — Natural Canvas V3.1, Quiet Gallery v1 and Sculptural Editorial v1. Generative candidates, **not ordinary studio photographs**; identity review is **not reviewed**. Style-consistent prompts change photographic context, not a guarantee of identity or identical pixels. Original PNGs keep identical bytes and Content Credentials (`caBX`); structural presence is not cryptographic validation.

Objectloom is a local-first visual AI engine and Studio for controllable product photography: **Reference → Scene → Generate → Compare → Evaluate → Approve → Export**. Bring a real reference, choose a scene, select local or cloud intelligence, inspect applicable evidence, record a human decision and export only approved results.

## Studio Next

![Objectloom Studio Next Review workspace comparing the original Cup reference with its generated Creative candidate, showing Unreviewed status, human review controls and honest evidence applicability](assets/screenshots/studio-next/04-review-and-evidence.png)

*Studio Next Review — original reference (left) and real FLUX 3.1 Creative candidate (right), **Unreviewed** with decision controls. Creative outputs are not shown as pixel-preserving; no aggregate score is invented. Original `Tasse.jpg` appears with owner authorization for this screenshot only.*

Studio Next is a React/TypeScript workspace backed by FastAPI and the same Python engine as the CLI, with **Create**, **Collections**, **Review** and **Lab**. Presets are immutable and versioned: **Quiet Craft — Natural Canvas V3.1** is the default, historical V2 prompts/plans stay unchanged, and Creative/Hybrid scene-only prompts are independently editable with overrides recorded in plans and lineage.

## Workflow

1. **Reference:** picker or drag-and-drop upload; originals preserved, bounded working copy normalized (EXIF orientation, ICC to sRGB, size/pixel limits).
2. **Scene:** versioned preset or Custom Scene; style-consistent prompts share direction but may vary geometry, scene-locked methods reuse an exact background and record fitting/cropping.
3. **Generate:** select Creative/Hybrid methods, inspect an immutable hash-bound plan, run a supervised job. Cloud is off by default and needs opt-in, cost authorization and reference-transfer acknowledgment for editing; no silent fallback or automatic paid retry.
4. **Compare:** synchronized zoom/pan, filmstrip and keyboard navigation.
5. **Evaluate:** exact preservation evidence where applicable, plus exploratory proxies with provenance and limits.
6. **Approve:** hash-bound append-only decisions with reviewer, reason and optional qualitative checklist (not a score); failed/corrupted outputs cannot be approved, regenerated candidates start Unreviewed.
7. **Export:** approved-only ZIP with byte-identical PNGs, sanitized provenance/evidence, decisions and `SHA256SUMS`; no inference/provider calls, sources, credentials, signed URLs or private state.

## Three approaches

| Approach | What it does | Guarantee | Limitation |
| --- | --- | --- | --- |
| **Creative** | Local MFLUX/FLUX 3 Image Klein or BFL cloud editing, including FLUX 3.1 Image Quality. | Highest creative freedom; model, prompt, parameters and provenance recorded. | Appearance may drift; no identity guarantee. Cloud sends references only after authorization. |
| **Fidelity** | BiRefNet segmentation, alpha policy and deterministic compositing onto a supplied/archived background. | Opaque (`alpha == 255`) pixels preserved exactly, verified after save. | Mask-relative: a wrong mask preserves wrong pixels perfectly. No relighting, viewpoint change or edge decontamination. |
| **Hybrid** | Generate an empty scene or reuse a locked background, composite the original foreground with a heuristic shadow. | Preserves opaque product pixels exactly; scene-only prompts receive no reference images. | Lighting, placement and perspective stay constrained; generated “empty” scenes can contain unwanted objects (FC-01); prompts cannot guarantee emptiness. |

## Multiple objects. One visual direction.

| Lidded Vessel | Cup | Teapot |
| :---: | :---: | :---: |
| <img src="assets/showcase/signature-collection/lidded-vessel.png" alt="Generated product-photography candidate: turquoise lidded ceramic vessel with pink knob, gold accents and painted leaf motifs on warm ivory canvas" width="260"> | <img src="assets/showcase/signature-collection/cup.png" alt="Generated product-photography candidate: hand-painted yellow ceramic cup with blue interior, red handle and ornamental heart border on warm ivory canvas" width="260"> | <img src="assets/showcase/signature-collection/teapot.png" alt="Generated product-photography candidate: multicolour glazed teapot with purple lid knob, spout, loop handle and warmer base on warm ivory canvas" width="260"> |

**Quiet Craft — Natural Canvas V3.1.** Generated product-photography candidates made with **FLUX 3.1 Image Quality** Creative reference editing (768 × 1024 PNG) from owner references with one shared scene prompt. Generative candidates, **not ordinary studio photographs**; identity review is **not reviewed**. Shared direction does not mean identical background pixels. Original PNGs keep identical bytes and Content Credentials (`caBX`); structural presence is not cryptographic validation.

## Local and cloud orchestration

![Objectloom Studio Next Models and methods workspace showing Creative and Hybrid tabs, compact Local and Cloud rows, FLUX 3.1 Quality selection and explicit cloud authorization](assets/screenshots/studio-next/02-models-and-methods.png)

*Studio Next Models & methods — Creative/Hybrid tabs, compact Local/Cloud rows including FLUX 3.1 Quality, selection summary and explicit cloud authorization (no job submitted).*

Local inference runs MFLUX/FLUX 3 Image Klein on Apple Silicon (Q8 validated default; BF16 unverified). Cloud integrates Black Forest Labs including native **FLUX 3.1 Image Quality** Creative editing (no seed, steps or guidance controls), uses conservative list-tier estimates and records provider cost separately. Studio derives runtime status from capabilities, checks the worker environment before planning/execution, keeps local workers credential-free and is loopback-only.

## Evidence-driven evaluation

Objectloom separates **verified invariants** (compare RGB with the normalized reference where effective `alpha == 255`), **exploratory proxies** (silhouette IoU/aspect ratio, material-region CIEDE2000, texture descriptors; shared-mask IoU is a consistency control, not independent shape measurement) and **human review** (hash-bound decisions). There is **no calibrated aggregate identity score** and **no automated semantic failure detection**. Exact preservation is mask-relative and does not prove segmentation correctness, complete identity or absence of objects outside the protected region; segmentation contamination, outside-mask duplication and empty-scene contamination (FC-01) remain documented failure classes.

**Key results:** pilot composites preserved 461,525 / 461,525 opaque pixels with 0 mismatches; scene-locked Hybrid preserved 2,242,160 opaque pixels with 0 mismatches and max channel error 0 (3005 × 3992); local Q8 Creative took 239.06 s at 22.63 GB peak MLX; cloud FLUX 3.1 Quality took 8.71 s at USD 0.0225 measured spend with structural `caBX`. Historical observations, not benchmarks. The Signature Collection used 3 paid submissions (measured 6.75 credits / USD 0.0675) and remains unreviewed.

## Real-world case study

> **Beyond Pixel Preservation — An Objectloom × Pottery Posner case study in controllable product photography.** An exploratory study across five handmade ceramic products comparing local compositing and generation with a frontier-model research comparator: 86 outputs, 36 exact protected-region checks and documented failure classes showing why pixel equality alone is insufficient for product identity. [Read the case study](docs/case-studies/pottery-posner/README.md).

The case study's results are unchanged; the Signature Collection is a separate portfolio presentation, not an extension of that experiment.

## Quickstart

**Prerequisites:** Python 3.13, [uv](https://docs.astral.sh/uv/), Node.js/npm (verified Node 24; Studio only). Local inference tested only on macOS/Apple Silicon.

```bash
uv sync --locked --inexact --group studio --group dev
npm --prefix studio/web ci
npm --prefix studio/web run build
uv run --locked --no-sync uvicorn objectloom.studio.api:app --host 127.0.0.1 --port 8765
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). Studio starts without weights or inference; bring your own references/models, launch from repo root so `studio/web/dist` is found, and see the [installation/backend guide](docs/QUICKSTART.md) for provisioning, existing-environment startup, CLI, cloud setup and tests.

> **Local-first, not hosted.** Studio has no authentication and is loopback-only; never expose it publicly. Cloud is off by default, needs server opt-in and per-job estimated-cost authorization (not a provider cap), and never falls back silently or retries paid calls automatically.

## Architecture and documentation

Python owns engine processing/verification; Studio owns UI, plans, review and the worker queue. **Stack:** Python 3.13 · NumPy · Pillow · BiRefNet · ONNX Runtime · FLUX 3 Image Klein · MFLUX · MLX · FastAPI · React · TypeScript · Vite · Tailwind · Playwright.

Docs: [workflow/export/security](docs/M6_FINAL_WORKFLOW.md) · [failure cases](docs/M6_FAILURE_CASES.md) · [scene presets](docs/SCENE_PRESETS.md) · [asset inventory](docs/SCENE_ASSET_INVENTORY.md) · [Fidelity](docs/M1_FIDELITY.md)/[Creative](docs/M2_CREATIVE.md)/[Hybrid](docs/M3_HYBRID.md) · [evaluation](docs/M4_EVALUATION.md) · [Studio](docs/M5_STUDIO.md) · [roadmap](ROADMAP.md) · [changelog](CHANGELOG.md) · [provenance](docs/assets/PROVENANCE.md). Source `src/objectloom/`, `studio/web/`; tests `tests/`, `studio/tests/`. Model weights, private notebooks, references, runtime state and run archives are not distributed.

## Limitations, security and licenses

- **Scientific limits:** no calibrated aggregate identity score, automated semantic failure detection or complete identity guarantee. Content Credentials reporting is structural `caBX` presence only, not cryptographic validation; provider exactly-once execution is not claimed.
- **Engineering limits:** local inference validated for Q8 Apple Silicon; Fidelity/Hybrid add no relighting, colour matching, matting or edge decontamination; shadows are heuristic; metrics are uncalibrated and pilot evidence covers one product. FLUX 3.1 here is Creative reference editing only (no masked edit, bounding boxes or webhooks).
- **Security/deployment:** loopback-only software with no authentication, not hosted multi-user or production-ready; cloud authorization is estimate-based, not a spending cap. Automated tests are model-free (354 Python passed, 1 optional skipped; 23 Playwright passed), no paid calls/downloads. External commercial adoption is not claimed.
- **Future research (not shipped):** identity calibration, semantic failure detection, segmentation, adaptive placement, masked edit, relighting.
- **Licenses/media:** original source/docs are [Apache-2.0](LICENSE). **Not covered:** `assets/brand/`, `docs/assets/`, `docs/case-studies/pottery-posner/assets/`, and Signature Collection candidates/screenshots in `assets/showcase/` and `assets/screenshots/`—documentation-only publication, no reuse license beyond GitHub viewing/forking; AI outputs remain subject to model/provider terms and Content Credentials must not be removed. See [asset inventory](docs/SCENE_ASSET_INVENTORY.md) and [notices](THIRD_PARTY_NOTICES.md). Model weights/services are not distributed.
- **Names:** “Objectloom” and “The Field” are unregistered; no trademark clearance claimed. Independent project by Leonard Posner, not affiliated with Black Forest Labs or any vendor.

<p align="center"><strong>Same object. Infinite contexts.</strong></p>
