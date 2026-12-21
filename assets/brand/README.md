# Objectloom — The Field

**Same object. Infinite contexts.**

Brand identity 1.0 draft. The Field represents a fixed rounded-square object contour surrounded by a family of continuously changing closed contours.

## Conceptual Foundation

The mathematical construction of **The Field** directly reflects Objectloom's core engineering philosophy:

- **Object Invariance ($t = 0$):** The inner core is a fixed, invariant superellipse contour. In Objectloom's visual engineering pipeline, source object identity and opaque reference pixels are preserved unconditionally ($\Delta = 0$).
- **Continuous Transformation Field ($t \in (0, 1]$):** The surrounding family of closed contours smoothly deforms from the fixed inner object contour toward an outer oriented ellipse. This geometric transformation represents the infinite variety of surrounding contexts, environments, and lighting scenarios.

*Note:* The curves serve as a geometric metaphor for continuous vector transformations and flow matching concepts; they do not imply that the deterministic SVG generator executes diffusion inference or that unconstrained generative models inherently guarantee pixel invariance.

## Brand Architecture

All sub-brands share the same Field mark and typography, distinguished by their functional domain:

- **Objectloom** — Parent brand and unified visual engineering platform.
- **Objectloom Studio** — Interactive visual application for inspecting runs, configuring generations, and analyzing evidence.
- **Objectloom Engine** — Core generation, segmentation, shadow simulation, and exact composition infrastructure (Fidelity, Creative, Hybrid).
- **Objectloom Lab** — Experimental research, calibration notebooks, and benchmark evaluation.

## Assets

| Surface | Asset |
| --- | --- |
| Primary logo on dark/light surfaces | `logo/lockup-dark.svg` / `logo/lockup-light.svg` |
| Logo with claim | `logo/hero-dark.svg` / `logo/hero-light.svg` |
| Standalone mark | `logo/field-{dark,light}.svg` |
| Compact mark | `logo/field-compact-{dark,light}.svg` |
| Studio / Engine / Lab | `logo/lockup-{studio,engine,lab}-{dark,light}.svg` |
| Wordmark | `logo/wordmark-{dark,light}.svg` |
| GitHub README | `social/github-banner.svg` (or 2560×1280 PNG) |
| GitHub social preview | `social/social-preview.png` (1280×640) |
| Browser favicon | `favicon/favicon.svg`, with PNG fallbacks |

SVG lockups are transparent; dark/light denotes the intended surface. Text is outlined using Inter Display SemiBold and Inter Regular, so rendering does not require fonts at runtime. Use the full 11-contour mark for large surfaces, the five-contour compact mark in app headers and the three-contour micro mark for favicons. Do not squeeze the mark, invert it blindly or add gradients. Keep the claim on hero surfaces, not in compact navigation. Use current app surface tokens rather than globally replacing the existing UI palette.

## Geometry and regeneration

For polar angle θ, the fixed inner contour has radius `r0 = 92 / (|cos θ|^p + |sin θ|^p)^(1/p)`, with `p = 4.5`. The outer contour is a rotated ellipse with semi-axes 260 and 132 (compact: 145). Interpolate radii by `r(t,θ) = (1−t)r0(θ) + t r1(θ)`. The core is `t=0` and stays fixed; each closed contour is approximated using periodic cubic Hermite segments. No diffusion model, raster tracing, or external generation is needed. This is a new vector construction inspired by the approved raster concept, not an exact reproduction.

From repository root, using locally installed Inter font files:

```sh
uv run --with fonttools --with cairosvg python scripts/generate_brand_assets.py \
  --bold-font /path/to/InterDisplay-SemiBold.otf \
  --regular-font /path/to/Inter-Regular.otf
```

Same inputs produce identical SVG geometry and text outlines; PNG rendering may differ with Cairo versions. Fonts are not bundled. The script does not need to be invoked when building or running Studio. These assets are excluded from the Apache-2.0 software license (see the root README). "Objectloom" and "The Field" are unregistered names; only a limited, desk-based screening was performed before publication and no trademark or visual-conflict clearance is claimed.
