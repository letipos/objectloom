# Changelog

All notable changes to Objectloom are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow [PEP 440](https://peps.python.org/pep-0440/) for the Python package and SemVer pre-release identifiers for the web package.

## [0.2.0a1] — Studio Next developer preview

Git tag: `v0.2.0-alpha.1` (proposed release candidate; publication pending explicit
owner approval). Python package `0.2.0a1`; web package `0.2.0-alpha.1`. Not published
to PyPI.

### Added
- Quiet Craft — Natural Canvas V3.1 as the default preset for new collections, with
  exact Creative/style-consistent and independent Hybrid scene-only prompts, scene
  metadata and creative shadow direction. Natural Canvas V2, earlier scene versions
  and historical collections/prompts remain immutable; the private generated V2
  preview retains its V2 lineage and V3.1 uses the approved public fallback labelled
  illustrative (not a verified V3.1 output). See `docs/SCENE_PRESETS.md`.
- Photography-first collection workflow: versioned scene presets, capability-aware local/cloud model and method selection, immutable plans, sequential supervised collection execution, cancellation/recovery and preserved partial failures.
- Safe high-resolution reference ingestion preserving original uploads byte-identically and normalizing working copies to bounded dimensions without upscaling.
- Native FLUX 3.1 Image Quality Creative reference-edit adapter with capability matrix, tier pricing estimates, explicit cost/reference-transfer authorization, private write-ahead provider state, validated polling/download recovery, exact provider-original PNG byte preservation and structural Content Credentials inspection (no cryptographic validation claimed).
- Explicit scene-only Hybrid prompt contract, product-free built-in scene-only prompts, custom scene-only requirement, scene-locked fit/crop geometry and FC-01 regression coverage.
- Comparison-first Review with synchronized zoom/pan, keyboard/filmstrip navigation, hash-bound append-only approve/reject decisions with reviewer/reason, optional qualitative observation checklist, failed-candidate retry/regeneration lineage and explicit separation from commercial publication approval.
- Approved-only reproducible ZIP export with read-only plan, eligible/exclusion reasons, snapshot consistency, byte-identical PNG originals, sanitized evidence/manifest/review decisions, `SHA256SUMS`, path/symlink/limit/cleanup protections and no inference/provider calls.
- Honest authoritative runtime indicators and local runtime preflight/recheck with actionable capability/method reasons and documented existing-environment startup.
- Optional scene-library reading from private runtime with procedural fallback illustrations; public scene asset inventory and retained failure-case documentation.
- Per-collection editable Creative and separate Hybrid scene-only prompts with modified indicators, Reset to preset, draft persistence across steps/presets, immutable plan hash inclusion and `prompt_lineage` in candidate manifests/export provenance.
- OS drag-and-drop reference uploads using the same validated ingestion pipeline (single in Create Collections, ordered multiple in New Generation), drag-over/upload status, actionable errors and preserved existing uploads on failure.
- Photography-first Models & Methods tabs (Creative/Hybrid) with compact model rows, local/cloud/deterministic badges, selection counts across tabs, consolidated runtime notices, on-demand unavailable explanations and expandable technical details; scene-locked deterministic Fidelity/Hybrid options no longer imply a generative model.

### Changed
- Versions aligned to Python `0.2.0a1` and web `0.2.0-alpha.1`; README repositioned
  around the product workflow, execution approaches and scientific limitations.
- Added scene preset, runtime/troubleshooting, export format and public asset
  inventory documentation; Beyond Pixel Preservation case study preserved.
- Studio runtime indicators now distinguish fixture mode, local availability, cloud disabled/enabled/missing-credential/missing-model states.
- Existing documentation updated for M6 implemented functionality, review/export semantics and release readiness.

### Security
- Export excludes references, credentials, signed URLs, provider operational state, private paths/logs, confidential provider request identifiers and unapproved/rejected images.
- Public scene inventory distinguishes committed procedural fallbacks from privately generated scene photographs pending rights review.

### Known limitations
- No calibrated aggregate identity score, automatic semantic failure detection, masked edit or video production.
- Exact opaque-pixel preservation is mask-relative and does not prove complete semantic product identity; segmented contamination, outside-mask duplication and empty-scene contamination remain documented failure classes.
- Prompt wording cannot guarantee an empty scene or exact product identity; scene-only contracts reduce contamination risk only.
- Content Credentials reporting is structural PNG chunk presence only, not cryptographic validation; provider exactly-once execution is not claimed.
- Approved export is identity-review scoped only and does not authorize commercial publication.
- Local inference is validated only for Q8 on Apple Silicon; Studio is loopback-only local software, not a hosted multi-user service.

## [0.1.0a1] — First Public Developer Preview

Git tag: `v0.1.0-alpha.1` (GitHub prerelease). Python package `0.1.0a1`; web package `0.1.0-alpha.1`. Not published to PyPI.

### Added
- **Fidelity Mode:** BiRefNet segmentation with an explicit alpha policy and deterministic composition that preserves effective `alpha == 255` pixels exactly (verified after save).
- **Creative Mode:** FLUX 3 Image Klein text-to-image and reference editing through local MFLUX/MLX or the optional Black Forest Labs API.
- **Hybrid Mode:** generated or supplied empty scene, heuristic contact shadow and exact opaque-pixel composition.
- **Evaluation engine:** provenance-aware preservation checks, exploratory geometry, color and texture proxies, explicit human review records, and no combined identity score.
- **Objectloom Studio:** local React/FastAPI workspace with a supervised job queue, Compare, Evidence and annotation workflows, and opt-in cloud execution with per-job cost authorization.
- Apache-2.0 `LICENSE`, `THIRD_PARTY_NOTICES.md`, `SECURITY.md`, public documentation and Quickstart, curated media with recorded provenance.
- Model-free GitHub Actions workflow (locked Python and frontend checks; no secrets, model downloads or paid calls).

### Security
- Credential isolation: `BFL_API_KEY` is only available to authorized cloud workers; local workers run in a credential-free environment.
- Studio API version derived from package metadata; version alignment guarded by a regression test.
- Studio is restricted to loopback hosts and clients; cloud execution is disabled by default.

### Known limitations
See "Known limitations" in the [README](README.md): pixel preservation is not proof of correct segmentation or product identity; evidence covers a single product; local generation is validated only for Q8 on Apple Silicon; Linux and other platforms are supported only to the extent the model-free CI exercises them.
