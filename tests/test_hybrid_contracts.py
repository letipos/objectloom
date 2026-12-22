from __future__ import annotations

from pathlib import Path

import pytest

from objectloom.contracts import (
    CreativeBrief,
    HybridRequest,
    InvalidInputError,
    SceneOnlyBrief,
    ShadowParameters,
    SupportAnchor,
)
from objectloom.hybrid_pipeline import compile_empty_scene_prompt


def test_shadow_parameters_validation():
    params = ShadowParameters(
        enabled=True, opacity=0.7, offset_x=2, offset_y=10, spread=0.9, softness=20.0
    )
    assert params.opacity == 0.7
    assert params.offset_x == 2
    assert params.offset_y == 10
    assert params.spread == 0.9
    assert params.softness == 20.0

    d = params.as_dict()
    assert d["enabled"] is True
    assert d["opacity"] == 0.7
    assert d["color"] == [0, 0, 0]

    with pytest.raises(InvalidInputError, match="opacity"):
        ShadowParameters(opacity=1.5)

    with pytest.raises(InvalidInputError, match="spread"):
        ShadowParameters(spread=0.0)

    with pytest.raises(InvalidInputError, match="softness"):
        ShadowParameters(softness=-1.0)

    with pytest.raises(InvalidInputError, match="finite"):
        ShadowParameters(opacity=float("nan"))

    with pytest.raises(InvalidInputError, match="finite"):
        ShadowParameters(spread=float("inf"))

    with pytest.raises(InvalidInputError, match="blending space"):
        ShadowParameters(blending_space="non_linear_gamma")

    with pytest.raises(InvalidInputError, match="color"):
        ShadowParameters(color=(0, 0, 300))


def test_support_anchor_contract():
    anchor = SupportAnchor(y=100, x=50, width=40, estimated_automatically=True)
    assert anchor.y == 100
    assert anchor.x == 50
    assert anchor.width == 40
    assert anchor.estimated_automatically is True

    d = anchor.as_dict()
    assert d == {
        "y": 100,
        "x": 50,
        "width": 40,
        "estimated_automatically": True,
    }

    with pytest.raises(InvalidInputError, match="finite"):
        SupportAnchor(y=float("nan"), x=10, width=20)

    with pytest.raises(InvalidInputError, match="non-negative"):
        SupportAnchor(y=-1, x=10, width=20)

    with pytest.raises(InvalidInputError, match="strictly positive"):
        SupportAnchor(y=10, x=10, width=0)


def test_hybrid_request_rejects_both_supplied_and_generated_background():
    with pytest.raises(
        InvalidInputError, match="both a supplied background and a scene"
    ):
        HybridRequest(
            reference=Path("ref.png"),
            output_dir=Path("runs"),
            background=Path("bg.png"),
            scene_prompt="A studio pedestal",
        )


def test_hybrid_request_rejects_missing_background_source():
    with pytest.raises(InvalidInputError, match="exactly one background source"):
        HybridRequest(
            reference=Path("ref.png"),
            output_dir=Path("runs"),
        )


def test_hybrid_request_accepts_supplied_background():
    req = HybridRequest(
        reference=Path("ref.png"),
        output_dir=Path("runs"),
        background=Path("bg.png"),
    )
    assert req.background == Path("bg.png")
    assert req.scene_prompt is None


def test_hybrid_request_accepts_scene_prompt():
    req = HybridRequest(
        reference=Path("ref.png"),
        output_dir=Path("runs"),
        scene_prompt="Empty limestone pedestal",
        backend="cloud",
    )
    assert req.scene_prompt == "Empty limestone pedestal"
    assert req.backend == "cloud"


def test_hybrid_request_accepts_scene_brief():
    brief = CreativeBrief(scene="Editorial studio", surface="limestone")
    req = HybridRequest(
        reference=Path("ref.png"),
        output_dir=Path("runs"),
        scene_brief=brief,
    )
    assert req.scene_brief == brief
    assert req.backend == "cloud"


def test_compile_empty_scene_prompt():
    prompt_str = compile_empty_scene_prompt(
        "warm sandstone pedestal in soft morning light"
    )
    assert "Photorealistic empty photography studio set" in prompt_str
    assert "warm sandstone pedestal in soft morning light" in prompt_str
    assert "handmade object" not in prompt_str
    assert "glaze" not in prompt_str
    assert "no products" not in prompt_str

    brief = SceneOnlyBrief(
        scene="Clean studio", surface="limestone block", lighting="soft daylight"
    )
    anchor = SupportAnchor(y=750, x=500, width=300)
    prompt_brief = compile_empty_scene_prompt(
        brief, anchor=anchor, canvas_size=(1000, 1000)
    )
    assert "Clean studio. limestone block. soft daylight." in prompt_brief
    assert "lower third" in prompt_brief
    assert "centred" in prompt_brief
    assert "unoccupied open area" in prompt_brief

    with pytest.raises(InvalidInputError, match="cannot be empty"):
        compile_empty_scene_prompt("   ")

    with pytest.raises(InvalidInputError, match="Legacy CreativeBrief"):
        compile_empty_scene_prompt(
            CreativeBrief(scene="Editorial studio photograph of a ceramic object")
        )
