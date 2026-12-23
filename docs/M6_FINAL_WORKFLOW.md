# M6 Final Workflow — Implementation, Export & Release Readiness

Status: release candidate `v0.2.0-alpha.1` prepared on the development branch,
pending explicit owner publication approval. No release tag, push or publication has
been created. This document describes only implemented and model-free-verified
functionality; real inference observations from M6.2.1 are historical recorded
experiments and are not re-executed here.

See also [Scene presets and versions](SCENE_PRESETS.md) for Quiet Craft Natural Canvas
V3.1 (the default preset for new collections) and historical V2 preservation.

## Workflow

`Reference → Scene → Model Selection → Generate Collection → Compare → Evaluate → Approve / Reject / Regenerate → Export`

## Runtime correctness and environment readiness

- Studio runtime indicators (header/footer/method cards) derive from authoritative
  `/api/v1/capabilities` state (`runtime_status`): fixture mode, real runtime with cloud
  disabled, real runtime with cloud enabled, and cloud opt-in unavailable because of
  missing credentials or unavailable models are distinguished. Cloud availability never
  implies per-job reference-transfer or cost authorization.
- Cloud remains disabled by default; enabling requires explicit server opt-in and a
  server-side credential. Local workers remain credential-isolated, Studio remains
  loopback-only, and fixture workspaces/workers remain separate from real runtime data.
- Local preflight inspects the actual Studio interpreter/worker environment for MFLUX
  CLI tools, cached Q8 weights, and vision dependencies/cached BiRefNet where required.
  Missing components surface as unavailable capabilities/methods with actionable
  `docs/QUICKSTART.md` guidance. Plans reject unavailable methods before acceptance and
  workers recheck critical prerequisites before candidate execution. Model-free fixture
  tests explicitly bypass real checks through the test-only worker plugin.
- Startup with an existing local environment is documented generically in
  `docs/QUICKSTART.md` (no hardcoded personal paths in public source).

## Editable per-collection scene prompts, drag-and-drop and Models & Methods UX

- Per-collection prompt editing initializes from the selected versioned preset; Creative / style-consistent and Hybrid scene-only prompts are separate editable contracts with independent modified indicators and Reset to preset. Drafts persist across workflow steps and preset switching for the current collection only; global presets and historical versions are never overwritten. Overrides are validated (non-empty, max 6000 characters), recorded in the immutable plan snapshot/hash, carried in candidate manifests as `prompt_lineage`, and included in sanitized export provenance. Hybrid empty-scene generation still never uses the Creative prompt or reference images (FC-01); scene-locked methods are not modified by prompt edits.
- Reference upload areas accept OS drag-and-drop using the same validated upload endpoint/pipeline as file selection: single reference in Create Collections, ordered multiple references in New Generation where permitted, drag-over state, upload/normalization status, actionable errors, failed-drop preservation of existing uploads, window file-drop navigation prevention and retained keyboard-accessible pickers.
- Models & Methods presents Creative and Hybrid tabs with compact photography-first model rows (human-readable names, local/cloud/deterministic badges, availability, concise provider/variant detail, estimated cost, candidate controls, expandable technical details). Tabs preserve selections/counts across both tabs with a persistent summary, consolidate cloud-disabled guidance into one contextual runtime notice, keep unavailable options visibly disabled with on-demand reasons, and expose deterministic Fidelity/Hybrid scene-locked composition without implying a generative model is required. Method identifiers/contracts and plan hashing are unchanged.
- Obsolete milestone wording in user-facing UI was replaced with concise capability descriptions (e.g. scene-guided conditioning is honestly described as unavailable in this preview).

## Collection recovery and human review

- Collections remain immutable-plan/append-only; original failed runs are preserved.
  Existing regeneration appends a new independent candidate with `origin: regenerated`
  and `regenerated_from`. Failed non-deterministic candidates now expose an explicit
  **Retry as new candidate** action in Review (and Collections regeneration), showing
  the failure reason and successor/recovery lineage in both directions. Deterministic
  composites remain non-regenerable. No real candidate was regenerated or reviewed in
  this implementation session.
- Decisions are hash-bound, append-only and record reviewer, timestamp, reason and scope.
  Rejection requires a meaningful reason; a later explicit decision supersedes the
  effective decision without erasing history. Regenerated candidates start unreviewed.
  Failed/cancelled/incomplete/missing-output candidates and candidates with changed
  output hashes cannot be approved.
- A compact optional qualitative observation checklist covers shape/proportions,
  color/material appearance, distinctive surface details, and missing/additional
  components. Defaults are “Not assessed” (nothing preselected); checklist items are
  human observations, not scientific scores, and are optional for routine review.
- Product identity review, aesthetic preference, scientific evidence and commercial
  publication approval remain explicitly separate; no calibrated aggregate identity
  score exists.

## Approved-only export

- API: `GET /api/v1/collections/{id}/export/plan` (read-only snapshot plan with eligible
  count, exclusions/reasons, estimated image payload, snapshot hash, disclaimer) and
  `POST /api/v1/collections/{id}/export` (optional `expected_snapshot_hash`). The plan
  drives a compact UI panel in Collections and Review; export is disabled with an
  explanatory state when no candidate is eligible. Export never runs inference,
  provider calls or jobs.
- Eligibility: successful terminal execution, existing immutable output artifact,
  current output SHA-256 matching candidate binding and run manifest, latest effective
  decision Approved bound to the exact output hash/run. Unreviewed, rejected, failed,
  cancelled, incomplete and stale-binding candidates are excluded with explicit reasons.
  Approved candidates failing artifact integrity verification abort export with an
  explicit conflict error rather than being silently omitted. A collection with no
  eligible candidates returns an explanatory state/error and never produces a misleading
  empty ZIP.
- Package structure (`objectloom-export/`): `images/candidate-NNN.png` (byte-identical
  approved outputs), `evidence/candidate-NNN.json` (sanitized existing evaluation
  summaries with applicability/limitations and no aggregate score), `export-manifest.json`
  (schema `objectloom.export.v1`: collection, scene/mode semantics, sanitized parameters,
  dimensions/media type/SHA-256, reference hash, decision binding, evidence references,
  preservation/Content Credentials status, disclaimer), `review-decisions.json`
  (append-only decision history for exported candidates, commercial-publication false),
  `SHA256SUMS`, `README.txt`.
- Security: all run/output paths resolve against the authorized runs root with regex,
  symlink and path-traversal rejection; ZIP entry names are generated safely from the
  collection ID/candidate index (collection names never become paths); collection
  snapshot is frozen under lock and expected snapshot hash rejects concurrent review
  changes; per-image and total payload/entry limits enforced; temporary ZIP built in
  private mode, verified and cleaned on failure; final ZIP re-opened and all image bytes
  and checksum entries re-verified. Sanitized provenance excludes original/normalized
  reference images, keys, signed polling/delivery URLs, provider operational state,
  private paths, environment variables, worker logs, confidential provider request IDs
  and unapproved/rejected images.
- Byte identity: PNG outputs are written without re-encoding, resizing, cropping or
  metadata stripping; provider `caBX` Content Credentials chunks remain byte-identical.
  Content Credentials reporting is structural presence only; cryptographic validation is
  not claimed.

## Scientific evidence integrity

Existing M4 behavior is preserved: exact opaque-pixel preservation is separated from
exploratory geometry/color/texture proxies; missing/unavailable metrics remain marked
missing with reasons, never zero; annotations/bindings remain image-specific; shared-mask
geometry controls are labeled as consistency controls, not independent measurements; no
combined identity score is shown. Review evidence and exported evidence explain that
exact opaque-pixel preservation does not prove complete semantic product identity or
absence of additional objects outside the protected region.

Retained failure classes (documented in the public case study and
`docs/M6_FAILURE_CASES.md`): segmentation contamination (preserved background object
inside a mask), generative object/feature duplication outside a protected region, and
empty-scene contamination (FC-01).

## Verification summary

Model-free regression baseline for release candidate `v0.2.0-alpha.1`: 354 Python
tests passed, 1 optional private-photo test skipped; ruff check/format, lockfile check,
TypeScript typecheck, ESLint and production build passed; 23 Playwright tests passed
(including Quiet Craft Natural Canvas V3.1 default/exact prompts/historical V2
compatibility, editable prompts/lineage, single/multiple drag-and-drop, Models &
Methods tabs/scene-locked compatibility/cloud-disabled notice, export ZIP
verification, qualitative checklist, failed-candidate retry and runtime indicators).
No real local inference, paid inference, model download or dependency addition was
performed in this implementation session.

## Release candidate version and notes

Release candidate version: **0.2.0-alpha.1** (Python `0.2.0a1`, web
`0.2.0-alpha.1`), pending explicit owner approval to push/tag/publish.

Release notes:

- Studio Next photography-first collection workflow: Create, Collections, Review, Lab.
- Versioned scene library with original procedural illustrations and optional private
  locally generated empty-scene library assets (private assets not distributed).
- Quiet Craft — Natural Canvas V3.1 as the default preset for new collections, with
  exact owner-requested Creative and independent Hybrid scene-only prompts; Natural
  Canvas V2 and all historical prompts/collections remain immutable and the V2
  generated preview keeps its V2 provenance.
- Capability-aware model/method selection, collection planning/cost/transfer
  authorization, FLUX 3.1 Image Quality Creative reference editing, normalized uploads
  with preserved originals, scene-only Hybrid contract.
- Honest runtime indicators and local runtime preflight/recheck.
- Hash-bound append-only human review with optional qualitative checklist, explicit
  failed-candidate retry lineage and regeneration workflow.
- Approved-only byte-identical ZIP export with sanitized provenance, evidence,
  manifest, decisions and SHA-256 verification.
- Retained M1–M5 engine/CLI and M4 evidence semantics; no calibrated identity score.
- Known limitations: exact pixel preservation does not prove semantic product identity;
  no masked edit/automatic semantic failure detection; local inference validated only for
  Q8 on Apple Silicon; Studio remains loopback-only local software; private generated
  scene photographs require separate publication-rights review; production bundle-size
  advisory remains.
