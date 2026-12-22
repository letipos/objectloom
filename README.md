<h1 align="center">Objectloom</h1>
<p align="center"><strong>Same object. Infinite contexts.</strong></p>
<p align="center">An evidence-driven visual AI engine for controllable product photography.</p>
<p align="center"><code>Developer preview · version 0.1.0a1 · Active development</code></p>
<p align="center">
  <a href="#three-modes-one-object">Three modes</a> ·
  <a href="#studio">Studio</a> ·
  <a href="#real-world-case-study">Case study</a> ·
  <a href="#engineering-evidence">Evidence</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#quickstart">Quickstart</a>
</p>

![Objectloom Studio displaying a real locally generated product photograph and its inference parameters](docs/assets/studio.png)

*Actual Studio capture (current interface) of a single-product local inference pilot; no mock generation results.*

> **Developer preview.** Objectloom is an independent research and engineering project, not a production-ready photography service. Exact pixel preservation is a narrowly defined invariant, not a guarantee of product identity. Generative outputs and exploratory metrics require review.

## Why Objectloom?

A product photograph is not just an image. Shape, glaze, texture, proportions and small manufacturing details describe the actual object being sold. Generative models can transform its context beautifully, but they can also change the object itself.

Objectloom makes that trade-off explicit. Rather than treating image generation as a single operation, it brings three approaches together in one local-first application: generative reference editing, deterministic foreground preservation, and a hybrid of generative scene synthesis and controlled composition. Every completed run carries evidence of what was done and what can actually be verified.

## Real-world case study

> **Beyond pixel preservation — Objectloom × Pottery Posner.** A real-world exploratory study across five handmade ceramic products, comparing local compositing and generation with a separate frontier-model research comparator. 86 product outputs, 36 exact protected-region checks and two concrete failure classes that show why pixel equality is insufficient for product identity. [Read the case study](docs/case-studies/pottery-posner/README.md).

## Three modes, one object

| Reference | Fidelity | Creative | Hybrid |
| :---: | :---: | :---: | :---: |
| <img src="docs/assets/reference.png" alt="Original handmade ceramic teapot" height="220"> | <img src="docs/assets/fidelity.png" alt="Teapot composited onto a supplied studio background" height="220"> | <img src="docs/assets/creative.png" alt="Locally generated editorial product image" height="220"> | <img src="docs/assets/hybrid.png" alt="Teapot composited into a locally generated empty scene" height="220"> |
| Original photograph | **Preserve** | **Reimagine** | **Compose** |

*Exact output files from three local pilot runs on the same ceramic reference (see [`docs/assets/PROVENANCE.md`](docs/assets/PROVENANCE.md)); the HTML `height` attribute only scales the display. Fidelity and Hybrid preserve the fully opaque effective-mask region; Creative can reinterpret the product. Visual inspection is not pixel-level verification.*

| Mode | How it works | Trade-off |
| --- | --- | --- |
| **Fidelity** | BiRefNet foreground segmentation, explicit alpha policy, deterministic composition onto a supplied background. | Exact normalized RGB preservation inside the opaque mask; no generative relighting or change of viewpoint. |
| **Creative** | FLUX text-to-image or reference editing, using local MFLUX/MLX or the BFL API. | Highest creative flexibility; product appearance may drift. |
| **Hybrid** | Generate an empty scene or supply a background, then composite the original foreground with a heuristic contact shadow. | Retains the opaque-pixel invariant while allowing scene variation; lighting and placement remain constrained. |

## Studio

**Upload → Configure → Generate → Compare → Annotate → Evaluate**

Objectloom Studio is a React/TypeScript workspace backed by FastAPI and the same Python engine used by the CLI.

- **Create:** reference uploads, structured briefs or raw prompts, mode-specific parameters, local/cloud backend selection and supervised generation jobs.
- **Inspect:** side-by-side comparison, linked pan and zoom, aligned-image wipe, run history, reusable backgrounds and artifact inspection.
- **Evaluate:** image-bound silhouette polygons, corresponding material regions, diagnostic overlays, exploratory metrics and explicit human reviews.
- **Trace:** append-only run/evaluation manifests, hashes, seeds, timings, model configuration, provider provenance and recorded costs.

![Compare workspace showing the original ceramic reference next to a real local FLUX reference edit](docs/assets/compare.png)

*Compare an original photograph with its generated result. A successful generation is not the same as a successful identity review.*

## Engineering evidence

| Observed pilot result | Measurement |
| --- | ---: |
| Exact opaque RGB preservation in tested composites | **461,525 / 461,525 pixels** |
| Opaque RGB mismatches | **0** |
| Opaque coverage of the nontransparent effective mask | **94.56%** |
| Opaque coverage of the entire reference image | 20.19% |
| Local Creative repeat with the same tested configuration | Byte-identical PNG (SHA-256 match) |
| Offline test suites (release candidate) | 242 engine + 52 Studio tests (294 total); 7 browser tests at M5.5 acceptance |

The pixel counts apply to a 1134 × 2016 normalized reference and its effective alpha mask (the Fidelity and Hybrid pilot runs shown above give identical counts). They do **not** establish segmentation correctness, preservation of partially transparent boundaries, or overall product identity. The repeat observation is specific to one tested configuration, not a general determinism guarantee.

<details>
<summary>Single-product pilot timings and costs</summary>

The local pilot ran on an Apple Silicon MacBook Pro (M5 Max, 36 GB unified memory). The values below are the engine wall-clock times recorded in each run manifest for one run each; they are not a benchmark distribution and exclude browser and queue overhead.

| Pilot run | Engine wall clock | Output size | Direct API spend |
| --- | ---: | --- | ---: |
| Fidelity (BiRefNet + CPU) | 7.65 s | 1134 × 2016 | $0 |
| Creative (FLUX Q8, reference edit) | 96.16 s | 768 × 1024 | $0 |
| Hybrid (integrated: local scene generation, segmentation, shadow, composition, verification) | 22.575 s | 1134 × 2016 | $0 |

Creative used seed 42 and 16 steps and reported 12.43 GB peak MLX allocation, not total system memory. The Hybrid wall clock **includes** the empty-scene generation (local Creative child run, 576 × 1024, seed 42, 16 steps). The manifest records these stages: scene generation 15.353 s, segmentation 6.551 s, shadow synthesis 0.291 s, composition 0.135 s and verification 0.119 s (plus 0.117 s loading the reference). The scene generation is a child of the Hybrid run and must not be added again. The runs differ in image dimensions, conditioning and work performed, so they are not a controlled speed comparison. A separate live BFL Studio acceptance job recorded 0.9 credits (USD 0.009 in its run record); this is a historical observation, not a current price quote. Local electricity and hardware costs are excluded.

</details>

### Evidence, not an identity score

![Evidence workspace showing reference and Hybrid output, verified opaque preservation and shared-mask controls](docs/assets/evidence.png)

The evaluation engine separates three kinds of evidence:

| Evidence class | Interpretation |
| --- | --- |
| **Verified invariants** | Decode the saved PNG and compare its RGB channels with the normalized reference wherever effective `alpha == 255`. Zero mismatches is a deterministic check. |
| **Exploratory proxies** | Silhouette IoU and aspect-ratio error, material-region CIEDE2000, and texture-gradient descriptors. Applicability, region provenance and limitations are retained. Shared-mask IoU is a consistency control, not an independent shape measurement. |
| **Human review** | Separate ratings for geometry, color, texture, detail and creative adherence, plus a critical identity-change decision. No automatic positive ratings or composite identity score. |

New Studio annotations are tied to the exact reference and candidate hashes and dimensions. Draft regions can be inspected and refined; missing metrics remain unavailable. Pilot outputs are **not reviewed** for product identity. The exploratory measurements have not been calibrated against a multi-product ground truth. Evaluation currently requires a reference artifact; text-only outputs and non-primary references in multi-reference runs are not supported for new evaluations.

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

The engine owns image normalization, segmentation, prompt compilation, inference, composition and numerical verification. Studio owns interaction, safe artifact access and job orchestration. Local execution is supervised by a single-active-worker policy with a bounded queue, process-group cancellation and persisted job state. No database or distributed infrastructure is required.

**Stack:** Python 3.13 · NumPy · Pillow · BiRefNet · ONNX Runtime · FLUX 3 Image Klein · MFLUX · MLX · FastAPI · React · TypeScript · Vite · Tailwind · Playwright.

## Quickstart

**Prerequisites:** Python 3.13, [uv](https://docs.astral.sh/uv/), Node.js and npm (verified with Node.js 24; Node is only needed for the Studio interface). Local inference has been exercised only on macOS/Apple Silicon; Linux and other platforms are not claimed until the CI workflow has passed.

From the repository root:

```bash
uv sync --locked --inexact --group studio --group dev
npm --prefix studio/web ci
npm --prefix studio/web run build
uv run --locked --no-sync uvicorn objectloom.studio.api:app --host 127.0.0.1 --port 8765
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). This starts the application without provisioning model weights or invoking inference. A fresh checkout contains no private run archive; bring your own reference images and compatible models.

| To run | Additional setup |
| --- | --- |
| Fidelity / Hybrid composition | Install the `vision` group and provision the cached BiRefNet ONNX model. |
| Local Creative / generated Hybrid scenes | Install the `local` group on supported Apple Silicon hardware and provision MFLUX weights. |
| Cloud Creative / generated Hybrid scenes | Explicitly opt the server in and configure a BFL API key server-side. Hybrid composition still requires the vision prerequisites. |

See the [installation and backend guide](docs/QUICKSTART.md) for model provisioning, CLI usage, cloud configuration and test commands.

> **Local-first, not a hosted service.** Studio has no authentication and is intended for loopback use only. Never expose it directly on a public interface. Cloud execution is off by default; enabling it requires explicit server configuration and per-job estimated-cost authorization. That authorization is not a guaranteed provider-enforced spending cap. Cloud Creative sends reference images to the provider; cloud Hybrid sends the scene prompt, not the original product image. No automatic paid retry or silent fallback is performed.

## Known limitations

- Pixel preservation is not evidence of a correct segmentation or of product identity: a wrong mask preserves the wrong pixels perfectly. No visual identity validation has been performed on the pilot outputs.
- The default alpha snapping threshold of 250 is a provisional engineering policy; most raw BiRefNet alpha values near the object lie below 255. Partially transparent pixels are blended, not preserved.
- Fidelity and Hybrid apply no relighting, color matching, matting or edge decontamination; baked-in lighting stays as photographed. Hybrid contact shadows are heuristic.
- Segmentation runs on the CPU only. Local generation is validated only for Q8 on Apple Silicon; BF16 is unverified.
- Evidence is a single product, not a multi-product benchmark, and the exploratory metrics are uncalibrated.

## Development and research

| Area | Details |
| --- | --- |
| Segmentation and exact composition | [M1 · Fidelity](docs/M1_FIDELITY.md) |
| Local and cloud generative adapters | [M2 · Creative](docs/M2_CREATIVE.md) |
| Empty-scene synthesis and contact shadows | [M3 · Hybrid](docs/M3_HYBRID.md) |
| Provenance-aware evaluation | [M4 · Evaluation](docs/M4_EVALUATION.md) · [Evaluation framework](docs/EVALUATION_FRAMEWORK.md) |
| Interactive local-first application | [M5 · Studio](docs/M5_STUDIO.md) |
| Real-world case study | [Beyond pixel preservation — Objectloom × Pottery Posner](docs/case-studies/pottery-posner/README.md) |
| Future work | [Roadmap](ROADMAP.md) |

The source lives in `src/objectloom/`, the web client in `studio/web/`, engine tests in `tests/`, and Studio integration tests in `studio/tests/`. Model weights, private research notebooks, references, runtime state and full run archives are not distributed.

### What's next

The first developer preview (`0.1.0a1`) establishes the engineering foundation. The proposed, not-yet-implemented M6 workflow is a product vision — `Reference → Scene → Generate → Compare → Evaluate → Human Review → Export` — not a fully implemented feature set; see the [roadmap](ROADMAP.md#proposed-m6-workflow-not-implemented). Planned research also includes multiple products, calibrated identity proxies, controlled backend and quantization comparisons, and the limitations of fixed-viewpoint hybrid composition. Adaptive placement and controlled relighting remain research directions rather than current capabilities, and no calibrated aggregate identity score exists.

## License and acknowledgments

Objectloom's original source code and documentation are licensed under the [Apache License, Version 2.0](LICENSE) (Copyright 2026 Leonard Posner). The license covers only that original material. It does **not** cover:

- **Brand assets** in `assets/brand/` and **example and case-study media** (photographs, generated outputs, screenshots and original PNG artifacts) in `docs/assets/` and `docs/case-studies/pottery-posner/assets/`. They are published to document the project; no license to reuse them elsewhere is granted, except what the GitHub Terms of Service allow for viewing and forking. AI-generated images are also subject to the terms of the model or service that produced them; see [`docs/assets/PROVENANCE.md`](docs/assets/PROVENANCE.md) and [`docs/case-studies/pottery-posner/PROVENANCE.md`](docs/case-studies/pottery-posner/PROVENANCE.md).
- **Model weights and provider services** (FLUX 3 Image Klein, BiRefNet, the Black Forest Labs API). None are distributed; each has its own license or terms, listed in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).
- **Third-party software** installed by your package manager, which keeps its own license.
- **Names and logos.** "Objectloom" and "The Field" are unregistered names used by the author. The Apache-2.0 license grants no trademark rights, and no trademark clearance is claimed.

Objectloom integrates technologies from Black Forest Labs, the MFLUX community, Apple MLX, BiRefNet and rembg. The local FLUX 3 Image Klein weights are governed by the FLUX Kommunity License, not the Objectloom source-code license. No model weights or provider credentials are bundled.

Objectloom is an independent personal engineering project by Leonard Posner. It is not affiliated with or endorsed by Black Forest Labs or any other vendor.

<p align="center"><strong>Same object. Infinite contexts.</strong></p>
