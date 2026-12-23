import { useEffect, useMemo, useRef, useState, type DragEvent } from "react";
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  ArrowUpRight,
  Ban,
  CheckCircle2,
  Columns2,
  Cpu,
  Film,
  Focus,
  FolderOpen,
  Image as ImageIcon,
  Layers3,
  LoaderCircle,
  PanelLeft,
  PanelRight,
  Plus,
  ScanLine,
  SlidersHorizontal,
  Trash2,
  Upload,
  X,
  XCircle,
} from "lucide-react";
import {
  errorMessage,
  img,
  read,
  shortId,
  uploadUrl,
  type BackgroundOption,
  type Capabilities,
  type GenerationJob,
  type GenerationRequest,
  type Mode,
  type UploadInfo,
  type Workspace,
} from "../data";
import { Empty, Row, Section } from "./Common";
import { UPLOAD_ACCEPT, isFileDrag, uploadImageFile } from "../upload";

type BriefMode = "structured" | "raw";
type HybridSource = "generate" | "supply";
type BackgroundDraft =
  | { kind: "upload"; info: UploadInfo }
  | { kind: "archive"; option: BackgroundOption }
  | null;

type DraftState = {
  mode: Mode;
  references: UploadInfo[];
  briefMode: BriefMode;
  brief: {
    scene: string;
    surface: string;
    lighting: string;
    composition: string;
    mood: string;
    raw_prompt: string;
  };
  hybridSource: HybridSource;
  background: BackgroundDraft;
  backend: string;
  model: string;
  quantization: string;
  cloudCostAcknowledged: boolean;
  cloudReferenceTransferAcknowledged: boolean;
  cloudMaxAuthorizedUsd: number;
  seed: number;
  steps: number;
  width: number;
  height: number;
  shadow: {
    enabled: boolean;
    opacity: number;
    offset_x: number;
    offset_y: number;
    spread: number;
    softness: number;
  };
  alpha: { opaque_threshold: number; transparent_threshold: number };
};

const DRAFT_KEY = "objectloom.studio.generation-draft.v1";
const JOB_KEY = "objectloom.studio.generation-job.v1";
const EMPTY_BRIEF = {
  scene: "",
  surface: "",
  lighting: "",
  composition: "",
  mood: "",
  raw_prompt: "",
};

function defaultDraft(): DraftState {
  return {
    mode: "creative",
    references: [],
    briefMode: "structured",
    brief: { ...EMPTY_BRIEF },
    hybridSource: "generate",
    background: null,
    backend: "local",
    model: "",
    quantization: "q8",
    cloudCostAcknowledged: false,
    cloudReferenceTransferAcknowledged: false,
    cloudMaxAuthorizedUsd: 0.01,
    seed: 42,
    steps: 16,
    width: 1024,
    height: 1024,
    shadow: {
      enabled: true,
      opacity: 0.5,
      offset_x: 0,
      offset_y: 8,
      spread: 0.85,
      softness: 24,
    },
    alpha: { opaque_threshold: 250, transparent_threshold: 0 },
  };
}

function loadDraft(): DraftState {
  const base = defaultDraft();
  try {
    const raw = localStorage.getItem(DRAFT_KEY);
    if (!raw) return base;
    const parsed = JSON.parse(raw) as Partial<DraftState>;
    if (!parsed || typeof parsed !== "object") return base;
    const mode: Mode =
      parsed.mode === "fidelity" ||
      parsed.mode === "creative" ||
      parsed.mode === "hybrid"
        ? parsed.mode
        : base.mode;
    const background =
      parsed.background &&
      typeof parsed.background === "object" &&
      "kind" in parsed.background
        ? (parsed.background as BackgroundDraft)
        : null;
    return {
      ...base,
      ...parsed,
      mode,
      references: Array.isArray(parsed.references)
        ? parsed.references.filter(
            (r): r is UploadInfo =>
              !!r && typeof r.id === "string" && typeof r.display_name === "string",
          )
        : [],
      brief: { ...base.brief, ...(parsed.brief ?? {}) },
      shadow: { ...base.shadow, ...(parsed.shadow ?? {}) },
      alpha: { ...base.alpha, ...(parsed.alpha ?? {}) },
      briefMode: parsed.briefMode === "raw" ? "raw" : "structured",
      hybridSource: parsed.hybridSource === "supply" ? "supply" : "generate",
      cloudCostAcknowledged: parsed.cloudCostAcknowledged === true,
      cloudReferenceTransferAcknowledged:
        parsed.cloudReferenceTransferAcknowledged === true,
      cloudMaxAuthorizedUsd:
        typeof parsed.cloudMaxAuthorizedUsd === "number" &&
        Number.isFinite(parsed.cloudMaxAuthorizedUsd)
          ? parsed.cloudMaxAuthorizedUsd
          : base.cloudMaxAuthorizedUsd,
      background,
    };
  } catch {
    return base;
  }
}

function briefHasContent(draft: DraftState): boolean {
  if (draft.briefMode === "raw") return draft.brief.raw_prompt.trim().length > 0;
  return (
    draft.brief.scene.trim().length > 0 ||
    draft.brief.surface.trim().length > 0 ||
    draft.brief.lighting.trim().length > 0 ||
    draft.brief.composition.trim().length > 0 ||
    draft.brief.mood.trim().length > 0
  );
}

type CloudModelSpec = NonNullable<
  NonNullable<Capabilities["backends"][number]["model_capabilities"]>[number]
>;
type CloudEstimate = {
  credits: number;
  usd: number;
  tier?: string;
  basis: string;
};

function estimateCloudCost(
  spec: CloudModelSpec | undefined,
  pricing: Capabilities["backends"][number]["pricing"] | null,
  width: number,
  height: number,
): CloudEstimate | null {
  const modelPricing = spec?.pricing ?? pricing;
  const tiers = spec?.pricing_tiers ?? pricing?.pricing_tiers ?? [];
  if (tiers.length) {
    const pixels = width * height;
    const tier =
      tiers.find((item) => pixels <= item.max_output_pixels) ??
      tiers[tiers.length - 1];
    if (tier) {
      return {
        credits: tier.credits,
        usd: tier.usd,
        tier: tier.tier,
        basis: `FLUX 3.1 Image Quality conservative output tier ${tier.tier} for ${width}x${height} (${pixels} pixels); list price ${tier.credits} credits = USD ${tier.usd.toFixed(4)}. ${modelPricing?.basis ?? ""}`,
      };
    }
  }
  if (!modelPricing) return null;
  return {
    credits: modelPricing.estimated_credits_per_image,
    usd: modelPricing.estimated_usd_per_image,
    basis: modelPricing.basis,
  };
}

function buildRequest(
  draft: DraftState,
  backend: "local" | "cloud",
  cloudEstimate: CloudEstimate | null,
  cloudModels: string[],
): GenerationRequest {
  const structured = {
    scene: draft.brief.scene,
    surface: draft.brief.surface,
    lighting: draft.brief.lighting,
    composition: draft.brief.composition,
    mood: draft.brief.mood,
    raw_prompt: draft.briefMode === "raw" ? draft.brief.raw_prompt : null,
  };
  const sceneOnlyStructured = {
    contract: "objectloom.scene_only_brief.v1" as const,
    ...structured,
  };
  const request: GenerationRequest = {
    mode: draft.mode,
    reference_upload_ids: draft.references.map((r) => r.id),
    brief: structured,
    seed: draft.seed,
    steps: draft.steps,
    width: draft.width,
    height: draft.height,
    shadow: { ...draft.shadow },
    alpha_policy: { ...draft.alpha },
  };
  const setBackground = () => {
    if (!draft.background) return;
    if (draft.background.kind === "upload") {
      request.background_upload_id = draft.background.info.id;
    } else {
      request.historical_background = {
        run_id: draft.background.option.run_id,
        artifact_key: draft.background.option.artifact_key,
      };
    }
  };
  const setCloudAuthorization = () => {
    if (cloudEstimate) {
      request.cloud_cost_authorization = {
        provider: "bfl",
        acknowledged: draft.cloudCostAcknowledged,
        estimated_credits: cloudEstimate.credits,
        estimated_usd: cloudEstimate.usd,
        max_authorized_usd: draft.cloudMaxAuthorizedUsd,
        reference_transfer_acknowledged:
          draft.cloudReferenceTransferAcknowledged,
      };
    }
  };
  if (draft.mode === "fidelity") {
    request.brief = { ...EMPTY_BRIEF, raw_prompt: null };
    setBackground();
  } else if (draft.mode === "creative") {
    request.backend = backend;
    if (backend === "cloud") {
      request.model =
        draft.model && cloudModels.includes(draft.model) ? draft.model : null;
      request.quantization = null;
      setCloudAuthorization();
    } else {
      request.model = draft.model || null;
      request.quantization = draft.quantization || null;
    }
  } else if (draft.hybridSource === "supply") {
    request.brief = { ...EMPTY_BRIEF, raw_prompt: null };
    setBackground();
  } else {
    // Hybrid empty-scene generation uses the explicit scene-only contract;
    // the legacy creative brief is never passed to empty-scene generation.
    request.brief = { ...EMPTY_BRIEF, raw_prompt: null };
    request.scene_only_brief = sceneOnlyStructured;
    request.backend = backend;
    if (backend === "cloud") {
      request.model =
        draft.model && cloudModels.includes(draft.model) ? draft.model : null;
      request.quantization = null;
      setCloudAuthorization();
    } else {
      request.model = draft.model || null;
      request.quantization = draft.quantization || null;
    }
  }
  return request;
}

function delay(ms: number, signal: AbortSignal) {
  return new Promise<void>((resolve) => {
    const timer = window.setTimeout(resolve, ms);
    signal.addEventListener(
      "abort",
      () => {
        window.clearTimeout(timer);
        resolve();
      },
      { once: true },
    );
  });
}

function modelForQuantization(quantization: string, caps: Capabilities | null) {
  const models =
    caps?.backends.find((b) => b.id === "local")?.supported_models ?? [];
  if (quantization === "q4")
    return (
      models.find((m) => m.endsWith("-q4")) ??
      "mflux-community/flux-3-image-klein-mflux-q4"
    );
  if (quantization === "bf16")
    return (
      models.find((m) => m.endsWith("-bf16")) ??
      "mflux-community/flux-3-image-klein-mflux-bf16"
    );
  return (
    models.find((m) => m.endsWith("-q8")) ??
    "mflux-community/flux-3-image-klein-mflux-q8"
  );
}

function modelLabel(model: string) {
  const known = model.replace("mflux-community/flux-3-image-klein-mflux-", "");
  if (known !== model) return `FLUX 3 Image Klein · ${known.toUpperCase()}`;
  return model;
}

type Props = {
  go: (v: Workspace, id?: string) => void;
  onGenerated: (runId: string) => Promise<void>;
};

export function NewGeneration({ go, onGenerated }: Props) {
  const [draft, setDraft] = useState<DraftState>(loadDraft);
  const [caps, setCaps] = useState<Capabilities | null>(null);
  const [capsError, setCapsError] = useState(false);
  const [backgrounds, setBackgrounds] = useState<BackgroundOption[]>([]);
  const [backgroundsLoaded, setBackgroundsLoaded] = useState(false);
  const [job, setJob] = useState<GenerationJob | null>(null);
  const [jobBase, setJobBase] = useState<{
    elapsed: number;
    at: number;
  } | null>(null);
  const [tick, setTick] = useState(0);
  const [submitting, setSubmitting] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [uploading, setUploading] = useState<"reference" | "background" | null>(
    null,
  );
  const [uploadStatus, setUploadStatus] = useState<string | null>(null);
  const [draggingReference, setDraggingReference] = useState(false);
  const [previewKey, setPreviewKey] = useState("");
  const [showRail, setShowRail] = useState(false);
  const [inspector, setInspector] = useState(false);
  const refsInput = useRef<HTMLInputElement>(null);
  const bgInput = useRef<HTMLInputElement>(null);
  const pollRef = useRef<AbortController | null>(null);
  const pendingKeyRef = useRef<{ key: string; body: string } | null>(null);
  const onGeneratedRef = useRef(onGenerated);
  onGeneratedRef.current = onGenerated;

  useEffect(() => {
    try {
      localStorage.setItem(DRAFT_KEY, JSON.stringify(draft));
    } catch {
      // Local draft persistence is best-effort and never blocks the workflow.
    }
  }, [draft]);

  useEffect(() => {
    function preventFileNavigation(event: globalThis.DragEvent) {
      if (
        event.dataTransfer &&
        Array.from(event.dataTransfer.types ?? []).includes("Files")
      ) {
        event.preventDefault();
      }
    }
    window.addEventListener("dragover", preventFileNavigation);
    window.addEventListener("drop", preventFileNavigation);
    return () => {
      window.removeEventListener("dragover", preventFileNavigation);
      window.removeEventListener("drop", preventFileNavigation);
    };
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    read<Capabilities>("capabilities", controller.signal)
      .then(setCaps)
      .catch(() => {
        if (!controller.signal.aborted) setCapsError(true);
      });
    read<BackgroundOption[]>("backgrounds", controller.signal)
      .then((items) => {
        setBackgrounds(items);
        setBackgroundsLoaded(true);
      })
      .catch(() => {
        if (!controller.signal.aborted) setBackgroundsLoaded(true);
      });
    return () => controller.abort();
  }, []);

  const applyJob = (next: GenerationJob) => {
    setJob(next);
    setJobBase(
      next.elapsed_seconds != null
        ? { elapsed: next.elapsed_seconds, at: performance.now() }
        : null,
    );
    try {
      localStorage.setItem(JOB_KEY, next.id);
    } catch {
      // ignore storage failures
    }
  };

  const startPollingRef = useRef<(id: string) => void>(() => undefined);
  startPollingRef.current = (id: string) => {
    pollRef.current?.abort();
    const controller = new AbortController();
    pollRef.current = controller;
    const poll = async () => {
      while (!controller.signal.aborted) {
        let next: GenerationJob;
        try {
          const response = await fetch(
            "/api/v1/jobs/" + encodeURIComponent(id),
            { signal: controller.signal },
          );
          if (!response.ok) throw new Error("Status unavailable");
          next = (await response.json()) as GenerationJob;
        } catch {
          if (controller.signal.aborted) return;
          setFormError("The local job status could not be read. Retrying…");
          await delay(800, controller.signal);
          continue;
        }
        applyJob(next);
        if (next.status === "succeeded") {
          if (next.run_id) {
            try {
              await onGeneratedRef.current(next.run_id);
            } catch {
              setFormError("The new run was created but could not be selected.");
            }
          }
          return;
        }
        if (next.status === "failed" || next.status === "cancelled") return;
        await delay(350, controller.signal);
      }
    };
    void poll();
  };

  useEffect(() => {
    const saved = localStorage.getItem(JOB_KEY);
    if (saved) {
      const controller = new AbortController();
      fetch("/api/v1/jobs/" + encodeURIComponent(saved), {
        signal: controller.signal,
      })
        .then(async (response) =>
          response.ok ? ((await response.json()) as GenerationJob) : null,
        )
        .then((restored) => {
          if (!restored) {
            localStorage.removeItem(JOB_KEY);
            return;
          }
          applyJob(restored);
          if (restored.status === "queued" || restored.status === "running") {
            startPollingRef.current(restored.id);
          }
        })
        .catch(() => undefined);
      return () => controller.abort();
    }
    const cleanup = () => pollRef.current?.abort();
    window.addEventListener("beforeunload", cleanup);
    return () => {
      cleanup();
      window.removeEventListener("beforeunload", cleanup);
    };
  }, []);

  useEffect(
    () => () => {
      pollRef.current?.abort();
    },
    [],
  );

  useEffect(() => {
    if (job?.status !== "queued" && job?.status !== "running") return;
    const timer = window.setInterval(() => setTick(performance.now()), 100);
    return () => window.clearInterval(timer);
  }, [job?.status]);

  const active =
    job?.status === "queued" || job?.status === "running" || submitting;
  const elapsed = useMemo(() => {
    if (!job) return null;
    if (job.status === "running" && jobBase) {
      return (
        jobBase.elapsed +
        Math.max(0, (Math.max(tick, jobBase.at) - jobBase.at) / 1000)
      );
    }
    return job.elapsed_seconds ?? null;
  }, [job, jobBase, tick]);

  const localBackend = caps?.backends.find((b) => b.id === "local");
  const cloudBackend = caps?.backends.find((b) => b.id === "cloud");
  const maxRefs =
    localBackend?.max_reference_images ?? caps?.max_reference_images ?? 10;
  const maxUploadBytes = caps?.max_upload_bytes ?? 25 * 1024 * 1024;
  const maxSourceImagePixels =
    caps?.max_source_image_pixels ?? 64_000_000;
  const maxJobInputBytes = caps?.max_job_input_bytes ?? 100 * 1024 * 1024;
  const maxJobInputPixels = caps?.max_job_input_pixels ?? 48_000_000;
  const verifiedQuantizations = localBackend?.verified_quantizations ?? [
    "q8",
    "q4",
  ];
  const unverifiedQuantizations = localBackend?.unverified_quantizations ?? [
    "bf16",
  ];
  const defaultQuantization = localBackend?.default_quantization ?? "q8";
  const quantizationText = (q: string) =>
    q === defaultQuantization
      ? `${q} · validated default`
      : unverifiedQuantizations.includes(q)
        ? `${q} · unverified`
        : verifiedQuantizations.includes(q)
          ? q
          : q;
  const cloudEnabled = Boolean(cloudBackend?.enabled);
  const localComponents = caps?.runtime_status?.local_components ?? null;
  const localReadyForMode =
    caps?.fixture_mode === true
      ? Boolean(localBackend?.enabled)
      : localComponents
        ? draft.mode === "creative"
          ? Boolean(
              localComponents.mflux_edit_cli && localComponents.mflux_q8_cached,
            )
          : draft.mode === "fidelity" ||
              (draft.mode === "hybrid" && draft.hybridSource === "supply")
            ? Boolean(
                localComponents.vision_dependencies &&
                  localComponents.vision_model_cached,
              )
            : Boolean(
                localComponents.mflux_scene_cli &&
                  localComponents.mflux_q8_cached &&
                  localComponents.vision_dependencies &&
                  localComponents.vision_model_cached,
              )
        : Boolean(localBackend?.enabled);
  const localModeReason = localReadyForMode
    ? null
    : caps?.runtime_status?.local_reason ??
      localBackend?.reason ??
      "Local runtime prerequisites are unavailable for this mode in the Studio Python environment. Start Studio with the existing local/vision environment and cached models (see docs/QUICKSTART.md).";
  const cloudPricing = cloudBackend?.pricing ?? null;
  const cloudModels = cloudBackend?.supported_models ?? [
    "flux-3-image-klein",
  ];
  const cloudModelSpecs = cloudBackend?.model_capabilities ?? [];
  const cloudModelMap = new Map(cloudModelSpecs.map((spec) => [spec.model, spec]));
  const effectiveBackend: "local" | "cloud" =
    draft.backend === "cloud" && cloudEnabled ? "cloud" : "local";
  const selectedCloudModel =
    effectiveBackend === "cloud"
      ? draft.model || cloudBackend?.default_model || cloudModels[0] || ""
      : "";
  const selectedCloudSpec =
    effectiveBackend === "cloud"
      ? cloudModelMap.get(selectedCloudModel)
      : undefined;
  const cloudEstimate = estimateCloudCost(
    selectedCloudSpec,
    cloudPricing,
    draft.width,
    draft.height,
  );
  const selectedOperations = selectedCloudSpec?.operations ?? [];
  const selectedModes = selectedCloudSpec?.modes ?? ["creative", "hybrid"];
  const cloudNeedsReference =
    !!selectedCloudSpec &&
    selectedOperations.length > 0 &&
    selectedOperations.every((op) => op === "reference_edit");
  const cloudModelCompatible =
    !selectedCloudSpec ||
    (selectedModes.includes(draft.mode) &&
      (!cloudNeedsReference || draft.references.length > 0));
  const supportsCloudSeed = !(
    effectiveBackend === "cloud" &&
    selectedCloudSpec &&
    !selectedCloudSpec.supports_seed
  );
  const supportsCloudSteps = !(
    effectiveBackend === "cloud" &&
    selectedCloudSpec &&
    !selectedCloudSpec.supports_steps
  );
  const widthStep =
    effectiveBackend === "cloud" && selectedCloudSpec
      ? selectedCloudSpec.dimension_multiple_of ?? 1
      : 16;
  const widthMin =
    effectiveBackend === "cloud" && selectedCloudSpec?.min_width
      ? selectedCloudSpec.min_width
      : 16;
  const heightMin =
    effectiveBackend === "cloud" && selectedCloudSpec?.min_height
      ? selectedCloudSpec.min_height
      : 16;
  const widthMax =
    effectiveBackend === "cloud" && selectedCloudSpec?.max_width
      ? selectedCloudSpec.max_width
      : 4096;
  const heightMax =
    effectiveBackend === "cloud" && selectedCloudSpec?.max_height
      ? selectedCloudSpec.max_height
      : 4096;

  useEffect(() => {
    if (effectiveBackend === "cloud" && draft.model && !cloudModelCompatible) {
      setDraft((current) => ({
        ...current,
        model: "",
        cloudCostAcknowledged: false,
        cloudReferenceTransferAcknowledged: false,
      }));
    }
  }, [effectiveBackend, draft.model, cloudModelCompatible]);

  const previewItems = useMemo(() => {
    const items: {
      key: string;
      label: string;
      src: string;
      width: number;
      height: number;
      alt: string;
    }[] = draft.references.map((ref, index) => ({
      key: `ref:${ref.id}`,
      label: `Reference ${String(index + 1).padStart(2, "0")} · ${ref.display_name}`,
      src: uploadUrl(ref.id),
      width: ref.width,
      height: ref.height,
      alt: `Reference ${ref.display_name}`,
    }));
    if (
      draft.background &&
      (draft.mode === "fidelity" ||
        (draft.mode === "hybrid" && draft.hybridSource === "supply"))
    ) {
      if (draft.background.kind === "upload") {
        const info = draft.background.info;
        items.push({
          key: "background",
          label: `Background · ${info.display_name}`,
          src: uploadUrl(info.id),
          width: info.width,
          height: info.height,
          alt: `Background ${info.display_name}`,
        });
      } else {
        const option = draft.background.option;
        items.push({
          key: "background",
          label: option.label,
          src: img(option.run_id, option.artifact_key),
          width: option.width,
          height: option.height,
          alt: "Historical background",
        });
      }
    }
    return items;
  }, [draft.references, draft.background, draft.mode, draft.hybridSource]);
  const activePreview =
    previewItems.find((item) => item.key === previewKey) ?? previewItems[0];

  const modeTitle: Record<Mode, string> = {
    fidelity: "Fidelity",
    creative: "Creative",
    hybrid: "Hybrid",
  };
  const modeHelp: Record<Mode, string> = {
    fidelity: "Pixel-preserving composite on a supplied background.",
    creative: "Generative scene synthesis from a brief and optional references.",
    hybrid: "Generated or supplied scene with exact product pixels and shadows.",
  };

  const setMode = (mode: Mode) => {
    setFormError(null);
    setDraft((current) => ({
      ...current,
      mode,
      references:
        mode === "creative"
          ? current.references
          : current.references.slice(0, 1),
      cloudCostAcknowledged: false,
      cloudReferenceTransferAcknowledged: false,
    }));
  };

  async function handleReferenceFiles(files: FileList | File[] | null) {
    if (!files || !files.length || uploading === "reference") return;
    const list = Array.from(files);
    setFormError(null);
    if (draft.mode !== "creative" && draft.references.length + list.length > 1) {
      setFormError("Fidelity and Hybrid modes accept exactly one reference image.");
      if (refsInput.current) refsInput.current.value = "";
      return;
    }
    if (draft.references.length + list.length > maxRefs) {
      setFormError(`At most ${maxRefs} reference images are supported.`);
      if (refsInput.current) refsInput.current.value = "";
      return;
    }
    const oversized = list.find((file) => file.size > maxUploadBytes);
    if (oversized) {
      setFormError(
        `"${oversized.name}" exceeds the ${Math.round(maxUploadBytes / (1024 * 1024))} MiB upload limit.`,
      );
      if (refsInput.current) refsInput.current.value = "";
      return;
    }
    setUploading("reference");
    setUploadStatus(
      `Uploading ${list.length} reference image${list.length === 1 ? "" : "s"}…`,
    );
    try {
      const added: UploadInfo[] = [];
      for (const file of list) {
        added.push(await uploadImageFile(file, "reference"));
      }
      setDraft((current) => ({
        ...current,
        references: [...current.references, ...added],
        cloudCostAcknowledged: false,
        cloudReferenceTransferAcknowledged: false,
      }));
      if (!activePreview && added[0]) setPreviewKey(`ref:${added[0].id}`);
      setUploadStatus(
        `Uploaded ${added.length} reference image${added.length === 1 ? "" : "s"} · original bytes preserved · working copy normalized`,
      );
    } catch (error) {
      setUploadStatus(null);
      setFormError(
        error instanceof Error ? error.message : "The image could not be uploaded.",
      );
    } finally {
      setUploading(null);
      if (refsInput.current) refsInput.current.value = "";
    }
  }

  function onReferenceDragOver(event: DragEvent<HTMLDivElement>) {
    if (!isFileDrag(event)) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = "copy";
    setDraggingReference(true);
  }

  function onReferenceDragLeave(event: DragEvent<HTMLDivElement>) {
    if (
      event.relatedTarget &&
      event.currentTarget.contains(event.relatedTarget as Node)
    ) {
      return;
    }
    setDraggingReference(false);
  }

  function onReferenceDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    event.stopPropagation();
    setDraggingReference(false);
    const dropped = Array.from(event.dataTransfer.files ?? []);
    if (dropped.length) void handleReferenceFiles(dropped);
  }

  async function handleBackgroundFile(files: FileList | null) {
    if (!files || !files.length) return;
    const file = files[0];
    setFormError(null);
    if (file.size > maxUploadBytes) {
      setFormError(
        `"${file.name}" exceeds the ${Math.round(maxUploadBytes / (1024 * 1024))} MiB upload limit.`,
      );
      if (bgInput.current) bgInput.current.value = "";
      return;
    }
    setUploading("background");
    try {
      const info = await uploadImageFile(file, "background");
      setDraft((current) => ({
        ...current,
        background: { kind: "upload", info },
      }));
      setPreviewKey("background");
    } catch (error) {
      setFormError(
        error instanceof Error ? error.message : "The image could not be uploaded.",
      );
    } finally {
      setUploading(null);
      if (bgInput.current) bgInput.current.value = "";
    }
  }

  function moveReference(index: number, direction: -1 | 1) {
    setDraft((current) => {
      const target = index + direction;
      if (target < 0 || target >= current.references.length) return current;
      const next = [...current.references];
      [next[index], next[target]] = [next[target], next[index]];
      return { ...current, references: next };
    });
  }

  function removeReference(id: string) {
    setDraft((current) => ({
      ...current,
      references: current.references.filter((ref) => ref.id !== id),
      cloudCostAcknowledged: false,
      cloudReferenceTransferAcknowledged: false,
    }));
    setPreviewKey((key) => (key === `ref:${id}` ? "" : key));
  }

  async function handleSubmit() {
    if (submitting || active) return;
    setFormError(null);
    if (!caps) {
      setFormError("Loading engine capabilities. Try again in a moment.");
      return;
    }
    if (draft.mode !== "creative" && draft.references.length !== 1) {
      setFormError(`${modeTitle[draft.mode]} mode requires exactly one reference image.`);
      return;
    }
    const needsBackground =
      draft.mode === "fidelity" ||
      (draft.mode === "hybrid" && draft.hybridSource === "supply");
    if (needsBackground && !draft.background) {
      setFormError("Choose a background image for this mode.");
      return;
    }
    if (
      (draft.mode === "creative" ||
        (draft.mode === "hybrid" && draft.hybridSource === "generate")) &&
      !briefHasContent(draft)
    ) {
      setFormError("Describe the scene or provide a raw prompt.");
      return;
    }
    if (draft.mode === "creative") {
      const effectiveSpec =
        effectiveBackend === "cloud" ? selectedCloudSpec : undefined;
      const multiple =
        effectiveBackend === "cloud" && effectiveSpec
          ? effectiveSpec.dimension_multiple_of
          : 16;
      if (
        multiple &&
        (draft.width % multiple !== 0 || draft.height % multiple !== 0)
      ) {
        setFormError(`Width and height must be multiples of ${multiple} pixels.`);
        return;
      }
      if (effectiveBackend === "cloud" && effectiveSpec) {
        if (
          effectiveSpec.min_width &&
          draft.width < effectiveSpec.min_width
        ) {
          setFormError(
            `Width must be at least ${effectiveSpec.min_width} pixels for ${effectiveSpec.label}.`,
          );
          return;
        }
        if (
          effectiveSpec.min_height &&
          draft.height < effectiveSpec.min_height
        ) {
          setFormError(
            `Height must be at least ${effectiveSpec.min_height} pixels for ${effectiveSpec.label}.`,
          );
          return;
        }
        if (effectiveSpec.max_width && draft.width > effectiveSpec.max_width) {
          setFormError(
            `Width must not exceed ${effectiveSpec.max_width} pixels.`,
          );
          return;
        }
        if (effectiveSpec.max_height && draft.height > effectiveSpec.max_height) {
          setFormError(
            `Height must not exceed ${effectiveSpec.max_height} pixels.`,
          );
          return;
        }
        const pixels = draft.width * draft.height;
        if (
          (effectiveSpec.min_pixels && pixels < effectiveSpec.min_pixels) ||
          (effectiveSpec.max_pixels && pixels > effectiveSpec.max_pixels)
        ) {
          setFormError(
            `${effectiveSpec.label} supports output areas between ${effectiveSpec.min_pixels ?? 1} and ${effectiveSpec.max_pixels ?? "unbounded"} pixels.`,
          );
          return;
        }
        if (
          effectiveSpec.max_aspect_ratio &&
          Math.max(draft.width / draft.height, draft.height / draft.width) >
            effectiveSpec.max_aspect_ratio
        ) {
          setFormError(
            `${effectiveSpec.label} requires an aspect ratio within ${effectiveSpec.max_aspect_ratio}:1.`,
          );
          return;
        }
        if (
          !effectiveSpec.supports_text_to_image &&
          cloudNeedsReference &&
          draft.references.length === 0
        ) {
          setFormError(
            `${effectiveSpec.label} currently supports reference editing only; add a reference image.`,
          );
          return;
        }
      }
    }
    const inferenceActive =
      draft.mode === "creative" ||
      (draft.mode === "hybrid" && draft.hybridSource === "generate");
    if (effectiveBackend === "local" && !localReadyForMode) {
      setFormError(
        localModeReason ??
          "Local runtime is unavailable for this mode in the Studio Python environment.",
      );
      return;
    }
    if (inferenceActive && effectiveBackend === "cloud") {
      if (!cloudEnabled || !cloudEstimate) {
        setFormError(
          cloudBackend?.reason ?? "Cloud execution is not available on this server.",
        );
        return;
      }
      if (!draft.cloudCostAcknowledged) {
        setFormError("Authorize the estimated cloud cost for this job.");
        return;
      }
      if (draft.cloudMaxAuthorizedUsd + 1e-9 < cloudEstimate.usd) {
        setFormError(
          "Authorization threshold must cover the estimated cloud cost.",
        );
        return;
      }
      if (
        draft.mode === "creative" &&
        draft.references.length > 0 &&
        !draft.cloudReferenceTransferAcknowledged
      ) {
        setFormError(
          "Acknowledge that reference images are transmitted to BFL for Creative cloud reference editing.",
        );
        return;
      }
    }
    const body = buildRequest(
      draft,
      effectiveBackend,
      cloudEstimate,
      cloudModels,
    );
    const bodyString = JSON.stringify(body);
    const key =
      pendingKeyRef.current && pendingKeyRef.current.body === bodyString
        ? pendingKeyRef.current.key
        : crypto.randomUUID();
    pendingKeyRef.current = { key, body: bodyString };
    setSubmitting(true);
    try {
      const response = await fetch("/api/v1/generations", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Idempotency-Key": key,
        },
        body: bodyString,
      });
      const data: unknown = await response.json().catch(() => null);
      if (!response.ok) {
        pendingKeyRef.current = null;
        setFormError(errorMessage(data, "Generation could not be started."));
        setSubmitting(false);
        return;
      }
      pendingKeyRef.current = null;
      const created = data as GenerationJob;
      setDraft((current) => ({
        ...current,
        cloudCostAcknowledged: false,
        cloudReferenceTransferAcknowledged: false,
      }));
      applyJob(created);
      startPollingRef.current(created.id);
      setSubmitting(false);
    } catch {
      setFormError(
        "The local Studio could not be reached. Your draft is preserved.",
      );
      setSubmitting(false);
    }
  }

  async function handleCancel() {
    if (!job || !["queued", "running"].includes(job.status) || cancelling) return;
    setCancelling(true);
    setFormError(null);
    try {
      const response = await fetch(
        "/api/v1/jobs/" + encodeURIComponent(job.id) + "/cancel",
        { method: "POST" },
      );
      const data: unknown = await response.json().catch(() => null);
      if (!response.ok) {
        setFormError(errorMessage(data, "The job could not be cancelled."));
      } else {
        pollRef.current?.abort();
        applyJob(data as GenerationJob);
      }
    } catch {
      setFormError("The local Studio could not be reached.");
    } finally {
      setCancelling(false);
    }
  }

  const showBrief =
    draft.mode === "creative" ||
    (draft.mode === "hybrid" && draft.hybridSource === "generate");
  const showBackground =
    draft.mode === "fidelity" ||
    (draft.mode === "hybrid" && draft.hybridSource === "supply");
  const showInference =
    draft.mode === "creative" ||
    (draft.mode === "hybrid" && draft.hybridSource === "generate");
  const showAlpha = draft.mode !== "creative";
  const quantizations =
    localBackend?.supported_quantizations?.length
      ? localBackend.supported_quantizations
      : ["q8", "q4", "bf16"];
  const localModels = localBackend?.supported_models ?? [];
  const showCloudAuthorization = showInference && effectiveBackend === "cloud";

  return (
    <div
      className={
        "studio-grid generation-grid " + (inspector ? "with-inspector" : "")
      }
    >
      <aside className="source-rail">
        <div
          className={
            "generation-reference-drop-area" +
            (draggingReference ? " drag-over" : "")
          }
          onDragOver={onReferenceDragOver}
          onDragLeave={onReferenceDragLeave}
          onDrop={onReferenceDrop}
        >
        <div className="rail-heading">
          <span>
            <Layers3 /> References
          </span>
          <span className="counter">
            {String(draft.references.length).padStart(2, "0")}
          </span>
        </div>
        <input
          ref={refsInput}
          className="visually-hidden"
          type="file"
          accept={UPLOAD_ACCEPT}
          multiple={draft.mode === "creative"}
          aria-label="Upload reference image"
          onChange={(event) => {
            const files = Array.from(event.target.files ?? []);
            event.currentTarget.value = "";
            void handleReferenceFiles(files);
          }}
        />
        <button
          className="upload-button"
          onClick={() => refsInput.current?.click()}
          disabled={uploading !== null}
        >
          <Upload size={14} />
          {uploading === "reference" ? "Uploading…" : "Add reference"}
        </button>
        <p className="rail-hint">
          {draggingReference
            ? "Drop images here to add references"
            : draft.mode === "creative"
              ? `Optional · ordered · up to ${maxRefs} images`
              : "Required · one image"}
        </p>
        <p className="reference-upload-status" role="status">
          {draggingReference
            ? "Release to upload reference images"
            : (uploadStatus ?? "")}
        </p>
        <div className="reference-list">
          {draft.references.map((ref, index) => {
            const key = `ref:${ref.id}`;
            return (
              <div
                key={ref.id}
                className={
                  "generation-reference " +
                  (activePreview?.key === key ? "selected" : "")
                }
              >
                <button
                  className="reference-main"
                  aria-label={`Preview reference ${index + 1}: ${ref.display_name}`}
                  onClick={() => setPreviewKey(key)}
                >
                  <span className="order-badge">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <img src={uploadUrl(ref.id)} alt="" draggable={false} />
                  <span className="reference-meta">
                    <strong>{ref.display_name}</strong>
                    <small>
                      {ref.width} × {ref.height}
                    </small>
                  </span>
                </button>
                <div className="reference-actions">
                  <button
                    aria-label={`Move reference ${index + 1} up`}
                    disabled={index === 0}
                    onClick={() => moveReference(index, -1)}
                  >
                    <ArrowUp size={12} />
                  </button>
                  <button
                    aria-label={`Move reference ${index + 1} down`}
                    disabled={index === draft.references.length - 1}
                    onClick={() => moveReference(index, 1)}
                  >
                    <ArrowDown size={12} />
                  </button>
                  <button
                    aria-label={`Remove reference ${index + 1}`}
                    onClick={() => removeReference(ref.id)}
                  >
                    <Trash2 size={12} />
                  </button>
                </div>
              </div>
            );
          })}
          {!draft.references.length && (
            <p className="inset-note">
              {draft.mode === "creative"
                ? "Add a reference for editing, or generate from text only."
                : "Add one product reference photograph."}
            </p>
          )}
        </div>
        </div>
        <div className="rail-heading history">
          <span>
            <ImageIcon /> Background
          </span>
          <span className="counter">
            {draft.background &&
            (draft.mode === "fidelity" ||
              (draft.mode === "hybrid" && draft.hybridSource === "supply"))
              ? "01"
              : "00"}
          </span>
        </div>
        {draft.background &&
        (draft.mode === "fidelity" ||
          (draft.mode === "hybrid" && draft.hybridSource === "supply")) ? (
          <button
            className={
              "reference-tile background-tile " +
              (activePreview?.key === "background" ? "selected" : "")
            }
            onClick={() => setPreviewKey("background")}
          >
            {draft.background.kind === "upload" ? (
              <img
                src={uploadUrl(draft.background.info.id)}
                alt="Selected background"
                draggable={false}
              />
            ) : (
              <img
                src={img(
                  draft.background.option.run_id,
                  draft.background.option.artifact_key,
                )}
                alt="Selected historical background"
                draggable={false}
              />
            )}
            <div>
              <strong>
                {draft.background.kind === "upload"
                  ? draft.background.info.display_name
                  : draft.background.option.label}
              </strong>
              <small>
                {draft.background.kind === "upload"
                  ? draft.background.info.width +
                    " × " +
                    draft.background.info.height
                  : draft.background.option.width +
                    " × " +
                    draft.background.option.height}
              </small>
            </div>
          </button>
        ) : (
          <p className="inset-note">
            {draft.mode === "creative"
              ? "Creative mode builds a new scene; no background input is used."
              : draft.mode === "hybrid" && draft.hybridSource === "generate"
                ? "The scene will be generated from the brief."
                : "No background selected."}
          </p>
        )}
        <div className="rail-heading history">
          <span>
            <Film /> Run archive
          </span>
        </div>
        <button className="rail-footer" onClick={() => go("Gallery")}>
          <FolderOpen size={15} /> Open gallery <ArrowUpRight size={14} />
        </button>
      </aside>

      <main className="central">
        <div className="view-heading">
          <div>
            <div className="context">
              <button
                className="mobile-rail icon-btn"
                aria-label="Toggle source rail"
                onClick={() => setShowRail(!showRail)}
              >
                <PanelLeft size={16} />
              </button>
              <span className="sage-dot" />
              Configure new run <span>/</span> Historical runs stay unchanged
            </div>
            <h1>New Generation</h1>
          </div>
          <button
            className="mobile-inspector icon-btn"
            aria-label="Toggle configuration"
            onClick={() => setInspector(!inspector)}
          >
            <PanelRight size={17} />
          </button>
        </div>
        <div className="canvas-toolbar">
          <span className="tool-label">
            <Focus size={15} /> Source preview
          </span>
          <select
            aria-label="Previewed source"
            value={activePreview?.key ?? ""}
            disabled={!previewItems.length}
            onChange={(event) => setPreviewKey(event.target.value)}
          >
            {previewItems.length ? (
              previewItems.map((item) => (
                <option key={item.key} value={item.key}>
                  {item.label}
                </option>
              ))
            ) : (
              <option value="">No sources yet</option>
            )}
          </select>
        </div>
        {activePreview ? (
          <div className="viewport generation-preview">
            <img
              key={activePreview.key}
              src={activePreview.src}
              alt={activePreview.alt}
              width={activePreview.width}
              height={activePreview.height}
              draggable={false}
            />
          </div>
        ) : (
          <Empty title="No source selected">
            {draft.mode === "creative"
              ? "Add a reference photograph for reference-guided editing, or describe a scene to generate from text."
              : "Upload a reference photograph and choose a background to configure this run."}
          </Empty>
        )}
        {job && (
          <div
            className={"job-panel " + job.status}
            data-testid="job-panel"
            data-status={job.status}
            role="status"
          >
            <div className="job-icon">
              {job.status === "queued" && <LoaderCircle size={18} />}
              {job.status === "running" && <LoaderCircle size={18} />}
              {job.status === "succeeded" && <CheckCircle2 size={18} />}
              {job.status === "failed" && <AlertTriangle size={18} />}
              {job.status === "cancelled" && <Ban size={18} />}
            </div>
            <div className="job-copy">
              <strong className="job-title">
                {job.status === "queued"
                  ? job.summary.backend === "cloud"
                    ? "Queued for BFL Cloud generation"
                    : "Queued for local generation"
                  : job.status === "running"
                    ? job.summary.backend === "cloud"
                      ? "Running BFL Cloud inference"
                      : "Running local inference"
                    : job.status === "succeeded"
                      ? "Generation complete"
                      : job.status === "failed"
                        ? "Generation failed"
                        : "Generation cancelled"}
              </strong>
              <small>
                {job.mode === "evaluation" ? "Evaluation" : modeTitle[job.mode]}
                {job.summary.backend
                  ? " · " +
                    (job.summary.backend === "cloud"
                      ? "BFL Cloud"
                      : job.summary.backend === "local"
                        ? "MFLUX Local"
                        : job.summary.backend)
                  : ""}
                {job.status === "running" && elapsed != null
                  ? ` · Elapsed ${elapsed.toFixed(1)} s`
                  : job.status === "queued"
                    ? ` · Queue position ${job.queue_position ?? 1}`
                    : elapsed != null
                      ? ` · Elapsed ${elapsed.toFixed(1)} s`
                      : ""}
              </small>
              {job.status === "running" && (
                <p>
                  {job.summary.backend === "cloud"
                    ? "Cloud inference runs in a supervised process. No automatic retries of billable submissions; provider-reported cost and request provenance are recorded."
                    : "Inference runs in a supervised local process. The interface stays responsive; no percentage estimate is shown."}
                </p>
              )}
              {job.status === "queued" && (
                <p>Waiting for the active inference job to finish.</p>
              )}
              {job.cost &&
                (job.cost.actual_provider_credits != null ||
                  job.cost.actual_cost_usd != null ||
                  job.cost.estimated_usd != null) && (
                  <p className="job-cost">
                    {job.cost.actual_cost_usd != null
                      ? `Provider-reported cost: ${
                          job.cost.actual_provider_credits != null
                            ? job.cost.actual_provider_credits +
                              " credits / "
                            : ""
                        }USD ${job.cost.actual_cost_usd.toFixed(4)}`
                      : job.cost.estimated_usd != null
                        ? `Estimated authorized cost: ${
                            job.cost.estimated_credits ?? 0
                          } credits / USD ${job.cost.estimated_usd.toFixed(4)}`
                        : "Cost unavailable"}
                    {job.cost.provider_request_id && (
                      <>
                        {" "}
                        · Request <code>{job.cost.provider_request_id}</code>
                      </>
                    )}
                  </p>
                )}
              {(job.status === "failed" || job.status === "cancelled") && (
                <>
                  <p>
                    {job.error?.message ??
                      (job.status === "cancelled"
                        ? "The job was cancelled."
                        : "The local generation could not be completed.")}
                  </p>
                  <p className="draft-preserved">
                    Your draft is preserved. Adjust parameters or try again.
                  </p>
                </>
              )}
              {job.status === "succeeded" && job.run_id && (
                <p>
                  Run <code>{shortId(job.run_id)}</code> was added to the local
                  archive.
                  {job.background_run_id && (
                    <>
                      {" "}
                      Background scene{" "}
                      <code>{shortId(job.background_run_id)}</code>.
                    </>
                  )}
                </p>
              )}
            </div>
            <div className="job-actions">
              {["queued", "running"].includes(job.status) && (
                <button
                  className="job-button"
                  onClick={() => void handleCancel()}
                  disabled={cancelling}
                >
                  <Ban size={13} />
                  {cancelling ? "Cancelling…" : "Cancel"}
                </button>
              )}
              {(job.status === "failed" || job.status === "cancelled") && (
                <button
                  className="job-button"
                  onClick={() => void handleSubmit()}
                  disabled={active}
                >
                  Try again
                </button>
              )}
              {job.status === "succeeded" && job.run_id && (
                <>
                  <button
                    className="job-button"
                    onClick={() => go("Studio", job.run_id || undefined)}
                  >
                    Open run
                  </button>
                  <button
                    className="job-button"
                    onClick={() => go("Compare", job.run_id || undefined)}
                  >
                    <Columns2 size={13} /> Compare
                  </button>
                  <button
                    className="job-button"
                    onClick={() => go("Evidence", job.run_id || undefined)}
                  >
                    <ScanLine size={13} /> Evidence
                  </button>
                </>
              )}
            </div>
          </div>
        )}
        <div className="canvas-footer">
          <span>
            <ImageIcon size={14} />
            {activePreview
              ? activePreview.width + " × " + activePreview.height + " px"
              : "—"}
          </span>
          <span className="mono">
            {uploading ? "Uploading image…" : "Draft saved locally"}
          </span>
        </div>
      </main>

      <aside className="inspector generation-inspector">
        <div className="rail-heading">
          <span>
            <SlidersHorizontal /> Configuration
          </span>
          <button
            className="mobile-inspector icon-btn"
            aria-label="Close configuration"
            onClick={() => setInspector(false)}
          >
            ×
          </button>
        </div>
        <div className="generation-scroll">
          <Section name="Engine mode">
            <div className="mode-tabs" role="group" aria-label="Generation mode">
              {(["fidelity", "creative", "hybrid"] as Mode[]).map((mode) => (
                <button
                  key={mode}
                  aria-pressed={draft.mode === mode}
                  onClick={() => setMode(mode)}
                >
                  {modeTitle[mode]}
                </button>
              ))}
            </div>
            <p className="section-help">{modeHelp[draft.mode]}</p>
          </Section>

          {draft.mode === "hybrid" && (
            <Section name="Background source">
              <div
                className="mode-tabs two"
                role="group"
                aria-label="Hybrid background source"
              >
                <button
                  aria-pressed={draft.hybridSource === "generate"}
                  onClick={() => {
                    setFormError(null);
                    setDraft((current) => ({
                      ...current,
                      hybridSource: "generate",
                    }));
                  }}
                >
                  Generate scene
                </button>
                <button
                  aria-pressed={draft.hybridSource === "supply"}
                  onClick={() => {
                    setFormError(null);
                    setDraft((current) => ({
                      ...current,
                      hybridSource: "supply",
                    }));
                  }}
                >
                  Use background
                </button>
              </div>
            </Section>
          )}

          {showBackground && (
            <Section name={draft.mode === "fidelity" ? "Background" : "Supplied background"}>
              <input
                ref={bgInput}
                className="visually-hidden"
                type="file"
                accept={UPLOAD_ACCEPT}
                aria-label="Upload background image"
                onChange={(event) => void handleBackgroundFile(event.target.files)}
              />
              <div className="button-row">
                <button
                  className="secondary-button"
                  onClick={() => bgInput.current?.click()}
                  disabled={uploading !== null}
                >
                  <Upload size={13} />
                  {uploading === "background" ? "Uploading…" : "Upload background"}
                </button>
                {draft.background && (
                  <button
                    className="secondary-button"
                    aria-label="Remove background"
                    onClick={() => {
                      setDraft((current) => ({ ...current, background: null }));
                      setPreviewKey((key) => (key === "background" ? "" : key));
                    }}
                  >
                    <X size={13} /> Remove
                  </button>
                )}
              </div>
              <label className="field">
                <span>Historical background</span>
                <select
                  aria-label="Historical background"
                  value={
                    draft.background?.kind === "archive"
                      ? draft.background.option.run_id +
                        "::" +
                        draft.background.option.artifact_key
                      : ""
                  }
                  onChange={(event) => {
                    const value = event.target.value;
                    if (!value) return;
                    const option = backgrounds.find(
                      (item) => item.run_id + "::" + item.artifact_key === value,
                    );
                    if (option) {
                      setDraft((current) => ({
                        ...current,
                        background: { kind: "archive", option },
                      }));
                      setPreviewKey("background");
                    }
                  }}
                >
                  <option value="">
                    {backgroundsLoaded
                      ? backgrounds.length
                        ? "Choose from archive…"
                        : "No eligible historical backgrounds"
                      : "Loading archive backgrounds…"}
                  </option>
                  {backgrounds.map((item) => (
                    <option
                      key={item.run_id + "::" + item.artifact_key}
                      value={item.run_id + "::" + item.artifact_key}
                    >
                      {item.label} · {shortId(item.run_id)} · {item.width} ×{" "}
                      {item.height}
                    </option>
                  ))}
                </select>
              </label>
              {!draft.background && (
                <p className="section-help">
                  Upload a background image or reuse an eligible historical
                  background from the local archive.
                </p>
              )}
            </Section>
          )}

          {showBrief && (
            <Section
              name={
                draft.mode === "hybrid"
                  ? "Scene-only brief"
                  : "Creative brief"
              }
            >
              {draft.mode === "hybrid" && (
                <p className="section-help">
                  Empty-scene generation accepts only scene-only descriptions
                  (environment, surface, light, composition, mood). Do not
                  include product details, glaze or preservation instructions;
                  this brief is never sent with the product reference.
                </p>
              )}
              <div
                className="mode-tabs two"
                role="group"
                aria-label="Creative brief input"
              >
                <button
                  aria-pressed={draft.briefMode === "structured"}
                  onClick={() =>
                    setDraft((current) => ({
                      ...current,
                      briefMode: "structured",
                    }))
                  }
                >
                  Structured
                </button>
                <button
                  aria-pressed={draft.briefMode === "raw"}
                  onClick={() =>
                    setDraft((current) => ({ ...current, briefMode: "raw" }))
                  }
                >
                  Raw prompt
                </button>
              </div>
              {draft.briefMode === "structured" ? (
                <div className="brief-fields">
                  {(
                    [
                      ["scene", "Scene", "Setting or environment"],
                      ["surface", "Surface", "Pedestal or placement material"],
                      ["lighting", "Lighting", "Direction and quality"],
                      ["composition", "Composition", "Camera angle and framing"],
                      ["mood", "Mood", "Atmosphere and tone"],
                    ] as const
                  ).map(([key, label, placeholder]) => (
                    <label className="field" key={key}>
                      <span>{label}</span>
                      <textarea
                        aria-label={label}
                        rows={key === "scene" ? 2 : 1}
                        placeholder={placeholder}
                        value={draft.brief[key]}
                        onChange={(event) =>
                          setDraft((current) => ({
                            ...current,
                            brief: {
                              ...current.brief,
                              [key]: event.target.value,
                            },
                          }))
                        }
                      />
                    </label>
                  ))}
                </div>
              ) : (
                <label className="field">
                  <span>Raw prompt</span>
                  <textarea
                    aria-label="Raw prompt"
                    rows={6}
                    placeholder="Write the complete prompt sent verbatim to the local model…"
                    value={draft.brief.raw_prompt}
                    onChange={(event) =>
                      setDraft((current) => ({
                        ...current,
                        brief: {
                          ...current.brief,
                          raw_prompt: event.target.value,
                        },
                      }))
                    }
                  />
                </label>
              )}
            </Section>
          )}

          {draft.mode === "hybrid" && (
            <Section name="Contact shadow">
              <label className="toggle-row">
                <input
                  type="checkbox"
                  aria-label="Contact shadow"
                  checked={draft.shadow.enabled}
                  onChange={(event) =>
                    setDraft((current) => ({
                      ...current,
                      shadow: {
                        ...current.shadow,
                        enabled: event.target.checked,
                      },
                    }))
                  }
                />
                <span>Synthesize deterministic contact shadow</span>
              </label>
              {draft.shadow.enabled && (
                <>
                  <label className="field">
                    <span>Opacity</span>
                    <input
                      type="number"
                      aria-label="Shadow opacity"
                      min={0}
                      max={1}
                      step={0.05}
                      value={draft.shadow.opacity}
                      onChange={(event) =>
                        setDraft((current) => ({
                          ...current,
                          shadow: {
                            ...current.shadow,
                            opacity: Number(event.target.value),
                          },
                        }))
                      }
                    />
                  </label>
                  <details className="advanced nested">
                    <summary>Shadow geometry</summary>
                    <div className="field-grid two">
                      <label className="field">
                        <span>Offset X</span>
                        <input
                          type="number"
                          aria-label="Shadow offset X"
                          value={draft.shadow.offset_x}
                          onChange={(event) =>
                            setDraft((current) => ({
                              ...current,
                              shadow: {
                                ...current.shadow,
                                offset_x: Number(event.target.value),
                              },
                            }))
                          }
                        />
                      </label>
                      <label className="field">
                        <span>Offset Y</span>
                        <input
                          type="number"
                          aria-label="Shadow offset Y"
                          value={draft.shadow.offset_y}
                          onChange={(event) =>
                            setDraft((current) => ({
                              ...current,
                              shadow: {
                                ...current.shadow,
                                offset_y: Number(event.target.value),
                              },
                            }))
                          }
                        />
                      </label>
                      <label className="field">
                        <span>Spread</span>
                        <input
                          type="number"
                          aria-label="Shadow spread"
                          min={0.01}
                          step={0.05}
                          value={draft.shadow.spread}
                          onChange={(event) =>
                            setDraft((current) => ({
                              ...current,
                              shadow: {
                                ...current.shadow,
                                spread: Number(event.target.value),
                              },
                            }))
                          }
                        />
                      </label>
                      <label className="field">
                        <span>Softness</span>
                        <input
                          type="number"
                          aria-label="Shadow softness"
                          min={0}
                          step={1}
                          value={draft.shadow.softness}
                          onChange={(event) =>
                            setDraft((current) => ({
                              ...current,
                              shadow: {
                                ...current.shadow,
                                softness: Number(event.target.value),
                              },
                            }))
                          }
                        />
                      </label>
                    </div>
                  </details>
                </>
              )}
            </Section>
          )}

          {showCloudAuthorization && (
            <Section name="Cloud execution & cost authorization">
              {!cloudEnabled || !cloudEstimate ? (
                <p className="form-error" role="alert">
                  <AlertTriangle size={14} />{" "}
                  {cloudBackend?.reason ??
                    "Cloud execution is not available on this server."}
                </p>
              ) : (
                <>
                  <p className="cloud-disclosure">
                    {cloudBackend?.disclosure}
                  </p>
                  {selectedCloudSpec && (
                    <p className="section-help">
                      Selected model: <strong>{selectedCloudSpec.label}</strong>
                      {selectedCloudSpec.supports_seed ||
                      selectedCloudSpec.supports_steps
                        ? ""
                        : " · no seed, steps or guidance controls are supported or sent."}
                      {selectedOperations.length === 1 &&
                      selectedOperations[0] === "reference_edit"
                        ? " · Creative reference editing only."
                        : ""}
                    </p>
                  )}
                  {draft.mode === "creative" &&
                    draft.references.length > 0 && (
                      <label className="toggle-row cloud-warning">
                        <input
                          type="checkbox"
                          aria-label="Authorize cloud reference image transfer"
                          checked={draft.cloudReferenceTransferAcknowledged}
                          onChange={(event) =>
                            setDraft((current) => ({
                              ...current,
                              cloudReferenceTransferAcknowledged:
                                event.target.checked,
                            }))
                          }
                        />
                        <span>
                          I understand {draft.references.length} reference
                          image{draft.references.length === 1 ? "" : "s"} will
                          be transmitted to BFL for cloud reference editing.
                        </span>
                      </label>
                    )}
                  <div className="cloud-estimate">
                    <span>
                      Estimated cost before submission
                      {cloudEstimate.tier
                        ? ` · output tier ${cloudEstimate.tier}`
                        : ""}
                    </span>
                    <strong>
                      {cloudEstimate.credits} BFL credits ≈ USD{" "}
                      {cloudEstimate.usd.toFixed(4)}
                    </strong>
                    <small>{cloudEstimate.basis}</small>
                    {draft.mode === "hybrid" && (
                      <small>
                        One BFL image is billed for the generated empty scene;
                        product segmentation and composition remain local. The
                        Hybrid child run is not counted twice.
                      </small>
                    )}
                  </div>
                  <label className="toggle-row">
                    <input
                      type="checkbox"
                      aria-label="Authorize estimated cloud cost"
                      checked={draft.cloudCostAcknowledged}
                      onChange={(event) =>
                        setDraft((current) => ({
                          ...current,
                          cloudCostAcknowledged: event.target.checked,
                        }))
                      }
                    />
                    <span>
                      Authorize this per-job cloud cost. No automatic retries
                      of billable submissions.
                    </span>
                  </label>
                  <label className="field">
                    <span>Authorization threshold (USD, estimate-based)</span>
                    <input
                      type="number"
                      aria-label="Max authorized USD"
                      min={0}
                      step={0.001}
                      value={draft.cloudMaxAuthorizedUsd}
                      onChange={(event) =>
                        setDraft((current) => ({
                          ...current,
                          cloudMaxAuthorizedUsd: Number(event.target.value),
                        }))
                      }
                    />
                  </label>
                  <p className="section-help">
                    This authorizes a single job based on the estimate above; it
                    is not a provider-enforced spending cap. The provider-reported
                    cost is recorded after submission.
                  </p>
                  {draft.cloudMaxAuthorizedUsd + 1e-9 <
                    cloudEstimate.usd && (
                    <p className="section-help warning-note">
                      Authorization threshold must cover the estimated cost.
                    </p>
                  )}
                </>
              )}
            </Section>
          )}
          <details className="advanced" data-testid="advanced-parameters">
            <summary>Advanced parameters</summary>
            <div className="advanced-body">
              {showInference && (
                <>
                  <label className="field">
                    <span>Backend</span>
                    <select
                      aria-label="Backend"
                      value={effectiveBackend}
                      onChange={(event) => {
                        const value = event.target.value;
                        setDraft((current) => ({
                          ...current,
                          backend: value,
                          model: "",
                          cloudCostAcknowledged: false,
                          cloudReferenceTransferAcknowledged: false,
                        }));
                      }}
                    >
                      <option value="local" disabled={!localReadyForMode}>
                        {localBackend?.label ?? "MFLUX Local"}
                        {localReadyForMode ? "" : " (unavailable)"}
                      </option>
                      <option value="cloud" disabled={!cloudEnabled}>
                        {cloudBackend?.label ?? "BFL Cloud"}
                        {cloudEnabled ? "" : " (disabled)"}
                      </option>
                    </select>
                  </label>
                  {!localReadyForMode && effectiveBackend === "local" && (
                    <p className="section-help">
                      <Cpu size={12} /> {localModeReason}
                    </p>
                  )}
                  {cloudBackend && !cloudEnabled && (
                    <p className="section-help">
                      <Cpu size={12} /> {cloudBackend.reason}
                    </p>
                  )}
                  {cloudBackend && cloudEnabled && effectiveBackend === "local" && (
                    <p className="section-help">
                      <Cpu size={12} /> BFL Cloud is enabled on this server.
                      Select it for explicit per-job cost authorization.
                    </p>
                  )}
                  {effectiveBackend === "cloud" ? (
                    <label className="field">
                      <span>Model</span>
                      <select
                        aria-label="Model"
                        value={
                          cloudModels.includes(draft.model) ? draft.model : ""
                        }
                        onChange={(event) =>
                          setDraft((current) => ({
                            ...current,
                            model: event.target.value,
                          }))
                        }
                      >
                        <option value="">
                          Backend default ({cloudBackend?.default_model})
                        </option>
                        {cloudModels.map((model) => {
                          const spec = cloudModelMap.get(model);
                          const specOperations = spec?.operations ?? [];
                          const specModes = spec?.modes ?? [
                            "creative",
                            "hybrid",
                          ];
                          const needsReference =
                            !!spec &&
                            specOperations.length > 0 &&
                            specOperations.every(
                              (op) => op === "reference_edit",
                            );
                          const modeOk = !spec || specModes.includes(draft.mode);
                          const referenceOk =
                            !needsReference || draft.references.length > 0;
                          const disabled = !modeOk || !referenceOk;
                          const reason = !modeOk
                            ? ` · not available for ${draft.mode}`
                            : !referenceOk
                              ? " · requires a reference image"
                              : "";
                          return (
                            <option
                              key={model}
                              value={model}
                              disabled={disabled}
                            >
                              {model}
                              {spec ? ` · ${spec.label}` : ""}
                              {reason}
                            </option>
                          );
                        })}
                      </select>
                    </label>
                  ) : (
                    <div className="field-grid two">
                      <label className="field">
                        <span>Model</span>
                        <select
                          aria-label="Model"
                          value={draft.model}
                          onChange={(event) => {
                            const value = event.target.value;
                            setDraft((current) => ({
                              ...current,
                              model: value,
                              quantization: value
                                ? value.endsWith("-q4")
                                  ? "q4"
                                  : value.endsWith("-bf16")
                                    ? "bf16"
                                    : "q8"
                                : current.quantization,
                            }));
                          }}
                        >
                          <option value="">Backend default</option>
                          {localModels.map((model) => (
                            <option key={model} value={model}>
                              {modelLabel(model)}
                            </option>
                          ))}
                        </select>
                      </label>
                      <label className="field">
                        <span>Quantization</span>
                        <select
                          aria-label="Quantization"
                          value={draft.quantization}
                          onChange={(event) => {
                            const value = event.target.value;
                            setDraft((current) => ({
                              ...current,
                              quantization: value,
                              model:
                                current.model &&
                                current.model !==
                                  modelForQuantization(value, caps)
                                  ? ""
                                  : current.model,
                            }));
                          }}
                        >
                          {quantizations.map((q) => (
                            <option key={q} value={q}>
                              {quantizationText(q)}
                            </option>
                          ))}
                        </select>
                      </label>
                    </div>
                  )}
                  {effectiveBackend === "cloud" && (
                    <p className="section-help">
                      Quantization applies to local MFLUX only. BFL Cloud
                      execution is billed per job and never falls back silently
                      to local inference.
                    </p>
                  )}
                  {effectiveBackend === "local" &&
                    unverifiedQuantizations.includes(draft.quantization) && (
                      <p className="section-help warning-note">
                        <AlertTriangle size={12} />{" "}
                        {draft.quantization.toUpperCase()} is available but marked
                        unverified. Q8 remains the validated local default.
                      </p>
                    )}
                  {(supportsCloudSeed || supportsCloudSteps) ? (
                    <div className="field-grid two">
                      {supportsCloudSeed && (
                        <label className="field">
                          <span>Seed</span>
                          <input
                            type="number"
                            aria-label="Seed"
                            min={0}
                            step={1}
                            value={draft.seed}
                            onChange={(event) =>
                              setDraft((current) => ({
                                ...current,
                                seed: Number(event.target.value),
                              }))
                            }
                          />
                        </label>
                      )}
                      {supportsCloudSteps && (
                        <label className="field">
                          <span>Steps</span>
                          <input
                            type="number"
                            aria-label="Steps"
                            min={1}
                            max={100}
                            step={1}
                            value={draft.steps}
                            onChange={(event) =>
                              setDraft((current) => ({
                                ...current,
                                steps: Number(event.target.value),
                              }))
                            }
                          />
                        </label>
                      )}
                    </div>
                  ) : (
                    <p className="section-help">
                      {selectedCloudSpec?.label ?? "The selected model"} exposes
                      no seed or steps controls; none are sent.
                    </p>
                  )}
                  {draft.mode === "creative" ? (
                    <div className="field-grid two">
                      <label className="field">
                        <span>Width</span>
                        <input
                          type="number"
                          aria-label="Width"
                          min={widthMin}
                          max={widthMax}
                          step={widthStep}
                          value={draft.width}
                          onChange={(event) =>
                            setDraft((current) => ({
                              ...current,
                              width: Number(event.target.value),
                            }))
                          }
                        />
                      </label>
                      <label className="field">
                        <span>Height</span>
                        <input
                          type="number"
                          aria-label="Height"
                          min={heightMin}
                          max={heightMax}
                          step={widthStep}
                          value={draft.height}
                          onChange={(event) =>
                            setDraft((current) => ({
                              ...current,
                              height: Number(event.target.value),
                            }))
                          }
                        />
                      </label>
                    </div>
                  ) : (
                    <p className="section-help">
                      Scene dimensions follow the reference aspect ratio.
                    </p>
                  )}
                </>
              )}
              {showAlpha && (
                <div className="field-grid two">
                  <label className="field">
                    <span>Opaque threshold</span>
                    <input
                      type="number"
                      aria-label="Opaque threshold"
                      min={1}
                      max={255}
                      value={draft.alpha.opaque_threshold}
                      onChange={(event) =>
                        setDraft((current) => ({
                          ...current,
                          alpha: {
                            ...current.alpha,
                            opaque_threshold: Number(event.target.value),
                          },
                        }))
                      }
                    />
                  </label>
                  <label className="field">
                    <span>Transparent threshold</span>
                    <input
                      type="number"
                      aria-label="Transparent threshold"
                      min={0}
                      max={254}
                      value={draft.alpha.transparent_threshold}
                      onChange={(event) =>
                        setDraft((current) => ({
                          ...current,
                          alpha: {
                            ...current.alpha,
                            transparent_threshold: Number(event.target.value),
                          },
                        }))
                      }
                    />
                  </label>
                </div>
              )}
              <Row label="Run provenance">
                <span>Local workspace</span>
              </Row>
              <Row label="Input limits">
                <span>
                  {Math.round(maxUploadBytes / (1024 * 1024))} MiB /{" "}
                  {Math.round(maxSourceImagePixels / 1_000_000)} MP source each
                </span>
              </Row>
              <Row label="Job input limit">
                <span>
                  {Math.round(maxJobInputPixels / 1_000_000)} MP /{" "}
                  {Math.round(maxJobInputBytes / (1024 * 1024))} MiB combined
                </span>
              </Row>
            </div>
          </details>
        </div>

        <div className="generate generation-footer">
          {formError && (
            <p className="form-error" role="alert">
              <XCircle size={14} /> {formError}
            </p>
          )}
          {capsError && (
            <p className="form-error" role="alert">
              <AlertTriangle size={14} /> Engine capabilities unavailable.
            </p>
          )}
          <div className="generate-actions">
            <button
              className="primary-button"
              onClick={() => void handleSubmit()}
              disabled={
                submitting ||
                active ||
                !caps ||
                uploading !== null ||
                (effectiveBackend === "local" && !localReadyForMode)
              }
              title={
                effectiveBackend === "local" && !localReadyForMode
                  ? (localModeReason ?? undefined)
                  : undefined
              }
            >
              {submitting ? (
                <LoaderCircle size={14} />
              ) : (
                <Plus size={14} />
              )}
              {submitting
                ? "Starting…"
                : job?.status === "queued"
                  ? "Queued…"
                  : job?.status === "running"
                    ? "Running…"
                    : "Generate"}
            </button>
            {job && ["queued", "running"].includes(job.status) && (
              <button
                className="secondary-button"
                onClick={() => void handleCancel()}
                disabled={cancelling}
              >
                <Ban size={13} /> {cancelling ? "Cancelling…" : "Cancel"}
              </button>
            )}
          </div>
          <small>
            {showInference && effectiveBackend === "cloud"
              ? `${modeTitle[draft.mode]} · BFL Cloud · explicit per-job authorization`
              : `${modeTitle[draft.mode]} · ${
                  draft.mode === "fidelity" ? "Local CPU" : "MFLUX Local"
                } · cloud inference ${cloudEnabled ? "available" : "disabled"}`}
          </small>
        </div>
      </aside>
    </div>
  );
}
