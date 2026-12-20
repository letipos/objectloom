# Objectloom

Objectloom is an independent, personal research project on identity-preserving visual engineering for product
photography. It is not affiliated with Black Forest Labs or any other vendor.

**Same object. Infinite contexts.**

Objectloom includes [Fidelity](docs/M1_FIDELITY.md) for exact opaque-pixel composition, [Creative](docs/M2_CREATIVE.md) for local or cloud generation, and [Hybrid](docs/M3_HYBRID.md) for deterministic product placement and contact shadows. The [evaluation engine](docs/M4_EVALUATION.md) records preservation, exploratory measurements and human assessments separately. Objectloom Studio browses the local run archive.

## Local Studio

From the repository root, install the locked application packages and build the interface once:

```bash
uv sync --locked --inexact --group studio --group dev
npm --prefix studio/web ci
npm --prefix studio/web run build
```

Launch the read-only app from the repository root:

```bash
uv run --locked --no-sync uvicorn objectloom.studio.api:app --host 127.0.0.1 --port 8765
```

Open [local Studio](http://127.0.0.1:8765). The built UI and API share this origin. Studio reads existing top-level run directories under `runs/`. For a separate local archive set `OBJECTLOOM_RUNS` before launch. The main workspaces inspect recorded outputs, compare images, browse history and read evaluation evidence. Generation, uploads and review editing are deferred.

For frontend development run `npm --prefix studio/web run dev` alongside the API. Regenerate the API types after schema changes with `npm --prefix studio/web run api:types`. Run the original tests with `uv run --locked --no-sync pytest tests` and the Studio adapter tests with `uv run --locked --no-sync pytest studio/tests`.

## Fidelity Mode

Replaces the background of an existing product photograph. Nothing is generated: the product's original,
orientation- and sRGB-normalized RGB pixels are kept **exactly** wherever the effective alpha is 255, and the
background pixels exactly wherever it is 0. Partially transparent pixels are blended with documented integer rounding.

Pipeline: load and normalize → BiRefNet-general segmentation (CPU, via rembg) → alpha policy → composition →
lossless PNGs → decode the saved PNG and verify the pixels → `manifest.json`. A run only counts as successful if the
opaque region is non-empty and has zero RGB mismatches; otherwise it fails and the CLI exits with status 1.

Each run gets a unique directory under `runs/` containing `reference.png`, `background.png`, `mask_raw.png`,
`mask_effective.png`, `output.png` and `manifest.json` (hashes, policies, versions, mask statistics, timings,
preservation metrics). Every run has `identity_review_status: not_reviewed`.

## Reproduction

Requires Python 3.13 and [uv](https://docs.astral.sh/uv/).

```bash
# offline tests and checks (no model, no network, no private data)
uv lock --check
uv run --locked --no-sync pytest -q
uv run --locked --no-sync ruff check src tests
uv run --locked --no-sync ruff format --check src tests

# Fidelity run
uv run --locked --no-sync python -m objectloom.cli fidelity \
  --reference PATH_TO_PRODUCT_PHOTO --background PATH_TO_BACKGROUND --output-dir runs
```

Options: `--opaque-threshold` (default 250, provisional; 255 disables snapping), `--transparent-threshold` (default 0),
`--max-pixels`. Exit status 0 = verified success, 1 = failed run or invalid input, 2 = usage error.

### Fresh environment

Segmentation needs two things that Objectloom never does for you:

1. **Packages** – `uv sync --locked --inexact --group vision` installs `rembg[cpu]==2.0.94` and `onnxruntime`
   (`--inexact` keeps other installed groups). Without them the run fails with `missing_dependency`.
2. **Model file** – `birefnet-general.onnx` must already be in rembg's cache (default `~/.rembg/models/birefnet-general/`).
   Objectloom verifies its MD5 and refuses to download or re-fetch it (`model_unavailable`).

Details, design decisions and measured results: [`docs/M1_FIDELITY.md`](docs/M1_FIDELITY.md).

## Fidelity limitations

- Pixel preservation is not evidence of a correct segmentation or of product identity. A wrong mask preserves the wrong
  pixels perfectly. No visual identity validation has been performed.
- The alpha threshold of 250 is a provisional engineering policy: BiRefNet's soft alpha rarely reaches exactly 255.
  On the teapot test, 95.7 % of non-transparent mask pixels were below 255 before snapping.
- No relighting, shadows, color matching, matting or edge decontamination; baked-in lighting stays as photographed.
- CPU only; images above `--max-pixels` are rejected; rembg is pinned and its internals must be revalidated on upgrade.
- Inputs and run outputs may be private and are git-ignored (`data/`, `runs/`); model weights are not tracked.

## Repository layout

`src/objectloom/` engine · `tests/` offline tests · `docs/` documentation · `notebooks/` research notebooks
(kept locally and not committed; only two helper modules are tracked; not part of the package) · `data/`, `runs/` local and ignored.
