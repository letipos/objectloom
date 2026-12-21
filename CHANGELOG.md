# Changelog

All notable changes to Objectloom are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow [PEP 440](https://peps.python.org/pep-0440/) for the Python package and SemVer pre-release identifiers for the web package.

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
