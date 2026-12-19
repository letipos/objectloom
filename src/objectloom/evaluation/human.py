"""Human review schema, loader and template exporter for identity evaluation (M4)."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from objectloom.contracts import InvalidInputError
from objectloom.evaluation.contracts import HumanReview
from objectloom.runstore import utc_now


def load_human_review(path: Path | str | None) -> HumanReview | None:
    """Load human review record from JSON or CSV file."""
    if path is None:
        return None

    p = Path(path).resolve()
    if not p.is_file():
        raise InvalidInputError(f"Human review file '{p.name}' does not exist")

    text = p.read_text(encoding="utf-8")

    if p.suffix.lower() == ".json":
        try:
            data = json.loads(text)
        except Exception as exc:
            raise InvalidInputError(
                f"Malformed human review JSON in '{p.name}'"
            ) from exc

        unacc_raw = data.get("unacceptable_identity_change")
        unacc: bool | None = None
        if unacc_raw is not None:
            if isinstance(unacc_raw, bool):
                unacc = unacc_raw
            elif str(unacc_raw).strip().lower() in ("true", "1", "yes"):
                unacc = True
            elif str(unacc_raw).strip().lower() in ("false", "0", "no"):
                unacc = False

        return HumanReview(
            rater_id=str(data.get("rater_id", "unassigned")),
            timestamp_utc=str(data.get("timestamp_utc", utc_now().isoformat())),
            review_type=str(data.get("review_type", "unreviewed")),
            candidate_sha256=data.get("candidate_sha256"),
            candidate_run_id=data.get("candidate_run_id"),
            geometry=data.get("geometry"),
            color=data.get("color") or data.get("material_color"),
            texture=data.get("texture"),
            distinctive_details=data.get("distinctive_details"),
            creative_adherence=data.get("creative_adherence")
            or data.get("brief_adherence"),
            photorealism=data.get("photorealism") or data.get("realism"),
            unacceptable_identity_change=unacc,
            identity_failure_reason=str(data.get("identity_failure_reason", "")),
            feature_ratings=data.get("feature_ratings", {}),
            notes=str(data.get("notes", "")),
        )

    if p.suffix.lower() == ".csv":
        try:
            reader = csv.DictReader(text.splitlines())
            rows = list(reader)
            if not rows:
                raise InvalidInputError(f"Empty human review CSV in '{p.name}'")
            row = rows[0]
        except Exception as exc:
            raise InvalidInputError(
                f"Malformed human review CSV in '{p.name}'"
            ) from exc

        def _parse_score(val: Any) -> int | None:
            if val is None or str(val).strip() in ("", "None", "null", "N/A", "nan"):
                return None
            try:
                score = int(float(val))
                return score if 1 <= score <= 5 else None
            except ValueError:
                return None

        unacc_val = row.get("unacceptable_identity_change")
        unacc_csv: bool | None = None
        if unacc_val is not None and str(unacc_val).strip() not in (
            "",
            "None",
            "null",
            "N/A",
            "nan",
        ):
            unacc_csv = str(unacc_val).strip().lower() in ("true", "1", "yes")

        return HumanReview(
            rater_id=row.get("rater_id", "unassigned"),
            timestamp_utc=utc_now().isoformat(),
            review_type=row.get("review_type", "unreviewed"),
            candidate_sha256=row.get("candidate_sha256"),
            candidate_run_id=row.get("candidate_run_id"),
            geometry=_parse_score(row.get("geometry")),
            color=_parse_score(row.get("color") or row.get("material_color")),
            texture=_parse_score(row.get("texture")),
            distinctive_details=_parse_score(row.get("distinctive_details")),
            creative_adherence=_parse_score(
                row.get("brief_adherence") or row.get("creative_adherence")
            ),
            photorealism=_parse_score(row.get("realism") or row.get("photorealism")),
            unacceptable_identity_change=unacc_csv,
            identity_failure_reason=row.get("identity_failure_reason", ""),
            notes=row.get("notes", ""),
        )

    raise InvalidInputError(
        f"Unsupported human review format '{p.suffix}'; use .json or .csv"
    )


def export_default_review_template(
    product_id: str = "pottery-posner-teapot",
    rater_id: str = "unassigned",
) -> dict[str, Any]:
    """Generate a clean unrated human review JSON template."""
    return {
        "product_id": product_id,
        "rater_id": rater_id,
        "review_type": "unreviewed",
        "candidate_sha256": None,
        "candidate_run_id": None,
        "timestamp_utc": utc_now().isoformat(),
        "geometry": None,  # 1..5: 1=failure, 2=major discrepancy, 3=material deviation, 4=minor discrepancy, 5=no visible discrepancy
        "color": None,  # 1..5: glaze hue, chroma and relative relationships
        "texture": None,  # 1..5: surface finish, roughness, irregularities
        "distinctive_details": None,  # 1..5: painted motifs, bands, contour markings
        "creative_adherence": None,  # 1..5: requested scene, lighting, placement
        "photorealism": None,  # 1..5: secondary dimension (lighting, contact, artifacts)
        "unacceptable_identity_change": None,  # null=not reviewed, false=no unacceptable change, true=unacceptable change observed
        "identity_failure_reason": "",
        "feature_ratings": {
            "lid and knob": {"status": "unreviewed", "evidence": ""},
            "handle": {"status": "unreviewed", "evidence": ""},
            "spout": {"status": "unreviewed", "evidence": ""},
            "coral band": {"status": "unreviewed", "evidence": ""},
            "gold line": {"status": "unreviewed", "evidence": ""},
            "painted motifs": {"status": "unreviewed", "evidence": ""},
            "blue glaze": {"status": "unreviewed", "evidence": ""},
        },
        "notes": "",
    }
