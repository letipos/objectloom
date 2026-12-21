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

## Known non-blocking note

- The production Studio build emits a Vite bundle-size warning
  (`500.28 kB > 500 kB` chunk); the build succeeds and acceptance is unaffected.
