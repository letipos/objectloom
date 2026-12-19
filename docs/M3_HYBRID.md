# Objectloom Engine v0.3 — M3: Hybrid Mode

## 1. Übersicht & Zielsetzung

Meilenstein 3 (M3) führt den **Hybrid Mode** in Objectloom ein. Der Hybrid Mode kombiniert:
1. Die **generative Inferenz** (M2) zur automatischen Erstellung sauberer, unbesetzter Studioszenen (oder das Laden eines existierenden Hintergrundbildes).
2. Die **deterministische BiRefNet-Segmentierung** und **Alpha-Policy** (M1).
3. Eine neuartige, deterministische **Kontaktschatten-Synthese** (Contact Shadow Synthesis) an der Produkt-Standlinie.
4. Die **pixel-erhaltende Integer-Komposition** (M1) mit strikter Post-Save-Laufzeitverifikation.

**Kerninvariante:** Das Produkt selbst wird **nicht** generiert oder verändert. Seine opaken Original-RGB-Pixelwerte werden mathematisch exakt ($0$ Channel Error, $0$ Mismatching Pixels) auf die neue Studioszene übertragen.

---

## 2. Architektur & Wiederverwendungs-Map (Reuse Map)

```
src/objectloom/
├── backends/                  # M2: BFL Cloud & MFLUX Local Inferenz-Adapter
├── cli.py                     # M1, M2 & neu: M3 'hybrid' Subcommand
├── compose.py                 # M1: Pure Integer RGB/Alpha Composition & Alpha-Policy
├── contracts.py               # M1, M2 & neu: HybridRequest, HybridResult, ShadowParameters, SupportAnchor
├── creative_pipeline.py       # M2: Generative Inferenz für leere Studioszenen
├── hybrid_pipeline.py         # M3: Orchestrierung, Szenen-Kompilierung, Schatten-Anwendung & Verifikation
├── imaging.py                 # M1: EXIF-Normalisierung, sRGB-Konvertierung, fit_background
├── runstore.py                # M1: Atomare Run-Verzeichnisse, Hashing & Manifest-Persistenz
├── segmentation.py            # M1: BiRefNet Offline-Inferenz & CPU-Session
├── shadow.py                  # M3: Support-Anchor-Schätzung & deterministische Kontaktschatten-Synthese
└── verify.py                  # M1: Pixel-Invarianz-Prüfung (require_preserved)
```

---

## 3. Kontaktschatten-Synthese (Methodik & Annahmen)

### 3.1 Support-Anchor-Schätzung (`estimate_support_anchor`)
Aus der effektiven Produktmaske wird automatisch die Standlinie ermittelt:
- Ermittlung der maximalen vertikalen Ausdehnung $y_{max}$ (Unterkante des Produkts).
- Analyse der untersten 3 % der Produkthöhe (Basisscheibe), um die horizontale Kontaktbreite $w_{contact} = x_{max} - x_{min} + 1$ und den Mittelpunkt $x_{center}$ zu bestimmen.
- Für Sonderfälle kann der Support-Anchor über `--anchor-y`, `--anchor-x` und `--anchor-width` manuell übersteuert werden.

### 3.2 Schattenmodell & Blending
- **Geometrie:** Unterhalb des Kontaktankers wird eine horizontal gestreckte, vertikal flache Ellipse mit Radius $r_x = \max(4.0, (w_{contact} / 2) \cdot \text{spread})$ und $r_y = \max(2.0, r_x \cdot 0.25)$ erzeugt.
- **Weichzeichnung:** Deterministischer Gauß-Filter (`softness`), der die Ränder sanft ausklingen lässt.
- **Blending:** Der Schatten wird im linearen sRGB-Farbraum vor der Vordergrund-Komposition auf den Hintergrund gerendert:
  $$\text{bg\_shadowed} = \text{round}\Big(\text{bg} \cdot (1.0 - S) + \text{shadow\_color} \cdot S\Big)$$
  wobei $S \in [0.0, \text{opacity}]$.
- **Invarianz:** Da der opake Vordergrund ($\alpha = 255$) anschließend über $\text{bg\_shadowed}$ geblendet wird, bleiben alle opaken Produktpixel exakt unverändert.

*Hinweis:* Es handelt sich um eine deterministische Heuristik für lokale Kontaktschatten, nicht um volumetrisches Raytracing oder neuronale Relighting-Modelle.

---

## 4. Verifikation & Provenienz

Jeder Hybrid-Run persistiert folgende Artefakte:
- `reference.png`: Normalisiertes Produkt-Eingangsbild.
- `background.png`: Eingepasstes Hintergrundbild (geliefert oder generiert).
- `mask_raw.png`: Unbearbeitete BiRefNet-Segmentierungsmaske.
- `mask_effective.png`: Nach Alpha-Policy bereinigte Maske ($\alpha \ge 250 \to 255, \alpha \le 0 \to 0$).
- `shadow_mask.png`: 8-Bit Graustufenmaske des Kontaktschattens.
- `background_shadowed.png`: Hintergrund mit eingerechnetem Kontaktschatten.
- `output.png`: Verlustfreies Endprodukt.
- `manifest.json`: Vollständige Provenienz mit Hashes, Timings, Kosten und Verifikationsreport.

Die Post-Save-Verifikation prüft:
1. `opaque_pixels > 0`
2. `opaque_mismatch_pixels == 0`
3. `opaque_max_channel_error == 0`
4. `transparent_mismatch_pixels == 0` (geprüft gegen `background_shadowed`, nicht das unschattierte Original).

---

## 5. Exakt ausgeführte Pilot-Befehle & Provenienz

### Experiment A — Hybrid mit M1-Hintergrund & Kontaktschatten
```bash
uv run --locked --no-sync python -m objectloom.cli hybrid \
    --reference data/references/my-cup.jpg \
    --background runs/20261219T140927142548Z-pixel-preserving-composition/background.png \
    --shadow-opacity 0.45 \
    --shadow-offset-y 8 \
    --shadow-spread 0.85 \
    --shadow-softness 22.0 \
    --output-dir runs
```
*Run-ID:* `20261219T180832679279Z-3d5b4273-hybrid` | *Kosten:* $0.0000 USD (Hintergrund-Wiederverwendung).

### Experiment B — BFL Cloud Empty Studio Scene Generation (576×1024)
```bash
uv run --locked --no-sync python -m objectloom.cli creative \
    --backend cloud \
    --width 576 \
    --height 1024 \
    --seed 42 \
    --steps 16 \
    --prompt "Empty minimalist product display studio, solid concrete surface in foreground, soft natural daylight from left, clean neutral architectural studio background, eye-level product photography, elegant modern aesthetic, completely empty surface ready for a product to be placed on it, clean foreground with no objects, no cups, no teapots, no props, completely empty tabletop" \
    --output-dir runs
```
*Run-ID:* `20261219T180920217072Z-f8459e69-creative` | *Artefakt:* `output.png` (SHA-256: `6c8f485a...`) | *Kosten:* $0.0080 USD (0.8 BFL Credits).

### Experiment C1 (Ablation: Ohne Schatten)
```bash
uv run --locked --no-sync python -m objectloom.cli hybrid \
    --reference data/references/my-cup.jpg \
    --background runs/20261219T180920217072Z-f8459e69-creative/output.png \
    --no-shadow \
    --output-dir runs
```
*Run-ID:* `20261219T180935955024Z-935f3c4d-hybrid` | *Kosten:* $0.0000 USD.

### Experiment C2 (Ablation: Mit Kontaktschatten)
```bash
uv run --locked --no-sync python -m objectloom.cli hybrid \
    --reference data/references/my-cup.jpg \
    --background runs/20261219T180920217072Z-f8459e69-creative/output.png \
    --shadow-opacity 0.45 \
    --shadow-offset-y 8 \
    --shadow-spread 0.85 \
    --shadow-softness 22.0 \
    --output-dir runs
```
*Run-ID:* `20261219T180948835741Z-5f79b60e-hybrid` | *Kosten:* $0.0000 USD.

*Hinweis zur Generierungs-Pfad-Architektur:*
Im Live-Pilotlauf wurde die Szene separat über Creative Mode erzeugt und als Hintergrund in C1/C2 übergeben, um die exakte Wiederverwendbarkeit desselben Hintergrund-Artefakts für die deterministische Schatten-Ablation sicherzustellen. Der integrierte All-in-One-Generierungspfad (`hybrid --scene-prompt ...`) wird vollständig unterstützt und im Rahmen der Testsuite mit gemockten Backends validiert.

---

## 6. Verifizierte Pilot-Läufe & Unabhängige Verifikation

### 6.1 Unabhängige Artefakt- und Reproduktionsprüfung
- **Testsuite:** 196 / 196 Tests bestanden.
- **SHA-256 Checksummen:** Alle 23 Artefakt-Hashes der Pilotläufe wurden verifiziert.
- **Deterministische Reproduzierbarkeit:** Alle drei Hybrid-Kompositionen (Exp A, C1, C2) und Schatten-Artefakte wurden ohne Modell-Inferenz pixel-exakt reproduziert.
- **Invarianz:** Alle 461.525 opaken Produktpixel blieben in allen Hybrid-Ausgaben zu 100 % unverändert ($0$ Channel Error).

| Experiment | Run-ID | Typ / Hintergrund | Schatten | Opaque Mismatches | Max Channel Error | Kosten (USD) |
|---|---|---|---|---|---|---|
| **A** | `20261219T180832679279Z-3d5b4273-hybrid` | M1 Hintergrund (`3f70df77...`) | Ja (Opacity 0.45, Y+8) | **0** (461.525 px) | **0** | $0.0000 |
| **B** | `20261219T180920217072Z-f8459e69-creative` | BFL Cloud Empty Studio Scene ($576 \times 1024$) | N/A (Szene) | N/A | N/A | **$0.0080** |
| **C1** | `20261219T180935955024Z-935f3c4d-hybrid` | Generierte Szene aus Exp B (`6c8f485a...`) | Nein (`--no-shadow`) | **0** (461.525 px) | **0** | $0.0000 |
| **C2** | `20261219T180948835741Z-5f79b60e-hybrid` | Generierte Szene aus Exp B (`6c8f485a...`) | Ja (Opacity 0.45, Y+8) | **0** (461.525 px) | **0** | $0.0000 |

### 6.2 Detaillierte Schatten-Ablations-Metriken (Exp C1 vs. C2)
Der pixel-genaue Vergleich zwischen `output.png` aus Run C1 (ohne Schatten) und Run C2 (mit Kontaktschatten) ergab:
- **Veränderte Pixel insgesamt:** **32.507 Pixel** (1,42 % der Bildfläche).
- **Opake Produktpixel:** **0 Pixel verändert** (exakt $461.525$ / $461.525$ invariant).
- **Partielle Alpha-Pixel (Übergangskante):** **2.110 Pixel verändert**.
- **Transparente Hintergrund-Pixel:** **30.397 Pixel verändert** (reine Schattendämpfung unterhalb der Standlinie).

---

## 7. Erwartete Kosten (BFL Cloud Hintergrund)

- **Szenengenerierung:** BFL FLUX 3 Image Klein Text-to-Image (1024×1024 oder 768×1024):
  - **Provider Credits:** 0.9 Credits
  - **Erwartete Kosten:** **$0.0090 USD**
- **Segmentierung, Schattensynthese & Komposition:** Lokale CPU/Metal-Berechnung (**$0.00 USD**).
- **Gesamtkosten pro Hybrid-Run mit Cloud-Szene:** **$0.0090 USD**.
- **Gesamtkosten mit existierendem Hintergrund:** **$0.0000 USD**.

---

## 8. Bekannte Risiken & Limitationen

1. **Beleuchtungsinkonsistenz (Relighting):** Der Hybrid Mode schützt die Originalpixel exakt. Weicht die Beleuchtungsrichtung der generierten Szene stark von der Originalaufnahme ab, kann das Produkt visuell aufgesetzt wirken. Echtes Relighting erfordert andere Verträge (Fidelity vs. Generative Trade-off).
2. **Geometrische Bindung & Szenenausrichtung:** Die Position und Perspektive des Produkts auf der Arbeitsfläche ist durch die Originalaufnahme festgelegt. Das Prompt-Conditioning instruiert die Bildkomposition der generierten Szene, garantiert jedoch keine mathematisch exakte Fluchtpunkt-, Höhen- oder Tiefenschärfe-Übereinstimmung.
3. **Heuristisches Schattenmodell:** Die Kontaktschatten-Synthese ist eine deterministische geometrische Dämpfungsheuristik im linearen sRGB-Farbraum und modelliert keinen physikalisch exakten Lichttransport oder Raytracing.
4. **Komplexe Standflächen:** Die Standlinie wird konservativ heuristisch aus der Maskenunterkante geschätzt. Bei Objekten mit Beinen oder asymmetrischen Füßen empfiehlt sich die manuelle Übersteuerung via `--anchor-y`, `--anchor-x`, `--anchor-width`.
5. **Rechtsverbindliche Produktidentität:** `identity_review_status` verbleibt systemweit auf `not_reviewed`.
