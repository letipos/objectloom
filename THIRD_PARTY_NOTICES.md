# Third-party notices

Objectloom's original source code and documentation are licensed under the [Apache License 2.0](LICENSE). This file records the third-party components, models and services Objectloom builds on, and how each is covered. It is an engineering inventory, not legal advice.

**How to read this file.** Objectloom does not bundle or redistribute third-party software, model weights or fonts. Python and JavaScript dependencies are *installed by you* from their upstream registries according to `uv.lock` and `studio/web/package-lock.json`, and each package ships its own license text with its distribution. The only third-party material *redistributed inside this repository* is listed in section 1.

## 1. Third-party material redistributed in this repository

| Component | Where | License | Notes |
| --- | --- | --- | --- |
| shadcn/ui primitives (adapted `Slider`) | `studio/web/src/components/ui/` | MIT, Copyright (c) 2023 shadcn | Full text below and in `studio/web/src/components/ui/LICENSE.md`. |
| Inter letterforms (outlined) | `assets/brand/` SVG/PNG artwork | SIL Open Font License 1.1, Copyright (c) 2016 The Inter Project Authors | Only vector outlines of glyphs appear in artwork; no font software is included or redistributed. Fonts are needed only to regenerate the artwork with `scripts/generate_brand_assets.py`. Source: https://github.com/rsms/inter |

No other third-party source code, fonts, images or model weights are copied into the repository.

### MIT License — shadcn/ui

```text
MIT License

Copyright (c) 2023 shadcn

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## 2. Models and services (not distributed; separate terms apply)

| Component | Terms | Source |
| --- | --- | --- |
| FLUX 3 Image Klein (local weights, including MFLUX conversions Q4/Q8/BF16) | FLUX Kommunity License v1.0 (`license: other`, `flux-kommunity-license`). Noncommercial use and a defined commercial-output exception apply; qualifying users have content-review and AI-disclosure obligations. Community conversions inherit the original license. **Read the license yourself before use.** | https://huggingface.co/black-forest-labs/flux-3-image-klein · https://huggingface.co/mflux-community/flux-3-image-klein-mflux-q8 |
| Black Forest Labs API (optional cloud backend) | BFL Developer Terms of Service and FLUX API Service Terms. **EU Developer Terms of Service (last revised 2026-08-26)** apply if you are located in the EU or use the service through an EU establishment: https://bfl.ai/legal/eu-developer-terms-of-service (service terms: https://bfl.ai/legal/eu-flux-api-service-terms). Otherwise the global terms apply. In both, you are responsible for the rights in your inputs (including any person's likeness), for reviewing outputs before use, and must not remove or obscure Content Credentials (EU terms §§3, 4, 6). The Usage Policy is incorporated by reference. | https://bfl.ai/legal/developer-terms-of-service · https://bfl.ai/legal/usage-policy |
| BiRefNet-general ONNX checkpoint (via rembg) | MIT (code and released weights; Copyright (c) 2024 ZhengPeng). Objectloom pins and verifies one specific checkpoint (`birefnet-general.onnx`, see `docs/M1_FIDELITY.md`); you provision it yourself. | https://github.com/ZhengPeng7/BiRefNet |

Objectloom ships no model weights and no provider credentials. Objectloom's Apache-2.0 license does not extend to models, outputs' third-party rights, or provider services. Provider Content Credentials present in cloud outputs must not be removed.

## 3. Brand assets and example media (not under the Apache-2.0 license)

`assets/brand/` (The Field mark, logos, banner, favicons), `docs/assets/` (example photographs, generated images, Studio screenshots), `docs/case-studies/pottery-posner/assets/` (original PNG artifacts from the case study, including byte-identical provider PNGs retaining Content Credentials), `assets/showcase/signature-collection/` (three Quiet Craft Signature Collection provider-original PNG candidates retaining Content Credentials), `assets/showcase/one-object-three-contexts/` (two additional provider-original hero candidates retaining Content Credentials) and `assets/screenshots/studio-next/` (actual Studio Next viewport captures, including the owner-authorized `Tasse.jpg` appearance in the Review screenshot) are published by the author to document the project and are **not** licensed under Apache-2.0; see the README, [`docs/assets/PROVENANCE.md`](docs/assets/PROVENANCE.md), [`docs/case-studies/pottery-posner/PROVENANCE.md`](docs/case-studies/pottery-posner/PROVENANCE.md) and [`docs/SCENE_ASSET_INVENTORY.md`](docs/SCENE_ASSET_INVENTORY.md). AI-generated images are additionally subject to the terms of the model or service that produced them. "Objectloom" and "The Field" are unregistered names; the Apache-2.0 license grants no trademark rights, and no trademark clearance is claimed.

## 4. Python packages installed by users (not redistributed)

Versions come from `uv.lock`. The group column shows the smallest dependency group that installs the package: `core` (always), `studio` (`--group studio`), `vision` (`--group vision`: rembg/BiRefNet), `local` (`--group local`: MFLUX/MLX). The `dev` and `lab` groups are not listed. License identifiers are those declared in the package metadata, cross-checked against PyPI metadata; where metadata was missing or ambiguous they were resolved from the upstream repository's license file (e.g. `hf-transfer`: Apache-2.0; `colorama`: BSD-3-Clause; `triton`: MIT).

| Package | Version | License | Group | Platform |
| --- | --- | --- | --- | --- |
| annotated-doc | 0.0.7 | MIT | `studio` | all |
| annotated-types | 0.8.0 | MIT | `studio` | all |
| anyio | 4.16.0 | MIT | `core` | all |
| certifi | 2026.11.20 | MPL-2.0 | `core` | all |
| charset-normalizer | 3.5.3 | MIT | `local` | all |
| click | 8.5.1 | BSD-3-Clause | `studio` | all |
| colorama | 0.4.6 | BSD-3-Clause | `vision` | Windows only |
| contourpy | 1.4.0 | BSD-3-Clause | `local` | all |
| cuda-bindings | 13.5.1 | Apache-2.0 | `local` | Linux only |
| cuda-pathfinder | 1.10.1 | Apache-2.0 | `local` | Linux only |
| cuda-toolkit | 13.2.2 | NVIDIA proprietary (CUDA EULA) | `local` | Linux only |
| cycler | 0.12.1 | BSD-3-Clause | `local` | all |
| fastapi | 0.168.3 | MIT | `studio` | all |
| fastjsonschema | 2.22.3 | BSD-3-Clause | `vision` | all |
| filelock | 4.7.0 | MIT | `local` | all |
| flatbuffers | 26.12.11 | Apache-2.0 | `vision` | all |
| fonttools | 4.69.1 | MIT | `local` | all |
| fsspec | 2026.9.0 | BSD-3-Clause | `local` | all |
| h11 | 0.16.0 | MIT | `core` | all |
| hf-transfer | 0.1.9 | Apache-2.0 | `local` | all |
| hf-xet | 1.8.2 | Apache-2.0 | `local` | all |
| httpcore | 1.0.9 | BSD-3-Clause | `core` | all |
| httpx | 0.29.0 | BSD-3-Clause | `core` | all |
| huggingface-hub | 1.33.0 | Apache-2.0 | `local` | all |
| idna | 3.22 | BSD-3-Clause | `core` | all |
| jinja2 | 3.1.6 | BSD-3-Clause | `local` | all |
| kiwisolver | 1.5.1 | BSD-3-Clause | `local` | all |
| llvmlite | 0.50.0 | BSD-2-Clause AND Apache-2.0 WITH LLVM-exception | `vision` | all |
| markdown-it-py | 4.4.0 | MIT | `local` | all |
| markupsafe | 3.0.4 | BSD-3-Clause | `local` | all |
| matplotlib | 3.11.2 | Matplotlib license (PSF-based) | `local` | all |
| mdurl | 0.1.2 | MIT | `local` | all |
| mflux | 0.24.0 | MIT | `local` | all |
| mlx | 0.32.5 | MIT | `local` | macOS only |
| mlx-cuda-13 | 0.32.2 | MIT | `local` | Linux only |
| mlx-metal | 0.32.5 | MIT | `local` | macOS only |
| mpmath | 1.3.0 | BSD-3-Clause | `local` | all |
| networkx | 3.7 | BSD-3-Clause | `local` | all |
| numba | 0.68.1 | BSD-2-Clause | `vision` | all |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | `core` | all |
| nvidia-cublas | 13.4.3.11 | NVIDIA proprietary (CUDA EULA) | `local` | Linux only |
| nvidia-cuda-cccl | 13.3.5.0.6 | NVIDIA proprietary (CUDA EULA) | `local` | Linux only |
| nvidia-cuda-cupti | 13.2.86 | NVIDIA proprietary (CUDA EULA) | `local` | Linux only |
| nvidia-cuda-nvrtc | 13.2.86 | NVIDIA proprietary (CUDA EULA) | `local` | Linux only |
| nvidia-cuda-runtime | 13.2.86 | NVIDIA proprietary (CUDA EULA) | `local` | Linux only |
| nvidia-cudnn-cu13 | 9.28.1.4 | NVIDIA proprietary (CUDA EULA) | `local` | Linux only |
| nvidia-cufft | 12.2.0.57 | NVIDIA proprietary (CUDA EULA) | `local` | Linux only |
| nvidia-cufile | 1.17.1.22 | NVIDIA proprietary (CUDA EULA) | `local` | Linux only |
| nvidia-cusolver | 12.2.0.11 | NVIDIA proprietary (CUDA EULA) | `local` | Linux only |
| nvidia-cusparse | 12.7.10.12 | NVIDIA proprietary (CUDA EULA) | `local` | Linux only |
| nvidia-cusparselt-cu13 | 0.8.1.post1 | NVIDIA proprietary (CUDA EULA) | `local` | Linux only |
| nvidia-nccl-cu13 | 2.32.3 | NVIDIA proprietary (CUDA EULA) | `local` | Linux only |
| nvidia-nvjitlink | 13.5.79 | NVIDIA proprietary (CUDA EULA) | `local` | Linux only |
| nvidia-nvshmem-cu13 | 3.8.0 | NVIDIA proprietary (CUDA EULA) | `local` | Linux only |
| nvidia-nvtx | 13.2.86 | NVIDIA proprietary (CUDA EULA) | `local` | Linux only |
| onnxruntime | 1.32.0 | MIT (wheels carry further third-party notices) | `vision` | all |
| opencv-python | 5.1.0.95 | Apache-2.0 (wheels bundle further third-party libraries, see note) | `local` | all |
| opentelemetry-api | 1.46.2 | Apache-2.0 | `studio` | all |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | `vision` | all |
| piexif | 1.1.3 | MIT | `local` | all |
| pillow | 13.0.0 | MIT-CMU | `core` | all |
| platformdirs | 4.16.0 | MIT | `local` | all |
| protobuf | 7.37.1 | BSD-3-Clause | `vision` | all |
| pydantic | 2.14.4 | MIT | `studio` | all |
| pydantic-core | 2.50.5 | MIT | `studio` | all |
| pygments | 2.21.0 | BSD-2-Clause | `local` | all |
| pymatting | 1.1.16 | MIT | `vision` | all |
| pyparsing | 3.3.4 | MIT | `local` | all |
| python-dateutil | 4.0.0 | BSD-3-Clause | `local` | all |
| python-dotenv | 1.2.4 | BSD-3-Clause | `core` | all |
| pyyaml | 6.0.5 | MIT | `local` | all |
| regex | 2026.12.19 | Apache-2.0 AND CNRI-Python | `local` | all |
| rembg | 2.0.94 | MIT | `vision` | all |
| requests | 2.34.2 | Apache-2.0 | `local` | all |
| rich | 15.0.0 | MIT | `local` | all |
| safetensors | 0.8.0 | Apache-2.0 | `local` | all |
| scipy | 1.18.1 | BSD-3-Clause | `vision` | all |
| sentencepiece | 0.2.3 | Apache-2.0 | `local` | all |
| setuptools | 84.2.1 | MIT | `local` | all |
| shellingham | 1.5.4 | ISC | `local` | all |
| starlette | 1.11.2 | BSD-3-Clause | `studio` | all |
| sympy | 1.14.0 | BSD-3-Clause | `local` | all |
| tokenizers | 0.23.3 | Apache-2.0 | `local` | all |
| toml | 0.10.2 | MIT | `local` | all |
| torch | 2.16.0 | Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND ISC AND MIT AND Zlib | `local` | all |
| tqdm | 4.70.2 | MPL-2.0 AND MIT | `vision` | all |
| transformers | 5.24.1 | Apache-2.0 | `local` | all |
| triton | 3.9.0 | MIT | `local` | Linux only |
| typer | 0.29.5 | MIT | `local` | all |
| typing-extensions | 4.16.0 | PSF-2.0 | `core` | all |
| typing-inspection | 0.4.5 | MIT | `studio` | all |
| tzdata | 2026.6 | Apache-2.0 | `local` | all |
| urllib3 | 2.8.1 | MIT | `local` | all |
| uvicorn | 0.58.0 | BSD-3-Clause | `studio` | all |

Notes:

- **NVIDIA/CUDA packages** (`cuda-toolkit`, `nvidia-*`) are installed only on Linux through the optional MLX CUDA and PyTorch dependencies of `mflux`. They are proprietary NVIDIA components under NVIDIA's CUDA license terms, are not installed on macOS and not by the default or CI installation, and are never redistributed by Objectloom.
- **opencv-python** (via `rembg`) is Apache-2.0; its binary wheels bundle additional libraries (for example FFmpeg under LGPL) with their own licenses, documented by the OpenCV package. They are installed by you, not redistributed here.
- **certifi** and **tqdm** include MPL-2.0 components; **numpy**, **torch** and **llvmlite** are multi-license distributions. Consult each installed package's `dist-info/licenses` for the complete texts.

## 5. Frontend packages installed by users (production dependency closure)

From `studio/web/package-lock.json` (declared licenses). Development tooling (Vite, TypeScript, ESLint, Tailwind CSS, Playwright and their dependencies) is installed only for development and builds; it is not listed. A locally built Studio bundle (`studio/web/dist/`, git-ignored) includes the packages below; if you redistribute a built bundle, include their license notices. `lucide-react` is ISC-licensed and contains icons derived from Feather (MIT).

| Package | Version | Declared license |
| --- | --- | --- |
| @radix-ui/react-collection | 1.2.4 | MIT |
| @radix-ui/react-compose-refs | 1.1.7 | MIT |
| @radix-ui/react-context | 1.3.2 | MIT |
| @radix-ui/react-direction | 1.2.2 | MIT |
| @radix-ui/react-primitive | 2.2.4 | MIT |
| @radix-ui/react-slider | 1.7.1 | MIT |
| @radix-ui/react-slot | 1.5.4 | MIT |
| @radix-ui/react-use-controllable-state | 1.3.4 | MIT |
| @radix-ui/react-use-effect-event | 0.0.7 | MIT |
| @radix-ui/react-use-layout-effect | 1.1.6 | MIT |
| @radix-ui/react-use-size | 1.1.8 | MIT |
| @radix-ui/utils | 0.0.6 | MIT |
| @types/react | 19.3.4 | MIT |
| @types/react-dom | 19.3.0 | MIT |
| csstype | 3.2.4 | MIT |
| framer-motion | 12.43.0 | MIT |
| lucide-react | 0.562.0 | ISC |
| motion | 12.43.0 | MIT |
| motion-dom | 12.43.0 | MIT |
| motion-utils | 12.39.0 | MIT |
| react | 19.3.1 | MIT |
| react-dom | 19.3.1 | MIT |
| scheduler | 0.28.0 | MIT |
| tslib | 2.9.1 | 0BSD |

## 6. Scope and limitations

- Identifiers were verified from package metadata and upstream license files on 2026-12-21; this is not a formal legal audit. Re-generate this inventory when `uv.lock` or `package-lock.json` change.
- Model and service terms can change; always read the current upstream text.
- If you believe a notice is missing or wrong, please open an issue.
