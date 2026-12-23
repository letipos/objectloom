"""Versioned reusable photography scene presets and method compatibility.

These prompts are public, product-agnostic translations of the exploratory
case-study art directions. They contain no private product details, paths or
media. Scene-guided reference conditioning is explicitly not exposed in M6.1
because the current engine has no distinct compatible-scene-reference contract;
scene-locked reuse is available through supplied/archived background artifacts.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote

from objectloom.contracts import (
    FLUX31_QUALITY_MODEL_CLOUD,
    CreativeBrief,
    InvalidInputError,
    SceneOnlyBrief,
)

from .capabilities import (
    flux31_cloud_pricing,
    local_runtime_status,
    studio_capabilities,
)
from .models import (
    BriefInput,
    GeneratedSceneProvenance,
    MethodOption,
    SceneModeSupport,
    SceneOnlyPromptInput,
    ScenePreset,
)

SCENE_LIBRARY_FILENAME = "scene-library.json"
SCENE_LIBRARY_SCHEMA = "objectloom.scene_library.assets.v1"
_SAFE_COMPONENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,199}")
_GENERATED_PREVIEW_NOTE = (
    "Generated empty-scene photograph for scene direction. Style-consistent "
    "prompts do not reproduce this exact background; scene-locked mode reuses "
    "the exact artifact."
)


def load_scene_library(
    state_root: Path | None, runs_root: Path
) -> dict[str, dict[str, Any]]:
    """Read the private generated scene-library registry if one is installed.

    Generated scene photographs live outside the public repository in the
    private Studio runtime. When the registry is absent (fresh install, tests,
    fixture mode) the procedural illustration fallbacks remain active. Every
    entry is verified against an existing local non-symlinked run artifact.
    """
    if state_root is None:
        return {}
    manifest_path = Path(state_root) / SCENE_LIBRARY_FILENAME
    if manifest_path.is_symlink() or not manifest_path.is_file():
        return {}
    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    if not isinstance(raw, dict) or raw.get("schema") != SCENE_LIBRARY_SCHEMA:
        return {}
    entries = raw.get("scenes")
    if not isinstance(entries, dict):
        return {}
    verified: dict[str, dict[str, Any]] = {}
    for scene_id, entry in entries.items():
        if not isinstance(scene_id, str) or not isinstance(entry, dict):
            continue
        run_id = entry.get("run_id")
        artifact_key = entry.get("artifact_key", "output")
        if not isinstance(run_id, str) or not _SAFE_COMPONENT.fullmatch(run_id):
            continue
        if not isinstance(artifact_key, str) or not _SAFE_COMPONENT.fullmatch(
            artifact_key
        ):
            continue
        run_dir = runs_root / run_id
        artifact = run_dir / f"{artifact_key}.png"
        manifest_path = run_dir / "manifest.json"
        if (
            run_dir.is_symlink()
            or not run_dir.is_dir()
            or artifact.is_symlink()
            or not artifact.is_file()
            or manifest_path.is_symlink()
            or not manifest_path.is_file()
        ):
            continue
        try:
            run_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            continue
        if (
            not isinstance(run_manifest, dict)
            or run_manifest.get("kind") != "creative"
            or run_manifest.get("technical_status") != "succeeded"
        ):
            continue
        inputs = run_manifest.get("inputs") or {}
        if not isinstance(inputs, dict):
            continue
        if inputs.get("reference") or inputs.get("references"):
            continue
        run_artifacts = run_manifest.get("artifacts") or {}
        if not isinstance(run_artifacts, dict):
            continue
        artifact_meta = run_artifacts.get(artifact_key)
        if (
            not isinstance(artifact_meta, dict)
            or artifact_meta.get("path") != f"{artifact_key}.png"
        ):
            continue
        generation = entry.get("generation")
        verified[scene_id] = {
            "run_id": run_id,
            "artifact_key": artifact_key,
            "generation": generation if isinstance(generation, dict) else {},
        }
    return verified


SCENE_MODE_LABELS = {
    "style_consistent": "Style-consistent",
    "scene_guided": "Scene-guided",
    "scene_locked": "Scene-locked",
}

SCENE_GUIDED_REASON = (
    "Unavailable in this preview: there is no distinct compatible scene-reference "
    "conditioning contract in the current engine."
)
SCENE_LOCKED_REASON = (
    "Reuses an exact supplied or archived background artifact through Hybrid or "
    "Fidelity composition. No private campaign media is bundled."
)


def _modes() -> list[SceneModeSupport]:
    return [
        SceneModeSupport(
            mode="style_consistent",
            label=SCENE_MODE_LABELS["style_consistent"],
            supported=True,
            reason="Uses the shared versioned scene prompt; generative backends may vary scene geometry.",
        ),
        SceneModeSupport(
            mode="scene_guided",
            label=SCENE_MODE_LABELS["scene_guided"],
            supported=False,
            reason=SCENE_GUIDED_REASON,
        ),
        SceneModeSupport(
            mode="scene_locked",
            label=SCENE_MODE_LABELS["scene_locked"],
            supported=True,
            reason=SCENE_LOCKED_REASON,
        ),
    ]


def _compile(prompt: BriefInput) -> str:
    try:
        return CreativeBrief(
            scene=prompt.scene,
            surface=prompt.surface,
            lighting=prompt.lighting,
            composition=prompt.composition,
            mood=prompt.mood,
            raw_prompt=prompt.raw_prompt,
        ).compile_prompt()
    except InvalidInputError:
        return ""


def _compile_scene_only(prompt: SceneOnlyPromptInput) -> str:
    try:
        return SceneOnlyBrief(
            scene=prompt.scene,
            surface=prompt.surface,
            lighting=prompt.lighting,
            composition=prompt.composition,
            mood=prompt.mood,
            raw_prompt=prompt.raw_prompt,
        ).compile_prompt()
    except InvalidInputError:
        return ""


# Exact owner-requested V3.1 prompts. They are stored verbatim as raw prompts so
# compilation preserves the paragraph breaks and wording exactly.
_QUIET_CRAFT_V31_CREATIVE_PROMPT = (
    "Create an authentic product photograph of the referenced handmade object "
    "for a small independent studio. Place the object on a continuous, gently "
    "curved, warm ivory natural cotton canvas backdrop extending seamlessly "
    "from beneath the object into the background, with no visible horizon "
    "line, tabletop edge or wall junction. The canvas should be smoothly "
    "stretched, with a fine, subtle woven texture and gentle organic tonal "
    "variations. Avoid prominent wrinkles, creases, coarse fabric texture or "
    "visible folds. The background should remain understated and visually "
    "calm.\n\n"
    "Illuminate the scene with warm, directional natural sunlight from the "
    "upper left, creating a distinct, realistically defined cast shadow "
    "extending towards the lower right, natural contact shadows and gentle "
    "highlights on the glazed surfaces. Use moderately pronounced contrast "
    "while preserving detail in both highlights and shadows; avoid harsh "
    "artificial lighting effects.\n\n"
    "Use a balanced portrait composition with sufficient negative space around "
    "the entire object and keep the whole object sharply in focus with natural "
    "photographic perspective and accurate colours. Warm, tactile, quiet, "
    "intimate and believable; preserve the referenced object's proportions, "
    "geometry, glaze, patterns, metallic components where applicable, surface "
    "texture and handmade imperfections; avoid props, additional objects, "
    "pedestals, decorative fabrics, exaggerated saturation, artificial glow, "
    "heavy background blur or synthetic 3D-render aesthetics."
)

_QUIET_CRAFT_V31_SCENE_ONLY_PROMPT = (
    "Photorealistic interior photograph of an empty photography studio set. A "
    "continuous, gently curved, warm ivory natural cotton canvas backdrop "
    "extends seamlessly from the bare foreground floor into the background, "
    "with no visible horizon line, tabletop edge or wall junction. The canvas "
    "is smoothly stretched, with a fine, subtle woven texture and gentle "
    "organic tonal variations. Avoid prominent wrinkles, creases, coarse "
    "fabric texture or visible folds.\n\n"
    "Warm, directional natural sunlight enters from the upper left, creating "
    "gentle directional illumination, natural tonal gradients and moderately "
    "pronounced contrast while retaining detail in highlights and shadows. "
    "The atmosphere is warm, tactile, quiet and believable, with realistic "
    "photographic perspective and restrained editorial styling.\n\n"
    "Keep the centre and lower portion of the scene completely clear and "
    "unoccupied. The backdrop and foreground must remain empty, with no "
    "products, ceramics, vessels, props, furniture, pedestals, decorative "
    "objects or text. Do not introduce isolated cast shadows from nonexistent "
    "foreground objects."
)


# Verified product-free scene-only prompts used for the M6.1.3 generated
# scene-library photographs. They describe only the empty environment, surface,
# light, composition and mood; no product, glaze or preservation language.
_SCENE_ONLY_PROMPTS: dict[str, dict[str, str]] = {
    "quiet-craft-natural-canvas-v3-1": {
        "raw_prompt": _QUIET_CRAFT_V31_SCENE_ONLY_PROMPT,
    },
    "quiet-craft-natural-canvas-v2": {
        "scene": "Photorealistic interior photograph of an empty photography studio set.",
        "surface": (
            "A continuous, gently curved warm off-white natural cotton canvas "
            "backdrop sweeps seamlessly from the bare foreground floor up into "
            "the background with no visible horizon line, tabletop edge, wall "
            "junction or fabric fold; fine natural woven cotton texture and "
            "subtle matte weave detail."
        ),
        "lighting": (
            "Soft natural window light enters from the upper left, creating very "
            "subtle diffuse light and shadow variation across the canvas weave, "
            "realistic soft shadow falloff and restrained contrast; no harsh "
            "sunlight patterns, dramatic shadows or artificial lighting effects."
        ),
        "composition": (
            "Balanced horizontal composition with generous quiet open negative "
            "space in the centre and lower third, the entire sweep completely "
            "clear and unoccupied, sharp natural focus throughout, accurate warm "
            "colours and natural photographic perspective."
        ),
        "mood": (
            "Warm, quiet, intimate and believable; rich tactile fabric detail, "
            "medium-format editorial photography realism, completely vacant empty "
            "studio set with nothing on the backdrop."
        ),
    },
    "quiet-gallery": {
        "scene": (
            "Photorealistic architectural interior photograph of an empty quiet "
            "gallery space."
        ),
        "surface": (
            "A warm limestone floor slab with subtle natural texture and a soft "
            "matte finish sits beneath a pale ivory plaster wall, minimal refined "
            "architecture with clean subtle edges and tactile stone grain and "
            "plaster detail."
        ),
        "lighting": (
            "Diffused directional daylight washes across the wall and limestone, "
            "creating gentle natural tonal variation, delicate gradients and "
            "restrained soft shadow falloff."
        ),
        "composition": (
            "Refined minimalist composition with generous open negative space and "
            "an uninterrupted empty limestone surface across the lower third, "
            "completely vacant and unoccupied, full sharp focus and natural "
            "perspective."
        ),
        "mood": (
            "Understated, calm and believable; sophisticated editorial "
            "photography, medium-format camera realism, tactile natural materials, "
            "completely empty space with nothing in the room."
        ),
    },
    "mediterranean-minimal": {
        "scene": (
            "Photorealistic interior photograph of an empty calm Mediterranean studio."
        ),
        "surface": (
            "A pale matte limestone surface in the foreground meets a quiet ivory "
            "lime-plaster wall behind it, hand-troweled chalky plaster with "
            "subtle organic texture and restrained warm-neutral tonal separation, "
            "subtle natural imperfections in the stone and plaster."
        ),
        "lighting": (
            "Soft natural daylight diffuses evenly across the scene with gentle "
            "gradients, airy highlights and realistic soft shadow transitions."
        ),
        "composition": (
            "Balanced centred composition with generous breathing room and a clear "
            "bare limestone area across the lower third, natural photographic "
            "perspective, sharp focus throughout, completely vacant and "
            "unoccupied."
        ),
        "mood": (
            "Warm-neutral, calm, airy and understated; high-end architectural "
            "editorial photography, medium-format film-like realism, serene "
            "completely empty space with nothing placed on the surface."
        ),
    },
    "sculptural-editorial": {
        "scene": (
            "Photorealistic fine-art photograph of an empty dark stone plinth in a "
            "deep graphite photography studio."
        ),
        "surface": (
            "A single dark charcoal natural stone pedestal with a flat bare top "
            "and fine matte mineral texture stands alone in the centre against a "
            "plain seamless deep graphite background, rich stone material detail."
        ),
        "lighting": (
            "Controlled directional studio light from the left creates crisp "
            "sculptural highlights along the stone edge, deep quiet shadow "
            "gradients and a grounded soft shadow, restrained dramatic contrast."
        ),
        "composition": (
            "Centred minimalist eye-level gallery composition preserving the "
            "complete silhouette of the empty pedestal with generous dark "
            "negative space around it, the flat top completely clear and "
            "unoccupied."
        ),
        "mood": (
            "Quiet, graphic, realistic and dramatic; medium-format still-life "
            "photography, completely vacant unoccupied set with nothing resting "
            "on the bare pedestal."
        ),
    },
}


_SCENE_DEFINITIONS: tuple[dict, ...] = (
    {
        "id": "quiet-craft-natural-canvas-v3-1",
        "material": "Smoothly stretched warm ivory cotton canvas with fine woven texture.",
        "atmosphere": "Warm, tactile, understated, artisanal editorial photography.",
        "lighting": (
            "Directional natural sunlight from the upper left, moderately "
            "pronounced contrast."
        ),
        "shadow_direction": ("Distinct natural cast shadow towards the lower right."),
        "preview_image": "/scenes/quiet-craft-natural-canvas-v2.png",
        "preview_note": (
            "Illustrative procedural reference for the Quiet Craft direction; "
            "not a verified V3.1 output and not a fixed background. The "
            "private generated V2 preview photograph preserves its V2 "
            "generation lineage."
        ),
        "version": "3.1",
        "name": "Quiet Craft — Natural Canvas V3.1",
        "tagline": ("Warm directional sunlight, calm ivory natural cotton canvas"),
        "description": (
            "The refined Quiet Craft direction: warm directional sunlight and "
            "distinct natural shadows over a smoothly stretched warm ivory "
            "cotton canvas with a fine, subtle weave. V3.1 reduces the visual "
            "prominence of fabric wrinkles compared with V3 while retaining "
            "improved directional lighting over the softer V2 baseline."
        ),
        "prompt": BriefInput(raw_prompt=_QUIET_CRAFT_V31_CREATIVE_PROMPT),
    },
    {
        "id": "quiet-craft-natural-canvas-v2",
        "material": "Seamless warm off-white cotton canvas",
        "atmosphere": "Quiet, warm, intimate studio",
        "lighting": "Soft window light from upper left",
        "preview_image": "/scenes/quiet-craft-natural-canvas-v2.png",
        "version": "2",
        "name": "Quiet Craft — Natural Canvas V2",
        "tagline": "Warm natural canvas, soft window light, quiet realism",
        "description": (
            "A restrained studio catalogue look derived from the Natural Canvas "
            "V2 art direction: seamless off-white cotton canvas, soft upper-left "
            "window light and realistic contact shadows."
        ),
        "prompt": BriefInput(
            scene=(
                "Create an authentic product photograph of the referenced "
                "handmade object for a small independent studio."
            ),
            surface=(
                "Place the object on a continuous, gently curved, warm off-white "
                "natural cotton canvas backdrop extending seamlessly from beneath "
                "the object into the background, with no visible horizon line, "
                "tabletop edge, wall junction or fabric fold."
            ),
            lighting=(
                "Illuminate the scene with soft natural window light from the upper "
                "left, very subtle diffuse light and shadow variation, realistic "
                "soft contact shadows and restrained contrast; avoid strong sunlight "
                "patterns, dramatic shadows and artificial lighting effects."
            ),
            composition=(
                "Use a balanced portrait composition with sufficient negative space "
                "around the entire object and keep the whole object sharply in focus "
                "with natural photographic perspective and accurate colours."
            ),
            mood=(
                "Warm, quiet, intimate and believable; preserve the referenced "
                "object's proportions, geometry, glaze, patterns, metallic "
                "components where applicable, surface texture and handmade "
                "imperfections; avoid props, additional objects, pedestals, "
                "decorative fabrics, exaggerated saturation, artificial glow, heavy "
                "background blur or synthetic 3D-render aesthetics."
            ),
        ),
    },
    {
        "id": "quiet-gallery",
        "material": "Warm limestone and ivory plaster",
        "atmosphere": "Editorial, refined, minimal",
        "lighting": "Diffused directional daylight",
        "preview_image": "/scenes/quiet-gallery.png",
        "version": "1",
        "name": "Quiet Gallery",
        "tagline": "Limestone, ivory plaster, directional daylight",
        "description": (
            "The exploratory editorial baseline: a warm limestone surface against "
            "a soft ivory plaster backdrop with refined minimalist direction."
        ),
        "prompt": BriefInput(
            scene=(
                "Create an editorial product photograph of the referenced handmade "
                "object in a quiet gallery setting."
            ),
            surface="Warm limestone surface with subtle natural texture.",
            lighting=(
                "Diffused directional daylight, gentle natural contact shadows and "
                "restrained tonal variation."
            ),
            composition=(
                "Refined minimalist composition with generous negative space and "
                "the complete product in sharp focus."
            ),
            mood=(
                "Understated and believable; preserve the object's geometry, "
                "proportions, glaze colours, decorative patterns and handmade "
                "imperfections; do not add, remove or redesign product elements."
            ),
        ),
    },
    {
        "id": "mediterranean-minimal",
        "material": "Pale matte limestone and lime plaster",
        "atmosphere": "Calm, airy, understated",
        "lighting": "Soft natural daylight",
        "preview_image": "/scenes/mediterranean-minimal.png",
        "version": "1",
        "name": "Mediterranean Minimal",
        "tagline": "Pale matte limestone and quiet ivory plaster",
        "description": (
            "A calm, warm-neutral setting using pale matte limestone and a restrained "
            "lime-plaster backdrop."
        ),
        "prompt": BriefInput(
            scene=(
                "Create an authentic product photograph of the referenced handmade "
                "object in a restrained Mediterranean studio setting."
            ),
            surface=(
                "Pale matte limestone surface against a quiet ivory lime-plaster "
                "wall, with restrained tonal separation and no visible props."
            ),
            lighting=(
                "Soft natural daylight with gentle diffused gradients and realistic "
                "soft contact shadows."
            ),
            composition=(
                "Single centred object in a balanced portrait frame with generous "
                "breathing room and natural perspective."
            ),
            mood=(
                "Warm-neutral, calm and understated; preserve the referenced "
                "object's geometry, glaze, patterns and handmade imperfections; "
                "avoid extra objects, vivid enhancement or artificial studio lighting."
            ),
        ),
    },
    {
        "id": "sculptural-editorial",
        "material": "Charcoal natural stone and deep graphite",
        "atmosphere": "Graphic, dramatic, gallery still life",
        "lighting": "Controlled directional light from left",
        "preview_image": "/scenes/sculptural-editorial.png",
        "version": "1",
        "name": "Sculptural Editorial",
        "tagline": "Charcoal stone, graphite backdrop, directional light",
        "description": (
            "A darker gallery still life: a charcoal natural-stone pedestal against "
            "a deep graphite background with controlled, sculptural light."
        ),
        "prompt": BriefInput(
            scene=(
                "Create a sculptural editorial product photograph of the referenced "
                "handmade object."
            ),
            surface=(
                "Place the object on a dark charcoal natural stone pedestal against "
                "a plain deep graphite background."
            ),
            lighting=(
                "Controlled directional light from the left with crisp highlights, "
                "sculptural shadows and a grounded contact shadow beneath the object."
            ),
            composition=(
                "Centred minimalist gallery composition at eye level, preserving "
                "the object's complete silhouette and proportions."
            ),
            mood=(
                "Quiet, graphic and realistic; preserve the referenced object's "
                "geometry, glaze, patterns, metallic accents and handmade "
                "imperfections; include no other objects, text or added product "
                "components."
            ),
        ),
    },
    {
        "id": "custom-scene",
        "material": "Your chosen surface and backdrop",
        "atmosphere": "Your direction, your mood",
        "lighting": "Your chosen light",
        "preview_image": "/scenes/custom-scene.png",
        "version": "1",
        "name": "Custom Scene",
        "tagline": "Write your own restrained photography direction",
        "description": (
            "Author a reusable scene prompt for this collection. Custom scenes are "
            "style-consistent unless paired with a supplied or archived background "
            "in scene-locked mode."
        ),
        "custom": True,
        "prompt": BriefInput(),
    },
)


def _generated_provenance(
    asset: dict[str, Any],
) -> GeneratedSceneProvenance:
    generation = asset.get("generation") or {}
    return GeneratedSceneProvenance(
        generation_id=(
            str(generation["generation_id"])
            if generation.get("generation_id") is not None
            else None
        ),
        run_id=asset["run_id"],
        artifact_key=asset.get("artifact_key", "output"),
        seed=generation.get("seed"),
        steps=generation.get("steps"),
        width=generation.get("width"),
        height=generation.get("height"),
        model=generation.get("model"),
        quantization=generation.get("quantization"),
        prompt_sha256=generation.get("prompt_sha256"),
        generated_at=generation.get("generated_at"),
        visibility=generation.get(
            "visibility", "private_review_pending_publication_rights_review"
        ),
    )


def scene_presets(
    asset_registry: dict[str, dict[str, Any]] | None = None,
) -> list[ScenePreset]:
    presets: list[ScenePreset] = []
    registry = asset_registry or {}
    for item in _SCENE_DEFINITIONS:
        prompt = item["prompt"]
        asset = None if item.get("custom") else registry.get(item["id"])
        if asset:
            preview_image = (
                "/api/v1/runs/"
                + quote(asset["run_id"], safe="")
                + "/artifacts/"
                + quote(asset.get("artifact_key", "output"), safe="")
            )
            preview_kind = "generated_photograph"
            preview_note = _GENERATED_PREVIEW_NOTE
            generated_scene = _generated_provenance(asset)
        else:
            preview_image = item.get("preview_image", "")
            preview_kind = "procedural_illustration"
            preview_note = item.get(
                "preview_note",
                "Original procedural illustration of scene direction; not a fixed background.",
            )
            generated_scene = None
        scene_only_data = _SCENE_ONLY_PROMPTS.get(item["id"])
        scene_only_prompt = (
            SceneOnlyPromptInput(**scene_only_data)
            if scene_only_data is not None
            else SceneOnlyPromptInput()
        )
        presets.append(
            ScenePreset(
                id=item["id"],
                version=item["version"],
                name=item["name"],
                tagline=item["tagline"],
                description=item["description"],
                material=item.get("material", ""),
                atmosphere=item.get("atmosphere", ""),
                lighting=item.get("lighting", ""),
                shadow_direction=item.get("shadow_direction", ""),
                preview_image=preview_image,
                preview_kind=preview_kind,
                preview_note=preview_note,
                generated_scene=generated_scene,
                custom=bool(item.get("custom", False)),
                default_mode="style_consistent",
                prompt=prompt,
                compiled_prompt=_compile(prompt),
                scene_only_prompt=scene_only_prompt,
                scene_only_compiled_prompt=_compile_scene_only(scene_only_prompt),
                modes=_modes(),
            )
        )
    return presets


def get_scene(
    scene_id: str, asset_registry: dict[str, dict[str, Any]] | None = None
) -> ScenePreset | None:
    return next(
        (preset for preset in scene_presets(asset_registry) if preset.id == scene_id),
        None,
    )


def available_methods(
    allow_cloud: bool | None = None, *, fixture_mode: bool = False
) -> list[MethodOption]:
    caps = studio_capabilities(allow_cloud, fixture_mode=fixture_mode)
    local_status = local_runtime_status(fixture_mode=fixture_mode)
    local = next(backend for backend in caps.backends if backend.id == "local")
    cloud = next(backend for backend in caps.backends if backend.id == "cloud")
    local_model = local.default_model or (
        local.supported_models[0] if local.supported_models else None
    )
    local_quantization = local.default_quantization or "q8"
    cloud_enabled = cloud.enabled
    cloud_reason = cloud.reason
    creative_local_reason = (
        local_status.reason_for_method("creative_local")
        if not local_status.creative_ready
        else None
    )
    hybrid_local_reason = (
        local_status.reason_for_method("hybrid_local")
        if not (local_status.scene_ready and local_status.vision_ready)
        else None
    )
    vision_reason = (
        local_status.reason_for_method("hybrid_locked")
        if not local_status.vision_ready
        else None
    )
    creative_local_enabled = (
        local_status.creative_ready if not fixture_mode else local.enabled
    )
    hybrid_local_enabled = (
        local_status.scene_ready and local_status.vision_ready
        if not fixture_mode
        else local.enabled
    )
    vision_enabled = local_status.vision_ready if not fixture_mode else local.enabled
    hybrid_cloud_enabled = bool(
        cloud_enabled and (local_status.vision_ready or fixture_mode)
    )
    hybrid_cloud_reason = cloud_reason or (
        None if hybrid_cloud_enabled else vision_reason
    )

    style_modes: list[str] = ["style_consistent"]
    locked_modes: list[str] = ["scene_locked"]
    return [
        MethodOption(
            id="creative_local",
            label="Creative · MFLUX Local",
            description=(
                "Reference-guided local generation with the scene prompt. Product "
                "pixels may be reinterpreted."
            ),
            mode="creative",
            backend="local",
            model=local_model,
            quantization=local_quantization,
            enabled=creative_local_enabled,
            reason=None if creative_local_enabled else creative_local_reason,
            max_candidates=4,
            scene_modes=style_modes,
            requires_reference_transfer_authorization=False,
            requires_cost_authorization=False,
            deterministic=False,
        ),
        MethodOption(
            id="creative_cloud",
            label="Creative · BFL Cloud",
            description=(
                "Reference-guided cloud generation with the scene prompt. Sends the "
                "product reference to Black Forest Labs and requires explicit cost "
                "and transfer authorization."
            ),
            mode="creative",
            backend="cloud",
            model=cloud.default_model,
            quantization=None,
            enabled=cloud_enabled,
            reason=cloud_reason,
            max_candidates=4,
            scene_modes=style_modes,
            requires_reference_transfer_authorization=True,
            requires_cost_authorization=True,
            pricing=cloud.pricing,
            deterministic=False,
            supports_seed=True,
            supports_steps=True,
        ),
        MethodOption(
            id="creative_cloud_flux31",
            label="Creative · BFL FLUX 3.1 Quality",
            description=(
                "Reference-guided cloud generation with FLUX 3.1 Image Quality. "
                "Sends the product reference and prompt to Black Forest Labs; "
                "requires explicit cost and transfer authorization. No seed, steps "
                "or guidance controls are supported or sent."
            ),
            mode="creative",
            backend="cloud",
            model=FLUX31_QUALITY_MODEL_CLOUD,
            quantization=None,
            enabled=cloud_enabled,
            reason=cloud_reason,
            max_candidates=4,
            scene_modes=style_modes,
            requires_reference_transfer_authorization=True,
            requires_cost_authorization=True,
            pricing=flux31_cloud_pricing(),
            deterministic=False,
            supports_seed=False,
            supports_steps=False,
            supports_guidance=False,
        ),
        MethodOption(
            id="hybrid_local",
            label="Hybrid · MFLUX Local scene",
            description=(
                "Local generated empty scene followed by deterministic opaque-pixel "
                "composition and a heuristic contact shadow."
            ),
            mode="hybrid",
            backend="local",
            model=local_model,
            quantization=local_quantization,
            enabled=hybrid_local_enabled,
            reason=None if hybrid_local_enabled else hybrid_local_reason,
            max_candidates=4,
            scene_modes=style_modes,
            requires_reference_transfer_authorization=False,
            requires_cost_authorization=False,
            deterministic=False,
        ),
        MethodOption(
            id="hybrid_cloud",
            label="Hybrid · BFL Cloud scene",
            description=(
                "Cloud-generated empty scene followed by exact local composition. "
                "Only the text scene prompt is sent to the provider."
            ),
            mode="hybrid",
            backend="cloud",
            model=cloud.default_model,
            quantization=None,
            enabled=hybrid_cloud_enabled,
            reason=hybrid_cloud_reason,
            max_candidates=4,
            scene_modes=style_modes,
            requires_reference_transfer_authorization=False,
            requires_cost_authorization=True,
            pricing=cloud.pricing,
            deterministic=False,
        ),
        MethodOption(
            id="hybrid_locked",
            label="Hybrid · Locked background",
            description=(
                "Deterministic opaque-pixel composition onto an exact supplied or "
                "archived background artifact with the existing Hybrid shadow policy."
            ),
            mode="hybrid",
            backend="local",
            model=None,
            quantization=None,
            enabled=vision_enabled,
            reason=None if vision_enabled else vision_reason,
            max_candidates=1,
            scene_modes=locked_modes,
            requires_background=True,
            requires_reference_transfer_authorization=False,
            requires_cost_authorization=False,
            deterministic=True,
        ),
        MethodOption(
            id="fidelity_locked",
            label="Fidelity · Locked background",
            description=(
                "Deterministic local CPU pixel-preserving composite onto an exact "
                "supplied or archived background artifact."
            ),
            mode="fidelity",
            backend="local",
            model=None,
            quantization=None,
            enabled=vision_enabled,
            reason=None if vision_enabled else vision_reason,
            max_candidates=1,
            scene_modes=locked_modes,
            requires_background=True,
            requires_reference_transfer_authorization=False,
            requires_cost_authorization=False,
            deterministic=True,
        ),
    ]
