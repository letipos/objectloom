# Security policy

Objectloom is a **developer preview** (`0.1.0-alpha.1`). Only the latest commit on `main` and the latest prerelease receive security fixes.

## Reporting a vulnerability

Please report suspected vulnerabilities **privately** through GitHub's [private vulnerability reporting](https://github.com/letipos/objectloom/security/advisories/new) for this repository. Do not open a public issue for an unpatched vulnerability, and do not include real API keys, private images or run archives in a report.

This is a personal project maintained on a best-effort basis. I aim to acknowledge reports within about seven days, but I cannot promise a fixed response or fix time.

## Scope and security model

- **Local-first.** Objectloom Studio has no authentication and is intended for loopback use (`127.0.0.1`) only. The server rejects non-loopback hosts and clients, but you must never expose it on a public or shared interface or put it behind a reverse proxy without adding your own access control.
- **Credentials.** The only provider credential is `BFL_API_KEY`. Cloud execution is disabled by default and needs both `OBJECTLOOM_STUDIO_ALLOW_CLOUD=1` and a server-side key. The credential is passed only to authorized cloud workers and never to local inference workers. Keep keys in the environment or an untracked `.env` file; never commit them.
- **Data.** Reference images, prompts, runs and manifests stay on your machine. Cloud Creative sends reference images to the provider; cloud Hybrid sends only the scene prompt.
- **Models.** Model weights are not distributed and are never downloaded automatically by tests or CI. Only provision weights from sources you trust and verify the documented checksums.

Out of scope: issues that require a malicious local user with access to your account or run directory, vulnerabilities in third-party dependencies or models (report those upstream), and misuse of the Studio on a publicly exposed interface.
