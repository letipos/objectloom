from __future__ import annotations

from pathlib import Path

import pytest

from objectloom.contracts import (
    DEFAULT_CREATIVE_MODEL_CLOUD,
    DEFAULT_CREATIVE_MODEL_LOCAL,
    BackendCapabilities,
    CreativeBrief,
    CreativeRequest,
    InvalidInputError,
)


def test_creative_brief_compilation_deterministic():
    brief = CreativeBrief(
        scene="Minimalist studio scene",
        surface="warm limestone pedestal",
        lighting="soft directional morning light",
        composition="three-quarter elevated camera angle",
        mood="restrained earthy palette",
    )
    prompt = brief.compile_prompt()
    assert (
        prompt
        == "Minimalist studio scene. warm limestone pedestal. soft directional morning light. three-quarter elevated camera angle. restrained earthy palette."
    )


def test_creative_brief_partial_fields():
    brief = CreativeBrief(
        scene="Concrete pedestal.",
        lighting="Dramatic backlight",
    )
    assert brief.compile_prompt() == "Concrete pedestal. Dramatic backlight."


def test_creative_brief_raw_prompt_overrides_components():
    brief = CreativeBrief(
        scene="Ignored scene",
        raw_prompt="Direct handcrafted ceramic teapot photo",
    )
    assert brief.compile_prompt() == "Direct handcrafted ceramic teapot photo"


def test_creative_brief_empty_raises_invalid_input():
    brief = CreativeBrief()
    with pytest.raises(InvalidInputError, match="must specify at least one"):
        brief.compile_prompt()


def test_creative_request_reference_tuple_conversion():
    req = CreativeRequest(
        backend="local",
        output_dir=Path("runs"),
        brief=CreativeBrief(raw_prompt="test"),
        reference=Path("data/ref.png"),
    )
    assert req.references == (Path("data/ref.png"),)
    assert req.reference == Path("data/ref.png")


def test_creative_request_multiple_references():
    req = CreativeRequest(
        backend="local",
        output_dir=Path("runs"),
        brief=CreativeBrief(raw_prompt="test"),
        references=(Path("data/ref1.png"), Path("data/ref2.png")),
    )
    assert req.reference == Path("data/ref1.png")
    assert len(req.references) == 2


def test_creative_request_validation():
    brief = CreativeBrief(raw_prompt="test")
    with pytest.raises(InvalidInputError, match="seed"):
        CreativeRequest(backend="local", output_dir=Path("runs"), brief=brief, seed=-1)
    with pytest.raises(InvalidInputError, match="steps"):
        CreativeRequest(backend="local", output_dir=Path("runs"), brief=brief, steps=0)
    with pytest.raises(InvalidInputError, match="width and height"):
        CreativeRequest(backend="local", output_dir=Path("runs"), brief=brief, width=8)


def test_backend_capabilities_contracts():
    caps = BackendCapabilities(
        backend_name="bfl-api",
        supported_models=(DEFAULT_CREATIVE_MODEL_CLOUD,),
        default_model=DEFAULT_CREATIVE_MODEL_CLOUD,
        supports_reference_edit=True,
        max_reference_images=10,
    )
    assert caps.supports_text_to_image is True
    assert caps.supports_reference_edit is True
    assert caps.max_reference_images == 10

    local_caps = BackendCapabilities(
        backend_name="mflux-local",
        supported_models=(DEFAULT_CREATIVE_MODEL_LOCAL,),
        supports_reference_edit=True,
        max_reference_images=10,
        supported_quantizations=("q8", "q4", "bf16"),
    )
    assert local_caps.supports_reference_edit is True
    assert local_caps.max_reference_images == 10
