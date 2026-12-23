# M6 Retained Failure Cases

These failure classes remain documented limitations of deterministic preservation and
generative evaluation. They are not automatically detected or scored by Studio.

1. **Segmentation contamination.** A segmentation mask can include background material
   (for example a leaf beside a vessel), so exact pixel preservation faithfully preserves
   the wrong pixels. Zero protected-region RGB mismatch is therefore not proof of correct
   segmentation or product identity. See the public Pottery Posner case study,
   “Failure 1 — P03 mask includes a background leaf”.
2. **Generative feature/object duplication outside the protected region.** A masked edit
   can add or duplicate product features outside the protected region while preserving
   the protected region exactly. Outside-mask semantic checks are not implemented; human
   whole-image review is required. See the case study “Failure 2 — P02 masked edit adds
   features outside protected region”.
3. **Empty-scene contamination (FC-01).** A text-only scene generation can render an
   unwanted product-like object into a supposed empty scene; deterministic composition
   can then place the real product in front of an occupied background while still
   passing exact opaque preservation. The M6 scene-only contract reduces prompt
   contamination risk but cannot guarantee an empty generated scene. See
   `docs/M6.1.3_FAILURE_CASES.md`.

Human identity review is scoped and explicit; it is not commercial publication approval,
and no calibrated aggregate identity score exists.
