# Objectloom Engine v0.4 — M4: Evaluation Engine

## 1. Executive Summary & Methodological Clarification

Die Objectloom Evaluation Engine (**M4**) bietet ein transparentes, reproduzierbares, multidimensionales Evaluierungs-Framework zur getrennten Erfassung von:
1. **Verifizierten mathematischen Invarianten** (bit-genaue RGB-Pixel-Gleichheit im opaken Vordergrund)
2. **Konsistenz-Kontrollen aus geteilten Engine-Masken** (zur Verifikation der Pipeline-Integrität)
3. **Explorativen Ähnlichkeitsmetriken** (Geometrie, CIEDE2000 Farbdifferenz $\Delta E_{00}$, Luminanz-Gradienten-RMS)
4. **Strukturierter menschlicher Identitätsbegutachtung** (1–5 Rubrik nach Expertenkriterien)

### Wichtiger methodischer Hinweis zur Korrektur früherer Zwischenberichte
Frühere vorläufige Teekannen-Auswertungen waren methodisch fehlerhaft und wurden **vollständig verworfen**:
- Dieselben Polygon- und Patch-Koordinaten wurden unzulässig für unterschiedliche generierte Creative-Kandidaten wiederverwendet, was zu Messfehlern und verzerrten Seitenverhältnissen führte.
- Frühere angebliche menschliche Bewertungen stammten nicht von menschlichen Gutachtern, sondern waren vorübergehend agentengenerierte Beobachtungen.
- Der Bounding-Box IoU von $1.0000$ bei Fidelity und Hybrid beruht auf der Wiederverwendung derselben Segmentierungsmaske für Referenz und Kandidat und stellt eine **interne Konsistenz-Kontrolle** dar, **keine** unabhängige Messung der Geometrietreue. Sie darf nicht als Rangfolgenkriterium gegenüber generativen Modi verwendet werden.

Die Engine prüft vorhandene Hash- und Dimensionsbindungen (`EvaluationAnnotation`). Historische Bindungen können unvollständig sein. Unbegutachtete Bewertungen werden als `NOT REVIEWED` geführt (`unacceptable_identity_change: null`), und Bildüberlagerungen (`diagnostic_overlay_*.png`) dokumentieren die exakten ROI-Begrenzungen.

---

## 2. Mathematische Definitionen & Metrik-Kategorien

### A. Verifizierte Pixel-Invarianten (`verified_invariant`)
Für Pixel-erhaltende Pipelines (**Fidelity Mode**, **Hybrid Mode Strict**) wird die exakte RGB-Gleichheit aller opaken Pixel ($\alpha = 255$) unabhängig nachgerechnet:
$$\text{Mismatch}_{\text{opaque}} = \sum_{p \in \mathcal{M}_{\alpha = 255}} [\mathbf{C}_{\text{ref}}(p) \neq \mathbf{C}_{\text{out}}(p)]$$
- **`pixel_preservation_invariant`:** $1.0$, wenn $\text{Mismatch}_{\text{opaque}} = 0$; sonst $0.0$.

### B. Geometrie-Metriken
- **`frame_iou`:** Unbeschnittener IoU im Bildkoordinatensystem. Nur anwendbar bei identischem Standpunkt und identischer Bildauflösung (`same_viewpoint=True`). Bei unterschiedlichen Blickwinkeln oder Dimensionen strikt `null` (`None`).
- **`bbox_isotropic_normalized_iou` (`bbox_normalized_iou`):** Zuschneiden auf die engste Bounding-Box, isotrope Skalierung unter Beibehaltung des 2D-Seitenverhältnisses und zentriertes Einbetten mit Null-Padding auf $256 \times 256$.
- **`bbox_anisotropic_normalized_iou`:** Anisotrope Skalierung auf $256 \times 256$ (entfernt 2D-Seitenverhältnisverzerrungen gezielt).
- **`relative_aspect_error`:**
  $$\text{Error}_{\text{aspect}} = \left| \frac{\text{AR}_{\text{cand}}}{\text{AR}_{\text{ref}}} - 1 \right|$$
  Nur bei identischem 3D-Kamerablickwinkel anwendbar; bei veränderten Blickwinkeln strikt `null`.

### C. Farb-Fidelity (`median_CIELAB_ciede2000`)
- Umrechnung sRGB $\to$ CIELAB D65 Weißpunkt nach Standard.
- Maskierte Extraktion annotierter Material-ROIs (z. B. `turquoise`, `blue`, `coral`).
- **Strikte Vordergrundprüfung:** Nur Pixel mit Maske $\ge 128$ werden berücksichtigt. Enthält ein Patch $< 50\%$ Vordergrund oder $< 16$ Pixel, wird die Region mit Status `rejected` abgewiesen und nicht in den Mittelwert eingerechnet.
- Berechnung der Farbdifferenz $\Delta E_{00}$ zwischen den Median-Lab-Vektoren nach Standard CIEDE2000.

### D. Textur-Proxy (`resampled_48x48_luminance_gradient_rms`)
- Resampling auf Standard-Gitter $48 \times 48$ zur Beseitigung von Pixel-Raster-Größenunterschieden.
- *Hinweis:* Dies beseitigt Raster-Bias, erzeugt jedoch keine optische Auflösungs-Invarianz.
- Berechnung des Root-Mean-Square der räumlichen Luminanz-Gradienten:
  $$\text{RMS}_{\text{grad}} = \sqrt{\frac{1}{N} \sum (\Delta_x L^{*2} + \Delta_y L^{*2})}$$

### E. Strukturierte menschliche Identitätsbegutachtung (1–5 Rubrik)
Erfassung der 1–5 Rubrik für:
- **Geometry Fidelity (1–5)**
- **Color Fidelity (1–5)**
- **Texture Fidelity (1–5)**
- **Distinctive Details Fidelity (1–5)**
- **Creative Brief Adherence (1–5)**
- **Photorealism (1–5)** (sekundäre Dimension)
- **`unacceptable_identity_change`:** `null` (nicht begutachtet), `false` (bestanden), `true` (fehlgeschlagen; erfordert `identity_failure_reason`).

---

## 3. Offizielle Evaluierungsergebnisse der Teekannen-Läufe

Die Ergebnisse wurden direkt aus den atomaren Evaluierungs-Manifesten generiert (Referenz: `data/references/my-cup.jpg`, SHA-256: `14e60988...`):

| Inferenz-Lauf & Modus | Verifizierte Invariante | Opaque RGB Mismatches | Frame IoU (Status) | Bbox Iso IoU | Rel. Aspect Error | $\Delta E_{00}$ Türkis | $\Delta E_{00}$ Koralle | Mean Texture Error | Human Review |
|---|---|---|---|---|---|---|---|---|---|
| **M1 Fidelity** (`7f082071`) | **1.0 (Erfüllt)** | **0 px** | 1.0000 (`shared_mask_control`) | 1.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | `NOT REVIEWED` |
| **M2 Creative Local Q8** (`b738b699`) | `null` (N/A) | — | `null` (`differing_viewpoint`) | `null` | `null` | 16.7555 | 5.6289 | 1.1145 | `NOT REVIEWED` |
| **M2 Creative BFL Cloud** (`c42d0ae8`) | `null` (N/A) | — | `null` (`differing_viewpoint`) | `null` | `null` | 5.5709 | 20.4774 | 0.5201 | `NOT REVIEWED` |
| **M3 Hybrid A** (`3d5b4273`) | **1.0 (Erfüllt)** | **0 px** | 1.0000 (`shared_mask_control`) | 1.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | `NOT REVIEWED` |
| **M3 Hybrid C1** (`935f3c4d`) | **1.0 (Erfüllt)** | **0 px** | 1.0000 (`shared_mask_control`) | 1.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | `NOT REVIEWED` |
| **M3 Hybrid C2** (`5f79b60e`) | **1.0 (Erfüllt)** | **0 px** | 1.0000 (`shared_mask_control`) | 1.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | `NOT REVIEWED` |

---

### Reproduktion und historische Bindungen

Die sechs finalen Evaluierungen (`bfcad43f`, `70424d8d`, `834e2236`, `32e203c6`, `e55e681a`, `29d30e1b`) wurden aus den gespeicherten Bildern erneut berechnet. Für die Farbspalten gelten `delta_e00_turquoise` und `delta_e00_coral`. Die Creative-Patches sind Entwürfe. Der Fixansicht-Datensatz enthält freigegebene Patches, Referenz-Hash und Bildgrößen, aber keinen Kandidaten-Hash in der Annotation. Der Kandidaten-Hash der Evaluierung ist separat gespeichert. Sieben ältere Manifeste derselben Schemaversion enthalten keine explizite Review-Provenienz und keine diagnostischen Overlays.

Bei den vier Kompositen beschreibt der gespeicherte Metriktext die Schwelle als `alpha >= 250`. Die aktuelle Verifikation prüft die effektive Maske mit `alpha == 255`. Bei der verwendeten Alpha-Policy wird Roh-Alpha ab 250 auf 255 gesetzt. Die vier Wiederholungen ergaben jeweils 461.525 opake Pixel mit null RGB-Abweichungen.

## 4. CLI Schnittstelle

### Evaluierung eines Inferenz-Laufs
```bash
python -m objectloom.cli evaluate \
  --reference data/references/my-cup.jpg \
  --candidate-run runs/20261219T180832679279Z-3d5b4273-hybrid \
  --annotations data/annotations/teapot_fixed_viewpoint.json \
  --output-dir runs
```

### Export von leeren Review-Templates
```bash
python -m objectloom.cli evaluate --export-template review
```

---

## 5. Verifikation & Test-Suite

```bash
$ uv lock --check
$ uv run --locked --no-sync pytest
============================= 232 passed in 1.48s ==============================

$ uv run --locked --no-sync ruff check src tests
All checks passed!

$ uv run --locked --no-sync ruff format --check src tests
48 files already formatted
```
