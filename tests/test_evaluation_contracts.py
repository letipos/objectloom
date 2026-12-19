from __future__ import annotations

from pathlib import Path

import pytest

from objectloom.contracts import InvalidInputError
from objectloom.evaluation.contracts import (
    EvaluationRequest,
    HumanReview,
    MetricResult,
)


def test_metric_result_as_dict():
    m = MetricResult(
        name="frame_iou",
        value=0.92,
        unit=None,
        definition="Silhouette IoU in frame space",
        method="frame_space_intersection_over_union",
        applicability="Comparable viewpoints",
        annotation_status="verified_engine_artifact",
        limitations="Viewpoint sensitive",
        details={"extra": 123},
    )
    d = m.as_dict()
    assert d["name"] == "frame_iou"
    assert d["value"] == 0.92
    assert d["unit"] is None
    assert d["details"] == {"extra": 123}


def test_metric_result_null_representation():
    m = MetricResult(
        name="frame_iou",
        value=None,
        unit=None,
        definition="Silhouette IoU",
        method="frame_space_intersection_over_union",
        applicability="Comparable viewpoints",
        annotation_status="missing",
        limitations="Different camera viewpoints prevent direct frame comparison",
    )
    d = m.as_dict()
    assert d["value"] is None
    assert d["limitations"] is not None


def test_human_review_validation():
    hr = HumanReview(
        rater_id="test_rater",
        timestamp_utc="2026-12-19T18:00:00Z",
        geometry=5,
        color=4,
        texture=4,
        distinctive_details=5,
        creative_adherence=5,
        photorealism=4,
        unacceptable_identity_change=False,
        notes="High quality output",
    )
    d = hr.as_dict()
    assert d["geometry"] == 5
    assert d["unacceptable_identity_change"] is False

    with pytest.raises(InvalidInputError, match="Human review score"):
        HumanReview(
            rater_id="rater",
            timestamp_utc="2026-12-19T18:00:00Z",
            geometry=6,  # Invalid: > 5
        )

    with pytest.raises(InvalidInputError, match="Human review score"):
        HumanReview(
            rater_id="rater",
            timestamp_utc="2026-12-19T18:00:00Z",
            color=0,  # Invalid: < 1
        )

    # Critical failure reason required when unacceptable_identity_change is True
    with pytest.raises(InvalidInputError, match="identity_failure_reason is required"):
        HumanReview(
            rater_id="rater",
            timestamp_utc="2026-12-19T18:00:00Z",
            unacceptable_identity_change=True,
            identity_failure_reason="",
        )

    # Valid failure review with reason
    hr_failed = HumanReview(
        rater_id="rater",
        timestamp_utc="2026-12-19T18:00:00Z",
        unacceptable_identity_change=True,
        identity_failure_reason="Spout deformed and handle geometry distorted",
    )
    assert hr_failed.unacceptable_identity_change is True
    assert (
        hr_failed.identity_failure_reason
        == "Spout deformed and handle geometry distorted"
    )

    # Null review state is valid (unreviewed)
    hr_null = HumanReview(
        rater_id="unassigned",
        timestamp_utc="2026-12-19T18:00:00Z",
        unacceptable_identity_change=None,
    )
    assert hr_null.unacceptable_identity_change is None


def test_evaluation_request_validation():
    req = EvaluationRequest(
        reference=Path("data/ref.png"),
        candidate_run=Path("runs/test-run"),
        output_dir=Path("runs"),
    )
    assert req.reference == Path("data/ref.png")

    with pytest.raises(InvalidInputError, match="must specify a candidate run"):
        EvaluationRequest(
            reference=Path("data/ref.png"),
            candidate_run=Path(""),
            output_dir=Path("runs"),
        )
