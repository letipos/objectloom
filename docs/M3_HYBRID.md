# Objectloom Engine M3: Hybrid Mode

## 1. Overview and goal

Milestone 3 (M3) introduces **Hybrid Mode**. It combines:

1. **Generative inference** (M2) to create clean, empty studio scenes, or loading an existing background image.
2. **Deterministic BiRefNet segmentation** and the **alpha policy** (M1).
3. A deterministic **contact-shadow synthesis** at the product's support line.
4. **Pixel-preserving integer composition** (M1) with strict post-save runtime verification.

**Core invariant:** the product itself is **not** generated or modified. Its opaque original RGB values are transferred to the new studio scene exactly (0 channel error, 0 mismatching pixels).

---

## 2. Architecture and reuse map

```
src/objectloom/
├── backends/                  # M2: BFL cloud and MFLUX local inference adapters
├── cli.py                     # M1, M2 and, new in M3, the 'hybrid' subcommand
├── compose.py                 # M1: pure integer RGB/alpha composition and alpha policy
├── contracts.py               # M1, M2 and new: HybridRequest, HybridResult, ShadowParameters, SupportAnchor
├── creative_pipeline.py       # M2: generative inference for empty studio scenes
├── hybrid_pipeline.py         # M3: orchestration, scene compilation, shadow application and verification
├── imaging.py                 # M1: EXIF normalization, sRGB conversion, fit_background
├── runstore.py                # M1: atomic run directories, hashing and manifest persistence
├── segmentation.py            # M1: BiRefNet offline inference and CPU session
├── shadow.py                  # M3: support-anchor estimation and deterministic contact-shadow synthesis
└── verify.py                  # M1: pixel-invariance check (require_preserved)
```

---

## 3. Contact-shadow synthesis (method and assumptions)

### 3.1 Support-anchor estimation (`estimate_support_anchor`)

The support line is derived automatically from the effective product mask:

- Determine the maximum vertical extent $y_{max}$ (the lower edge of the product).
- Analyze the lowest 3 % of the product height (the base) to determine the horizontal contact width $w_{contact} = x_{max} - x_{min} + 1$ and the center $x_{center}$.
- For special cases the anchor can be overridden manually with `--anchor-y`, `--anchor-x` and `--anchor-width`.

### 3.2 Shadow model and blending

- **Geometry:** below the contact anchor, a horizontally stretched, vertically flat ellipse is generated with radius $r_x = \max(4.0, (w_{contact} / 2) \cdot \text{spread})$ and $r_y = \max(2.0, r_x \cdot 0.25)$.
- **Softening:** a deterministic Gaussian filter (`softness`) fades the edges.
- **Blending:** the shadow is rendered onto the background in linear sRGB before the foreground is composited:
  $$\text{bg\_shadowed} = \text{round}\Big(\text{bg} \cdot (1.0 - S) + \text{shadow\_color} \cdot S\Big)$$
  where $S \in [0.0, \text{opacity}]$.
- **Invariance:** because the opaque foreground ($\alpha = 255$) is blended over $\text{bg\_shadowed}$ afterwards, all opaque product pixels stay exactly unchanged.

*Note:* this is a deterministic heuristic for local contact shadows, not volumetric ray tracing or a neural relighting model.

---

## 4. Verification and provenance

Every Hybrid run persists these artifacts:

- `reference.png`: normalized product input image.
- `background.png`: fitted background image (supplied or generated).
- `mask_raw.png`: unmodified BiRefNet segmentation mask.
- `mask_effective.png`: mask after the alpha policy ($\alpha \ge 250 \to 255$, $\alpha \le 0 \to 0$).
- `shadow_mask.png`: 8-bit grayscale mask of the contact shadow.
- `background_shadowed.png`: background with the contact shadow applied.
- `output.png`: lossless final image.
- `manifest.json`: complete provenance with hashes, timings, costs and the verification report.

The post-save verification checks:

1. `opaque_pixels > 0`
2. `opaque_mismatch_pixels == 0`
3. `opaque_max_channel_error == 0`
4. `transparent_mismatch_pixels == 0` (checked against `background_shadowed`, not the unshadowed original).

---

## 5. Pilot commands and provenance

The pilot used a single handmade ceramic product. Replace `PATH_TO_PRODUCT_PHOTO` and the background paths with your own inputs; the original pilot inputs and run archives are not distributed. Short run identifiers refer to private run manifests.

### Experiment A: Hybrid with the M1 background and contact shadow

```bash
uv run --locked --no-sync python -m objectloom.cli hybrid \
    --reference PATH_TO_PRODUCT_PHOTO \
    --background PATH_TO_BACKGROUND \
    --shadow-opacity 0.45 \
    --shadow-offset-y 8 \
    --shadow-spread 0.85 \
    --shadow-softness 22.0 \
    --output-dir runs
```

Pilot run `3d5b4273`. Cost: USD 0.0000 (background reuse).

### Experiment B: BFL cloud empty studio scene generation (576 × 1024)

This is a paid provider call and requires `BFL_API_KEY`.

```bash
uv run --locked --no-sync python -m objectloom.cli creative \
    --backend cloud \
    --width 576 \
    --height 1024 \
    --seed 42 \
    --steps 16 \
    --prompt "Empty minimalist product display studio, solid concrete surface in foreground, soft natural daylight from left, clean neutral architectural studio background, eye-level product photography, elegant modern aesthetic, completely empty surface ready for a product to be placed on it, clean foreground with no objects, no cups, no teapots, no props, completely empty tabletop" \
    --output-dir runs
```

Pilot run `f8459e69`. Artifact `output.png` (SHA-256 prefix `6c8f485a`). Cost: USD 0.0080 (0.8 BFL credits).

### Experiment C1 (ablation: no shadow)

```bash
uv run --locked --no-sync python -m objectloom.cli hybrid \
    --reference PATH_TO_PRODUCT_PHOTO \
    --background PATH_TO_GENERATED_SCENE \
    --no-shadow \
    --output-dir runs
```

Pilot run `935f3c4d`. Cost: USD 0.0000.

### Experiment C2 (ablation: with contact shadow)

```bash
uv run --locked --no-sync python -m objectloom.cli hybrid \
    --reference PATH_TO_PRODUCT_PHOTO \
    --background PATH_TO_GENERATED_SCENE \
    --shadow-opacity 0.45 \
    --shadow-offset-y 8 \
    --shadow-spread 0.85 \
    --shadow-softness 22.0 \
    --output-dir runs
```

Pilot run `5f79b60e`. Cost: USD 0.0000.

*Note on the generation path:* in the live pilot the scene was generated separately through Creative Mode and passed as the background to C1/C2, to guarantee that exactly the same background artifact was reused for the deterministic shadow ablation. The integrated all-in-one generation path (`hybrid --scene-prompt ...`) is supported and is validated with mocked backends in the test suite.

---

## 6. Verified pilot runs and independent verification

### 6.1 Independent artifact and reproduction check

- **Test suite at M3 acceptance:** 196 / 196 tests passed (the current suite is larger).
- **SHA-256 checksums:** all 23 artifact hashes of the pilot runs were verified.
- **Deterministic reproducibility:** all three Hybrid compositions (Exp A, C1, C2) and the shadow artifacts were reproduced pixel-exactly without any model inference.
- **Invariance:** all 461,525 opaque product pixels remained 100 % unchanged in all Hybrid outputs (0 channel error).

| Experiment | Run | Type / background | Shadow | Opaque mismatches | Max channel error | Cost (USD) |
|---|---|---|---|---|---|---|
| **A** | `3d5b4273` | M1 background (`3f70df77...`) | Yes (opacity 0.45, y +8) | **0** (461,525 px) | **0** | 0.0000 |
| **B** | `f8459e69` | BFL cloud empty studio scene (576 × 1024) | n/a (scene) | n/a | n/a | **0.0080** |
| **C1** | `935f3c4d` | Generated scene from Exp B (`6c8f485a...`) | No (`--no-shadow`) | **0** (461,525 px) | **0** | 0.0000 |
| **C2** | `5f79b60e` | Generated scene from Exp B (`6c8f485a...`) | Yes (opacity 0.45, y +8) | **0** (461,525 px) | **0** | 0.0000 |

### 6.2 Shadow ablation metrics (Exp C1 vs. C2)

The pixel-level comparison between `output.png` of run C1 (no shadow) and run C2 (contact shadow) showed:

- **Changed pixels in total:** **32,507 pixels** (1.42 % of the image area).
- **Opaque product pixels:** **0 pixels changed** (exactly 461,525 / 461,525 invariant).
- **Partial-alpha pixels (transition edge):** **2,110 pixels changed**.
- **Transparent background pixels:** **30,397 pixels changed** (shadow attenuation below the support line only).

---

## 7. Expected cost (BFL cloud background)

These are historical pilot values, not current price quotes.

- **Scene generation:** BFL FLUX 3 Image Klein text-to-image (1024 × 1024 or 768 × 1024):
  - **Provider credits:** 0.9 credits
  - **Expected cost:** **USD 0.0090**
- **Segmentation, shadow synthesis and composition:** local CPU computation (**USD 0.00**).
- **Total per Hybrid run with a cloud scene:** **USD 0.0090**.
- **Total with an existing background:** **USD 0.0000**.

---

## 8. Known risks and limitations

1. **Lighting inconsistency (relighting):** Hybrid Mode protects the original pixels exactly. If the lighting direction of the generated scene differs strongly from the original photograph, the product can look pasted on. True relighting requires different contracts (fidelity versus generative trade-off).
2. **Geometric binding and scene alignment:** the position and perspective of the product on the work surface are fixed by the original photograph. Prompt conditioning guides the composition of the generated scene but does not guarantee mathematically exact vanishing-point, height or depth-of-field consistency.
3. **Heuristic shadow model:** the contact-shadow synthesis is a deterministic geometric attenuation heuristic in linear sRGB and does not model physically exact light transport or ray tracing.
4. **Complex support surfaces:** the support line is estimated conservatively from the lower edge of the mask. For objects with legs or asymmetric feet, manual overrides via `--anchor-y`, `--anchor-x` and `--anchor-width` are recommended.
5. **Product identity:** `identity_review_status` stays at `not_reviewed` throughout the system.
