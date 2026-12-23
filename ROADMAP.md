# Objectloom Roadmap

**Status:** M1–M5 are accepted and verified. The first developer preview,
`0.1.0-alpha.1`, is published. The M6/Studio Next workflow — including Quiet Craft
Natural Canvas V3.1, review and approved-only export — is implemented and verified
with model-free automated tests in release candidate `v0.2.0-alpha.1` (Python
`0.2.0a1`, web `0.2.0-alpha.1`). Publication of that candidate is pending explicit
owner approval; no next version has been tagged or pushed.

## Completed milestones

- **M1 — Fidelity Engine:** deterministic pixel-preserving composition, verified
  opaque-pixel invariant and `identity_review_status: not_reviewed`.
- **M2 — Creative Mode:** local MFLUX and controlled BFL Cloud inference.
- **M3 — Hybrid Mode:** generated or supplied scene composition with exact
  product pixels and contact shadows.
- **M4 — Evaluation Engine:** provenance-aware preservation, exploratory
  geometry/color/texture proxies, explicit human review records, and no combined
  identity score.
- **M5 — Objectloom Studio:** local archive/Evidence workspace, supervised job
  queue, interactive evaluation, The Field branding, and controlled cloud
  execution (`M5.1–M5.5`). Final live BFL acceptance recorded in
  [`docs/M5_STUDIO.md`](docs/M5_STUDIO.md): one Creative reference-edit job,
  `0.9` BFL credits / `USD 0.009` measured, `identity_review_status: not_reviewed`.

## Next: after the first developer preview

- Complete a formal trademark search before any commercial use or registration of
  "Objectloom" or "The Field"; only a limited desk-based screening was done.
- Record a short demo video once a public URL exists.
- Continue with the research directions listed under "What's next" in the README.

## M6 / Studio Next workflow (release candidate v0.2.0-alpha.1)

**Status:** M6.1 collections/workflow, M6.2 FLUX 3.1 Quality/Scene-only correctness
and M6 final review/approved-only export are implemented in the release-candidate
branch and verified with model-free automated tests (see
[`docs/M6_FINAL_WORKFLOW.md`](docs/M6_FINAL_WORKFLOW.md) and
[`docs/SCENE_PRESETS.md`](docs/SCENE_PRESETS.md)). The currently tagged public
release remains Objectloom Studio `0.1.0a1` (M5.5); the `v0.2.0-alpha.1` candidate
has not been tagged, pushed or published and no calibrated identity score is
claimed. The direction is informed by the
[Pottery Posner case study](docs/case-studies/pottery-posner/README.md).

### Implemented Studio Next workflow

**Objectloom — An evidence-driven visual AI engine for controllable product
photography.**

The implemented workflow is:

**`Reference → Scene → Model Selection → Generate Collection → Compare → Evaluate → Approve / Reject / Regenerate → Export`**

Upload a product reference, choose a reusable versioned scene (Quiet Craft Natural
Canvas V3.1 by default), edit Creative or separate Hybrid scene-only prompts for the
collection, select capability-aware local/cloud/deterministic methods, inspect an
immutable plan, generate candidates, compare them against the reference, inspect
applicable scientific evidence, record an explicit hash-bound human decision and
export approved-only byte-identical results with sanitized provenance.

### Studio Next contract summary

| Stage | Operator experience | Implemented contract |
| --- | --- | --- |
| Reference | Upload one product photo; optionally add views | Immutable normalized reference with hash, orientation and rights metadata |
| Scene | Choose a saved scene or create one | Versioned preset with prompt, framing, light and optional clean background or style reference |
| Generate | Choose compatible local/cloud models, method and candidate count; one batch with individual candidate progress | Capability-aware options, transfer and estimated-spend preview, no silent substitutions, parent batch, independent child runs, persistent job state, bounded scheduling and no unapproved retry |
| Compare | Side-by-side reference, candidates, zoom and details | Comparable views, immutable outputs and run-level provenance |
| Evaluate | Review identity evidence and differences | Applicability gates, mask validation, independent semantic checks and a calibrated score only after validation |
| Human Review | Approve, reject or regenerate individual candidates | Explicit human identity decision separate from aesthetic preference, with reason, actor, timestamp and immutable candidate binding |
| Export | Export selected images and evidence | Approved-only by default, original/derivative lineage and no implied commercial rights clearance |

### Scene consistency contract

- **Style-consistent:** shared versioned art direction; generative backends may
  produce different scene geometry.
- **Scene-guided:** a shared clean scene or style reference passed only to
  compatible models; actual consistency is evaluated, not guaranteed.
- **Locked scene:** the exact background artifact is reused for deterministic
  composition with documented fitting and an optional shadow layer. Identical
  pixels outside the product are not promised across all methods.

Shared prompts must not be labelled as identical backgrounds. Scene
consistency and object identity remain separate objectives.

### Proposed identity evidence

No single 0–100 identity score is available or validated. The proposed
multi-dimensional evidence vector is:

| Component | Candidate metric or approach | Guardrails |
| --- | --- | --- |
| Exact pixel fidelity | Opaque RGB equality and edge-band change | Only registered, nonempty protected regions; report mask provenance |
| Shape | Independent silhouette masks, aligned IoU, aspect-ratio and landmark differences | Reject incomparable views; do not score a shared mask as independent evidence |
| Material and colour | Matched material patches, CIEDE2000 and texture descriptors | Account for lighting and viewpoint; not physical reflectance measurement |
| Local details | Corresponding feature or patch matches and distinctive patterns | Validate repeatability on handmade irregularities |
| Semantic identity | Candidate image embeddings and component-level similarity | Validate on near-identical different products and other hard negatives |
| Added or missing objects | Independent segmentation/detection and human-confirmed components | Outside-mask checks; distinguish missing evidence from a pass |

Exact-pixel checks remain separate from any future calibrated score. Until
validation, component metrics are exploratory; human rejection or an
unresolved critical error cannot be overridden by a high score, and there is no
automatic publication.

### Proposed calibration plan

1. Define a human identity rubric and critical failure labels separately from
   realism and aesthetics, including hard negatives and deliberate drift cases.
2. Collect independent annotations and blinded human ratings with repeated
   reviewers where practical, and estimate inter-rater reliability.
3. Split by product identity, not random generated images, into development and
   held-out evaluation sets to avoid leakage.
4. Evaluate candidate metrics against human decisions, including false
   acceptance of critical changes, uncertainty, strata and abstention rates.
5. Fit and freeze an aggregation only if evidence supports it, with defined
   semantics, calibration version and confidence; allow `N/A` when unsupported.
6. Keep exact-pixel checks separate and prevent automatic publication.

### Implementation status

| Milestone | Scope | Status |
| --- | --- | --- |
| M6.0 | Research protocol and test dataset | Future research (partial study published: Pottery Posner case study) |
| M6.1 | Scene library and batch run planning | Implemented and model-free verified in release candidate |
| M6.2 | Frontier adapter (Creative reference editing only; masked edit still future) | Implemented: native FLUX 3.1 Quality adapter with capability/pricing/authorization/state-recovery tests; masked edit explicitly out of scope |
| M6.3 | Identity evaluation lab (future research) | Not implemented: independent masks, semantic failure detection experiments and calibrated aggregate remain future research only if justified |
| M6.4 | Review and regeneration loop | Implemented: hash-bound append-only approve/reject, optional qualitative checklist, failed-candidate retry and regeneration lineage with original evidence preserved |
| M6.5 | Approved export and end-to-end acceptance | Implemented: approved-only byte-identical ZIP export with sanitized provenance/evidence/checksums and model-free browser/security tests |
| M6.6 | Quiet Craft Natural Canvas V3.1 scene update | Implemented: immutable V3.1 preset default for new collections, exact prompts, V2/historical preservation, illustrative preview labelling |

The release candidate preserves the local-first architecture, supervised worker,
evidence semantics and cloud-disabled default. No database, distributed inference
service or hosted multi-user application is required. Feature freeze is active for
the `v0.2.0-alpha.1` release; items under future research are not part of it.

## Known non-blocking note

- The production Studio build emits a non-blocking Vite bundle-size advisory
  (`>500 kB` chunk); the build succeeds and acceptance is unaffected.
