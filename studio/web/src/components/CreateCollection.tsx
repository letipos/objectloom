import { useEffect, useMemo, useState } from "react";
import { motion, useReducedMotion } from "motion/react";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Check,
  Cloud,
  Image as ImageIcon,
  Layers,
  Lock,
  Minus,
  Plus,
  SlidersHorizontal,
  Upload,
  X,
} from "lucide-react";
import {
  errorMessage,
  uploadUrl,
  type BackgroundOption,
  type CollectionCreateRequest,
  type CollectionPlan,
  type MethodOption,
  type ScenePreset,
  type UploadInfo,
} from "../data";

const STEPS = [
  { n: 1, label: "Reference" },
  { n: 2, label: "Scene" },
  { n: 3, label: "Models & methods" },
  { n: 4, label: "Plan" },
];

const MODE_LABELS: Record<string, string> = {
  style_consistent: "Style-consistent",
  scene_guided: "Scene-guided",
  scene_locked: "Scene-locked",
};

type Props = {
  openCollection: (id: string) => void;
  onRunsChanged: () => Promise<unknown>;
};

async function responseError(response: Response, fallback: string) {
  const data: unknown = await response.json().catch(() => null);
  return errorMessage(data, fallback);
}

function methodCost(
  method: MethodOption,
  width: number,
  height: number,
): { credits: number; usd: number; tier?: string } {
  const tiers = method.pricing?.pricing_tiers ?? [];
  if (tiers.length) {
    const pixels = width * height;
    const tier = tiers.find((item) => pixels <= item.max_output_pixels) ?? tiers[tiers.length - 1];
    if (tier) return { credits: tier.credits, usd: tier.usd, tier: tier.tier };
  }
  return {
    credits: method.pricing?.estimated_credits_per_image ?? 0,
    usd: method.pricing?.estimated_usd_per_image ?? 0,
  };
}

async function uploadFile(file: File, kind: "reference" | "background") {
  const response = await fetch(
    `/api/v1/uploads?kind=${kind}&filename=${encodeURIComponent(file.name)}`,
    {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: file,
    },
  );
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(errorMessage(data, "The image could not be uploaded."));
  }
  return data as UploadInfo;
}

export function CreateCollection({ openCollection, onRunsChanged }: Props) {
  const reduce = useReducedMotion();
  const [step, setStep] = useState(1);
  const [maxVisited, setMaxVisited] = useState(1);
  const [scenes, setScenes] = useState<ScenePreset[]>([]);
  const [methods, setMethods] = useState<MethodOption[]>([]);
  const [backgrounds, setBackgrounds] = useState<BackgroundOption[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [uploading, setUploading] = useState<"reference" | "background" | null>(
    null,
  );
  const [reference, setReference] = useState<UploadInfo | null>(null);
  const [collectionName, setCollectionName] = useState("");
  const [sceneId, setSceneId] = useState("");
  const [sceneMode, setSceneMode] = useState("style_consistent");
  const [customPrompt, setCustomPrompt] = useState("");
  const [customSceneOnlyPrompt, setCustomSceneOnlyPrompt] = useState("");
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [backgroundUpload, setBackgroundUpload] = useState<UploadInfo | null>(
    null,
  );
  const [archiveKey, setArchiveKey] = useState("");
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [seed, setSeed] = useState(42);
  const [steps, setSteps] = useState(16);
  const [width, setWidth] = useState(768);
  const [height, setHeight] = useState(1024);
  const [quantization, setQuantization] = useState("q8");
  const [cloudAcknowledged, setCloudAcknowledged] = useState(false);
  const [cloudTransferAcknowledged, setCloudTransferAcknowledged] =
    useState(false);
  const [cloudMaxUsd, setCloudMaxUsd] = useState("");
  const [plan, setPlan] = useState<CollectionPlan | null>(null);
  const [planning, setPlanning] = useState(false);
  const [generating, setGenerating] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      fetch("/api/v1/scenes", { signal: controller.signal }).then((r) => r.json()),
      fetch("/api/v1/methods", { signal: controller.signal }).then((r) => r.json()),
      fetch("/api/v1/backgrounds", { signal: controller.signal }).then((r) =>
        r.ok ? r.json() : [],
      ),
    ])
      .then(([sceneData, methodData, backgroundData]) => {
        const loadedScenes = sceneData as ScenePreset[];
        setScenes(loadedScenes);
        setMethods(methodData as MethodOption[]);
        setBackgrounds(backgroundData as BackgroundOption[]);
        setSceneId((current) => current || loadedScenes[0]?.id || "");
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setLoadError("The scene library could not be read.");
        }
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    setPlan(null);
    setActionError(null);
    setMaxVisited((current) => (current === 4 ? 3 : current));
  }, [collectionName, reference, sceneId, sceneMode, customPrompt, customSceneOnlyPrompt, counts, seed, steps, width, height, quantization, backgroundUpload, archiveKey]);

  const selectedScene = scenes.find((scene) => scene.id === sceneId) ?? null;
  const builtinScenes = useMemo(
    () => scenes.filter((scene) => !scene.custom),
    [scenes],
  );
  const customScene = scenes.find((scene) => scene.custom) ?? null;
  const generatedScenePreview = builtinScenes.some(
    (scene) => scene.preview_kind === "generated_photograph",
  );
  const compatibleMethods = useMemo(
    () =>
      methods.filter((method) => method.scene_modes.includes(sceneMode as never)),
    [methods, sceneMode],
  );
  const selectedMethods = compatibleMethods.filter(
    (method) => (counts[method.id] ?? 0) > 0,
  );
  const cloudMethods = selectedMethods.filter(
    (method) => method.requires_cost_authorization,
  );
  const totalCandidates = selectedMethods.reduce(
    (sum, method) => sum + (counts[method.id] ?? 0),
    0,
  );
  const estimatedCredits = cloudMethods.reduce(
    (sum, method) =>
      sum + methodCost(method, width, height).credits * (counts[method.id] ?? 0),
    0,
  );
  const estimatedUsd = cloudMethods.reduce(
    (sum, method) =>
      sum + methodCost(method, width, height).usd * (counts[method.id] ?? 0),
    0,
  );
  const needsTransfer = cloudMethods.some(
    (method) => method.requires_reference_transfer_authorization,
  );

  useEffect(() => {
    if (cloudMethods.length) {
      const suggested = Math.max(0.01, estimatedUsd).toFixed(4);
      setCloudMaxUsd((current) =>
        !current || Number(current) < estimatedUsd ? suggested : current,
      );
    } else {
      setCloudAcknowledged(false);
      setCloudTransferAcknowledged(false);
      setCloudMaxUsd("");
    }
  }, [cloudMethods.length, estimatedUsd]);

  const selectedBackgroundLabel = backgroundUpload
    ? backgroundUpload.display_name
    : archiveKey
      ? backgrounds.find(
          (item) => `${item.run_id}:${item.artifact_key}` === archiveKey,
        )?.label ?? "Archived background"
      : null;

  const lockedReady =
    sceneMode !== "scene_locked" || !!backgroundUpload || !!archiveKey;
  const canReview =
    !!reference &&
    !!selectedScene &&
    selectedMethods.length > 0 &&
    lockedReady &&
    (sceneMode !== "style_consistent" ||
      selectedScene.id !== "custom-scene" ||
      customPrompt.trim().length > 0);

  function buildRequest(
    includeCloudAuthorization: boolean,
  ): CollectionCreateRequest {
    const request: CollectionCreateRequest = {
      name: collectionName.trim() || "Untitled collection",
      reference_upload_id: reference?.id ?? "",
      scene: {
        scene_id: sceneId,
        mode: sceneMode as CollectionCreateRequest["scene"]["mode"],
        ...(selectedScene?.custom
          ? {
              custom_prompt: {
                scene: "",
                surface: "",
                lighting: "",
                composition: "",
                mood: "",
                raw_prompt: customPrompt,
              },
              ...(customSceneOnlyPrompt.trim()
                ? {
                    scene_only_prompt: {
                      contract: "objectloom.scene_only_brief.v1" as const,
                      scene: "",
                      surface: "",
                      lighting: "",
                      composition: "",
                      mood: "",
                      raw_prompt: customSceneOnlyPrompt,
                    },
                  }
                : {}),
            }
          : {}),
      },
      methods: selectedMethods.map((method) => ({
        method_id: method.id,
        candidate_count: counts[method.id] ?? 1,
      })),
      advanced: {
        seed,
        steps,
        width,
        height,
        quantization: quantization as "q8" | "q4" | "bf16",
      },
      ...(sceneMode === "scene_locked"
        ? backgroundUpload
          ? { background_upload_id: backgroundUpload.id }
          : {
              historical_background: {
                run_id: archiveKey.split(":")[0],
                artifact_key: archiveKey.split(":")[1],
              },
            }
        : {}),
    };
    if (includeCloudAuthorization && cloudMethods.length) {
      request.cloud_cost_authorization = {
        provider: "bfl",
        acknowledged: cloudAcknowledged,
        max_authorized_usd: Number(cloudMaxUsd) || 0,
        reference_transfer_acknowledged:
          needsTransfer && cloudTransferAcknowledged,
      };
    }
    return request;
  }

  async function loadPlan() {
    if (!canReview) return;
    setPlanning(true);
    setActionError(null);
    try {
      const response = await fetch("/api/v1/collections/plan", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildRequest(false)),
      });
      if (!response.ok) {
        throw new Error(
          await responseError(response, "The generation plan could not be built."),
        );
      }
      setPlan((await response.json()) as CollectionPlan);
      setMaxVisited(4);
      setStep(4);
    } catch (error) {
      setActionError(
        error instanceof Error ? error.message : "The plan could not be built.",
      );
    } finally {
      setPlanning(false);
    }
  }

  async function generate() {
    if (!plan || !canReview) return;
    if (cloudMethods.length) {
      if (!cloudAcknowledged) {
        setActionError("Authorize the estimated cloud cost before generating.");
        return;
      }
      if (needsTransfer && !cloudTransferAcknowledged) {
        setActionError(
          "Authorize the product reference transfer to BFL before generating.",
        );
        return;
      }
      if (!(Number(cloudMaxUsd) >= estimatedUsd)) {
        setActionError(
          `Max authorized USD must cover the estimated USD ${estimatedUsd.toFixed(4)}.`,
        );
        return;
      }
    }
    setGenerating(true);
    setActionError(null);
    try {
      const key =
        typeof crypto !== "undefined" && "randomUUID" in crypto
          ? `collection-ui-${crypto.randomUUID()}`
          : `collection-ui-${Date.now()}`;
      const body = {
        ...buildRequest(true),
        expected_plan_hash: plan.plan_hash,
      };
      const response = await fetch("/api/v1/collections", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Idempotency-Key": key,
        },
        body: JSON.stringify(body),
      });
      if (!response.ok) {
        throw new Error(
          await responseError(response, "The collection could not be created."),
        );
      }
      const collection = await response.json();
      await onRunsChanged();
      openCollection(collection.id);
    } catch (error) {
      setActionError(
        error instanceof Error
          ? error.message
          : "The collection could not be created.",
      );
    } finally {
      setGenerating(false);
    }
  }

  async function handleReference(file: File | undefined) {
    if (!file) return;
    setUploading("reference");
    setActionError(null);
    try {
      setReference(await uploadFile(file, "reference"));
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Upload failed.");
    } finally {
      setUploading(null);
    }
  }

  async function handleBackground(file: File | undefined) {
    if (!file) return;
    setUploading("background");
    setActionError(null);
    try {
      setBackgroundUpload(await uploadFile(file, "background"));
      setArchiveKey("");
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Upload failed.");
    } finally {
      setUploading(null);
    }
  }

  function setCandidateCount(method: MethodOption, next: number) {
    setCounts((current) => {
      const bounded = Math.max(0, Math.min(method.max_candidates, next));
      if (bounded === 0) {
        const rest = { ...current };
        delete rest[method.id];
        return rest;
      }
      return { ...current, [method.id]: bounded };
    });
  }

  function continueFromStep() {
    if (step === 1) {
      if (!reference) return;
      setMaxVisited((current) => Math.max(current, 2));
      setStep(2);
    } else if (step === 2) {
      const sceneValid =
        !!selectedScene &&
        (sceneMode !== "style_consistent" ||
          !selectedScene.custom ||
          customPrompt.trim().length > 0) &&
        (sceneMode !== "scene_locked" || lockedReady);
      if (!sceneValid) return;
      setMaxVisited((current) => Math.max(current, 3));
      setStep(3);
    } else if (step === 3) {
      if (!canReview || planning) return;
      void loadPlan();
    } else if (step === 4) {
      if (plan && canReview && !generating) void generate();
    }
  }

  const backDisabled = step === 1;
  const primaryDisabled =
    step === 1
      ? !reference
      : step === 2
        ? !selectedScene ||
          (sceneMode === "style_consistent" &&
            selectedScene.custom &&
            !customPrompt.trim()) ||
          (sceneMode === "scene_locked" && !lockedReady)
        : step === 3
          ? !canReview || planning
          : generating || !plan;
  const primaryLabel =
    step === 1
      ? "Continue to scene"
      : step === 2
        ? "Continue to methods"
        : step === 3
          ? planning
            ? "Building plan…"
            : "Continue to plan"
          : generating
            ? "Creating collection…"
            : "Generate collection";

  return (
    <main className="collection-create-page create-workspace">
      <header className="create-header">
        <div className="create-heading">
          <span className="context">New collection</span>
          <h1>Photography collection</h1>
        </div>
        <ol className="create-steps" aria-label="Create steps">
          {STEPS.map((item) => {
            const reachable =
              item.n <= maxVisited && (item.n !== 4 || !!plan);
            const active = step === item.n;
            return (
              <li key={item.n}>
                <button
                  type="button"
                  className={active ? "active" : ""}
                  aria-current={active ? "step" : undefined}
                  disabled={!reachable}
                  onClick={() => {
                    if (reachable) setStep(item.n);
                  }}
                >
                  <span className="step-number">
                    {step > item.n ? (
                      <Check size={12} />
                    ) : (
                      String(item.n).padStart(2, "0")
                    )}
                  </span>
                  <span>{item.label}</span>
                </button>
              </li>
            );
          })}
        </ol>
        <label className="collection-name-field">
          <span>Collection name</span>
          <input
            type="text"
            aria-label="Collection name"
            maxLength={120}
            placeholder="e.g. Natural Canvas — Turquoise vessel"
            value={collectionName}
            onChange={(event) => setCollectionName(event.target.value)}
          />
        </label>
      </header>

      {loadError && (
        <div className="collection-banner error" role="alert">
          <AlertTriangle size={15} /> {loadError}
        </div>
      )}
      {actionError && (
        <div className="collection-banner error" role="alert">
          <AlertTriangle size={15} /> {actionError}
        </div>
      )}

      <div className="create-stage-wrap">
        <motion.section
          className="collection-stage"
          key={step}
          initial={reduce ? false : { opacity: 0.88 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 0.12 }}
        >
          {step === 1 && (
            <div className="collection-step">
              <div className="collection-step-heading compact">
                <h2>Reference</h2>
                <p>One product photograph anchors every candidate.</p>
              </div>
              {reference ? (
                <div className="reference-card">
                  <div className="reference-card-image">
                    <img
                      src={uploadUrl(reference.id)}
                      alt={`Uploaded product reference ${reference.display_name}`}
                    />
                  </div>
                  <div className="reference-card-meta">
                    <div className="context">Product reference</div>
                    <h3>{reference.display_name}</h3>
                    <div className="reference-dims">
                      <div>
                        <span className="context">Original</span>
                        <strong>
                          {(reference.original_width || reference.width)} ×{" "}
                          {(reference.original_height || reference.height)}
                        </strong>
                        <small>
                          {(
                            (reference.original_size_bytes ||
                              reference.size_bytes) /
                            (1024 * 1024)
                          ).toFixed(1)}{" "}
                          MB
                        </small>
                      </div>
                      <ArrowRight size={15} />
                      <div>
                        <span className="context">Working reference</span>
                        <strong>
                          {(reference.normalized_width || reference.width)} ×{" "}
                          {(reference.normalized_height || reference.height)}
                        </strong>
                        <small>
                          {(
                            (reference.normalized_size_bytes ||
                              reference.size_bytes) /
                            1024
                          ).toFixed(0)}{" "}
                          KB
                        </small>
                      </div>
                    </div>
                    <p className="reference-normalization-note">
                      {reference.normalization?.applied
                        ? "Normalized working copy prepared for inference; original kept unchanged."
                        : "Already within working limits."}
                    </p>
                    <details className="technical-details">
                      <summary>Technical details</summary>
                      <dl>
                        <div>
                          <dt>Original</dt>
                          <dd>
                            {reference.original_width || reference.width} ×{" "}
                            {reference.original_height || reference.height} ·{" "}
                            {reference.media_type}
                          </dd>
                        </div>
                        <div>
                          <dt>Original SHA-256</dt>
                          <dd>
                            <code title={reference.original_sha256 || reference.sha256}>
                              {(reference.original_sha256 || reference.sha256).slice(
                                0,
                                20,
                              )}
                              …
                            </code>
                          </dd>
                        </div>
                        <div>
                          <dt>Working reference</dt>
                          <dd>
                            {reference.normalized_width || reference.width} ×{" "}
                            {reference.normalized_height || reference.height} ·{" "}
                            {reference.normalized_media_type || reference.media_type}
                          </dd>
                        </div>
                        <div>
                          <dt>Working SHA-256</dt>
                          <dd>
                            <code
                              title={
                                reference.normalized_sha256 || reference.sha256
                              }
                            >
                              {(reference.normalized_sha256 || reference.sha256).slice(
                                0,
                                20,
                              )}
                              …
                            </code>
                          </dd>
                        </div>
                        {reference.normalization && (
                          <>
                            <div>
                              <dt>Normalization</dt>
                              <dd>
                                {reference.normalization.resized
                                  ? `LANCZOS downscale ×${reference.normalization.scale}`
                                  : "No resize"}
                                {reference.normalization.exif_transposed
                                  ? ` · EXIF orientation ${reference.normalization.exif_orientation} applied`
                                  : " · EXIF orientation unchanged"}
                              </dd>
                            </div>
                            <div>
                              <dt>Colour / source</dt>
                              <dd>
                                {reference.normalization.color_policy} ·{" "}
                                {reference.normalization.source_mode}
                              </dd>
                            </div>
                            <div>
                              <dt>Safety limits</dt>
                              <dd>
                                {(
                                  reference.normalization.max_source_pixels /
                                  1_000_000
                                ).toFixed(0)}{" "}
                                MP source ·{" "}
                                {(
                                  reference.normalization.max_working_pixels /
                                  1_000_000
                                ).toFixed(0)}{" "}
                                MP working · max{" "}
                                {reference.normalization.max_dimension}px
                              </dd>
                            </div>
                          </>
                        )}
                      </dl>
                      <p>
                        Exact-pixel preservation checks are relative to the
                        normalized working reference. The original upload is
                        preserved locally unchanged and is not sent to a cloud
                        provider without explicit authorization.
                      </p>
                    </details>
                    <label className="secondary-button upload-replace">
                      Replace image
                      <input
                        type="file"
                        accept="image/png,image/jpeg,image/webp"
                        aria-label="Upload product reference"
                        onChange={(event) =>
                          void handleReference(event.target.files?.[0])
                        }
                      />
                    </label>
                  </div>
                </div>
              ) : (
                <label className="reference-dropzone">
                  <span className="dropzone-icon">
                    {uploading === "reference" ? (
                      <Upload size={22} />
                    ) : (
                      <ImageIcon size={22} />
                    )}
                  </span>
                  <strong>
                    {uploading === "reference"
                      ? "Preparing reference…"
                      : "Drop a product image or choose a file"}
                  </strong>
                  <span>PNG, JPEG or WebP · one product · up to 25 MiB</span>
                  <input
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    aria-label="Upload product reference"
                    disabled={uploading === "reference"}
                    onChange={(event) =>
                      void handleReference(event.target.files?.[0])
                    }
                  />
                </label>
              )}
            </div>
          )}

          {step === 2 && (
            <div className="collection-step scene-step">
              <div className="collection-step-heading compact row">
                <div>
                  <h2>Scene</h2>
                </div>
                {customScene && (
                  <button
                    type="button"
                    className={
                      "scene-custom-action " +
                      (sceneId === customScene.id ? "selected" : "")
                    }
                    aria-pressed={sceneId === customScene.id}
                    onClick={() => setSceneId(customScene.id)}
                  >
                    <Plus size={14} /> Custom scene
                  </button>
                )}
              </div>
              <p className="scene-library-note">
                {generatedScenePreview
                  ? "Generated empty-scene photographs show scene direction. Style-consistent prompts do not guarantee the same background pixels."
                  : "Procedural scene illustrations show direction only. Style-consistent prompts do not guarantee the same background pixels."}
              </p>
              <div className="scene-grid">
                {builtinScenes.map((scene) => {
                  const generated =
                    scene.preview_kind === "generated_photograph";
                  return (
                    <button
                      key={scene.id}
                      className={
                        "scene-card " + (sceneId === scene.id ? "selected" : "")
                      }
                      aria-pressed={sceneId === scene.id}
                      onClick={() => setSceneId(scene.id)}
                    >
                      <div className="scene-preview">
                        <img
                          src={scene.preview_image}
                          alt={
                            generated
                              ? `Generated scene preview: ${scene.name}`
                              : `Illustrative scene preview: ${scene.name}`
                          }
                          loading="lazy"
                        />
                        <span className="scene-preview-tag">
                          {generated ? "Generated scene" : "Illustrative preview"}
                        </span>
                        <span className="scene-version-tag">v{scene.version}</span>
                        {sceneId === scene.id && (
                          <span className="scene-selected-mark">
                            <Check size={14} /> Selected
                          </span>
                        )}
                      </div>
                      <div className="scene-card-copy">
                        <strong>{scene.name}</strong>
                        <div className="scene-attributes">
                          <span>{scene.material}</span>
                          <span>{scene.atmosphere}</span>
                          <span>{scene.lighting}</span>
                        </div>
                      </div>
                    </button>
                  );
                })}
              </div>
              {selectedScene && (
                <div className="scene-detail">
                  <div className="scene-detail-top">
                    <div className="scene-detail-identity">
                      <span className="context">
                        {selectedScene.custom
                          ? "Custom scene"
                          : `Selected scene · v${selectedScene.version}`}
                      </span>
                      <h3>{selectedScene.name}</h3>
                    </div>
                    <span className="scene-version">
                      Version {selectedScene.version}
                    </span>
                  </div>
                  <div className="scene-mode-grid">
                    {selectedScene.modes.map((mode) => (
                      <button
                        key={mode.mode}
                        className={
                          "scene-mode-card " +
                          (sceneMode === mode.mode ? "selected" : "")
                        }
                        aria-pressed={sceneMode === mode.mode}
                        disabled={!mode.supported}
                        title={mode.reason ?? undefined}
                        onClick={() => setSceneMode(mode.mode)}
                      >
                        <strong>{mode.label ?? MODE_LABELS[mode.mode]}</strong>
                        <small>
                          {mode.supported
                            ? mode.mode === "style_consistent"
                              ? "Shared prompt; geometry may vary"
                              : "Exact background artifact reuse"
                            : "Not available in M6.1"}
                        </small>
                      </button>
                    ))}
                  </div>
                  {selectedScene.modes
                    .filter((mode) => !mode.supported)
                    .map((mode) => (
                      <p className="scene-mode-note" key={mode.mode}>
                        <Lock size={12} /> {mode.label}: {mode.reason}
                      </p>
                    ))}
                  {selectedScene.custom && (
                    <>
                      <label className="field collection-custom-prompt">
                        <span>Custom scene direction</span>
                        <textarea
                          aria-label="Custom scene prompt"
                          rows={3}
                          placeholder="Describe the surface, light, composition and mood…"
                          value={customPrompt}
                          onChange={(event) =>
                            setCustomPrompt(event.target.value)
                          }
                        />
                      </label>
                      <label className="field collection-custom-prompt">
                        <span>
                          Empty-scene direction · scene-only (Hybrid)
                        </span>
                        <textarea
                          aria-label="Custom scene-only prompt"
                          rows={2}
                          placeholder="Required for Hybrid: describe only the empty set, surface, light, composition and mood — no product, glaze or preservation instructions."
                          value={customSceneOnlyPrompt}
                          onChange={(event) =>
                            setCustomSceneOnlyPrompt(event.target.value)
                          }
                        />
                      </label>
                    </>
                  )}
                  {!selectedScene.custom && (
                    <div className="scene-detail-meta">
                      <details className="advanced collection-prompt-preview">
                        <summary>Versioned scene prompts</summary>
                        <span className="context">
                          Creative / style-consistent prompt
                        </span>
                        <p className="prompt">
                          {selectedScene.compiled_prompt}
                        </p>
                        {selectedScene.scene_only_compiled_prompt && (
                          <>
                            <span className="context">
                              Verified scene-only prompt (Hybrid)
                            </span>
                            <p className="prompt">
                              {selectedScene.scene_only_compiled_prompt}
                            </p>
                          </>
                        )}
                      </details>
                      {selectedScene.generated_scene && (
                        <details className="advanced generated-scene-provenance">
                          <summary>Scene artifact provenance</summary>
                          <dl>
                            <div>
                              <dt>Source</dt>
                              <dd>
                                {selectedScene.generated_scene.model ?? "Local MFLUX"}
                                {" · "}
                                {selectedScene.generated_scene.quantization?.toUpperCase() ??
                                  "Q8"}
                              </dd>
                            </div>
                            <div>
                              <dt>Seed / steps</dt>
                              <dd>
                                {selectedScene.generated_scene.seed ?? "—"} ·{" "}
                                {selectedScene.generated_scene.steps ?? "—"}
                              </dd>
                            </div>
                            <div>
                              <dt>Size</dt>
                              <dd>
                                {selectedScene.generated_scene.width ?? "—"} ×{" "}
                                {selectedScene.generated_scene.height ?? "—"}
                              </dd>
                            </div>
                            <div>
                              <dt>Run ID</dt>
                              <dd>
                                <code>
                                  {selectedScene.generated_scene.run_id}
                                </code>
                              </dd>
                            </div>
                          </dl>
                          <p className="scene-provenance-note">
                            Private review asset. Style-consistent generation does
                            not reproduce this exact preview; choose Scene-locked
                            to reuse the exact artifact.
                          </p>
                        </details>
                      )}
                    </div>
                  )}
                  {sceneMode === "scene_locked" && (
                    <div className="locked-background-panel">
                      <div className="context">Scene-locked background</div>
                      <p>
                        The exact background artifact is reused through Hybrid
                        or Fidelity composition. Choose an uploaded background or
                        an archived / generated scene artifact.
                      </p>
                      <div className="background-choice-grid">
                        <label className="background-upload-input">
                          <span>
                            <Upload size={14} /> Upload background
                          </span>
                          <input
                            type="file"
                            accept="image/png,image/jpeg,image/webp"
                            aria-label="Upload scene background"
                            disabled={uploading === "background"}
                            onChange={(event) => {
                              void handleBackground(event.target.files?.[0]);
                              event.currentTarget.value = "";
                            }}
                          />
                        </label>
                        {backgroundUpload && (
                          <div className="background-selected">
                            <img
                              src={uploadUrl(backgroundUpload.id)}
                              alt="Uploaded locked background"
                            />
                            <div>
                              <strong>{backgroundUpload.display_name}</strong>
                              <small>
                                {backgroundUpload.width} ×{" "}
                                {backgroundUpload.height}
                              </small>
                              <button
                                className="text-action"
                                onClick={() => setBackgroundUpload(null)}
                              >
                                <X size={12} /> Remove
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                      <label className="field">
                        <span>
                          Or choose an archived / generated scene artifact
                        </span>
                        <select
                          aria-label="Archived scene background"
                          value={archiveKey}
                          onChange={(event) => {
                            setArchiveKey(event.target.value);
                            if (event.target.value) setBackgroundUpload(null);
                          }}
                        >
                          <option value="">None selected</option>
                          {backgrounds.map((option) => (
                            <option
                              key={`${option.run_id}:${option.artifact_key}`}
                              value={`${option.run_id}:${option.artifact_key}`}
                            >
                              {option.label} · {option.width} × {option.height}
                            </option>
                          ))}
                        </select>
                      </label>
                      {!lockedReady && (
                        <p className="form-error">
                          <AlertTriangle size={13} /> Choose or upload a
                          background for scene-locked mode.
                        </p>
                      )}
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {step === 3 && (
            <div className="collection-step">
              <div className="collection-step-heading compact">
                <h2>Models &amp; methods</h2>
                <p>Only live, compatible methods can be selected.</p>
              </div>
              <div className="method-list">
                {compatibleMethods.map((method) => {
                  const count = counts[method.id] ?? 0;
                  const selected = count > 0;
                  return (
                    <div
                      key={method.id}
                      className={
                        "method-card " +
                        (selected ? "selected " : "") +
                        (!method.enabled ? "unavailable" : "")
                      }
                    >
                      <div className="method-card-main">
                        <label className="method-check">
                          <input
                            type="checkbox"
                            aria-label={method.label}
                            checked={selected}
                            disabled={!method.enabled}
                            onChange={(event) =>
                              setCandidateCount(
                                method,
                                event.target.checked ? 1 : 0,
                              )
                            }
                          />
                          <span className="check-box">
                            {selected && <Check size={12} />}
                          </span>
                        </label>
                        <div className="method-copy">
                          <div className="method-title-row">
                            <strong>{method.label}</strong>
                            <span className="method-mode">
                              {method.mode === "creative"
                                ? "Creative · generative"
                                : method.mode === "hybrid"
                                  ? "Hybrid · composition"
                                  : "Fidelity · exact pixels"}
                            </span>
                          </div>
                          <p>{method.description}</p>
                          <div className="method-meta">
                            {method.model && (
                              <code>{method.model.split("/").pop()}</code>
                            )}
                            {method.quantization && (
                              <span>{method.quantization.toUpperCase()}</span>
                            )}
                            {method.requires_background && (
                              <span>Needs locked background</span>
                            )}
                            {!method.supports_seed && (
                              <span>No seed controls</span>
                            )}
                            {!method.supports_steps && (
                              <span>No steps controls</span>
                            )}
                            {method.deterministic && (
                              <span>Deterministic · max 1</span>
                            )}
                          </div>
                          {!method.enabled && method.reason && (
                            <p className="method-reason">
                              <Lock size={12} /> {method.reason}
                            </p>
                          )}
                        </div>
                      </div>
                      {selected && method.enabled && (
                        <div className="method-count">
                          <span>Candidate count</span>
                          <div className="stepper">
                            <button
                              type="button"
                              aria-label={`Decrease candidates for ${method.label}`}
                              disabled={count <= 1}
                              onClick={() =>
                                setCandidateCount(method, count - 1)
                              }
                            >
                              <Minus size={13} />
                            </button>
                            <input
                              type="number"
                              min={1}
                              max={method.max_candidates}
                              aria-label={`Candidate count for ${method.label}`}
                              value={count}
                              onChange={(event) =>
                                setCandidateCount(
                                  method,
                                  Number(event.target.value),
                                )
                              }
                            />
                            <button
                              type="button"
                              aria-label={`Increase candidates for ${method.label}`}
                              disabled={count >= method.max_candidates}
                              onClick={() =>
                                setCandidateCount(method, count + 1)
                              }
                            >
                              <Plus size={13} />
                            </button>
                          </div>
                          {method.pricing && (
                            <small>
                              {methodCost(method, width, height).credits} credits
                              {" · "}USD{" "}
                              {methodCost(method, width, height).usd.toFixed(4)}
                              {" / candidate"}
                              {methodCost(method, width, height).tier
                                ? ` · ${methodCost(method, width, height).tier} output tier`
                                : ""}
                            </small>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
                {!compatibleMethods.length && (
                  <p className="inset-note">
                    No methods are compatible with this scene mode.
                  </p>
                )}
              </div>

              {cloudMethods.length > 0 && (
                <div className="cloud-auth-panel">
                  <div className="cloud-auth-head">
                    <span className="cloud-icon">
                      <Cloud size={16} />
                    </span>
                    <div>
                      <span className="context">Cloud execution & authorization</span>
                      <h3>Explicit consent required</h3>
                    </div>
                  </div>
                  <p>
                    Estimated cloud total:{" "}
                    <strong>
                      {estimatedCredits.toFixed(2)} BFL credits · USD{" "}
                      {estimatedUsd.toFixed(4)}
                    </strong>
                    . Costs are provider-reported; this authorization is an
                    estimate-based constraint, not a provider-enforced cap.
                  </p>
                  {needsTransfer && (
                    <p className="cloud-disclosure">
                      Creative cloud candidates transmit the selected product
                      reference image to Black Forest Labs (BFL). Hybrid cloud
                      candidates send only the scene text prompt.
                    </p>
                  )}
                  <label className="checkbox-row">
                    <input
                      type="checkbox"
                      aria-label="Authorize estimated collection cloud cost"
                      checked={cloudAcknowledged}
                      onChange={(event) =>
                        setCloudAcknowledged(event.target.checked)
                      }
                    />
                    Authorize the estimated cloud cost for this collection
                  </label>
                  {needsTransfer && (
                    <label className="checkbox-row">
                      <input
                        type="checkbox"
                        aria-label="Authorize product reference transfer to BFL"
                        checked={cloudTransferAcknowledged}
                        onChange={(event) =>
                          setCloudTransferAcknowledged(event.target.checked)
                        }
                      />
                      Authorize product reference transfer to Black Forest Labs
                    </label>
                  )}
                  <label className="field cloud-budget">
                    <span>Max authorized USD</span>
                    <input
                      type="number"
                      step="0.001"
                      min="0"
                      aria-label="Max authorized collection USD"
                      value={cloudMaxUsd}
                      onChange={(event) => setCloudMaxUsd(event.target.value)}
                    />
                  </label>
                </div>
              )}

              <details
                className="advanced collection-advanced"
                open={showAdvanced}
                onToggle={(event) =>
                  setShowAdvanced((event.target as HTMLDetailsElement).open)
                }
              >
                <summary>
                  <SlidersHorizontal size={14} /> Advanced settings
                </summary>
                <div className="advanced-body">
                  <div className="advanced-grid">
                    <label className="field">
                      <span>Seed</span>
                      <input
                        type="number"
                        aria-label="Advanced seed"
                        min={0}
                        value={seed}
                        onChange={(event) =>
                          setSeed(Math.max(0, Number(event.target.value) || 0))
                        }
                      />
                    </label>
                    <label className="field">
                      <span>Steps</span>
                      <input
                        type="number"
                        aria-label="Advanced steps"
                        min={1}
                        max={100}
                        value={steps}
                        onChange={(event) =>
                          setSteps(
                            Math.max(
                              1,
                              Math.min(100, Number(event.target.value) || 16),
                            ),
                          )
                        }
                      />
                    </label>
                    <label className="field">
                      <span>Width</span>
                      <input
                        type="number"
                        aria-label="Advanced width"
                        min={16}
                        step={16}
                        value={width}
                        onChange={(event) =>
                          setWidth(
                            Math.max(16, Number(event.target.value) || 768),
                          )
                        }
                      />
                    </label>
                    <label className="field">
                      <span>Height</span>
                      <input
                        type="number"
                        aria-label="Advanced height"
                        min={16}
                        step={16}
                        value={height}
                        onChange={(event) =>
                          setHeight(
                            Math.max(16, Number(event.target.value) || 1024),
                          )
                        }
                      />
                    </label>
                    <label className="field">
                      <span>Local quantization</span>
                      <select
                        aria-label="Advanced quantization"
                        value={quantization}
                        onChange={(event) => setQuantization(event.target.value)}
                      >
                        <option value="q8">Q8 · validated default</option>
                        <option value="q4">Q4</option>
                        <option value="bf16">BF16 · unverified</option>
                      </select>
                    </label>
                  </div>
                  <p className="section-help">
                    Technical controls stay out of the creative flow unless
                    needed. Local dimensions must be multiples of 16.
                  </p>
                </div>
              </details>
            </div>
          )}

          {step === 4 && plan && (
            <div className="collection-step">
              <div className="collection-step-heading compact">
                <h2>Plan</h2>
                <p>Immutable plan; candidates run sequentially.</p>
              </div>
              <div className="plan-summary-grid">
                <div>
                  <span className="context">Reference</span>
                  <strong>{plan.reference.display_name}</strong>
                  <small>
                    {plan.reference.original_width &&
                    (plan.reference.original_width !== plan.reference.width ||
                      plan.reference.original_height !== plan.reference.height)
                      ? `Original ${plan.reference.original_width} × ${plan.reference.original_height} → working ${plan.reference.width} × ${plan.reference.height}`
                      : `${plan.reference.width} × ${plan.reference.height}`}{" "}
                    · SHA-256 {plan.reference.sha256.slice(0, 12)}…
                  </small>
                </div>
                <div>
                  <span className="context">Scene</span>
                  <strong>{plan.scene.name}</strong>
                  <small>
                    Version {plan.scene.version} ·{" "}
                    {MODE_LABELS[plan.scene.mode] ?? plan.scene.mode}
                  </small>
                </div>
                <div>
                  <span className="context">Candidates</span>
                  <strong>{plan.candidate_count} candidates</strong>
                  <small>
                    {plan.methods
                      .map((m) => `${m.method_id} × ${m.candidate_count}`)
                      .join(" · ")}
                  </small>
                </div>
                <div>
                  <span className="context">Estimated direct cost</span>
                  <strong>
                    {plan.estimated_usd > 0
                      ? `USD ${plan.estimated_usd.toFixed(4)}`
                      : "USD 0.00 local"}
                  </strong>
                  <small>
                    {plan.estimated_usd > 0
                      ? `${plan.estimated_credits.toFixed(2)} BFL credits · list-price estimate · provider-reported cost recorded after submission`
                      : "No direct API spend · local compute only"}
                  </small>
                </div>
              </div>
              {plan.background && (
                <div className="plan-background-note-block">
                  <p className="plan-background-note">
                    <Lock size={13} /> Locked background:{" "}
                    <strong>{plan.background.label}</strong> (
                    {plan.background.width} × {plan.background.height})
                  </p>
                  {plan.background.fit_preview && (
                    <p className="section-help">
                      Placement geometry ·{" "}
                      {plan.background.fit_preview.policy ===
                      "unchanged_matching_dimensions"
                        ? `dimensions match the working reference ${plan.background.fit_preview.target_size[0]} × ${plan.background.fit_preview.target_size[1]}; pixels used unchanged.`
                        : `centered cover-crop ${plan.background.fit_preview.source_size[0]} × ${plan.background.fit_preview.source_size[1]} → ${plan.background.fit_preview.target_size[0]} × ${plan.background.fit_preview.target_size[1]}, cropping ${(plan.background.fit_preview.cropped_source_area_fraction * 100).toFixed(2)}% of source area; aspect preserved, never stretched.`}
                    </p>
                  )}
                </div>
              )}
              {(plan.warnings ?? []).length > 0 && (
                <div className="plan-warnings">
                  {(plan.warnings ?? []).map((warning) => (
                    <p key={warning}>
                      <AlertTriangle size={13} /> {warning}
                    </p>
                  ))}
                </div>
              )}
              <div className="plan-candidate-list" data-testid="collection-plan">
                {plan.candidates.map((candidate) => (
                  <div className="plan-candidate-row" key={candidate.id}>
                    <span className="candidate-index">{candidate.id}</span>
                    <div>
                      <strong>{candidate.label}</strong>
                      <small>
                        {candidate.mode} · {candidate.backend}
                        {candidate.model
                          ? ` · ${candidate.model.split("/").pop()}`
                          : ""}
                        {candidate.quantization
                          ? ` · ${candidate.quantization.toUpperCase()}`
                          : ""}
                      </small>
                    </div>
                    <div className="plan-candidate-params">
                      {candidate.seed != null && <span>Seed {candidate.seed}</span>}
                      {candidate.width && candidate.height && (
                        <span>
                          {candidate.width} × {candidate.height}
                        </span>
                      )}
                      {candidate.steps != null && <span>{candidate.steps} steps</span>}
                    </div>
                    <span className="plan-candidate-cost">
                      {candidate.estimated_usd > 0
                        ? `USD ${candidate.estimated_usd.toFixed(4)}`
                        : "Local"}
                    </span>
                  </div>
                ))}
              </div>
              <div className="plan-hash">
                <span className="context">Immutable plan hash</span>
                <code>{plan.plan_hash}</code>
              </div>
              {cloudMethods.length > 0 && (
                <div className="cloud-auth-panel plan-cloud-auth">
                  <div className="cloud-auth-head">
                    <span className="cloud-icon">
                      <Cloud size={16} />
                    </span>
                    <div>
                      <span className="context">Cloud authorization</span>
                      <h3>Confirm before generation</h3>
                    </div>
                  </div>
                  <p>
                    This collection includes {cloudMethods.length} cloud method
                    {cloudMethods.length === 1 ? "" : "s"} with an estimated
                    total of{" "}
                    <strong>
                      {estimatedCredits.toFixed(2)} BFL credits · USD{" "}
                      {estimatedUsd.toFixed(4)}
                    </strong>
                    .
                  </p>
                  {needsTransfer && (
                    <p className="cloud-disclosure">
                      Creative cloud candidates transmit the selected product
                      reference image to Black Forest Labs (BFL). Hybrid cloud
                      candidates send only the scene text prompt.
                    </p>
                  )}
                  <label className="checkbox-row">
                    <input
                      type="checkbox"
                      aria-label="Authorize estimated collection cloud cost"
                      checked={cloudAcknowledged}
                      onChange={(event) =>
                        setCloudAcknowledged(event.target.checked)
                      }
                    />
                    Authorize the estimated cloud cost for this collection
                  </label>
                  {needsTransfer && (
                    <label className="checkbox-row">
                      <input
                        type="checkbox"
                        aria-label="Authorize product reference transfer to BFL"
                        checked={cloudTransferAcknowledged}
                        onChange={(event) =>
                          setCloudTransferAcknowledged(event.target.checked)
                        }
                      />
                      Authorize product reference transfer to Black Forest Labs
                    </label>
                  )}
                  <label className="field cloud-budget">
                    <span>Max authorized USD</span>
                    <input
                      type="number"
                      step="0.001"
                      min="0"
                      aria-label="Max authorized collection USD"
                      value={cloudMaxUsd}
                      onChange={(event) => setCloudMaxUsd(event.target.value)}
                    />
                  </label>
                </div>
              )}
            </div>
          )}
        </motion.section>
      </div>

      <footer className="create-actionbar">
        <details className="collection-summary-compact">
          <summary>
            <Layers size={14} />
            <strong>{collectionName.trim() || "Untitled collection"}</strong>
            <span className="summary-chip">
              {reference ? "Reference ready" : "No reference"}
            </span>
            <span className="summary-chip">
              {selectedScene ? selectedScene.name : "No scene"}
            </span>
            <span className="summary-chip">
              {totalCandidates} candidate{totalCandidates === 1 ? "" : "s"}
            </span>
            <span className="summary-chip">
              {estimatedUsd > 0
                ? `USD ${estimatedUsd.toFixed(4)} est.`
                : "USD 0.00 direct"}
            </span>
          </summary>
          <div className="summary-popover">
            <div className="summary-block">
              <span>Reference</span>
              {reference ? (
                <>
                  <strong>{reference.display_name}</strong>
                  <small>
                    {(reference.original_width || reference.width) !==
                      (reference.normalized_width || reference.width) ||
                    (reference.original_height || reference.height) !==
                      (reference.normalized_height || reference.height)
                      ? `${reference.original_width} × ${reference.original_height} → ${reference.normalized_width} × ${reference.normalized_height}`
                      : `${reference.width} × ${reference.height}`}
                  </small>
                </>
              ) : (
                <em>Not selected</em>
              )}
            </div>
            <div className="summary-block">
              <span>Scene</span>
              {selectedScene ? (
                <>
                  <strong>{selectedScene.name}</strong>
                  <small>
                    {MODE_LABELS[sceneMode] ?? sceneMode}
                    {sceneMode === "scene_locked" &&
                      ` · ${selectedBackgroundLabel ?? "background required"}`}
                  </small>
                </>
              ) : (
                <em>Not selected</em>
              )}
            </div>
            <div className="summary-block">
              <span>Methods</span>
              {selectedMethods.length ? (
                <ul className="summary-methods">
                  {selectedMethods.map((method) => (
                    <li key={method.id}>
                      <span>{method.label}</span>
                      <strong>× {counts[method.id] ?? 1}</strong>
                    </li>
                  ))}
                </ul>
              ) : (
                <em>No methods selected</em>
              )}
            </div>
            <div className="summary-note">
              <Lock size={13} />
              <span>
                No fallback or automatic paid retries. Review decisions are not
                commercial publication approval.
              </span>
            </div>
          </div>
        </details>
        <div className="create-action-buttons">
          <button
            className="secondary-button"
            disabled={backDisabled}
            onClick={() => {
              if (step > 1) setStep(step - 1);
            }}
          >
            <ArrowLeft size={14} /> Back
          </button>
          <button
            className="primary-button"
            disabled={primaryDisabled}
            onClick={continueFromStep}
          >
            {primaryLabel} <ArrowRight size={14} />
          </button>
        </div>
      </footer>
    </main>
  );
}
