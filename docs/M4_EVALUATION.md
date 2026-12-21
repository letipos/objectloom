# Objectloom Engine M4: Evaluation Engine

## 1. Executive summary and methodological clarification

The Objectloom evaluation engine (**M4**) provides a transparent, reproducible, multidimensional evaluation framework that records the following separately:

1. **Verified mathematical invariants** (bit-exact RGB equality in the opaque foreground).
2. **Consistency controls from shared engine masks** (to verify pipeline integrity).
3. **Exploratory similarity metrics** (geometry, CIEDE2000 color difference $\Delta E_{00}$, luminance-gradient RMS).
4. **Structured human identity review** (a 1–5 rubric).

### Important methodological note: correction of earlier interim reports

Earlier preliminary teapot evaluations were methodologically flawed and were **discarded entirely**:

- The same polygon and patch coordinates were improperly reused for different generated Creative candidates, which led to measurement errors and distorted aspect ratios.
- Earlier purported human ratings did not come from human reviewers; they were temporarily agent-generated observations.
- The bounding-box IoU of $1.0000$ for Fidelity and Hybrid results from reusing the same segmentation mask for reference and candidate. It is an **internal consistency control**, **not** an independent measurement of geometric fidelity, and it must not be used to rank these modes against generative modes.

The engine validates existing hash and dimension bindings (`EvaluationAnnotation`). Historical bindings can be incomplete. Unreviewed ratings are reported as `NOT REVIEWED` (`unacceptable_identity_change: null`), and image overlays (`diagnostic_overlay_*.png`) document the exact ROI boundaries.

---

## 2. Mathematical definitions and metric categories

### A. Verified pixel invariants (`verified_invariant`)

For pixel-preserving pipelines (**Fidelity Mode**, **Hybrid Mode strict**), exact RGB equality of all opaque pixels ($\alpha = 255$) is recomputed independently:
$$\text{Mismatch}_{\text{opaque}} = \sum_{p \in \mathcal{M}_{\alpha = 255}} [\mathbf{C}_{\text{ref}}(p) \neq \mathbf{C}_{\text{out}}(p)]$$

- **`pixel_preservation_invariant`:** $1.0$ if $\text{Mismatch}_{\text{opaque}} = 0$, otherwise $0.0$.

### B. Geometry metrics

- **`frame_iou`:** uncropped IoU in image coordinates. Applicable only for an identical viewpoint and identical image resolution (`same_viewpoint=True`). For differing viewpoints or dimensions it is strictly `null` (`None`).
- **`bbox_isotropic_normalized_iou` (`bbox_normalized_iou`):** crop to the tight bounding box, scale isotropically while keeping the 2D aspect ratio, and embed centered with zero padding in $256 \times 256$.
- **`bbox_anisotropic_normalized_iou`:** anisotropic scaling to $256 \times 256$ (deliberately removes 2D aspect-ratio distortion).
- **`relative_aspect_error`:**
  $$\text{Error}_{\text{aspect}} = \left| \frac{\text{AR}_{\text{cand}}}{\text{AR}_{\text{ref}}} - 1 \right|$$
  Applicable only for an identical 3D camera viewpoint; strictly `null` for changed viewpoints.

### C. Color fidelity (`median_CIELAB_ciede2000`)

- Standard conversion from sRGB to CIELAB with the D65 white point.
- Masked extraction of annotated material ROIs (for example `turquoise`, `blue`, `coral`).
- **Strict foreground check:** only pixels with mask $\ge 128$ are considered. If a patch contains $< 50\%$ foreground or $< 16$ pixels, the region is rejected with status `rejected` and excluded from the mean.
- The color difference $\Delta E_{00}$ is computed between the median Lab vectors using the standard CIEDE2000 formula.

### D. Texture proxy (`resampled_48x48_luminance_gradient_rms`)

- Resampling to a standard $48 \times 48$ grid to remove pixel-grid size differences.
- *Note:* this removes grid bias but does not produce optical resolution invariance.
- Root mean square of the spatial luminance gradients:
  $$\text{RMS}_{\text{grad}} = \sqrt{\frac{1}{N} \sum (\Delta_x L^{*2} + \Delta_y L^{*2})}$$

### E. Structured human identity review (1–5 rubric)

The 1–5 rubric records:

- **Geometry fidelity (1–5)**
- **Color fidelity (1–5)**
- **Texture fidelity (1–5)**
- **Distinctive details fidelity (1–5)**
- **Creative brief adherence (1–5)**
- **Photorealism (1–5)** (secondary dimension)
- **`unacceptable_identity_change`:** `null` (not reviewed), `false` (passed), `true` (failed; requires `identity_failure_reason`).

---

## 3. Pilot evaluation results for the teapot runs

The results were generated directly from the atomic evaluation manifests of a single-product pilot (reference SHA-256 prefix `14e60988`). The run identifiers are short IDs from private manifests that are not distributed.

| Inference run and mode | Verified invariant | Opaque RGB mismatches | Frame IoU (status) | Bbox iso IoU | Rel. aspect error | $\Delta E_{00}$ turquoise | $\Delta E_{00}$ coral | Mean texture error | Human review |
|---|---|---|---|---|---|---|---|---|---|
| **M1 Fidelity** (`7f082071`) | **1.0 (satisfied)** | **0 px** | 1.0000 (`shared_mask_control`) | 1.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | `NOT REVIEWED` |
| **M2 Creative local Q8** (`b738b699`) | `null` (n/a) | n/a | `null` (`differing_viewpoint`) | `null` | `null` | 16.7555 | 5.6289 | 1.1145 | `NOT REVIEWED` |
| **M2 Creative BFL cloud** (`c42d0ae8`) | `null` (n/a) | n/a | `null` (`differing_viewpoint`) | `null` | `null` | 5.5709 | 20.4774 | 0.5201 | `NOT REVIEWED` |
| **M3 Hybrid A** (`3d5b4273`) | **1.0 (satisfied)** | **0 px** | 1.0000 (`shared_mask_control`) | 1.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | `NOT REVIEWED` |
| **M3 Hybrid C1** (`935f3c4d`) | **1.0 (satisfied)** | **0 px** | 1.0000 (`shared_mask_control`) | 1.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | `NOT REVIEWED` |
| **M3 Hybrid C2** (`5f79b60e`) | **1.0 (satisfied)** | **0 px** | 1.0000 (`shared_mask_control`) | 1.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | `NOT REVIEWED` |

---

### Reproduction and historical bindings

The six final evaluations were recomputed from the stored images. The color columns correspond to `delta_e00_turquoise` and `delta_e00_coral`. The Creative patches are drafts. The fixed-viewpoint dataset contains approved patches, the reference hash and image sizes, but no candidate hash in the annotation; the candidate hash of the evaluation is stored separately. Seven older manifests of the same schema version contain no explicit review provenance and no diagnostic overlays.

For the four composites, the stored metric text describes the threshold as `alpha >= 250`. The current verification checks the effective mask with `alpha == 255`. With the alpha policy used, raw alpha from 250 upward is set to 255. The four repeats each produced 461,525 opaque pixels with zero RGB deviations.

## 4. CLI

### Evaluating an inference run

```bash
python -m objectloom.cli evaluate \
  --reference PATH_TO_PRODUCT_PHOTO \
  --candidate-run PATH_TO_RUN_DIRECTORY \
  --annotations PATH_TO_ANNOTATIONS_JSON \
  --output-dir runs
```

### Exporting empty review templates

```bash
python -m objectloom.cli evaluate --export-template review
```

---

## 5. Verification and test suite at M4 acceptance

At M4 acceptance the offline suite reported:

```bash
$ uv lock --check
$ uv run --locked --no-sync pytest
============================= 232 passed in 1.48s ==============================

$ uv run --locked --no-sync ruff check src tests
All checks passed!

$ uv run --locked --no-sync ruff format --check src tests
48 files already formatted
```

These are historical results. The current suites are larger; see the [Quickstart](QUICKSTART.md) for the current commands.
