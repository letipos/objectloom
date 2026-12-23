# Installation, backend and troubleshooting guide

Objectloom Studio is a local application built from the source checkout. It is not a hosted or multi-user service. The Python wheel alone does not include the built frontend. Current developer preview: `0.2.0-alpha.1` (Python `0.2.0a1`).

## 1. Start Studio without models

Install Python 3.13 (`requires-python = ">=3.13"`), [uv](https://docs.astral.sh/uv/), Node.js and npm. Use the repository lockfiles. Verified versions: uv 0.13.7 (the build backend is pinned to `uv_build>=0.13.7,<0.14`), Node.js 24.22.1 and npm 11.19.1; the CI workflow uses Node 24 and other versions are untested. Node and npm are needed only to build or develop Studio, not for the engine or CLI. Development and verification were done on macOS (Apple Silicon); Linux compatibility is not claimed until the CI workflow in `.github/workflows/ci.yml` has passed.

Dependency groups are installed with `uv sync --locked --inexact --group NAME`. `--inexact` keeps packages from groups you installed earlier; a plain `uv sync` removes everything outside the selected groups.

| Group | Purpose |
| --- | --- |
| *(default)* | Engine runtime: httpx, numpy, pillow, python-dotenv |
| `dev` | pytest and ruff |
| `studio` | FastAPI, uvicorn and pydantic for the local Studio API |
| `vision` | `rembg[cpu]==2.0.94` for automatic segmentation (Fidelity, Hybrid) |
| `local` | `mflux==0.24.0` for local Creative and Hybrid generation (validated only on Apple Silicon macOS) |
| `lab` | JupyterLab and plotting packages for private research notebooks (not part of the public preview) |

```bash
uv sync --locked --inexact --group studio --group dev
npm --prefix studio/web ci
npm --prefix studio/web run build
uv run --locked --no-sync uvicorn objectloom.studio.api:app --host 127.0.0.1 --port 8765
```

Open http://127.0.0.1:8765. Launch from the repository root: the built interface (`studio/web/dist`) is resolved relative to the working directory. The installation downloads dependencies, but starting Studio does not require model weights or paid calls and never downloads a model.

New collections default to the versioned **Quiet Craft — Natural Canvas V3.1** scene preset. Creative/style-consistent and Hybrid scene-only prompts are independently editable per collection with Reset to preset; historical scene versions and existing collections remain immutable. See [Scene presets](SCENE_PRESETS.md).

**Loopback only.** Studio has no authentication and is a single-user local tool. Always use `--host 127.0.0.1` (or `::1`); never bind it to `0.0.0.0` or another interface, and do not expose it through a reverse proxy, port forward or tunnel. As defense in depth the application rejects non-loopback clients, host headers other than `127.0.0.1`, `localhost` and `[::1]`, and cross-origin mutating requests, but these checks do not replace binding to loopback: a local proxy would make remote requests appear to come from a loopback client.

A fresh clone starts with an empty archive. Reference images, run artifacts and credentials are deliberately not shipped. The default run archive is `runs/`; Studio's local state defaults to `runs/.studio/`. `OBJECTLOOM_RUNS` and `OBJECTLOOM_STATE` select alternative locations. Keep these private.

### Using an existing local inference environment

Studio runs workers with the same Python interpreter that starts the server. If the local/vision dependency groups and cached model weights already live in a separate Python environment, start Studio with that environment's interpreter (generic example; never hardcode a personal path in public source):

```bash
# Existing Python environment with local/vision groups and cached checkpoints
OBJECTLOOM_RUNS=/path/to/runtime/runs \
OBJECTLOOM_STATE=/path/to/runtime/state \
PYTHONPATH=src \
/path/to/local-env/bin/python -m uvicorn objectloom.studio.api:app \
  --host 127.0.0.1 --port 8765
```

At startup and before job/candidate execution, Studio checks that the real worker environment can find the MFLUX CLI tools, the cached Q8 checkpoint and, where required, the vision dependencies/BiRefNet model. Missing components are reported through `/api/v1/capabilities` (`runtime_status`, local backend reason) and `/api/v1/methods` with actionable explanations; unavailable methods cannot be selected and invalid plans are rejected before accepting an executable plan. The worker rechecks critical prerequisites before execution. The explicit test worker plugin bypasses real environment checks for model-free automated tests only; it is never enabled in a normal Studio start and requires the test-only acknowledgement environment variable. No automatic model downloads or dependency changes are performed.

## 2. Enable local execution

### Fidelity and Hybrid

```bash
uv sync --locked --inexact --group vision
```

The engine uses the pinned rembg CPU integration and BiRefNet-general ONNX checkpoint. Provision `birefnet-general.onnx` (972 666 916 bytes, MD5 `7a35a0141cbbc80de11d9c9a28f52697`) in rembg's model directory, by default `~/.rembg/models/birefnet-general/` (`REMBG_HOME` and `U2NET_HOME` are honoured). Fetch it deliberately, verify the checksum and review its license before use; [M1](M1_FIDELITY.md) documents the upstream source. The engine verifies the checkpoint and refuses to download missing or mismatched weights (`model_unavailable`); without the `vision` group a run fails with `missing_dependency`. Do not substitute an arbitrary checkpoint. `rembg` is pinned to exactly 2.0.94 because the engine relies on version-specific internals; see [M1](M1_FIDELITY.md) before upgrading.

### Creative and generated Hybrid scenes

```bash
uv sync --locked --inexact --group local
```

Use compatible Apple Silicon hardware and the MFLUX version pinned in `uv.lock`. Provision the selected model in the Hugging Face hub cache (`HUGGINGFACE_HUB_CACHE`, `HF_HOME/hub` or `~/.cache/huggingface/hub`) before starting inference. Q4 (`-q4`) and BF16 (`-bf16`) variants exist; Q8 is the validated default and BF16 is marked unverified. The tested default is `mflux-community/flux-3-image-klein-mflux-q8`. The [Q8 model card](https://huggingface.co/mflux-community/flux-3-image-klein-mflux-q8) links to upstream acquisition instructions and license terms. Accept applicable terms before acquiring models, and verify the actual cache and revision required by your environment. The Studio worker uses offline model settings; a cache hit is not a guarantee that a checkpoint fits available memory.

For integrated local Hybrid generation, install both `vision` and `local`. No new dependencies are needed for model-free evaluation.

## 3. Enable optional cloud execution

Cloud is disabled by default. Supply `BFL_API_KEY` through the server process environment using a private secret-management mechanism. Set `OBJECTLOOM_STUDIO_ALLOW_CLOUD=1` explicitly for the Studio server:

```bash
# BFL_API_KEY must already be securely exported in the current shell.
OBJECTLOOM_STUDIO_ALLOW_CLOUD=1 \
  uv run --locked --no-sync uvicorn objectloom.studio.api:app --host 127.0.0.1 --port 8765
```

Never put the real key in a committed file, frontend variable, screenshot or shell command shared with others. The server requires both an explicit opt-in and a key; local workers do not receive the key. Each cloud job additionally requires cost authorization based on an estimate and, for reference editing, explicit reference-transfer acknowledgment. The estimated authorization is **not** a hard provider-side spending cap. Check [current BFL pricing](https://bfl.ai/pricing) and the [developer terms](https://bfl.ai/legal/developer-terms-of-service) before submitting jobs. Historical costs do not predict current billing.

Studio runtime indicators in the header/footer and Create method cards derive from authoritative `/api/v1/capabilities` state: fixture mode, real local inference with cloud disabled, real runtime with cloud enabled, and cloud opt-in with missing credentials/no compatible model are shown distinctly. Enabling cloud never authorizes reference transfer or any paid request for a particular job; per-collection/per-job cost and transfer authorizations remain required.

Cloud Creative sends the selected reference images; cloud Hybrid scene generation sends only the scene prompt, with segmentation and composition performed locally. Hybrid needs the vision prerequisites even when cloud is selected. There is no automatic potentially billable retry or silent fallback.

The command-line interface is explicit and differs from Studio: `creative` and `hybrid` runs with `--backend cloud` read only `BFL_API_KEY` from the process environment or, if unset there, from a `.env` file found by searching upward from the current working directory. No other `.env` entry is imported and an existing environment variable is never overridden. Copy [`.env.example`](../.env.example) to `.env` for CLI use; `.env` is ignored by Git. Studio never reads a `.env` file.

## 4. CLI and verification

Use the existing CLI to inspect available options:

```bash
uv run --locked --no-sync python -m objectloom.cli --help
```

After provisioning the vision dependencies and checkpoint, run a deterministic background replacement using your own inputs:

```bash
uv run --locked --no-sync python -m objectloom.cli fidelity \
  --reference PATH_TO_PRODUCT_PHOTO \
  --background PATH_TO_BACKGROUND \
  --output-dir runs
```

Creative, Hybrid and evaluation runs (local backend; requires the cached model):

```bash
uv run --locked --no-sync python -m objectloom.cli creative \
  --reference PATH_TO_PRODUCT_PHOTO --backend local \
  --prompt "Minimalist studio podium" --output-dir runs

uv run --locked --no-sync python -m objectloom.cli hybrid \
  --reference PATH_TO_PRODUCT_PHOTO --backend local \
  --scene-prompt "Marble countertop with morning sun" --output-dir runs

uv run --locked --no-sync python -m objectloom.cli evaluate \
  --candidate-run runs/RUN_ID --reference PATH_TO_PRODUCT_PHOTO \
  --annotations PATH_TO_ANNOTATIONS_JSON --output-dir runs
```

The default alpha policy snaps values at or above 250 to 255. Passing `--opaque-threshold 255` disables that snapping. Verification compares the decoded lossless output against the normalized source on effective `alpha == 255`, not the original compressed file bytes or every pixel in the foreground. See [Fidelity engineering notes](M1_FIDELITY.md).

Model-free checks (after dependency installation):

```bash
uv lock --check
uv run --locked --no-sync pytest -q tests
uv run --locked --no-sync pytest -q studio/tests
uv run --locked --no-sync ruff check src tests studio/tests
uv run --locked --no-sync ruff format --check src tests studio/tests
npm --prefix studio/web run lint
npm --prefix studio/web run typecheck
npm --prefix studio/web run build
```

The optional browser workflow suite (`npm --prefix studio/web run e2e`) additionally needs the built frontend, the `studio` and `dev` groups, `uv` on `PATH` and free local ports 8791 and 8792. `npm ci` does not install a browser: run `npm --prefix studio/web exec -- playwright install chromium` or point `PLAYWRIGHT_CHROMIUM_EXECUTABLE` at an existing Chromium. The tests use explicitly gated fixture workers rather than actual models, make no billable requests and are not part of the CI workflow. They cover Create → Collection → Review, qualitative checklist decisions, failed-candidate retry lineage, approved-only ZIP export with checksum/byte-identity verification, and honest runtime indicators. The production build emits a non-blocking Vite bundle-size advisory (`>500 kB` chunk).

### Approved-only export

Approved export is available from a collection or Review panel via `GET /api/v1/collections/{collection_id}/export/plan` and `POST /api/v1/collections/{collection_id}/export`. Only successful, hash-verified candidates whose latest effective human decision is an approval bound to the exact output hash are included. The ZIP contains byte-identical PNG originals, sanitized per-candidate evidence JSON, `export-manifest.json`, `review-decisions.json`, `SHA256SUMS` and `README.txt`; reference images, credentials, signed URLs, provider operational state, private paths, raw logs and confidential provider request identifiers are excluded. Export performs no inference or provider calls and does not authorize commercial publication. See [export format and security](M6_FINAL_WORKFLOW.md#approved-only-export).

## 5. Runtime and troubleshooting guidance

- **The browser shows an older Studio interface than the source.** Studio serves `studio/web/dist` relative to the server's working directory. Rebuild the frontend (`npm --prefix studio/web run build`) from the same checkout, then restart the server from the repository root so the new `index.html` and hashed JS/CSS bundle are served. Verify the served HTML asset hashes match `studio/web/dist/index.html`; a Vite development server or a stale dist directory is not the production UI.
- **The server imports an unexpected package.** Check where the running interpreter resolves `objectloom` from and whether `PYTHONPATH` points at this checkout's `src/`. When using an existing virtual environment from another checkout, set `PYTHONPATH=<repo>/src` as shown above and confirm the live `/api/v1/capabilities` version matches the package version.
- **Frontend build succeeds with a bundle-size warning.** The Vite `>500 kB` chunk advisory is non-blocking; it is not a build failure.
- **Local methods are unavailable.** Check `/api/v1/capabilities` (`runtime_status.local_components`) and `/api/v1/methods` reasons. The worker uses the same interpreter that started Studio, so that interpreter must have the `local` and/or `vision` dependency groups and cached artifacts. Install dependencies only with the locked commands; Studio never downloads model weights automatically. Fixture-mode automated tests bypass real checks through a test-only worker plugin and are not a model-free claim about real local readiness.
- **Cloud methods are disabled or unavailable.** Cloud requires both `OBJECTLOOM_STUDIO_ALLOW_CLOUD=1` on the server and a server-side `BFL_API_KEY`. Cloud disabled by default is intended; even when enabled, each paid collection still requires explicit cost authorization and, for reference editing, product-reference transfer acknowledgment. No automatic paid retry or fallback occurs.
- **An export is unavailable.** Check the collection export plan: only successful, hash-verified candidates with a latest effective approval bound to the exact output hash are eligible; unreviewed, rejected, failed, cancelled, stale and corrupted candidates are excluded with explicit reasons. The plan is identity-review scoped and does not authorize commercial publication.
- **Private generated scene photos do not appear.** Generated scene-library photographs live only in a private runtime `state/scene-library.json` plus verified run artifacts; fresh installs use approved procedural fallback illustrations. The V2 generated Quiet Craft preview keeps V2 provenance; V3.1 uses the approved fallback labelled illustrative until a separately approved V3.1 asset is provisioned.
- **Existing private runtime data looks missing.** Set `OBJECTLOOM_RUNS` and `OBJECTLOOM_STATE` to the same paths used previously. Never point fixture tests at a private runtime directory.

## 6. What is not included

No model weights, private notebooks, credentials, full historical runs or private photos are shipped. The Studio has no production authentication layer. Only the tested hardware/backend configurations are evidenced. Model licenses and service terms are independent of the source-code license.
