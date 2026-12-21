# Documentation media provenance

Status: **approved by the author for documentation use** (applicable third-party model and provider terms still apply). These files are used in `README.md` and are excluded from the Apache-2.0 software license: no license to reuse them is granted beyond what the GitHub Terms of Service allow for viewing and forking. AI-generated images are also subject to the terms of the model or service that produced them.

## Original run artifacts (byte-identical copies)

The four photographs are unmodified copies of artifacts from local pilot runs recorded on 2026-12-20. Their SHA-256 values equal the values recorded in each run's `manifest.json`. No image was regenerated, resized, recompressed or re-encoded, and the HTML `height` attribute in the README only scales the display. All three runs use `identity_review_status: not_reviewed`.

| File | Source run | Source artifact | SHA-256 | Pixels | Bytes | Nature |
| --- | --- | --- | --- | --- | ---: | --- |
| `reference.png` | `20261220T124754991289Z-2ce8aa6c-creative` | `reference.png` | `434e4aa9fb45799bd82d80a364b88cd289405c2664a90cb3153d6e150c23be0c` | 1134 × 2016 | 2 817 241 | Normalized lossless copy of the owner's original ceramic photograph |
| `fidelity.png` | `20261220T124933169665Z-6849c213-fidelity` | `output.png` | `b6c84ecfc97b19b1a8e2f51adf7078aa8b2c3f2c6c75fd03908b0e8356c84e03` | 1134 × 2016 | 1 288 406 | Deterministic composition; opaque pixels preserved |
| `creative.png` | `20261220T124754991289Z-2ce8aa6c-creative` | `output.png` | `c3d4023cffc09933ed069aa3ca9b6ece40637d2bcc7df86f29f739db96204711` | 768 × 1024 | 972 873 | AI-generated (local FLUX 3 Image Klein Q8 via MFLUX, reference edit, seed 42, 16 steps) |
| `hybrid.png` | `20261220T124942329851Z-7d53ca8b-hybrid` | `output.png` | `3cbbff4eb06010cf620ff11e612e4a3a907260f1fa0f5b0417493e85b1dc3fd8` | 1134 × 2016 | 1 886 759 | AI-generated empty scene (local, run `20261220T124949006415Z-0863032c-creative`) with exact opaque-pixel composition and a heuristic contact shadow |

Verification performed on the reference and output pairs of the Fidelity and Hybrid runs: 461 525 opaque (`alpha == 255`) pixels in the effective mask, 488 082 nontransparent pixels, 0 opaque RGB mismatches. This is a preservation check, not evidence of segmentation correctness or product identity.

Content Credentials: the local runs have no provider-supplied Content Credentials, and a byte scan found no C2PA/JUMBF markers in these files. Files must not be re-encoded in a way that would strip provider credentials from future cloud outputs.

## Studio screenshots

| File | SHA-256 | Pixels | Bytes | Capture |
| --- | --- | --- | ---: | --- |
| `studio.png` | `fd57e01f5c7e882f60a548103d4b3a554a0eb35e9121f50723a980b0f882921d` | 1440 × 1000 | 632 878 | Studio interface (M5.5) showing the Creative reference-edit run |
| `compare.png` | `cfe04622b41336a057915e9903b73d43e462f298c215392a921f558a0843f675` | 1440 × 1000 | 949 927 | Compare workspace |
| `evidence.png` | `edda82d30c4b00edc716cd0e5e62584397c308bdbeb106fb1086a69d44ecaf3f` | 1440 × 1000 | 758 742 | Evidence workspace for the Hybrid run |

The screenshots were captured with Playwright from the final M5.5 Studio interface, served on `127.0.0.1` from a temporary copy of the pilot runs above (no model, network or provider access; no inference). All images had decoded before capture. They display short run identifiers, hash prefixes and the source file name of the reference photograph (`my-cup.jpg`); the owner should confirm that this is acceptable or request a new capture.

## Not included

Manifests, prompts, logs, masks, evaluation records, brand assets and private data are not part of the documentation media.
