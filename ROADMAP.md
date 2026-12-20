# Objectloom Roadmap

**Status:** M1–M5 are accepted and verified. Public/portfolio release preparation
has not started.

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
  `0.9` BFL credits / `USD 0.009` measured, provider request
  `[provider request id redacted]`, `identity_review_status: not_reviewed`.

## Next: portfolio and public release preparation (not started)

- Brand/trademark and visual-conflict review for The Field assets (the logo
  remains an uncleared draft per `assets/brand/README.md`).
- Finalize public-facing README narrative, demo video and selected real
  screenshots; keep private references, runs and smoke archives ignored.
- Decide public repository packaging, licensing and CI/offline verification
  workflow.
- Create a release tag or publish only after explicit approval.

## Known non-blocking note

- The production Studio build emits a Vite bundle-size warning
  (`500.28 kB > 500 kB` chunk); the build succeeds and acceptance is unaffected.
