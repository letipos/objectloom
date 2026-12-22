# Objectloom Roadmap

**Status:** M1–M5 are accepted and verified. Technical hardening (R0.1), public
documentation (R0.2/R0.3) and release metadata are complete for the first
developer preview, `0.1.0-alpha.1`.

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

## Proposed M6 workflow (not implemented)

**Status: proposed future direction only.** The currently released product is
Objectloom Studio `0.1.0a1` (M5.5). No M6 capability, adapter, calibrated score
or implementation is shipped or claimed. The proposal is informed by the
[Pottery Posner case study](docs/case-studies/pottery-posner/README.md).

### Product vision (not a fully implemented feature set)

**Objectloom — An evidence-driven visual AI engine for controllable product
photography.**

The planned workflow is:

**`Reference → Scene → Generate → Compare → Evaluate → Human Review → Export`**

Upload a product reference, choose a reusable scene, generate candidates with
selected local or cloud models, compare them against the reference, inspect
scientifically interpretable identity evidence, explicitly review each
candidate and export approved results. This is the proposed product vision, not
a description of currently shipped Studio capabilities.

### Proposed M6 workflow

| Stage | Operator experience | Required engineering contract |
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

### Proposed implementation sequence

| Milestone | Proposed scope | Acceptance |
| --- | --- | --- |
| M6.0 | Research protocol and test dataset | Versioned rubric, splits, failure labels and applicability definitions |
| M6.1 | Scene library and batch run planning | Scene/model/candidate selection, cost and privacy preview, saved configuration |
| M6.2 | Frontier adapters and mask correction | Integrate a frontier model only after capability verification, model-free tests, review/version masks before use and preserve existing local/CLI contracts |
| M6.3 | Identity evaluation lab | Independent masks and region features; semantic failure detection experiments; held-out results; calibrated aggregate only if justified |
| M6.4 | Review and regeneration loop | Compare all candidates; approve/reject with reasons; regenerate selected candidate as a new run; original evidence preserved |
| M6.5 | Approved export and end-to-end acceptance | Full reference-to-reviewed-export workflow in local Studio with regression tests, local/cloud opt-in and explicit export lineage |

M6 ordering is proposed and starts only after the case study and demo. It
preserves the local-first architecture, supervised worker, evidence semantics
and cloud-disabled default. No database, distributed inference service or hosted
multi-user application is required unless a new requirement justifies it.

## Known non-blocking note

- The production Studio build emits a Vite bundle-size warning
  (`500.28 kB > 500 kB` chunk); the build succeeds and acceptance is unaffected.
