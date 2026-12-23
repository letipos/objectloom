# Scene Presets, Versions and Prompt Contracts

Objectloom Studio ships reusable, versioned photography scene presets. Presets are
immutable definitions; historical versions and existing collections are never mutated
when a new version is added. Per-collection edits live only in that collection's
immutable plan and candidate provenance.

## Built-in versions

| ID | Name | Version | Default for new collections |
| --- | --- | --- | --- |
| `quiet-craft-natural-canvas-v3-1` | Quiet Craft — Natural Canvas V3.1 | 3.1 | Yes (first preset) |
| `quiet-craft-natural-canvas-v2` | Quiet Craft — Natural Canvas V2 | 2 | Historical, preserved |
| `quiet-gallery` | Quiet Gallery | 1 | — |
| `mediterranean-minimal` | Mediterranean Minimal | 1 | — |
| `sculptural-editorial` | Sculptural Editorial | 1 | — |
| `custom-scene` | Custom Scene | 1 | Author-supplied |

Existing collections embed their full scene snapshot (preset ID, version, name,
prompt, compiled prompt, prompt lineage) in their immutable plan. Adding V3.1 does not
alter V2 collections, V2 plans, historical prompts or the V2 generated scene preview.

## Quiet Craft — Natural Canvas V3.1

V3.1 refines the Quiet Craft direction. The original V2 lighting was slightly too
diffuse and flat; V3 introduced warmer directional sunlight and more pronounced
natural shadows but made fabric wrinkles too prominent. V3.1 retains the improved
directional lighting while reducing the visual prominence of the fabric.

**Metadata**

- **Material:** Smoothly stretched warm ivory cotton canvas with fine woven texture.
- **Atmosphere:** Warm, tactile, understated, artisanal editorial photography.
- **Lighting:** Directional natural sunlight from the upper left, moderately pronounced contrast.
- **Creative shadow direction:** Distinct natural cast shadow towards the lower right.

### Creative / style-consistent prompt (exact)

```text
Create an authentic product photograph of the referenced handmade object for a small independent studio. Place the object on a continuous, gently curved, warm ivory natural cotton canvas backdrop extending seamlessly from beneath the object into the background, with no visible horizon line, tabletop edge or wall junction. The canvas should be smoothly stretched, with a fine, subtle woven texture and gentle organic tonal variations. Avoid prominent wrinkles, creases, coarse fabric texture or visible folds. The background should remain understated and visually calm.

Illuminate the scene with warm, directional natural sunlight from the upper left, creating a distinct, realistically defined cast shadow extending towards the lower right, natural contact shadows and gentle highlights on the glazed surfaces. Use moderately pronounced contrast while preserving detail in both highlights and shadows; avoid harsh artificial lighting effects.

Use a balanced portrait composition with sufficient negative space around the entire object and keep the whole object sharply in focus with natural photographic perspective and accurate colours. Warm, tactile, quiet, intimate and believable; preserve the referenced object's proportions, geometry, glaze, patterns, metallic components where applicable, surface texture and handmade imperfections; avoid props, additional objects, pedestals, decorative fabrics, exaggerated saturation, artificial glow, heavy background blur or synthetic 3D-render aesthetics.
```

### Independent Hybrid scene-only prompt (exact)

```text
Photorealistic interior photograph of an empty photography studio set. A continuous, gently curved, warm ivory natural cotton canvas backdrop extends seamlessly from the bare foreground floor into the background, with no visible horizon line, tabletop edge or wall junction. The canvas is smoothly stretched, with a fine, subtle woven texture and gentle organic tonal variations. Avoid prominent wrinkles, creases, coarse fabric texture or visible folds.

Warm, directional natural sunlight enters from the upper left, creating gentle directional illumination, natural tonal gradients and moderately pronounced contrast while retaining detail in highlights and shadows. The atmosphere is warm, tactile, quiet and believable, with realistic photographic perspective and restrained editorial styling.

Keep the centre and lower portion of the scene completely clear and unoccupied. The backdrop and foreground must remain empty, with no products, ceramics, vessels, props, furniture, pedestals, decorative objects or text. Do not introduce isolated cast shadows from nonexistent foreground objects.
```

The two prompts are compiled and stored separately using the existing contracts:
`CreativeBrief` (`objectloom.creative_brief.v1`) for Creative/style-consistent
generation and `SceneOnlyBrief` (`objectloom.scene_only_brief.v1`) for generated
Hybrid empty scenes. The scene-only compilation contract adds product-free framing
and placement-anchor guidance around the base scene-only prompt; it never receives the
Creative prompt, product descriptions or reference images. Prompt wording cannot
guarantee that a generative model produces an empty scene or preserves exact product
identity; FC-01 remains a documented failure case.

## Editing, reset and provenance

- New collections initialize prompt drafts from the selected preset version.
- Creative/style-consistent and Hybrid scene-only prompts are independently editable
  for the current collection only. Global presets are never overwritten.
- **Reset to preset** restores the exact corresponding version's prompts.
- Overrides change the immutable plan hash and are recorded in
  `plan.scene.prompt_source`, original/effective prompts, candidate manifest
  `prompt_lineage` and sanitized export provenance.
- Candidate worker execution uses the effective planned prompts. Generated Hybrid scene
  children receive the planned scene-only prompt and no reference images.

## Preview lineage and publication status

- The public procedural fallback images in `studio/web/public/scenes/` are approved
  original illustrations of scene direction; they are not fixed backgrounds.
- A private Studio runtime may optionally register locally generated empty-scene
  photographs keyed by exact scene preset ID. Generated previews display their actual
  model, quantization, seed, steps, dimensions and run ID.
- The private generated Quiet Craft preview was produced for **V2**. It retains its V2
  identity and provenance and is never relabelled as a V3.1 render.
- Because no new preview was generated for V3.1, V3.1 displays the existing approved
  public fallback labelled as an illustrative visual reference, explicitly "not a
  verified V3.1 output". Private generated scene photographs remain pending
  publication-rights review and are not committed to the public repository.
- See [Scene asset inventory](SCENE_ASSET_INVENTORY.md).

## Scene-locked execution

Scene-locked Hybrid and Fidelity methods reuse an exact supplied or archived
background artifact. Selection of a scene prompt does not modify or regenerate that
artifact. Plans and manifests preserve the background artifact's identity, original
scene version and prompt provenance, and record any fitting or cropping geometry.
Editing a generative prompt has no effect on an existing locked background; the UI
states this explicitly in the prompt editor.

## Modes

- **Style-consistent:** uses the shared versioned Creative prompt; generative geometry
  may vary between outputs.
- **Scene-guided:** unavailable in this preview; there is no compatible distinct
  scene-reference conditioning contract.
- **Scene-locked:** deterministic reuse of an exact supplied or archived background
  artifact through Hybrid or Fidelity composition.
