# Objectloom — Evaluation Framework

> Historical design document. References to numbered notebooks (for example Notebook 06) concern private research notebooks that are not distributed; the implemented contract is described in [M4 · Evaluation](M4_EVALUATION.md).

**Version:** 0.1 | **Date:** 2026-12-19 | **Status:** Accepted dimensions; measurement methods and thresholds proposed, not validated.

## Objective
Evaluate whether an edited photograph depicts the same physical product while satisfying a creative brief. Visual appeal must not compensate for an identity failure. Report separately scored dimensions, not a single opaque quality score. Dimensions are conceptually distinct, not assumed statistically independent.

## Primary dimensions

| Dimension | Definition | Human evaluation | Candidate automated proxy (unvalidated) |
|---|---|---|---|
| Geometry Fidelity | Shape, proportions, silhouette, handle, spout, lid, foot and relative feature placement | Compare visible parts and proportions; flag missing or invented parts | Object masks, aligned silhouette IoU, normalized landmark error for comparable viewpoints |
| Color Fidelity | Glaze hue, chroma and relative color relationships under changed illumination | Compare corresponding glaze regions; distinguish shading from color changes | Region-level CIELAB / Delta E00 after documented color management and alignment; report raw appearance and illumination-normalized estimates separately |
| Texture Fidelity | Material, surface finish, roughness, glaze texture and fine irregularities | Inspect crops for smoothing, invented texture and material changes | Corresponding patch features or local texture descriptors; masked perceptual distances as exploratory proxies |
| Detail Fidelity | Product-specific painted motifs, lines, markings and handmade imperfections | Checklist of distinctive features and their positions; count missing, invented and altered details | Local feature matching, region-level embeddings, targeted VLM questions with evidence |
| Creative Adherence | Requested background, surface, lighting, composition and exclusions | Score against explicit brief requirements | Structured checklist / VLM rubric, calibrated against human ratings |

## Secondary dimensions (reported separately)
- Photorealism / visual quality: lighting coherence, shadows, contact, artifacts, composition and aesthetic appeal.
- Operational metrics: generation and total latency with measurement boundaries, peak MLX memory (not system memory), API cost, failure rate and cost per accepted output. Record hardware, versions, resolution, prompt, seed, steps, quantization and reference hash.

## Human scoring protocol
Use the existing Notebook 06 scale of 1–5 per dimension: 1 = clear failure, 2 = major discrepancies, 3 = recognizable but material deviations, 4 = strong agreement with minor discrepancies, 5 = no meaningful discrepancy visible at the inspected resolution. For creative adherence, replace agreement with fulfillment of the brief. Use N/A for occluded, unobservable or nonapplicable features, never zero. Record a short evidence note for each judgment. Earlier 1–10 chat scores are informal observations, not directly pooled with the notebook rubric.

Keep a separate binary `unacceptable_identity_change` flag and reason. Missing or invented product parts, changed distinguishing motifs, or materially misleading shape/color/material are grounds for rejection even when creative adherence is high. A provisional ecommerce acceptance policy: no unacceptable identity change, each applicable identity dimension >= 4/5, creative adherence >= 4/5, and human approval; unobservable required features require review. Thresholds must be calibrated before use. Do not equate visual similarity with exact pixel preservation.

Suggested schema: run_id, product_id, rater_id, geometry, material_color, texture, distinctive_details, brief_adherence, realism, unacceptable_identity_change, identity_failure_reason, notes. For Notebook 06, add texture as a distinct column; retain existing field names for compatibility.

## Validation plan
1. Start with one rights-cleared item and a fixed scene brief; compare text-only, reference edit with accurate description, reference edit with minimal scene-only instruction, and deliberately conflicting text as a failure control. Add a fixed-viewpoint pixel-preserving cutout/compositing baseline when feasible.
2. Evaluate the original and generated images at full resolution. Use object masks for object-specific metrics. For pixel/color comparisons, use corresponding regions or registered views; do not score unaligned global PSNR as identity. Without calibrated lighting/white balance, color distances describe apparent differences, not physical glaze accuracy.
3. Build same-item positives (different lighting/view), similar-but-different hard negatives and examples with targeted defects (changed handle, motif, hue). Collect independent human ratings, preferably blinded to method and randomized. Record inter-rater agreement and uncertainty.
4. Evaluate candidate automated metrics (including masked DINOv2-style embeddings and VLM rubrics) against human judgments and rejection labels. Test sensitivity to individual defects; report false acceptance of hard negatives. Do not use an embedding similarity alone as proof of identity.
5. Expand to multiple products, scenes and seeds only after pilot validation. Report per-dimension distributions, failure modes, coverage, sample counts, acceptance rates and uncertainty. Keep operational cost and latency separate from identity.

## Initial evidence — ceramic teapot pilot (2026-12-19)
- Notebook 06 successfully performed local reference editing and text-only generation on a synthetic cup, then on a user-supplied colorful ceramic teapot.
- With a stale cup description, the reference edit retained some color/handle cues but removed the lid and spout: a conditioning-conflict / identity-drift failure. Preserve this negative example.
- With a corrected teapot description, the reference edit retained recognizable shape, lid, handle, coral spout, turquoise/blue bands and distinctive decorative motifs substantially better than text-only generation. The latter invented a different teapot despite meeting the scene brief.
- The latest comparison (user-provided screenshot after color-preservation prompt) still appears somewhat muted in turquoise/blue relative to the outdoor source. Different lighting, apparent color changes and generative reconstruction are confounded. No calibrated color measurement or reliable before/after improvement has been established. Do not claim exact preservation.
- Evidence is qualitative: one product, one brief, limited runs, reduced-size comparison images. Full-resolution evaluation, ratings and latest run metadata are pending. No generalization or automated metric validation claimed.

## Next implementation
Use this document as the evaluation contract for Notebook 06 and the future `src/objectloom/evaluation/` package. First record manual scores and rejection reasons; then implement a minimal mask/region evaluation notebook before building a generalized scoring engine. Retain the five primary dimensions in reports and the Studio comparison UI. Keep raw runs private until rights and licensing are reviewed.
