# Objectloom M1 — Fidelity Mode vertical slice

Status: **technically accepted** (engineering review, source-level and independent offline test run; final review
changes F01–F04 applied). This is a technical acceptance of the engine, not a visual or product-identity validation:
the identity review status of every run is `not_reviewed`.

Fidelity Mode replaces the background of an existing product photograph and keeps the product's original
(normalized) RGB pixels exactly wherever the effective alpha is 255. Nothing is generated.
Pixel preservation is **not** evidence of a correct segmentation or of product identity.

## Reproduction

All commands run from the repository root with the existing environment (no sync, no network):

```bash
# offline tests (no model, no private assets, no network)
uv run --locked --no-sync pytest -q
uv run --locked --no-sync ruff check src tests
uv run --locked --no-sync ruff format --check src tests

# end-to-end run with the cached BiRefNet-general model (CPU) on your own product photo
uv run --locked --no-sync python -m objectloom.cli fidelity \
  --reference PATH_TO_PRODUCT_PHOTO \
  --background PATH_TO_BACKGROUND \
  --output-dir runs
```

`python -m objectloom.cli fidelity` is the specified contract with `--no-sync` added. Options:
`--opaque-threshold` (default 250; 255 disables snapping), `--transparent-threshold` (default 0),
`--max-pixels` (default 50 000 000). Exit status: 0 verified success, 1 failed run or invalid input, 2 usage error.
The `objectloom` console script (`objectloom:main`) delegates to the same CLI; because the environment is not
re-synced, prefer `python -m objectloom.cli` here.

Runtime dependencies: `numpy` and `pillow` are core dependencies. `rembg[cpu]==2.0.94` (with `onnxruntime`) lives in
the `vision` group and is imported lazily (only when the real segmenter initializes).

### Provisioning a fresh environment

Two independent steps; Objectloom performs neither automatically.

1. **Environment installation** (packages only). From the repository root:
   ```bash
   uv sync --locked --inexact --group vision   # add --group lab/local only if you need the notebooks
   ```
   `--inexact` keeps already-installed packages; a plain `uv sync` removes everything outside the selected groups.
   Without this group `fidelity` fails with `missing_dependency` and prints the same hint (exit status 1; a failed
   `manifest.json` is persisted).
2. **Model acquisition** (a separate, explicit step). The engine **never downloads** the model; if the cached file is
   absent or fails the MD5 check the run fails with `model_unavailable`. The expected file is
   `birefnet-general.onnx` (972 666 916 bytes, MD5 `7a35a0141cbbc80de11d9c9a28f52697`, from
   `https://github.com/danielgatis/rembg/releases/download/v0.0.0/BiRefNet-general-epoch_244.onnx`) in rembg's model
   directory (default `~/.rembg/models/birefnet-general/`; `REMBG_HOME` / `U2NET_HOME` are honoured). Fetch it
   deliberately (for example with rembg's own tooling), verify the checksum and review its license before use.

### Dependency pinning (rembg)

`rembg` is pinned to exactly `2.0.94` because Objectloom relies on version-specific internals: the
`rembg.sessions.birefnet_general.BiRefNetSessionGeneral` class (`resolve_existing`, `predict`, `inner_session`),
`rembg.download.retrieve` (replaced by a guard), cache resolution (`REMBG_HOME`/`U2NET_HOME`), the MD5 constant and
rembg's behaviour of returning an existing cached file without a hash check. **Before upgrading rembg (or
onnxruntime) these integration points, the checksum constant in `segmentation.py` and the download-prevention tests must
be re-validated against the new version's source.**

## Pipeline

`cli.py` → `pipeline.run_fidelity` → `imaging` (load/normalize) → `segmentation` (BiRefNet, injectable `Segmenter`)
→ `compose.apply_alpha_policy` → `compose.composite_rgb_alpha` → `runstore` (lossless PNGs) →
`verify` (decode saved PNG, compare) → `manifest.json`.

Run directory (`runs/<UTC-timestamp>-<8 hex>-fidelity/`, created with `exist_ok=False`, never reused):
`reference.png`, `background.png`, `mask_raw.png`, `mask_effective.png`, `output.png`, `manifest.json`.
PNG files are created exclusively (never overwritten); `manifest.json` is written atomically (temp file + fsync + replace).

## Design decisions

| Topic | Decision |
|---|---|
| Foreground | Normalized foreground dimensions are authoritative. Never resized, cropped, rotated or relit after normalization. The composite uses the normalized foreground RGB, not cutout RGB. |
| EXIF | Applied exactly once at load (`ImageOps.exif_transpose`); saved PNGs carry no orientation tag. |
| Modes | `RGB`, `L`, `P` (without transparency) accepted. Alpha/CMYK/16-bit inputs are rejected, not flattened. |
| ICC | Embedded RGB profile → converted to sRGB (Pillow/LittleCMS). Invalid or non-RGB profile → error. No profile → values assumed sRGB and unchanged (recorded as `no_icc_assumed_srgb`). |
| Background | Same dimensions → pixels unchanged. Otherwise centered cover-crop with LANCZOS (`ImageOps.fit`), never stretched. Source/effective size, interpolation and alignment are recorded. |
| Alpha policy (provisional) | `alpha >= opaque_threshold (250)` → 255; `alpha <= transparent_threshold (0)` → 0 (no-op); everything else unchanged. No feathering, erosion, dilation or binarisation. Raw and effective masks are both saved; thresholds, changed-pixel counts and statistics are in the manifest. This is an engineering policy, not a validated segmentation guarantee. |
| Composition | `(fg*a + bg*(255-a) + 127) // 255` in `uint32`; exact at a=255 / a=0, round-to-nearest otherwise (no ties because 255 is odd). |
| Mask rejection | Pipeline rejects empty masks, masks without any opaque pixel and fully opaque effective masks. The pure composition function still accepts fully transparent / opaque alpha. |
| Preservation invariant | The saved `output.png` is decoded and compared with the normalized foreground where effective alpha == 255 (and with the background where alpha == 0). Requires a non-empty opaque region, 0 mismatching pixels and max channel error exactly 0. Implemented as runtime validation (`PreservationError`), not `assert`. A violation yields a failed run (`technical_status: failed`) and CLI exit status 1. |
| Failures | A sanitized `manifest.json` (`technical_status: "failed"`, `failure.code/stage/message`) is persisted; no absolute paths, env values or raw third-party exception text. Unexpected exceptions are reduced to their class name. The pipeline raises `RunFailedError`; there is no fallback. |
| Model handling | Lazy session; reused by the same `BiRefNetSegmenter` instance. See "Download prevention". |
| Latency | `model_initialization` (cache lookup, lazy import of rembg/onnxruntime, MD5/SHA-256 of the 928 MB model, session creation) is recorded separately from `segmentation_inference` (`session.predict`). |
| Timing semantics | `timings_seconds.total_wall_clock` is measured from the start of the run (after argument parsing) until immediately **before** the final `manifest.json` is serialized and persisted. It therefore excludes the manifest write, CLI start-up/imports before the run and process exit. Per-stage timings are plain `perf_counter` differences; there is no further timing infrastructure. |
| Coverage metrics | Both `alpha.raw`, `alpha.effective` and `preservation` carry `opaque_coverage_of_image` (opaque pixels / all pixels) and `opaque_coverage_of_nontransparent_mask` (opaque pixels / pixels with alpha > 0; `null` if there are none). The legacy `opaque_coverage` key is kept unchanged and equals `opaque_coverage_of_image`. Manifests of earlier runs are not rewritten and lack the new keys. |

### Download prevention (rembg 2.0.94)

Verified in the installed source: `BiRefNetSessionGeneral.download_models` returns an existing cached file **without
checking its hash**, and only calls `download.retrieve` (which would re-fetch on a hash mismatch or if the file is
missing) when no file is found. Objectloom therefore (1) resolves the cached file via rembg's own
`resolve_existing` (honours `REMBG_HOME` / `U2NET_HOME`; neither was set), (2) verifies the published MD5
(`7a35a0141cbbc80de11d9c9a28f52697`) and records the SHA-256, (3) aborts with `model_unavailable` if the file is
missing or mismatched, and (4) replaces `rembg.download.retrieve` with a function that raises while the session is built.
The OS-level network was not blocked during the integration run; the guarantee is the code path above.

## Differences from the notebooks

| Notebook source | Engine |
|---|---|
| `_objectloom_fidelity.load_rgb` | `imaging.load_normalized_rgb`: typed errors, mode gate, pixel limit, explicit ICC error handling. |
| Notebook 10 `new_session` + `remove(only_mask=True)` | `segmentation.BiRefNetSegmenter`: `session.predict` directly (no second EXIF pass), cached-model verification, CPU provider pinned and checked, numerical warnings recorded. |
| `_objectloom_fidelity.composite` | `compose.composite_rgb_alpha`: integer blend, no Gaussian feathering, no synthetic shadow, no binarisation at 128, no `assert`. |
| Notebook 09 cell 9 round-trip check | `verify`: returns metrics, raises on violation, also checks the transparent region. |
| `_objectloom_lab.new_run/write_json/digest` | `runstore`: random suffix, exclusive PNG creation, atomic JSON. |
| Notebook 10 writes masks into `data/references/` | Engine writes only into its own run directory. |

The private research notebooks, the helper modules `notebooks/_objectloom_*.py` and existing runs are unchanged and are not imported by the package.

## Measured integration result (teapot, 2026-12-19)

Pilot run `7f082071` (a private run directory that is not distributed and was not modified after the run). Reference: the single-product pilot photograph
(sha256 `14e60988…`), background Notebook-09 `background.png` (sha256 `3f70df77…`), BiRefNet-general (CPUExecutionProvider,
rembg 2.0.94, onnxruntime 1.32.0, model sha256 `58f621f0…`, MD5 verified). Input dimensions 1134×2016, no EXIF orientation,
no ICC profile, background dimensions identical (unchanged).

| Metric | Value |
|---|---|
| Raw alpha: transparent / partial / opaque (255) pixels | 1 798 062 / 467 003 / 21 079 |
| Effective alpha: transparent / partial / opaque pixels | 1 798 062 / 26 557 / 461 525 |
| Pixels snapped to 255 (threshold 250) | 440 446 (snapped to 0: 0) |
| Opaque coverage of image (effective, `opaque_coverage` / `opaque_coverage_of_image`) | 20.19 % |
| Opaque coverage of non-transparent mask (effective, opaque ÷ 488 082 non-zero pixels) | 94.56 % (derived from the recorded counts; the run's manifest predates this metric) |
| Opaque RGB mismatch pixels (decoded PNG vs normalized foreground) | 0 |
| Max opaque RGB channel error | 0 |
| Transparent-region mismatch pixels / max error | 0 / 0 |
| Model initialization | 2.43 s |
| Segmentation inference | 3.94 s |
| Total wall clock (pipeline; ends before manifest persistence, see timing semantics) | 6.81 s (process incl. imports: 7.06 s) |

Cross-checks (hash comparison): `mask_raw.png` is byte-identical to the Notebook 10 mask `teapot_auto_mask.png`
(sha256 `f43a67c9…`), and `reference.png` is identical to the Notebook 09 working source (`434e4aa9…`).
The input files and existing runs were verified unchanged.

Warning recorded in the manifest: `RuntimeWarning: overflow encountered in exp (x1)` from rembg's sigmoid
(`1 / (1 + np.exp(-x))`). For very negative logits `exp` overflows to `inf` and the result is exactly `0.0`, so the value
stays finite. The resulting mask is a finite 8-bit image with plausible coverage and was not NaN-affected. The raw logits
were not inspected (that would require a second inference beyond the single approved run).

### Visual inspection (author's, not an identity approval)

The composite was inspected at reduced size and in 2–3× crops (handle, spout, lid, base). Edges looked clean; the handle
opening is correctly transparent. Defects seen: tiny dark fragments of the original hedge remain at the lid/spout junction;
there is no contact shadow, so the teapot looks slightly floating; the warm outdoor lighting is baked in against a cool,
dark studio background. Human review of segmentation quality and product identity is still required.

## Limitations and risks

- 95.7 % of the raw object pixels are not exactly 255 (most lie in 224–254, presumably because of rembg's min-max normalization and
  truncation to `uint8`). The default threshold of 250 makes them opaque; the 440 446 changed pixels are **model-confidence
  pixels promoted to opaque**, so the guarantee covers 20.2 % of the frame but depends on this policy. Threshold 250 is provisional.
- The invariant checks consistency of the pipeline, not mask correctness: a wrong mask preserves the wrong pixels perfectly.
- Edge pixels with 0 < alpha < 250 are blended with the background; some background color from the original may remain there.
- No relighting, shadow synthesis, color matching, matting or edge decontamination.
- ICC: only RGB profiles are supported; a profile-less image is assumed sRGB.
- CPU provider only (CoreML is not used); no batching, no tiling; images above `--max-pixels` are rejected.
- The MD5 constant is copied from rembg 2.0.94; rembg is pinned and must be revalidated before any upgrade (see "Dependency pinning").
- `manifest.json` records the file name of the inputs, not their paths; the hash is the identity.
- Run directories accumulate under `runs/`; there is no cleanup or retention policy.
