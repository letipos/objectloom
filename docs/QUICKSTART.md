# Installation and backend guide

Objectloom Studio is a local application built from the source checkout. It is not a hosted or multi-user service. The Python wheel alone does not include the built frontend.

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

**Loopback only.** Studio has no authentication and is a single-user local tool. Always use `--host 127.0.0.1` (or `::1`); never bind it to `0.0.0.0` or another interface, and do not expose it through a reverse proxy, port forward or tunnel. As defense in depth the application rejects non-loopback clients, host headers other than `127.0.0.1`, `localhost` and `[::1]`, and cross-origin mutating requests, but these checks do not replace binding to loopback: a local proxy would make remote requests appear to come from a loopback client.

A fresh clone starts with an empty archive. Reference images, run artifacts and credentials are deliberately not shipped. The default run archive is `runs/`; Studio's local state defaults to `runs/.studio/`. `OBJECTLOOM_RUNS` and `OBJECTLOOM_STATE` select alternative locations. Keep these private.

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

The optional browser workflow suite (`npm --prefix studio/web run e2e`) additionally needs the built frontend, the `studio` and `dev` groups, `uv` on `PATH` and free local ports 8791 and 8792. `npm ci` does not install a browser: run `npm --prefix studio/web exec -- playwright install chromium` or point `PLAYWRIGHT_CHROMIUM_EXECUTABLE` at an existing Chromium. The tests use explicitly gated fixture workers rather than actual models, make no billable requests and are not part of the CI workflow. The production build emits a non-blocking Vite bundle-size advisory (`>500 kB` chunk).

## 5. What is not included

No model weights, private notebooks, credentials, full historical runs or private photos are shipped. The Studio has no production authentication layer. Only the tested hardware/backend configurations are evidenced. Model licenses and service terms are independent of the source-code license.
