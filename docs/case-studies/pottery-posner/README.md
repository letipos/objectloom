# Beyond pixel preservation

*An Objectloom × Pottery Posner case study in controllable product photography.*

December 2026 · Exploratory engineering study · Objectloom v0.1.0-alpha.1

| Cup | Jug | Lidded vessel | Teapot | Coffee tamper |
| :---: | :---: | :---: | :---: | :---: |
| <img src="assets/catalog-cup-natural-canvas.png" alt="Selected Natural Canvas catalog candidate: pink and yellow ceramic cup with blue interior" height="220"> | <img src="assets/catalog-jug-natural-canvas.png" alt="Selected Natural Canvas catalog candidate: blue ceramic jug with yellow handle and purple rim" height="220"> | <img src="assets/catalog-lidded-vessel-natural-canvas.png" alt="Selected Natural Canvas catalog candidate: turquoise ceramic lidded vessel" height="220"> | <img src="assets/catalog-teapot-natural-canvas.png" alt="Selected Natural Canvas catalog candidate: multicolored ceramic teapot with warmer" height="220"> | <img src="assets/catalog-coffee-tamper-natural-canvas.png" alt="Selected Natural Canvas catalog candidate: red ceramic-handled coffee tamper with metal base" height="220"> |

*Aesthetically selected Natural Canvas catalog candidates for the five products (left to right: cup, jug, lidded vessel, teapot, coffee tamper). These are byte-identical FLUX 3.1 provider PNGs retaining Content Credentials, displayed at reduced height only. Selection was aesthetic only: formal identity review and commercial publication approval remain outstanding.*

**Can we transform an ordinary smartphone photograph into convincing product photography without misrepresenting the object?**

For handmade ceramics, the difference between a similar-looking object and the actual object matters. The shape of a handle, an irregular glaze pattern, a gold-colored accent or a small surface imperfection can be part of the identity of a unique piece. A visually impressive generation is not necessarily a faithful product photograph.

[Objectloom](https://github.com/letipos/objectloom) is an independent visual AI engineering project exploring this problem. This study uses real ceramics from Pottery Posner to investigate the trade-off between generative freedom, photographic realism and verifiable preservation.

## Results at a glance

| Scope | Recorded result |
| --- | ---: |
| Photographed products / source photographs | 5 / 10 |
| Initial comparison | 4 products × 2 captures × 5 methods = 40 outputs |
| Total product outputs | 86 |
| Shared generated empty scene (not a product output) | 1 |
| Applicable protected-region checks | 36 / 36 exact |
| Protected pixel comparisons across those checks | 23,081,607 |
| Protected-region RGB mismatches | 0 |
| Successful frontier API outputs / billed submissions | 62 / 63 |
| Provider-reported frontier API expenditure | USD 1.8675 |

These are recorded results from an exploratory series, not a population-level accuracy estimate. The 86 product outputs exclude the one shared generated scene; the 36 checks are repeated protected-region evaluations over those artifacts and masks, not additional outputs. No formal human identity ratings or approvals exist in the experiment records. Catalog candidates were selected aesthetically, not commercially approved. The pixel count includes repeated comparisons of the same reference regions. API expenditure includes one billed request whose result was lost; it excludes local computing, electricity and human effort.

## 1. Five ways to photograph the same object

The initial dataset contains four paired products: a cup, a jug, a lidded vessel and a teapot with warmer. Each was photographed in front of a neutral white background and in an everyday wooden-table setting. A second neutral teapot photograph was retained but not run, and a fifth product, a ceramic-handled coffee tamper, was added in the later catalog phase.

Source photographs were orientation-normalized, converted to sRGB and downsampled to 1536 × 2040 PNG working images. The initial comparison used a common *Quiet Gallery* art direction: warm limestone, ivory plaster and directional daylight.

| Method | Execution | Product treatment |
| --- | --- | --- |
| A — Fidelity | Local CPU · BiRefNet + deterministic compositing | Preserve opaque reference pixels on a supplied background |
| B — Local Creative | Local Apple Silicon · FLUX 3 Image Klein Q8 via MFLUX 0.24.0 | Reference-guided generation, seed 42, 16 steps |
| C — Hybrid | Local MLX scene generation + CPU compositing | Preserve opaque reference pixels; synthesize a contact shadow |
| D — Frontier Creative | BFL API · FLUX 3.1 Image Quality | Generative reference editing |
| E — Frontier Masked Edit | BFL API · FLUX 3.1 Image Quality + edit mask | Protect a region and generate the surrounding scene; verify afterward |

| Method | Neutral white | Everyday wooden table |
| --- | :---: | :---: |
| **Reference** (normalized, 1536 × 2040) | <img src="assets/cup-neutral-reference.png" alt="Normalized neutral-white reference photograph of the ceramic cup" height="200"> | <img src="assets/cup-everyday-reference.png" alt="Normalized everyday wooden-table reference photograph of the ceramic cup" height="200"> |
| **A — Fidelity** (local CPU, 1536 × 2040) | <img src="assets/cup-neutral-fidelity.png" alt="A Fidelity local composite of the cup on a Quiet Gallery background, neutral-white capture" height="200"> | <img src="assets/cup-everyday-fidelity.png" alt="A Fidelity local composite of the cup on a Quiet Gallery background, everyday capture" height="200"> |
| **B — Local Creative** (Klein Q8, 768 × 1024) | <img src="assets/cup-neutral-local-creative.png" alt="B Local Creative generation of the cup, neutral-white capture" height="200"> | <img src="assets/cup-everyday-local-creative.png" alt="B Local Creative generation of the cup, everyday capture" height="200"> |
| **C — Hybrid** (local scene, 1536 × 2040) | <img src="assets/cup-neutral-hybrid.png" alt="C Hybrid local composite of the cup on a generated scene, neutral-white capture" height="200"> | <img src="assets/cup-everyday-hybrid.png" alt="C Hybrid local composite of the cup on a generated scene, everyday capture" height="200"> |
| **D — FLUX 3.1 Creative** (research comparator, 768 × 1024) | <img src="assets/cup-neutral-frontier-creative.png" alt="D FLUX 3.1 Creative research-comparator output of the cup, neutral-white capture" height="200"> | <img src="assets/cup-everyday-frontier-creative.png" alt="D FLUX 3.1 Creative research-comparator output of the cup, everyday capture" height="200"> |
| **E — FLUX 3.1 Masked Edit** (research comparator, 1536 × 2040) | <img src="assets/cup-neutral-frontier-masked-edit.png" alt="E FLUX 3.1 Masked Edit research-comparator output of the cup, neutral-white capture" height="200"> | <img src="assets/cup-everyday-frontier-masked-edit.png" alt="E FLUX 3.1 Masked Edit research-comparator output of the cup, everyday capture" height="200"> |

*Figure 1. Initial five-method comparison for one cup. The two columns are different source captures, not a controlled intervention on the background alone. All PNG artifacts are byte-identical originals displayed at reduced height only; frontier outputs D–E are provider-original PNGs retaining Content Credentials.*

All methods were applied uniformly to both captures with no per-image tuning and shared the same reference pair and *Quiet Gallery* art direction, but execution differed by backend and available controls. Methods A and C reuse one locally generated empty-scene artifact, fitted to the reference dimensions. Method B is local FLUX 3 Image Klein Q8 via MFLUX (seed 42, 16 steps, 768 × 1024). Methods D and E are separate FLUX 3.1 Image Quality research-comparator calls without exposed seed, steps or guidance controls; D uses creative reference editing and E uses an inverted effective segmentation mask matching the 1536 × 2040 input resolution. Generative outputs are not formally human-reviewed, and this is not a controlled benchmark. No automatic registration is assumed for creative outputs.

**System boundary:** methods A–C use the released Objectloom engine. Methods D–E and subsequent frontier experiments use separate research scripts calling the BFL API. FLUX 3.1 Quality and its masked editing capability are not integrated into the published Studio in this release. The released engine has a separate cloud backend that was not used for this study.

## 2. What exact preservation proves

Let the normalized reference be $I$, the saved output be $O$, and the effective alpha mask be $\alpha$. For a registered image pair, define the protected set $P=\{p:\alpha(p)=255\}$. A protected RGB pixel mismatch is any position in $P$ where at least one channel of $I$ and $O$ differs.

Objectloom's deterministic Fidelity and Hybrid paths preserve all pixels in this set by construction. The check is repeated against the saved image artifacts. This says nothing about whether the mask describes the correct object.

| Method | Exact outputs / checked outputs | RGB mismatches |
| --- | ---: | ---: |
| Fidelity | 8 / 8 | 0 |
| Hybrid | 8 / 8 | 0 |
| Frontier Masked Edit — initial comparison | 8 / 8 | 0 |
| Frontier Masked Edit — additional art directions | 12 / 12 | 0 |
| **Total** | **36 / 36** | **0** |

Across all checks, the maximum absolute channel error was zero. In the 20 masked-edit outputs, the partially transparent edge band was changed by the provider: the fraction of differing edge-band pixels ranged from 0.407 to 1.0.

The distinction is fundamental: deterministic compositing provides a **mask-relative invariant**; the frontier masked-edit results provide **empirical evidence for the requests tested**, not a universal API guarantee. Reframed creative results cannot be meaningfully evaluated by unregistered pixel equality.

## 3. Two ways to pass the metric and fail the task

### Failure 1 — The protected region is wrong

| Input (normalized reference) | Effective alpha | Masked edit (FLUX 3.1) |
| :---: | :---: | :---: |
| <img src="assets/vessel-everyday-reference.png" alt="Everyday wooden-table reference photograph of the turquoise lidded vessel with a small leaf near its base" height="280"> | <img src="assets/vessel-everyday-effective-mask.png" alt="Effective alpha mask showing the vessel silhouette and a small included protrusion on the right for the background leaf" height="280"> | <img src="assets/vessel-everyday-frontier-masked-edit.png" alt="Frontier masked-edit output retaining the turquoise vessel and the included background leaf on a pale background" height="280"> |

*Figure 2. The everyday lidded-vessel capture, its BiRefNet-derived effective alpha mask and the resulting frontier masked edit. The mask includes a background leaf near the base, so the protected-region check preserves it along with the intended ceramic object. The masked edit is a byte-identical FLUX 3.1 provider PNG retaining Content Credentials.*

A BiRefNet-derived mask for the everyday photograph of the lidded vessel included a small leaf near the base. Fidelity, Hybrid and masked editing therefore preserved unwanted material while passing their protected-region checks. Later production experiments used the neutral source photograph instead.

**Implication:** mask inspection and correction must precede any claim about object preservation. Zero mismatches verify the treatment of the selected pixels, not the correctness of their selection.

### Failure 2 — The editable region is wrong

| Input (normalized reference) | Sculptural Editorial masked edit (FLUX 3.1) |
| :---: | :---: |
| <img src="assets/jug-everyday-reference.png" alt="Everyday wooden-table reference photograph of the blue ceramic jug with yellow handle" height="280"> | <img src="assets/jug-sculptural-editorial-frontier-masked-edit.png" alt="Sculptural Editorial masked-edit output showing the original blue jug with an additional handle and vessel rim behind the protected object" height="280"> |

*Figure 3. The everyday jug reference and the Sculptural Editorial masked-edit output. The protected region preserves the original jug, while the editable area visibly contains an additional handle and vessel rim behind it. The masked edit is a byte-identical FLUX 3.1 provider PNG retaining Content Credentials.*

In the Sculptural Editorial experiment, a masked-edit output contained duplicated product features outside the protected region. The protected region still contained **613,400 pixels with zero RGB mismatches and zero maximum channel error**.

The duplication is a visual observation, not a formally scored human assessment. It demonstrates a separate failure class: protected-region verification cannot detect unwanted objects added elsewhere in the image. The prevalence of this failure was not measured.

**Implication:** independent semantic and structural checks must complement pixel-level evidence, including inspection outside the protected region.

> Pixel-perfect preservation does not guarantee product identity.

## 4. From experiments to a real catalog

After the initial comparison, three additional art directions were explored with the two frontier methods: Mediterranean Atelier, Sculptural Editorial and Color Study. The owner judged the default local Hybrid contact shadows insufficiently convincing and selected FLUX 3.1 Creative reference edits for the final catalog, with stated goals of soft natural light, realistic contact shadows and a sharp whole object. These are qualitative preferences, not measured aesthetic or identity scores.

The creative phase then shifted from editorial imagery to the needs of a small pottery studio: natural materials, a quiet backdrop, accurate colors and an unobtrusive scene. Three restrained photography styles were explored before settling on *Quiet Craft — Natural Canvas*. A lidded-vessel image became the visual style reference, followed by a refined text brief with product-specific preservation instructions.

The resulting design system specifies a seamless warm cotton backdrop, subtle side lighting, natural contact shadows, full-object focus and portrait framing. The five selected catalog candidates are shown in the opening table. Their selection is aesthetic: formal identity review and commercial publication approval remain outstanding. The study ends with a handover package for a separate website project, not a claim of production deployment.

## 5. Cost, reproducibility and engineering discipline

| Frontier request category | Billed | Ready images | USD |
| --- | ---: | ---: | ---: |
| Creative — initial comparison and editorial exploration | 21 | 20 | 0.4725 |
| Masked Edit — initial comparison and editorial exploration | 20 | 20 | 0.9000 |
| Creative — Quiet Craft style exploration and refinement | 22 | 22 | 0.4950 |
| **Total** | **63** | **62** | **1.8675** |

One early cloud submission was billed but its result was lost after a comparator polling error. The polling implementation was corrected and an explicitly authorized replacement was submitted. Both charges are included. Costs are provider-reported. Prices reflect the recorded December 2026 promotional rate, not a prediction of future pricing.

The eight local Creative jobs took approximately 150–188 seconds each on a 36 GB Apple Silicon machine under substantial memory pressure. These times are not representative of a controlled hardware benchmark. Local and frontier methods also differ in model, resolution and execution environment.

The experiment records retain input/output hashes, prompts, model configuration, costs and mask-relative verification. This public documentation references unmodified PNG artifacts directly; no composite JPEG figures are used. Provider PNGs retain their original bytes and `caBX` Content Credentials containers. Their presence was recorded, but credential signatures were not independently validated. Normalized references, masks and local outputs are byte-identical original run artifacts without provider Content Credentials. Layout tables scale display height only; files are not cropped, resized, re-encoded or annotated. File hashes and provenance are recorded in the [media provenance](PROVENANCE.md).

## 6. What Objectloom should become

**Objectloom — An evidence-driven visual AI engine for controllable product photography.**

Rather than compete with foundation models on image generation alone, Objectloom should coordinate the available models and preservation strategies, surface their actual guarantees and give an operator a meaningful quality-control loop.

The study motivates a planned workflow built around a versioned scene and reference:

**Proposed M6 workflow (product vision, not a fully implemented feature set):** `Reference → Scene → Generate → Compare → Evaluate → Human Review → Export`

Generate multiple candidates across local and cloud backends, compare against the original, evaluate the evidence and explicitly approve, reject or regenerate individual results. Scene consistency and product identity are separate objectives. Exact background reuse is possible for compositing; a shared prompt alone does not guarantee identical scenes across generative backends.

The next research phase should investigate calibrated identity assessment, mask correction, detection of additional or missing components, and a versioned scene library. Any future aggregate identity score must be validated against independent human assessments before it is treated as a calibrated measure of similarity. Exact-pixel preservation, visual realism and human approval should remain separately visible.

These are planned directions, not features of the current release; the proposed, not-yet-implemented M6 workflow is outlined in the [roadmap](../../../ROADMAP.md#proposed-m6-workflow-not-implemented).

## 7. Limitations

- This is an exploratory series: the initial matrix contains single samples and later production runs typically two draws per condition. There are no reliable variance estimates or population-level conclusions.
- Neutral and everyday captures differ in lighting, framing and background; model comparisons also differ in resolution, provider and sampling controls.
- Masks are provisional, model-derived selections rather than independent product ground truth.
- There are no formal human identity ratings or approvals in the experiment records. The owner selected images aesthetically, and the two documented failures do not establish a general failure rate.
- Exact equality applies only to the protected region of normalized working images, not the entire original photograph or the object's semantic identity.
- Frontier requests did not expose seed, steps or guidance controls in the tested configuration. Stored request records document the procedure, but do not guarantee repeatable pixels.

## Conclusion

The strongest result is not that one model wins. It is that two visibly flawed outputs can pass a strict mathematical preservation check. A practical product photography workflow must therefore connect generation, independently meaningful evidence and explicit human judgment.

Objectloom is an independent personal engineering project, not affiliated with Black Forest Labs. Explore the [source repository](https://github.com/letipos/objectloom) and the [first developer preview](https://github.com/letipos/objectloom/releases/tag/v0.1.0-alpha.1).
