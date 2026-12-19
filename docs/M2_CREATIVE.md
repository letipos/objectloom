# Objectloom Engine v0.2 — M2: Creative Mode

## 1. Übersicht & Zielsetzung

Meilenstein 2 (M2) führt den generativen **Creative Mode** in Objectloom ein. Ergänzend zum pixel-erhaltenden **Fidelity Mode** (M1) ermöglicht der Creative Mode die synthetische Neukomposition und visuelle Szenengestaltung für Produktaufnahmen.

Die Implementierung extrahiert und typisiert die in den Forschungs-Notebooks evaluierten Inferenz-Pipelines:
1. **Lokale Inferenz:** Apple Silicon Inferenz über MFLUX 0.24.0 (FLUX 3 Image Klein in Q8/Q4).
2. **Cloud-Inferenz:** Offizielles Black Forest Labs (BFL) API (`/v1/flux-3-image-klein`).

---

## 2. Architektur & Komponenten

```
src/objectloom/
├── backends/
│   ├── __init__.py           # Export der Backend-Schnittstellen
│   ├── base.py               # CreativeBackend Protocol & BackendExecutionResult
│   ├── bfl.py                # BFL API Cloud Adapter (Base64-Editing, Text2Img, Header-Schutz)
│   └── mflux.py              # MFLUX Local Adapter (Q8/Q4, Cache-Check, Subprocess, Sidecar-Parsing)
├── cli.py                    # CLI-Subcommands 'fidelity' und 'creative'
├── contracts.py              # Typisierte Dataclasses (CreativeBrief, CreativeRequest, etc.)
├── creative_pipeline.py      # Orchestrierung, Normalisierung, Prompt-Provenienz & Manifest-Persistenz
└── runstore.py               # Atomare Run-Verzeichnis- und Manifest-Verwaltung
```

### 2.1 Typisierte Verträge (`contracts.py`)
- **`CreativeBrief`:** Unterstützt semantische Szenenbausteine (`scene`, `surface`, `lighting`, `composition`, `mood`) sowie `raw_prompt`. Kompiliert deterministisch zu einem fokussierten Prompt, ohne Produktdetails künstlich zu halluzinieren.
- **`BackendCapabilities`:** Deklariert die tatsächlichen Fähigkeiten des jeweiligen Backends (unterstützte Modelle, Referenzbildanzahl, Quantisierungen, Dimensionseinschränkungen).
- **`CreativeRequest`:** Vollständig typisierte Anfrage inklusive Seed, Steps, Dimensionen und Referenzen.
- **`CreativeResult`:** Strukturierte Rückgabe mit Pfaden, Timings, Kosten und Manifest.

### 2.2 Prompt-Provenienz (Prompt Provenance)
Creative Mode dokumentiert lückenlos den Prompt-Lebenszyklus:
- `user_prompt`: Vom Nutzer übergebener Prompt oder Brief-Parameter.
- `compiled_prompt`: An das Backend übergebener Prompt.
- `upsampling_policy`: `"provider_automatic"` (BFL) bzw. `"none"` (MFLUX).
- `upsampled_prompt`: Vom Provider umgeschriebener Prompt (sofern von der API zurückgegeben).

### 2.3 Sicherheit & Credential-Isolierung
- BFL API Keys werden strikt aus der Umgebung (`BFL_API_KEY` via `.env`) bezogen.
- Der `x-key`-Header wird ausschließlich an verifizierte offizielle HTTPS-Endpunkte (`api.bfl.ai`, `api.blackforestlabs.ai`) gesendet.
- Unsafe HTTP-Redirects auf authentifizierten Endpunkten werden strikt blockiert (`follow_redirects=False` auf Submission/Polling).
- Polling- und Download-URLs auf CDN/S3-Hosts (z. B. `delivery.bfl.ai`) erhalten den API-Schlüssel **nicht**.
- API-Schlüssel, signierte Download-URLs mit Tokens und Base64-Nutzlasten werden **weder in Logs noch in Manifesten oder Fehlermeldungen** persistiert.
- Bei Cloud-Fehlern nach erfolgreicher Submission (z. B. Polling-Timeout oder Moderationsfehler) werden Request-ID und Provider-Kosten im Manifest gesichert.

### 2.4 Offline-Durchsetzung & Subprocess-Sicherheit
- **Offline-Prüfung:** Hugging Face Cache-Auflösung prüft `HUGGINGFACE_HUB_CACHE` und `HF_HOME`. Ein nicht-leeres Snapshot-Verzeichnis reicht nicht aus; das Vorhandensein tatsächlicher Gewichtsdateien (`.safetensors`, `.gguf`, `.bin`) wird vor Prozessstart validiert.
- **Laufzeit-Isolation:** Der MFLUX-Subprocess wird mit `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` und `HF_HUB_DISABLE_TELEMETRY=1` gestartet, wodurch Downloads auf Runtime-Ebene blockiert werden.
- **Subprocess-Timeout:** Konfigurierbares Timeout (Standard: 300s). Bei Timeout wird `SIGTERM` gesendet, gefolgt von `SIGKILL` nach Gnadenfrist, und ein typisierter `timeout_error` persistiert.
- **Fehler-Sanitisierung:** Keine rohen Subprocess-Logauszüge oder Tracebacks in Fehlermeldungen.

---

## 3. Verifizierte Fähigkeiten-Matrix (Capability Matrix)

| Backend | Modell-Bezeichner | Text2Img | Reference-Edit | Max. Referenzen | Quantisierung | Dimensionen | Kosten |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`local` (MFLUX)** | `mflux-community/flux-3-image-klein-mflux-q8`<br>`mflux-community/flux-3-image-klein-mflux-q4` | Ja | Ja (`--image-paths`) | 10 | `q8`, `q4` | Vielfache von 16 | $0.00 (Lokal) |
| **`cloud` (BFL API)** | `flux-3-image-klein` | Ja | Ja (`images: [...]` Base64) | 10 | Keine (API) | Vielfache von 16 | 0.9 Credits ($0.009 USD) |

---

## 4. Reproduzierbare CLI-Befehle

### A. Lokale Referenz-Inferenz (MFLUX Q8)
```bash
uv run --locked --no-sync python -m objectloom.cli creative \
    --backend local \
    --reference data/references/my-cup.jpg \
    --prompt "Place the referenced product on a warm limestone pedestal in a minimalist editorial studio. Soft directional morning light, subtle natural contact shadows, neutral plaster background, refined product photography. Preserve the object's shape, proportions, glaze colors, surface texture and distinctive handmade details." \
    --quantization q8 \
    --width 768 \
    --height 1024 \
    --seed 42 \
    --steps 16 \
    --output-dir runs
```

### B. BFL Cloud Referenz-Inferenz
```bash
uv run --locked --no-sync python -m objectloom.cli creative \
    --backend cloud \
    --reference data/references/my-cup.jpg \
    --prompt "Place the referenced product on a warm limestone pedestal in a minimalist editorial studio. Soft directional morning light, subtle natural contact shadows, neutral plaster background, refined product photography. Preserve the object's shape, proportions, glaze colors, surface texture and distinctive handmade details." \
    --width 768 \
    --height 1024 \
    --seed 42 \
    --steps 16 \
    --output-dir runs
```

---

## 5. Messsemantik & Gemessene Ergebnisse der Live-Integrationsläufe

### 5.1 Präzise Messsemantik (Measurement Semantics)

Zur Vermeidung von Fehlinterpretationen unterscheidet Objectloom M2 strikt:
1. **Speicher:**
   - `peak_mlx_memory_gb`: Spitzenbelegung des Apple Silicon Unified Memory durch MLX/Metal.
   - `total_system_memory_gb`: Gesamtsystem-RAM (wird nicht spekulativ geschätzt, bleibt `null`).
2. **Kosten:**
   - `provider_credits`: Vom Provider ausgewiesene Inferenz-Credits (z. B. `0.9` bei BFL).
   - `direct_api_cost_usd`: Direkte Inferenzkosten (`$0.0090` bei BFL; `$0.00` bei MFLUX).
   - `economic_cost_usd`: Gesamtwirtschaftliche Kosten inklusive Hardware, Strom und Abschreibung (bei lokaler Inferenz ungemessen / `null`).
   - `reconciled_usd`: Durch Monatsrechnung abgeglichene Ist-Kosten (standardmäßig `null` vor Rechnungsabgleich).
3. **Laufzeiten:**
   - `provider_reported_duration_seconds`: Reine Inferenzdauer auf Provider-GPUs (`6.98s`).
   - `submission_seconds` / `polling_seconds` / `download_seconds`: Netzwerk- und Übertragungslatenzen.
   - `model_initialization_seconds`: Gemessene Modellladezeit (`9.98s`).
   - `local_process_overhead`: Subprozess- und I/O-Overhead (`0.19s`).

### 5.2 Lokaler Lauf (MFLUX Q8)
- **Run ID:** `20261219T172530725353Z-b738b699-creative`
- **Output:** `runs/20261219T172530725353Z-b738b699-creative/output.png`
- **Auflösung:** 768 × 1024 Pixel (RGB, PNG lossless)
- **Output SHA-256:** `c3d4023cffc09933ed069aa3ca9b6ece40637d2bcc7df86f29f739db96204711`
- **Modell:** `mflux-community/flux-3-image-klein-mflux-q8` (Base: `flux3-image-klein`)
- **Laufzeiten:**
  - Modell-Initialisierung: `9.98s`
  - Inferenz (16 Schritte): `80.56s`
  - Gesamt-Laufzeit (Wall Clock): `90.73s`
- **Peak MLX Memory:** `12.43 GB`
- **Direkte API-Kosten:** `$0.0000 USD` (Ökonomische Gesamtkosten: ungemessen / `null`)
- **Upsampling Policy:** `none`

### 5.3 BFL Cloud Lauf (`flux-3-image-klein`)
- **Run ID:** `20261219T173245916657Z-c42d0ae8-creative`
- **Output:** `runs/20261219T173245916657Z-c42d0ae8-creative/output.png`
- **Auflösung:** 768 × 1024 Pixel (RGB, PNG lossless)
- **Output SHA-256:** `3e1f734ccfce9eabed80c666d80fd97dc63895298d4ae06f1f169421e1d0e7bb`
- **BFL Request ID:** `[provider request id redacted]`
- **Laufzeiten:**
  - Submission: `3.13s`
  - Polling (11 Requests): `7.44s`
  - Download: `1.49s`
  - Provider Inferenzdauer: `6.98s`
  - Gesamt-Laufzeit (Wall Clock): `12.39s`
- **Provider Credits:** `0.9 Credits`
- **Direkte API-Kosten:** **$0.0090 USD**
- **Upsampling Policy:** `provider_automatic`
- **Provider Upsampled Prompt:**
  > *"Create a photograph of the referenced handmade ceramic teapot displayed on a warm beige limestone pedestal in a minimalist editorial studio, against a plain neutral plaster background. Preserve the teapot’s exact rounded body, compact proportions, broad turquoise handle curving upward at frame-left, short pointed coral-pink spout at frame-right, domed turquoise lid, and small cylindrical turquoise lid knob. Keep the original glaze colors and irregular horizontal bands: deep teal around the lower body, bright blue across the middle, pale aqua above, and a coral-pink band wrapping around the upper body and continuing onto the spout. Retain the fine gold-toned contour lines, scattered tiny speckles, small circular marks, and hand-painted red, green, and ochre floral motifs across the body, lid, handle, and spout. Preserve the slightly uneven rims, subtle glaze variation, pinprick marks, and other distinctive handmade surface details without smoothing or redesigning them. Soft directional morning light enters from frame-left, creating a gentle highlight across the lid and handle and a subtle natural contact shadow beneath the teapot. Keep the limestone surface lightly textured and the plaster wall unadorned, with no additional props or text."*

---

## 6. Qualitative Gegenüberstellung (5 Objectloom Dimensionen)

*Gegenüberstellung des Original-Referenzbildes (`my-cup.jpg` / Posner Keramik-Teekanne) mit den generativen Ergebnissen:*

| Dimension | Lokaler Lauf (MFLUX Q8) | BFL Cloud Lauf (`flux-3-image-klein`) |
| :--- | :--- | :--- |
| **1. Geometry Fidelity** | Grundproportionen, Tülle und Deckelknauf bleiben erkennbar erhalten; leichte Glättung der asymmetrischen handgedrehten Außenkontur. | Exzellente Erhaltung der Geometrie (Bauchung, Ausgusswinkel, Deckel und Henkelansatz stimmen präzise mit der Referenz überein). |
| **2. Color Fidelity** | Farbtonbereiche (Türkis, Koralle, Blau) sind stimmig; Farbübergänge wirken minimal diffuser als im Original. | Hohe Farbtreue der horizontalen Glasurbänder (Teal, Azurblau, Korallenband) mit feinen Farbnuancen. |
| **3. Texture Fidelity** | Seidenmatte Glasurtextur und Tonoberfläche gut abgebildet. | Realistische mikroskopische Glasurvariationen, Nadellöcher und Lichtreflexionen auf der Keramik. |
| **4. Detail Fidelity** | Feine Goldkonturlinien und gemalte Blütenmotive werden teilweise vereinfacht oder verschmolzen. | Detaillierte Wiedergabe der handgemalten Motive, feinen Goldkonturen und Sprenkelungen. |
| **5. Creative Adherence** | Sehr gute Umsetzung des Briefings: minimalistischer Sandstein-/Kalksteinsockel, weiches Morgenlicht, natürlicher Kontaktschatten. | Perfekte Umsetzung der Studioszene: strukturierter Kalksteinsockel, subtiler Kontaktschatten, neutraler Putzhintergrund. |

*Status:** Gemäß M2-Spezifikation bleibt `identity_review_status` auf `not_reviewed`. Der Creative Mode ersetzt keine manuelle Freigabe für rechtsverbindliche Markenidentitäten.

---

## 7. Verbleibende Risiken & Limitationen

1. **Single-Product Pilot Limitation:** Die M2-Pilotläufe wurden anhand eines einzelnen handgefertigten Keramikprodukts (`my-cup.jpg` Teekanne) validiert. Die Generalisierbarkeit auf andere Materialklassen (stark spiegelndes Glas, polierte Metalle, präzise Typografie/Verpackungsetiketten, artikulierte Objekte) ist noch nicht quantifiziert und Gegenstand von M3/M4.
2. **Nicht-Deterministische Natur:** Generative Inferenz variiert mit Prompt, Seed und Modellversion; exakter Pixelschutz wie in M1 (Fidelity Mode) ist bauartbedingt nicht gegeben.
3. **Konditionierungs-Diskrepanz:** BFL wendet serverseitiges automatisches Prompt-Upsampling an, während MFLUX den exakten Nutzerprompt verarbeitet.
4. **Hardwareanforderung:** MFLUX Q8 erfordert lokalen RAM-Peak von ~12.5 GB auf Apple Silicon (Dauer ca. 90s vs. 12s via Cloud).
5. **Rechtsverbindliche Produktidentität:** `identity_review_status` bleibt stets `not_reviewed`. Generative Ergebnisse erfordern vor kommerzieller Veröffentlichung eine manuelle Prüfung.
