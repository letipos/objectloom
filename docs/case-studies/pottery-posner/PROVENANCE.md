# Case study media provenance

Status: **owner-approved for documentation publication, subject to applicable media rights and provider terms being satisfied.**
These assets are published to document the exploratory study only and are
excluded from the Apache-2.0 software license; no license to reuse them is
granted beyond what the GitHub Terms of Service allow for viewing and forking.
Applicable third-party model and provider terms still apply.

This page replaces the earlier composite JPEG figures, which remain only in the
private review archive. Public files are byte-identical copies of the original
PNG artifacts: they are not cropped, resized, re-encoded, annotated or otherwise
modified. HTML/Markdown `height` attributes only scale display in the page
layout.

## Content Credentials and metadata

Provider-original PNGs contain the original PNG chunks `IHDR`, `caBX`, `IDAT`
and `IEND`; the `caBX` chunk carries a C2PA Content Credentials manifest.
Presence of `caBX` was verified for every provider PNG. No trusted C2PA
validator was available in the preparation environment, so credential
signature and trust validity were **not** independently validated. The
credentials are retained byte-for-byte in these files and must not be removed
or modified.

Normalized references, the effective mask and local run outputs contain only
`IHDR`, `IDAT` and `IEND` chunks and no provider Content Credentials. All public
assets were checked for other embedded metadata chunks (text, EXIF, iCCP,
eXIf): none are present. Structural metadata and `caBX` text were checked for
provider request IDs, prompts, signed URLs, credentials and private operational
paths: none were found. Original 50 MP source photographs, full experiment
archives, provider request IDs, signed URLs and private operational paths remain
private and are not distributed.

Selection of the five catalog candidates was **aesthetic only**. Formal
product-identity review and commercial publication approval remain outstanding
for those candidates; selection is not identity approval. The two documented
failure observations do not establish a general failure rate.

## Method comparison (Figure 1)

| File | Dimensions | Bytes | SHA-256 | Provenance / role / credentials |
| --- | ---: | ---: | --- | --- |
| `assets/cup-neutral-reference.png` | 1536 × 2040 | 1828927 | `511e0b5e0e46df34491586d7d66b4050c762ba682431cdf28c9ecab6d1341007` | Method comparison — normalized neutral-white reference for the cup. Byte-identical normalized metadata-free reference PNG; no provider Content Credentials. |
| `assets/cup-everyday-reference.png` | 1536 × 2040 | 3444458 | `f5cba9ed61c9fca3722ca7d4b22292ef3b78ccded49735e0a99ef77d9a58fef9` | Method comparison — normalized everyday wooden-table reference for the cup. Byte-identical normalized metadata-free reference PNG; no provider Content Credentials. |
| `assets/cup-neutral-fidelity.png` | 1536 × 2040 | 2349580 | `a0f0007783a03d183714a04320d9f9a587a037db6012d825a0e380fc105ef83f` | Method comparison — A Fidelity, local deterministic composite, neutral white. Byte-identical local Objectloom run output PNG; no provider Content Credentials. |
| `assets/cup-everyday-fidelity.png` | 1536 × 2040 | 2571379 | `e2ba9c5e38c7236ec24835f196a290736fbdbc20adeaae2a7241d8a443cfad0b` | Method comparison — A Fidelity, local deterministic composite, everyday wooden table. Byte-identical local Objectloom run output PNG; no provider Content Credentials. |
| `assets/cup-neutral-local-creative.png` | 768 × 1024 | 888092 | `eced830b6f76a5be07de986dc2b5191dce9abc27c7a0685a38984bcd822f0fbd` | Method comparison — B Local Creative (FLUX 3 Image Klein Q8, MFLUX), neutral white. Byte-identical local Objectloom run output PNG; no provider Content Credentials. |
| `assets/cup-everyday-local-creative.png` | 768 × 1024 | 927581 | `90969467e53c9434d1014b1a7dbb99eb2d133239f518079c94cba9f6dc435ad5` | Method comparison — B Local Creative (FLUX 3 Image Klein Q8, MFLUX), everyday wooden table. Byte-identical local Objectloom run output PNG; no provider Content Credentials. |
| `assets/cup-neutral-hybrid.png` | 1536 × 2040 | 2349992 | `fafc7ef0c676dfa9802603fb56e0c2ad48b02c019acd02c77eb7e1f3ce29a55e` | Method comparison — C Hybrid, local scene composite, neutral white. Byte-identical local Objectloom run output PNG; no provider Content Credentials. |
| `assets/cup-everyday-hybrid.png` | 1536 × 2040 | 2571353 | `d43446174911faa577b96b2ca1fb503a294fbed6d902b81b85201e230564597c` | Method comparison — C Hybrid, local scene composite, everyday wooden table. Byte-identical local Objectloom run output PNG; no provider Content Credentials. |
| `assets/cup-neutral-frontier-creative.png` | 768 × 1024 | 936466 | `6da3f85cc68c861f6c81d69443a98b84e71fd77cbe81d5b6ba59a397b491d5d5` | Method comparison — D Frontier Creative (FLUX 3.1 Image Quality research comparator), neutral white. Byte-identical FLUX 3.1 provider-original PNG; `caBX` Content Credentials present (signature/trust not independently validated). |
| `assets/cup-everyday-frontier-creative.png` | 768 × 1024 | 1072121 | `2960ac7abfd1a8cb962926f574b802f8ae9dabab9cdf5aafe4f21048698f7716` | Method comparison — D Frontier Creative (FLUX 3.1 Image Quality research comparator), everyday wooden table. Byte-identical FLUX 3.1 provider-original PNG; `caBX` Content Credentials present (signature/trust not independently validated). |
| `assets/cup-neutral-frontier-masked-edit.png` | 1536 × 2040 | 2961252 | `0e4755a76f8b2096adcb2fcbb5c46eef5a230d46af6f018d142284b0f960b35d` | Method comparison — E Frontier Masked Edit (FLUX 3.1 Image Quality research comparator), neutral white. Byte-identical FLUX 3.1 provider-original PNG; `caBX` Content Credentials present (signature/trust not independently validated). |
| `assets/cup-everyday-frontier-masked-edit.png` | 1536 × 2040 | 3016935 | `9ff968d861189e37299bc1d9b06fb9328571cc7ecb25546bce3b1fd0760a2a47` | Method comparison — E Frontier Masked Edit (FLUX 3.1 Image Quality research comparator), everyday wooden table. Byte-identical FLUX 3.1 provider-original PNG; `caBX` Content Credentials present (signature/trust not independently validated). |

## Failure 1 — P03 mask includes a background leaf (Figure 2)

| File | Dimensions | Bytes | SHA-256 | Provenance / role / credentials |
| --- | ---: | ---: | --- | --- |
| `assets/vessel-everyday-reference.png` | 1536 × 2040 | 3613992 | `18370f560267bdcea610b6b4b1a2091bebfa25fed46788d8d68b3517b826e560` | Failure 1 — normalized everyday wooden-table reference for the lidded vessel. Byte-identical normalized metadata-free reference PNG; no provider Content Credentials. |
| `assets/vessel-everyday-effective-mask.png` | 1536 × 2040 | 30598 | `f7f0fad66b3d642531de069739c1de7b46f50c5aa6c567fd479a14c53439fb45` | Failure 1 — BiRefNet-derived effective alpha mask for the everyday lidded vessel. Byte-identical BiRefNet-derived effective alpha mask PNG; no provider Content Credentials. |
| `assets/vessel-everyday-frontier-masked-edit.png` | 1536 × 2040 | 3322382 | `9c5ff86195f56ac050f1825de5f4c851eb43d108dcc5ca394c43cc13dd35f52c` | Failure 1 — frontier masked-edit output preserving the included background leaf. Byte-identical FLUX 3.1 provider-original PNG; `caBX` Content Credentials present (signature/trust not independently validated). |

## Failure 2 — P02 masked edit adds features outside protected region (Figure 3)

| File | Dimensions | Bytes | SHA-256 | Provenance / role / credentials |
| --- | ---: | ---: | --- | --- |
| `assets/jug-everyday-reference.png` | 1536 × 2040 | 3401391 | `8203b245ccc7b8d1d6f5f8d3caf08cd5b4a522221ddf4c5efffd55960e236bff` | Failure 2 — normalized everyday wooden-table reference for the jug. Byte-identical normalized metadata-free reference PNG; no provider Content Credentials. |
| `assets/jug-sculptural-editorial-frontier-masked-edit.png` | 1536 × 2040 | 3326335 | `92ef21beb5e4bdd2d5b412264e1b9c76ed3edf8f1cbaca6f8074cf3af2d35ed0` | Failure 2 — Sculptural Editorial frontier masked edit with additional handle and rim outside the protected region. Byte-identical FLUX 3.1 provider-original PNG; `caBX` Content Credentials present (signature/trust not independently validated). |

## Selected Natural Canvas catalog candidates (opening table)

| File | Dimensions | Bytes | SHA-256 | Provenance / role / credentials |
| --- | ---: | ---: | --- | --- |
| `assets/catalog-cup-natural-canvas.png` | 768 × 1024 | 1120127 | `95b72fff7a80cc39f782d300ea38146d507e803a1273a8621e4b3de365bfb0c2` | Selected Natural Canvas catalog candidate — cup (aesthetic selection only). Byte-identical FLUX 3.1 provider-original PNG; `caBX` Content Credentials present (signature/trust not independently validated). |
| `assets/catalog-jug-natural-canvas.png` | 768 × 1024 | 1084086 | `b12f68708ebf9ebbcf43a5c6a2230cf95a6e9a019c4040fa9e3cef351c159f69` | Selected Natural Canvas catalog candidate — jug (aesthetic selection only). Byte-identical FLUX 3.1 provider-original PNG; `caBX` Content Credentials present (signature/trust not independently validated). |
| `assets/catalog-lidded-vessel-natural-canvas.png` | 768 × 1024 | 989966 | `f364adbde36bd596175bc95e273653b7253533988167e24cb2c0eefb6ddaae43` | Selected Natural Canvas catalog candidate — lidded vessel / canonical style reference (aesthetic selection only). Byte-identical FLUX 3.1 provider-original PNG; `caBX` Content Credentials present (signature/trust not independently validated). |
| `assets/catalog-teapot-natural-canvas.png` | 768 × 1024 | 1055472 | `4ee3a1005b4d84f16a87ebb9eea0c078fe2c174f871daf5a20c67f4e557cc69a` | Selected Natural Canvas catalog candidate — teapot with warmer (aesthetic selection only). Byte-identical FLUX 3.1 provider-original PNG; `caBX` Content Credentials present (signature/trust not independently validated). |
| `assets/catalog-coffee-tamper-natural-canvas.png` | 768 × 1024 | 1062088 | `604aee21fed7ade35641a7f926973bed727c05dcb76422882b805ed0f7007d98` | Selected Natural Canvas catalog candidate — coffee tamper (aesthetic selection only). Byte-identical FLUX 3.1 provider-original PNG; `caBX` Content Credentials present (signature/trust not independently validated). |

Owner media publication approval applies to this documentation and its media
assets only, subject to applicable media rights and provider terms being
satisfied. It does not imply commercial product-identity approval or
cryptographic C2PA signature or trust validation.
