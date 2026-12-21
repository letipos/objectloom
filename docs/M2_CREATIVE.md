# Objectloom Engine M2: Creative Mode

## 1. Overview and goal

Milestone 2 (M2) introduces the generative **Creative Mode**. Alongside the pixel-preserving **Fidelity Mode** (M1), Creative Mode allows synthetic recomposition and visual scene design for product photographs.

The implementation extracts and types the inference pipelines that were evaluated in research notebooks:

1. **Local inference:** Apple Silicon inference through MFLUX 0.24.0 (FLUX 3 Image Klein, Q8/Q4).
2. **Cloud inference:** the official Black Forest Labs (BFL) API (`/v1/flux-3-image-klein`).

> Model weights are not distributed with Objectloom and are governed by their own licenses. See [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md).

---

## 2. Architecture and components

```
src/objectloom/
├── backends/
│   ├── __init__.py           # Backend interface exports
│   ├── base.py               # CreativeBackend protocol and BackendExecutionResult
│   ├── bfl.py                # BFL API cloud adapter (base64 editing, text-to-image, header protection)
│   └── mflux.py              # MFLUX local adapter (Q8/Q4, cache check, subprocess, sidecar parsing)
├── cli.py                    # CLI subcommands (fidelity, creative, hybrid, evaluate)
├── contracts.py              # Typed dataclasses (CreativeBrief, CreativeRequest, ...)
├── creative_pipeline.py      # Orchestration, normalization, prompt provenance, manifest persistence
└── runstore.py               # Atomic run directories and manifests
```

### 2.1 Typed contracts (`contracts.py`)

- **`CreativeBrief`:** semantic scene building blocks (`scene`, `surface`, `lighting`, `composition`, `mood`) plus `raw_prompt`. A brief compiles deterministically to a focused prompt without inventing product details.
- **`BackendCapabilities`:** declares the real capabilities of each backend (supported models, reference-image count, quantizations, dimension constraints).
- **`CreativeRequest`:** fully typed request including seed, steps, dimensions and references.
- **`CreativeResult`:** structured result with paths, timings, costs and manifest.

### 2.2 Prompt provenance

Creative Mode records the complete prompt lifecycle:

- `user_prompt`: the prompt or brief parameters supplied by the user.
- `compiled_prompt`: the prompt passed to the backend.
- `upsampling_policy`: `"provider_automatic"` (BFL) or `"none"` (MFLUX).
- `upsampled_prompt`: the prompt rewritten by the provider, when the API returns it.

### 2.3 Security and credential isolation

- The BFL API key is read from the process environment (`BFL_API_KEY`). The command-line interface may additionally read **only** `BFL_API_KEY` from a `.env` file, and only for explicit cloud runs (`--backend cloud`); importing the library or Studio never reads a `.env` file. See the [Quickstart](QUICKSTART.md#3-enable-optional-cloud-execution).
- The `x-key` header is sent only to verified official HTTPS endpoints (`api.bfl.ai`, `api.blackforestlabs.ai`).
- Unsafe HTTP redirects on authenticated endpoints are blocked (`follow_redirects=False` for submission and polling).
- Polling and download URLs on CDN/S3 hosts (for example `delivery.bfl.ai`) never receive the API key.
- API keys, signed download URLs with tokens and base64 payloads are **not persisted in logs, manifests or error messages**.
- If a cloud error occurs after a successful submission (for example a polling timeout or a moderation failure), the request ID and provider cost are preserved in the manifest.

### 2.4 Offline enforcement and subprocess safety

- **Offline check:** Hugging Face cache resolution inspects `HUGGINGFACE_HUB_CACHE` and `HF_HOME`. A non-empty snapshot directory is not sufficient; actual weight files (`.safetensors`, `.gguf`, `.bin`) must exist before the process starts.
- **Runtime isolation:** the MFLUX subprocess starts with `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` and `HF_HUB_DISABLE_TELEMETRY=1`, which blocks downloads at runtime.
- **Subprocess timeout:** configurable timeout (default 300 s). On timeout, `SIGTERM` is sent, followed by `SIGKILL` after a grace period, and a typed `timeout_error` is persisted.
- **Error sanitization:** raw subprocess log excerpts and tracebacks are not included in error messages.

---

## 3. Verified capability matrix

| Backend | Model identifier | Text-to-image | Reference edit | Max. references | Quantization | Dimensions | Cost |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`local` (MFLUX)** | `mflux-community/flux-3-image-klein-mflux-q8`<br>`mflux-community/flux-3-image-klein-mflux-q4` | Yes | Yes (`--image-paths`) | 10 | `q8`, `q4` | Multiples of 16 | USD 0.00 direct (local) |
| **`cloud` (BFL API)** | `flux-3-image-klein` | Yes | Yes (`images: [...]` base64) | 10 | None (API) | Multiples of 16 | 0.9 credits (USD 0.009) at the time of the pilot |

The cost figure is a historical observation, not a current price quote.

---

## 4. Reproducible CLI commands

Replace `PATH_TO_PRODUCT_PHOTO` with your own image. Reference images are not distributed with the repository.

### A. Local reference inference (MFLUX Q8)

```bash
uv run --locked --no-sync python -m objectloom.cli creative \
    --backend local \
    --reference PATH_TO_PRODUCT_PHOTO \
    --prompt "Place the referenced product on a warm limestone pedestal in a minimalist editorial studio. Soft directional morning light, subtle natural contact shadows, neutral plaster background, refined product photography. Preserve the object's shape, proportions, glaze colors, surface texture and distinctive handmade details." \
    --quantization q8 \
    --width 768 \
    --height 1024 \
    --seed 42 \
    --steps 16 \
    --output-dir runs
```

### B. BFL cloud reference inference

Requires `BFL_API_KEY` in the environment (or in a `.env` file found from the working directory for CLI runs). This is a paid provider call.

```bash
uv run --locked --no-sync python -m objectloom.cli creative \
    --backend cloud \
    --reference PATH_TO_PRODUCT_PHOTO \
    --prompt "Place the referenced product on a warm limestone pedestal in a minimalist editorial studio. Soft directional morning light, subtle natural contact shadows, neutral plaster background, refined product photography. Preserve the object's shape, proportions, glaze colors, surface texture and distinctive handmade details." \
    --width 768 \
    --height 1024 \
    --seed 42 \
    --steps 16 \
    --output-dir runs
```

---

## 5. Measurement semantics and results of the live integration runs

### 5.1 Measurement semantics

To avoid misinterpretation, Objectloom M2 separates:

1. **Memory**
   - `peak_mlx_memory_gb`: peak Apple Silicon unified-memory allocation by MLX/Metal.
   - `total_system_memory_gb`: total system RAM (never estimated speculatively; remains `null`).
2. **Cost**
   - `provider_credits`: inference credits reported by the provider (for example `0.9` for BFL).
   - `direct_api_cost_usd`: direct inference cost (USD 0.0090 for BFL; USD 0.00 for MFLUX).
   - `economic_cost_usd`: total economic cost including hardware, electricity and depreciation (not measured for local inference; `null`).
   - `reconciled_usd`: actual cost reconciled with a monthly invoice (`null` by default).
3. **Timings**
   - `provider_reported_duration_seconds`: pure inference time on provider GPUs.
   - `submission_seconds` / `polling_seconds` / `download_seconds`: network and transfer latencies.
   - `model_initialization_seconds`: measured model load time.
   - `local_process_overhead`: subprocess and I/O overhead.

### 5.2 Local run (MFLUX Q8), pilot run `b738b699`

- **Resolution:** 768 × 1024 pixels (RGB, lossless PNG)
- **Output SHA-256:** `c3d4023cffc09933ed069aa3ca9b6ece40637d2bcc7df86f29f739db96204711`
- **Model:** `mflux-community/flux-3-image-klein-mflux-q8` (base: `flux3-image-klein`)
- **Timings:** model initialization 9.98 s; inference (16 steps) 80.56 s; total wall clock 90.73 s
- **Peak MLX memory:** 12.43 GB
- **Direct API cost:** USD 0.0000 (economic cost not measured)
- **Upsampling policy:** `none`

A later repeat of the same configuration (same reference, prompt, seed 42, 16 steps, Q8) produced a byte-identical PNG with the same SHA-256. This is an observation for one tested configuration, not a general determinism guarantee.

### 5.3 BFL cloud run (`flux-3-image-klein`), pilot run `c42d0ae8`

- **Resolution:** 768 × 1024 pixels (RGB, lossless PNG)
- **Output SHA-256:** `3e1f734ccfce9eabed80c666d80fd97dc63895298d4ae06f1f169421e1d0e7bb`
- **Timings:** submission 3.13 s; polling (11 requests) 7.44 s; download 1.49 s; provider inference 6.98 s; total wall clock 12.39 s
- **Provider credits:** 0.9 credits
- **Direct API cost:** USD 0.0090
- **Upsampling policy:** `provider_automatic`
- **Provider-upsampled prompt:**
  > *"Create a photograph of the referenced handmade ceramic teapot displayed on a warm beige limestone pedestal in a minimalist editorial studio, against a plain neutral plaster background. Preserve the teapot's exact rounded body, compact proportions, broad turquoise handle curving upward at frame-left, short pointed coral-pink spout at frame-right, domed turquoise lid, and small cylindrical turquoise lid knob. Keep the original glaze colors and irregular horizontal bands: deep teal around the lower body, bright blue across the middle, pale aqua above, and a coral-pink band wrapping around the upper body and continuing onto the spout. Retain the fine gold-toned contour lines, scattered tiny speckles, small circular marks, and hand-painted red, green, and ochre floral motifs across the body, lid, handle, and spout. Preserve the slightly uneven rims, subtle glaze variation, pinprick marks, and other distinctive handmade surface details without smoothing or redesigning them. Soft directional morning light enters from frame-left, creating a gentle highlight across the lid and handle and a subtle natural contact shadow beneath the teapot. Keep the limestone surface lightly textured and the plaster wall unadorned, with no additional props or text."*

The provider request identifier is retained in the private run manifest and is intentionally not published.

---

## 6. Qualitative comparison (five Objectloom dimensions)

*Comparison of the original reference photograph (a handmade ceramic teapot) with the generative results. These are qualitative pilot notes for a single product, not a validated or human-reviewed rating.*

| Dimension | Local run (MFLUX Q8) | BFL cloud run (`flux-3-image-klein`) |
| :--- | :--- | :--- |
| **1. Geometry fidelity** | Basic proportions, spout and lid knob remain recognizable; slight smoothing of the asymmetric hand-thrown outer contour. | Strong preservation of geometry (belly, spout angle, lid and handle attachment closely match the reference). |
| **2. Color fidelity** | Hue ranges (turquoise, coral, blue) are plausible; color transitions appear slightly more diffuse than the original. | High color fidelity of the horizontal glaze bands (teal, azure, coral band) with fine nuances. |
| **3. Texture fidelity** | Satin-matte glaze texture and clay surface are well rendered. | Realistic microscopic glaze variation, pinholes and light reflections on the ceramic. |
| **4. Detail fidelity** | Fine gold contour lines and painted floral motifs are partially simplified or merged. | Detailed rendering of hand-painted motifs, fine gold contours and speckling. |
| **5. Creative adherence** | Very good execution of the brief: minimalist sandstone/limestone pedestal, soft morning light, natural contact shadow. | Faithful execution of the studio scene: textured limestone pedestal, subtle contact shadow, neutral plaster background. |

**Status:** per the M2 specification, `identity_review_status` remains `not_reviewed`. Creative Mode does not replace a manual approval of brand-critical product identity.

---

## 7. Remaining risks and limitations

1. **Single-product pilot:** the M2 pilot runs were validated on a single handmade ceramic product (a teapot). Generalization to other material classes (highly reflective glass, polished metal, precise typography and packaging labels, articulated objects) has not been quantified.
2. **Non-deterministic nature:** generative inference varies with prompt, seed and model version; exact pixel preservation as in M1 (Fidelity Mode) is not provided by design.
3. **Conditioning discrepancy:** BFL applies server-side automatic prompt upsampling, whereas MFLUX processes the exact user prompt.
4. **Hardware requirements:** MFLUX Q8 needs a local peak of about 12.5 GB on Apple Silicon (about 90 s versus 12 s through the cloud in the pilot).
5. **Product identity:** `identity_review_status` always remains `not_reviewed`. Generative results require manual review before commercial publication.
