import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Ban,
  CheckCircle2,
  FileImage,
  LoaderCircle,
  Plus,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import {
  errorMessage,
  pretty,
  shortId,
  type AnnotationDraftRequest,
  type AnnotationRecord,
  type EvaluationContext,
  type EvaluationDetail,
  type EvaluationJobRequest,
  type GenerationJob,
  type HumanReviewInput,
  type PatchPair,
  type PolygonGeometry,
  type ReferenceOption,
  type Run,
} from "../data";
import {
  AnnotationViewport,
  type Box,
  type DrawingTool,
  type Point,
  type PolygonShape,
} from "./AnnotationViewport";
import { Empty, Section } from "./Common";
import { EvaluationResults } from "./EvaluationResults";
import { HumanReviewForm } from "./HumanReviewForm";
import { ZoomBar, middle, type Center } from "./Viewport";

type Side = "reference" | "candidate";
type Tab = "results" | "annotate" | "review";

type LocalAnnotation = {
  id: string | null;
  candidate_run_id: string;
  reference_artifact_key: string;
  reference_sha256: string;
  reference_size: [number, number];
  candidate_sha256: string;
  candidate_size: [number, number];
  status: "draft" | "approved";
  same_viewpoint: boolean;
  reference_polygon: PolygonShape | null;
  candidate_polygon: PolygonShape | null;
  patches: { name: string; reference: Box; candidate: Box }[];
  updated_at?: string | null;
  saved_at?: number;
};

const REGION_NAME = /^[A-Za-z0-9][A-Za-z0-9 _-]{0,39}$/;
const MAX_HOLES = 8;
const MAX_POLYGON_POINTS = 128;

function localKey(
  runId: string,
  refKey: string,
  refSha: string,
  candSha: string,
) {
  return `objectloom.studio.annotation-draft.v1:${runId}:${refKey}:${refSha}:${candSha}`;
}

function recordToLocal(record: AnnotationRecord): LocalAnnotation {
  const toPolygon = (poly: PolygonGeometry | undefined | null): PolygonShape | null =>
    poly
      ? {
          outer: poly.outer.map(([x, y]) => [x, y] as Point),
          holes: (poly.holes ?? []).map((hole) =>
            hole.map(([x, y]) => [x, y] as Point),
          ),
        }
      : null;
  return {
    id: record.id,
    candidate_run_id: record.candidate_run_id,
    reference_artifact_key: record.reference_artifact_key,
    reference_sha256: record.reference_sha256,
    reference_size: [record.reference_size[0], record.reference_size[1]],
    candidate_sha256: record.candidate_sha256,
    candidate_size: [record.candidate_size[0], record.candidate_size[1]],
    status: record.status,
    same_viewpoint: record.same_viewpoint,
    reference_polygon: toPolygon(record.reference_polygon),
    candidate_polygon: toPolygon(record.candidate_polygon),
    patches: Object.entries(record.patches ?? {}).map(([name, pair]) => ({
      name,
      reference: [
        pair.reference[0],
        pair.reference[1],
        pair.reference[2],
        pair.reference[3],
      ],
      candidate: [
        pair.candidate[0],
        pair.candidate[1],
        pair.candidate[2],
        pair.candidate[3],
      ],
    })),
    updated_at: record.updated_at,
  };
}

function blankAnnotation(
  context: EvaluationContext,
  reference: ReferenceOption,
): LocalAnnotation {
  return {
    id: null,
    candidate_run_id: context.run_id,
    reference_artifact_key: reference.artifact_key,
    reference_sha256: reference.artifact_sha256,
    reference_size: [reference.width, reference.height],
    candidate_sha256: context.output.sha256,
    candidate_size: [context.output.width, context.output.height],
    status: "draft",
    same_viewpoint: true,
    reference_polygon: null,
    candidate_polygon: null,
    patches: [],
    updated_at: null,
  };
}

function hasGeometry(draft: LocalAnnotation | null) {
  return !!(
    draft &&
    (draft.reference_polygon ||
      draft.candidate_polygon ||
      draft.patches.length > 0)
  );
}

function annotationRequestBody(draft: LocalAnnotation): AnnotationDraftRequest {
  const patches: Record<string, PatchPair> = {};
  for (const patch of draft.patches) {
    patches[patch.name] = {
      reference: patch.reference,
      candidate: patch.candidate,
    };
  }
  return {
    candidate_run_id: draft.candidate_run_id,
    reference_artifact_key: draft.reference_artifact_key,
    reference_sha256: draft.reference_sha256,
    reference_size: draft.reference_size,
    candidate_sha256: draft.candidate_sha256,
    candidate_size: draft.candidate_size,
    status: draft.status,
    same_viewpoint: draft.same_viewpoint,
    reference_polygon: draft.reference_polygon
      ? {
          outer: draft.reference_polygon.outer,
          holes: draft.reference_polygon.holes,
        }
      : null,
    candidate_polygon: draft.candidate_polygon
      ? {
          outer: draft.candidate_polygon.outer,
          holes: draft.candidate_polygon.holes,
        }
      : null,
    patches,
  };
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

async function readResponseError(response: Response, fallback: string) {
  const data: unknown = await response.json().catch(() => null);
  return errorMessage(data, fallback);
}

export function Evidence({
  run,
  onRunsChanged,
}: {
  run: Run;
  onRunsChanged?: () => Promise<unknown> | void;
}) {
  const [context, setContext] = useState<EvaluationContext | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [referenceKey, setReferenceKey] = useState("");
  const [selectedEvalId, setSelectedEvalId] = useState<string | null>(null);
  const [detail, setDetail] = useState<EvaluationDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("results");
  const [annotation, setAnnotation] = useState<LocalAnnotation | null>(null);
  const annotationRef = useRef<LocalAnnotation | null>(null);
  const annotationRevisionRef = useRef(0);
  const [annotationError, setAnnotationError] = useState<string | null>(null);
  const [savingState, setSavingState] = useState<
    "idle" | "saving" | "saved" | "error"
  >("idle");
  const [tool, setTool] = useState<DrawingTool>(null);
  const [drawingPoints, setDrawingPoints] = useState<Point[]>([]);
  const [patchFlow, setPatchFlow] = useState<"new" | "redraw">("new");
  const [pendingPatchRef, setPendingPatchRef] = useState<Box | null>(null);
  const [newRegionName, setNewRegionName] = useState("");
  const [zoom, setZoom] = useState(0);
  const [centers, setCenters] = useState<{
    reference: Center;
    candidate: Center;
  }>({ reference: middle, candidate: middle });
  const [job, setJob] = useState<GenerationJob | null>(null);
  const [jobBase, setJobBase] = useState<{
    elapsed: number;
    at: number;
  } | null>(null);
  const [tick, setTick] = useState(0);
  const [jobError, setJobError] = useState<string | null>(null);
  const [submittingReview, setSubmittingReview] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [activeAnnotationId, setActiveAnnotationId] = useState("");
  const pollRef = useRef<AbortController | null>(null);
  const saveTimerRef = useRef<number | null>(null);
  const saveChainRef = useRef<Promise<unknown>>(Promise.resolve());
  const pendingKeyRef = useRef<{ key: string; body: string } | null>(null);
  const onRunsChangedRef = useRef(onRunsChanged);
  onRunsChangedRef.current = onRunsChanged;

  const setAnnotationState = (next: LocalAnnotation | null) => {
    annotationRef.current = next;
    setAnnotation(next);
    setActiveAnnotationId(next?.id ?? "");
  };

  const bumpAnnotationRevision = () => {
    annotationRevisionRef.current += 1;
    return annotationRevisionRef.current;
  };

  const fetchContext = useCallback(async (signal?: AbortSignal) => {
    const response = await fetch(
      `/api/v1/runs/${encodeURIComponent(run.id)}/evaluation-context`,
      { signal },
    );
    const data: unknown = await response.json().catch(() => null);
    if (!response.ok) {
      throw new Error(
        errorMessage(data, "Evaluation context could not be loaded."),
      );
    }
    return data as EvaluationContext;
  }, [run.id]);

  useEffect(() => {
    const controller = new AbortController();
    let alive = true;
    setLoading(true);
    setLoadError(null);
    fetchContext(controller.signal)
      .then((data) => {
        if (!alive) return;
        setContext(data);
        const dataReferences = data.references ?? [];
        const preferred =
          dataReferences.find((ref) => ref.supported) ?? dataReferences[0];
        setReferenceKey(preferred?.artifact_key ?? "");
        setSelectedEvalId((data.evaluations ?? [])[0]?.id ?? null);
        setLoading(false);
      })
      .catch((error) => {
        if (!alive || controller.signal.aborted) return;
        setLoadError(
          error instanceof Error
            ? error.message
            : "Evaluation context could not be loaded.",
        );
        setLoading(false);
      });
    return () => {
      alive = false;
      controller.abort();
    };
  }, [fetchContext]);

  useEffect(() => {
    if (!selectedEvalId) {
      setDetail(null);
      setDetailLoading(false);
      setDetailError(null);
      return;
    }
    const controller = new AbortController();
    let alive = true;
    setDetailLoading(true);
    setDetailError(null);
    fetch(`/api/v1/evaluations/${encodeURIComponent(selectedEvalId)}`, {
      signal: controller.signal,
    })
      .then(async (response) => {
        const data: unknown = await response.json().catch(() => null);
        if (!response.ok) {
          throw new Error(errorMessage(data, "Evaluation unavailable."));
        }
        if (alive) {
          setDetail(data as EvaluationDetail);
          setDetailLoading(false);
        }
      })
      .catch((error) => {
        if (!alive || controller.signal.aborted) return;
        setDetail(null);
        setDetailError(
          error instanceof Error ? error.message : "Evaluation unavailable.",
        );
        setDetailLoading(false);
      });
    return () => {
      alive = false;
      controller.abort();
    };
  }, [selectedEvalId]);

  const references = useMemo(
    () => context?.references ?? [],
    [context],
  );
  const evaluations = useMemo(
    () => context?.evaluations ?? [],
    [context],
  );
  const featureChecklist = useMemo(
    () => context?.feature_checklist ?? [],
    [context],
  );

  const reference = useMemo(
    () =>
      references.find((ref) => ref.artifact_key === referenceKey) ??
      references[0] ??
      null,
    [references, referenceKey],
  );

  const matchingAnnotations = useMemo(() => {
    if (!context || !reference) return [];
    return (context.annotations ?? []).filter(
      (record) =>
        record.candidate_run_id === context.run_id &&
        record.reference_artifact_key === reference.artifact_key &&
        record.reference_sha256 === reference.artifact_sha256 &&
        record.candidate_sha256 === context.output.sha256 &&
        record.reference_size[0] === reference.width &&
        record.reference_size[1] === reference.height &&
        record.candidate_size[0] === context.output.width &&
        record.candidate_size[1] === context.output.height,
    );
  }, [context, reference]);

  useEffect(() => {
    setTool(null);
    setDrawingPoints([]);
    setPendingPatchRef(null);
    setAnnotationError(null);
    setSavingState("idle");
    if (!context || !reference || !reference.supported) {
      setAnnotationState(null);
      return;
    }
    const key = localKey(
      context.run_id,
      reference.artifact_key,
      reference.artifact_sha256,
      context.output.sha256,
    );
    const server = matchingAnnotations[0] ?? null;
    let local: LocalAnnotation | null = null;
    try {
      const raw = localStorage.getItem(key);
      if (raw) {
        const parsed = JSON.parse(raw) as LocalAnnotation;
        if (
          parsed &&
          parsed.candidate_run_id === context.run_id &&
          parsed.reference_artifact_key === reference.artifact_key &&
          parsed.reference_sha256 === reference.artifact_sha256 &&
          parsed.candidate_sha256 === context.output.sha256 &&
          Array.isArray(parsed.reference_size) &&
          Array.isArray(parsed.candidate_size)
        ) {
          local = parsed;
        }
      }
    } catch {
      local = null;
    }
    const serverTime = server ? Date.parse(server.updated_at) || 0 : 0;
    const localTime = local?.saved_at ?? 0;
    bumpAnnotationRevision();
    if (local && localTime > serverTime) {
      setAnnotationState(local);
    } else if (server) {
      setAnnotationState(recordToLocal(server));
    } else {
      setAnnotationState(blankAnnotation(context, reference));
    }
    // Binding-keyed load only; context refreshes for the same images keep edits.
  }, [
    context?.run_id,
    context?.output.sha256,
    context?.output.width,
    context?.output.height,
    reference?.artifact_key,
    reference?.artifact_sha256,
    reference?.supported,
  ]);

  const bindingStorageKey =
    context && reference
      ? localKey(
          context.run_id,
          reference.artifact_key,
          reference.artifact_sha256,
          context.output.sha256,
        )
      : "";
  const annotationSavedAtRef = useRef<LocalAnnotation | null>(null);

  // Persist active annotation to localStorage as an immediate recoverable backup.
  useEffect(() => {
    if (!annotation || !bindingStorageKey) return;
    if (annotationSavedAtRef.current === annotation) return;
    annotationSavedAtRef.current = annotation;
    try {
      localStorage.setItem(
        bindingStorageKey,
        JSON.stringify({ ...annotation, saved_at: Date.now() }),
      );
    } catch {
      // Best-effort local draft backup.
    }
  }, [annotation, bindingStorageKey]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (!tool) return;
      if (event.key === "Escape") {
        setTool(null);
        setDrawingPoints([]);
        setPendingPatchRef(null);
      } else if (
        event.key === "Enter" &&
        (tool.kind === "outer" || tool.kind === "hole") &&
        drawingPoints.length >= 3
      ) {
        event.preventDefault();
        finishPolygon(drawingPoints);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  });

  useEffect(
    () => () => {
      pollRef.current?.abort();
      if (saveTimerRef.current) window.clearTimeout(saveTimerRef.current);
    },
    [],
  );

  useEffect(() => {
    if (job?.status !== "queued" && job?.status !== "running") return;
    const timer = window.setInterval(() => setTick(performance.now()), 100);
    return () => window.clearInterval(timer);
  }, [job?.status]);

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

  const applyJob = (next: GenerationJob) => {
    setJob(next);
    setJobBase(
      next.elapsed_seconds != null
        ? { elapsed: next.elapsed_seconds, at: performance.now() }
        : null,
    );
  };

  const refreshContext = useCallback(async () => {
    const data = await fetchContext();
    setContext(data);
    return data;
  }, [fetchContext]);

  const applySavedRecord = (
    record: AnnotationRecord,
    expectedRevision: number,
  ) => {
    setContext((current) => {
      if (!current) return current;
      const others = (current.annotations ?? []).filter(
        (item) => item.id !== record.id,
      );
      return {
        ...current,
        annotations: [record, ...others],
      };
    });
    const currentDraft = annotationRef.current;
    if (
      currentDraft &&
      currentDraft.candidate_run_id === record.candidate_run_id &&
      currentDraft.reference_sha256 === record.reference_sha256 &&
      currentDraft.candidate_sha256 === record.candidate_sha256
    ) {
      if (annotationRevisionRef.current !== expectedRevision) {
        // A newer local edit happened while this save was in flight; keep it
        // and only adopt the persisted record identity.
        setAnnotationState({
          ...currentDraft,
          id: record.id,
          updated_at: record.updated_at,
        });
      } else {
        setAnnotationState({
          ...recordToLocal(record),
          saved_at: Date.now(),
        });
      }
    }
  };

  const saveToServer = useCallback(
    async (
      draft: LocalAnnotation,
      options: { explicit?: boolean } = {},
    ): Promise<AnnotationRecord | null> => {
      if (!context || !reference || !reference.supported) return null;
      if (!options.explicit && draft.id === null && !hasGeometry(draft)) {
        return null;
      }
      const body = JSON.stringify(annotationRequestBody(draft));
      const revisionAtStart = annotationRevisionRef.current;
      const task = async (): Promise<AnnotationRecord | null> => {
        try {
          setSavingState("saving");
          setAnnotationError(null);
          const response = await fetch(
            draft.id
              ? `/api/v1/annotations/${encodeURIComponent(draft.id)}`
              : "/api/v1/annotations",
            {
              method: draft.id ? "PUT" : "POST",
              headers: { "Content-Type": "application/json" },
              body,
            },
          );
          const data: unknown = await response.json().catch(() => null);
          if (!response.ok) {
            throw new Error(
              errorMessage(data, "Annotation could not be saved."),
            );
          }
          const record = data as AnnotationRecord;
          applySavedRecord(record, revisionAtStart);
          setSavingState("saved");
          return record;
        } catch (error) {
          setAnnotationError(
            error instanceof Error
              ? error.message
              : "Annotation could not be saved.",
          );
          setSavingState("error");
          return null;
        }
      };
      const result = saveChainRef.current.then(task);
      saveChainRef.current = result.catch(() => null);
      return result;
    },
    [context, reference],
  );

  const scheduleAutoSave = useCallback(
    (draft: LocalAnnotation) => {
      if (saveTimerRef.current) window.clearTimeout(saveTimerRef.current);
      saveTimerRef.current = window.setTimeout(() => {
        saveTimerRef.current = null;
        void saveToServer(draft);
      }, 500);
    },
    [saveToServer],
  );

  const commitAnnotation = useCallback(
    (
      transform: (current: LocalAnnotation) => LocalAnnotation,
      options: { resetStatus?: boolean } = { resetStatus: true },
    ) => {
      const current = annotationRef.current;
      if (!current) return;
      const transformed = transform(current);
      const next: LocalAnnotation = {
        ...transformed,
        status:
          options.resetStatus && current.status === "approved"
            ? "draft"
            : transformed.status,
      };
      bumpAnnotationRevision();
      setAnnotationState(next);
      if (context && reference) {
        try {
          localStorage.setItem(
            localKey(
              context.run_id,
              reference.artifact_key,
              reference.artifact_sha256,
              context.output.sha256,
            ),
            JSON.stringify({ ...next, saved_at: Date.now() }),
          );
        } catch {
          // ignore storage failure
        }
      }
      scheduleAutoSave(next);
    },
    [context, reference, scheduleAutoSave],
  );

  function startPolygon(kind: "outer" | "hole", side: Side) {
    if (!annotation) return;
    if (kind === "hole") {
      const polygon =
        side === "reference"
          ? annotation.reference_polygon
          : annotation.candidate_polygon;
      if (!polygon) {
        setAnnotationError(
          "Draw a silhouette first before adding a hole.",
        );
        return;
      }
      if (polygon.holes.length >= MAX_HOLES) {
        setAnnotationError(`At most ${MAX_HOLES} holes are supported per silhouette.`);
        return;
      }
    }
    setTool({ kind, side });
    setDrawingPoints([]);
    setPendingPatchRef(null);
    setTab("annotate");
  }

  function finishPolygon(points: Point[]) {
    if (!tool || (tool.kind !== "outer" && tool.kind !== "hole")) return;
    if (points.length < 3) {
      setAnnotationError("A silhouette requires at least 3 vertices.");
      return;
    }
    const side = tool.side;
    const key = side === "reference" ? "reference_polygon" : "candidate_polygon";
    commitAnnotation((current) => {
      const existing = current[key];
      if (tool.kind === "outer") {
        return {
          ...current,
          [key]: { outer: points, holes: [] },
        };
      }
      if (!existing) return current;
      return {
        ...current,
        [key]: {
          ...existing,
          holes: [...existing.holes, points],
        },
      };
    });
    setTool(null);
    setDrawingPoints([]);
  }

  function addDrawingPoint(side: Side, point: Point) {
    if (!tool || tool.side !== side) return;
    setDrawingPoints((current) => {
      if (current.length >= MAX_POLYGON_POINTS) {
        setAnnotationError(
          `Silhouette polygon supports at most ${MAX_POLYGON_POINTS} vertices.`,
        );
        return current;
      }
      return [...current, point];
    });
  }

  function cancelTool() {
    setTool(null);
    setDrawingPoints([]);
    setPendingPatchRef(null);
  }

  function startNewPatch() {
    const name = newRegionName.trim();
    if (!REGION_NAME.test(name)) {
      setAnnotationError(
        "Region names must be 1-40 characters of letters, digits, spaces, '_' or '-'.",
      );
      return;
    }
    if (annotation?.patches.some((patch) => patch.name === name)) {
      setAnnotationError("A material region with this name already exists.");
      return;
    }
    setAnnotationError(null);
    setPatchFlow("new");
    setPendingPatchRef(null);
    setTool({ kind: "patch", side: "reference", name });
    setTab("annotate");
  }

  function startRedrawPatch(name: string, side: Side) {
    setAnnotationError(null);
    setPatchFlow("redraw");
    setPendingPatchRef(null);
    setTool({ kind: "patch", side, name });
    setTab("annotate");
  }

  function completePatch(side: Side, box: Box) {
    if (!tool || tool.kind !== "patch" || tool.side !== side) return;
    if (patchFlow === "new") {
      if (side === "reference") {
        setPendingPatchRef(box);
        setTool({ kind: "patch", side: "candidate", name: tool.name });
      } else if (pendingPatchRef) {
        const name = tool.name;
        const refBox = pendingPatchRef;
        commitAnnotation((current) => ({
          ...current,
          patches: [
            ...current.patches,
            { name, reference: refBox, candidate: box },
          ],
        }));
        setNewRegionName("");
        setPendingPatchRef(null);
        setTool(null);
      }
      return;
    }
    const name = tool.name;
    commitAnnotation((current) => ({
      ...current,
      patches: current.patches.map((patch) =>
        patch.name === name ? { ...patch, [side]: box } : patch,
      ),
    }));
    setTool(null);
  }

  function updateVertex(
    side: Side,
    which: "outer" | "hole",
    holeIndex: number,
    vertexIndex: number,
    point: Point,
  ) {
    const key = side === "reference" ? "reference_polygon" : "candidate_polygon";
    commitAnnotation((current) => {
      const polygon = current[key];
      if (!polygon) return current;
      if (which === "outer") {
        return {
          ...current,
          [key]: {
            ...polygon,
            outer: polygon.outer.map((vertex, index) =>
              index === vertexIndex ? point : vertex,
            ),
          },
        };
      }
      return {
        ...current,
        [key]: {
          ...polygon,
          holes: polygon.holes.map((hole, index) =>
            index === holeIndex
              ? hole.map((vertex, vIndex) =>
                  vIndex === vertexIndex ? point : vertex,
                )
              : hole,
          ),
        },
      };
    });
  }

  function deletePolygon(side: Side) {
    const key = side === "reference" ? "reference_polygon" : "candidate_polygon";
    cancelTool();
    commitAnnotation((current) => ({ ...current, [key]: null }));
  }

  function deleteHole(side: Side, holeIndex: number) {
    const key = side === "reference" ? "reference_polygon" : "candidate_polygon";
    commitAnnotation((current) => {
      const polygon = current[key];
      if (!polygon) return current;
      return {
        ...current,
        [key]: {
          ...polygon,
          holes: polygon.holes.filter((_hole, index) => index !== holeIndex),
        },
      };
    });
  }

  function deletePatch(name: string) {
    commitAnnotation((current) => ({
      ...current,
      patches: current.patches.filter((patch) => patch.name !== name),
    }));
  }

  function updatePatchBox(
    name: string,
    side: Side,
    coordinate: number,
    value: number,
  ) {
    if (!Number.isFinite(value)) return;
    const clamped = Math.max(0, Math.min(1, value));
    commitAnnotation((current) => ({
      ...current,
      patches: current.patches.map((patch) => {
        if (patch.name !== name) return patch;
        const box = [...patch[side]] as Box;
        box[coordinate] = clamped;
        return { ...patch, [side]: box };
      }),
    }));
  }

  function newBlankAnnotation() {
    if (!context || !reference || !reference.supported) return;
    cancelTool();
    setAnnotationError(null);
    setSavingState("idle");
    bumpAnnotationRevision();
    setAnnotationState(blankAnnotation(context, reference));
  }

  async function saveAnnotationNow(
    draft: LocalAnnotation,
    statusOverride?: "draft" | "approved",
  ) {
    if (saveTimerRef.current) {
      window.clearTimeout(saveTimerRef.current);
      saveTimerRef.current = null;
    }
    const next = {
      ...draft,
      status: statusOverride ?? draft.status,
      reference_polygon: draft.reference_polygon,
      candidate_polygon: draft.candidate_polygon,
      patches: draft.patches,
    };
    bumpAnnotationRevision();
    setAnnotationState(next);
    return saveToServer(next, { explicit: true });
  }

  async function approveAnnotation() {
    const current = annotationRef.current;
    if (!current) return;
    if (!hasGeometry(current)) {
      setAnnotationError(
        "Draw at least one silhouette or material region before approving annotations.",
      );
      return;
    }
    await saveAnnotationNow(current, "approved");
  }

  async function saveDraft() {
    const current = annotationRef.current;
    if (!current) return;
    const record = await saveAnnotationNow(current, "draft");
    if (record) setSavingState("saved");
  }

  async function setDraftStatus() {
    const current = annotationRef.current;
    if (!current) return;
    await saveAnnotationNow(current, "draft");
  }

  async function deleteAnnotationRecord() {
    const current = annotationRef.current;
    if (!current) return;
    if (!current.id) {
      newBlankAnnotation();
      return;
    }
    try {
      const response = await fetch(
        `/api/v1/annotations/${encodeURIComponent(current.id)}`,
        { method: "DELETE" },
      );
      if (!response.ok && response.status !== 204) {
        throw new Error(await readResponseError(response, "Could not delete annotation."));
      }
      setContext((existing) =>
        existing
          ? {
              ...existing,
              annotations: (existing.annotations ?? []).filter(
                (item) => item.id !== current.id,
              ),
            }
          : existing,
      );
      if (context && reference) {
        try {
          localStorage.removeItem(
            localKey(
              context.run_id,
              reference.artifact_key,
              reference.artifact_sha256,
              context.output.sha256,
            ),
          );
        } catch {
          // ignore
        }
      }
      cancelTool();
      setAnnotationState(
        context && reference && reference.supported
          ? blankAnnotation(context, reference)
          : null,
      );
      setSavingState("idle");
      setAnnotationError(null);
    } catch (error) {
      setAnnotationError(
        error instanceof Error ? error.message : "Could not delete annotation.",
      );
    }
  }

  function loadAnnotationRecord(record: AnnotationRecord) {
    cancelTool();
    setAnnotationError(null);
    setSavingState("idle");
    bumpAnnotationRevision();
    setAnnotationState(recordToLocal(record));
  }

  const pollEvaluationJob = useCallback(
    async (jobId: string, controller: AbortController): Promise<boolean> => {
      while (!controller.signal.aborted) {
        let next: GenerationJob;
        try {
          const response = await fetch(`/api/v1/jobs/${encodeURIComponent(jobId)}`, {
            signal: controller.signal,
          });
          if (!response.ok) throw new Error("Job status unavailable");
          next = (await response.json()) as GenerationJob;
        } catch {
          if (controller.signal.aborted) return false;
          await delay(800, controller.signal);
          continue;
        }
        applyJob(next);
        if (next.status === "succeeded") {
          if (next.evaluation_id) {
            try {
              await refreshContext();
              setSelectedEvalId(next.evaluation_id);
              if (onRunsChangedRef.current) await onRunsChangedRef.current();
              setTab("results");
            } catch {
              setJobError("Evaluation finished but context could not refresh.");
            }
            return true;
          }
          setJobError("Evaluation finished without a recorded manifest.");
          return false;
        }
        if (next.status === "failed") {
          setJobError(next.error?.message ?? "Evaluation failed.");
          return false;
        }
        if (next.status === "cancelled") {
          setJobError(next.error?.message ?? "Evaluation was cancelled.");
          return false;
        }
        await delay(350, controller.signal);
      }
      return false;
    },
    [refreshContext],
  );

  async function submitEvaluationRequest(
    humanReview?: HumanReviewInput,
  ): Promise<boolean> {
    if (!context || !reference || !reference.supported) {
      setJobError("This candidate has no supported reference artifact for evaluation.");
      return false;
    }
    if (job?.status === "queued" || job?.status === "running") {
      setJobError("An evaluation job is already active.");
      return false;
    }
    setJobError(null);
    let annotationId: string | null = null;
    const current = annotationRef.current;
    if (current && (current.id || hasGeometry(current))) {
      const saved = await saveAnnotationNow(current);
      if (!saved) {
        setJobError(
          annotationError ??
            "Annotation draft could not be saved before evaluation.",
        );
        return false;
      }
      annotationId = saved.id;
    }
    const body: EvaluationJobRequest = {
      candidate_run_id: context.run_id,
      reference_artifact_key: reference.artifact_key,
      reference_sha256: reference.artifact_sha256,
      candidate_sha256: context.output.sha256,
      annotation_id: annotationId,
    };
    if (humanReview) body.human_review = humanReview;
    const bodyString = JSON.stringify(body);
    const key =
      pendingKeyRef.current && pendingKeyRef.current.body === bodyString
        ? pendingKeyRef.current.key
        : crypto.randomUUID();
    pendingKeyRef.current = { key, body: bodyString };
    let created: GenerationJob;
    try {
      const response = await fetch("/api/v1/evaluations", {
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
        setJobError(errorMessage(data, "Evaluation could not be started."));
        return false;
      }
      pendingKeyRef.current = null;
      created = data as GenerationJob;
    } catch {
      setJobError("The local Studio could not be reached. Your draft is preserved.");
      return false;
    }
    applyJob(created);
    pollRef.current?.abort();
    const controller = new AbortController();
    pollRef.current = controller;
    return pollEvaluationJob(created.id, controller);
  }

  async function runEvaluation() {
    await submitEvaluationRequest();
  }

  async function handleReviewSubmit(review: HumanReviewInput) {
    setSubmittingReview(true);
    try {
      return await submitEvaluationRequest(review);
    } finally {
      setSubmittingReview(false);
    }
  }

  async function cancelEvaluation() {
    if (!job || !["queued", "running"].includes(job.status)) return;
    setCancelling(true);
    setJobError(null);
    try {
      const response = await fetch(
        `/api/v1/jobs/${encodeURIComponent(job.id)}/cancel`,
        { method: "POST" },
      );
      const data: unknown = await response.json().catch(() => null);
      if (!response.ok) {
        setJobError(errorMessage(data, "The evaluation could not be cancelled."));
      } else {
        applyJob(data as GenerationJob);
      }
    } catch {
      setJobError("The local Studio could not be reached.");
    } finally {
      setCancelling(false);
    }
  }

  if (loading) {
    return (
      <main className="full-page evidence-page">
        <div className="page-heading">
          <div>
            <div className="context">Run {shortId(run.id)}</div>
            <h1>Evidence</h1>
          </div>
        </div>
        <Empty title="Loading evaluation workspace…" />
      </main>
    );
  }

  if (loadError || !context) {
    return (
      <main className="full-page evidence-page">
        <div className="page-heading">
          <div>
            <div className="context">Run {shortId(run.id)}</div>
            <h1>Evidence</h1>
          </div>
        </div>
        <Empty title="Evaluation unavailable">
          {loadError ??
            "Select a successful Fidelity, Creative or Hybrid generation run to inspect evaluation evidence."}
        </Empty>
      </main>
    );
  }

  const referencePolygon = annotation?.reference_polygon ?? null;
  const candidatePolygon = annotation?.candidate_polygon ?? null;
  const referencePatches =
    annotation?.patches.map((patch) => ({
      name: patch.name,
      box: patch.reference,
    })) ?? [];
  const candidatePatches =
    annotation?.patches.map((patch) => ({
      name: patch.name,
      box: patch.candidate,
    })) ?? [];
  if (
    tool?.kind === "patch" &&
    patchFlow === "new" &&
    pendingPatchRef &&
    tool.side === "candidate"
  ) {
    referencePatches.push({ name: tool.name, box: pendingPatchRef });
  }
  const annotationStatus = annotation?.status ?? "draft";
  const activeJob = job?.status === "queued" || job?.status === "running";
  const hasAnnotationGeometry = hasGeometry(annotation);
  const referenceUnsupported =
    !reference || !reference.supported;

  return (
    <main className="full-page evidence-page evaluation-page">
      <div className="page-heading">
        <div>
          <div className="context">
            Run {shortId(run.id)} <span>/</span> {run.title}
          </div>
          <h1>Evidence</h1>
        </div>
        <div className="evaluation-head-controls">
          <label className="record-picker">
            Reference artifact
            <select
              aria-label="Reference artifact"
              value={reference?.artifact_key ?? ""}
              disabled={!references.length}
              onChange={(event) => {
                setReferenceKey(event.target.value);
                cancelTool();
              }}
            >
              {references.length ? (
                references.map((ref) => (
                  <option key={ref.artifact_key} value={ref.artifact_key}>
                    {ref.artifact_key} · normalized ·{" "}
                    {ref.original_input_file_name ?? ref.artifact_file_name}
                    {ref.supported ? "" : " (unsupported)"}
                  </option>
                ))
              ) : (
                <option value="">No reference artifact</option>
              )}
            </select>
          </label>
          <label className="record-picker">
            Evaluation
            <select
              aria-label="Evaluation record"
              value={selectedEvalId ?? ""}
              disabled={!evaluations.length}
              onChange={(event) =>
                setSelectedEvalId(event.target.value || null)
              }
            >
              <option value="">
                {evaluations.length
                  ? "Select evaluation…"
                  : "No evaluations yet"}
              </option>
              {evaluations.map((item) => (
                <option key={item.id} value={item.id}>
                  {shortId(item.id)} · {item.binding} ·{" "}
                  {item.preservation === "verified"
                    ? "preservation verified"
                    : "exploratory"}
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>

      <div className="evaluation-toolbar">
        <div
          className="segmented evaluation-tabs"
          role="group"
          aria-label="Evidence workflow stage"
        >
          <button
            aria-pressed={tab === "results"}
            onClick={() => setTab("results")}
          >
            Results
          </button>
          <button
            aria-pressed={tab === "annotate"}
            onClick={() => setTab("annotate")}
          >
            Annotate
          </button>
          <button
            aria-pressed={tab === "review"}
            onClick={() => setTab("review")}
          >
            Human review
          </button>
        </div>
        <div className="evaluation-toolbar-meta">
          <span className="context">
            {pretty(context.kind)} · {context.output.sha256.slice(0, 8)} ·{" "}
            {context.output.width} × {context.output.height}
          </span>
          <ZoomBar
            zoom={zoom}
            setZoom={(z) => {
              setZoom(z);
              if (z === 0)
                setCenters({ reference: middle, candidate: middle });
            }}
          />
        </div>
      </div>

      <div className="evaluation-workbench">
        <section className="evaluation-visuals" aria-label="Reference and candidate images">
          {!context.has_reference && (
            <p className="mask-note" role="note">
              <AlertTriangle size={14} /> {context.reference_note}
            </p>
          )}
          {reference && !reference.supported && (
            <p className="mask-note" role="note">
              <AlertTriangle size={14} />{" "}
              {reference.unsupported_reason ??
                "This reference artifact is not supported by the evaluation contract."}
            </p>
          )}
          <div className="evaluation-frames">
            <div className="evaluation-frame">
              <div className="frame-heading">
                <span className="frame-letter">A</span>
                <strong>Reference</strong>
                <small>
                  {reference
                    ? `${reference.width} × ${reference.height} · normalized artifact ${reference.artifact_sha256.slice(0, 8)}`
                    : "No reference artifact"}
                </small>
              </div>
              {reference ? (
                <AnnotationViewport
                  side="reference"
                  id={run.id}
                  role={reference.artifact_key}
                  alt="Evaluation reference"
                  width={reference.width}
                  height={reference.height}
                  zoom={zoom}
                  center={centers.reference}
                  onCenter={(center) =>
                    setCenters((current) => ({ ...current, reference: center }))
                  }
                  polygon={referencePolygon}
                  patches={referencePatches}
                  tool={tool}
                  editable={tab === "annotate" && reference.supported}
                  status={annotationStatus}
                  drawingPoints={
                    tool &&
                    tool.side === "reference" &&
                    (tool.kind === "outer" || tool.kind === "hole")
                      ? drawingPoints
                      : []
                  }
                  onAddPoint={addDrawingPoint}
                  onPatchComplete={completePatch}
                  onVertexMove={updateVertex}
                />
              ) : (
                <div className="evaluation-no-reference">
                  <FileImage size={22} />
                  <p>
                    Text-only generation has no reference artifact; no reference
                    is inferred.
                  </p>
                </div>
              )}
            </div>
            <div className="evaluation-frame">
              <div className="frame-heading">
                <span className="frame-letter">B</span>
                <strong>Candidate</strong>
                <small>
                  {context.output.width} × {context.output.height} · output{" "}
                  {context.output.sha256.slice(0, 8)}
                </small>
              </div>
              <AnnotationViewport
                side="candidate"
                id={run.id}
                role="output"
                alt="Evaluation candidate"
                width={context.output.width}
                height={context.output.height}
                zoom={zoom}
                center={centers.candidate}
                onCenter={(center) =>
                  setCenters((current) => ({ ...current, candidate: center }))
                }
                polygon={candidatePolygon}
                patches={candidatePatches}
                tool={tool}
                editable={tab === "annotate" && !!reference?.supported}
                status={annotationStatus}
                drawingPoints={
                  tool &&
                  tool.side === "candidate" &&
                  (tool.kind === "outer" || tool.kind === "hole")
                    ? drawingPoints
                    : []
                }
                onAddPoint={addDrawingPoint}
                onPatchComplete={completePatch}
                onVertexMove={updateVertex}
              />
            </div>
          </div>
          <div className="evaluation-frame-foot">
            <span className="context">
              Generate → Compare → Annotate → Evaluate → Review
            </span>
            <span className="mono">
              {reference
                ? `Original upload ${reference.original_input_file_name ?? "—"} · ${reference.original_input_sha256?.slice(0, 8) ?? "—"}`
                : "No uploaded input reference recorded"}
            </span>
          </div>
        </section>

        <aside className="evaluation-panel">
          {(job || jobError) && (
            <div
              className={
                "job-panel evaluation-job " + (job?.status ?? "failed")
              }
              data-testid="evaluation-job-panel"
              data-status={job?.status ?? "failed"}
              role="status"
            >
              <div className="job-icon">
                {job?.status === "running" || job?.status === "queued" ? (
                  <LoaderCircle size={18} />
                ) : job?.status === "succeeded" ? (
                  <CheckCircle2 size={18} />
                ) : job?.status === "cancelled" ? (
                  <Ban size={18} />
                ) : (
                  <AlertTriangle size={18} />
                )}
              </div>
              <div className="job-copy">
                <strong className="job-title">
                  {job?.status === "queued"
                    ? "Evaluation queued"
                    : job?.status === "running"
                      ? "Running local evaluation"
                      : job?.status === "succeeded"
                        ? "Evaluation complete"
                        : job?.status === "cancelled"
                          ? "Evaluation cancelled"
                          : "Evaluation failed"}
                </strong>
                <small>
                  Evaluation
                  {job && job.status === "running" && elapsed != null
                    ? ` · Elapsed ${elapsed.toFixed(1)} s`
                    : job && job.status === "queued"
                      ? ` · Queue position ${job.queue_position ?? 1}`
                      : job && elapsed != null
                        ? ` · Elapsed ${elapsed.toFixed(1)} s`
                        : ""}
                </small>
                {jobError && <p>{jobError}</p>}
                {job?.status === "failed" && job.error && (
                  <p>{job.error.message}</p>
                )}
                {job?.status === "succeeded" && job.evaluation_id && (
                  <p>
                    Saved evaluation{" "}
                    <code>{shortId(job.evaluation_id)}</code> as a new
                    append-only record.
                  </p>
                )}
              </div>
              <div className="job-actions">
                {activeJob && (
                  <button
                    className="job-button"
                    onClick={() => void cancelEvaluation()}
                    disabled={cancelling}
                  >
                    <Ban size={13} />{" "}
                    {cancelling ? "Cancelling…" : "Cancel"}
                  </button>
                )}
              </div>
            </div>
          )}

          {tab === "results" && (
            <div className="evaluation-panel-body">
              {!reference && (
                <p className="form-error" role="alert">
                  <AlertTriangle size={14} />{" "}
                  {context.reference_note ??
                    "No reference artifact is recorded for this run."}
                </p>
              )}
              {reference && !reference.supported && (
                <p className="form-error" role="alert">
                  <AlertTriangle size={14} />{" "}
                  {reference.unsupported_reason ??
                    "Reference is not supported by the evaluation contract."}
                </p>
              )}
              {reference && reference.supported && (
                <div className="evaluation-run-bar">
                  <button
                    className="primary-button"
                    onClick={() => void runEvaluation()}
                    disabled={activeJob || submittingReview}
                  >
                    <Plus size={14} />{" "}
                    {activeJob ? "Evaluation running…" : "Run evaluation"}
                  </button>
                  <small>
                    {hasAnnotationGeometry
                      ? `Uses ${
                          annotation?.status === "approved"
                            ? "approved"
                            : "draft"
                        } annotations bound to these exact images.`
                      : context.effective_mask_available
                        ? "No regions required: verified preservation and shared-mask control will be recorded; region metrics will be unavailable with reasons."
                        : "No regions defined yet: evaluation will return unavailable region metrics with explicit reasons."}
                  </small>
                </div>
              )}
              {detailError && (
                <p className="form-error" role="alert">
                  <AlertTriangle size={14} /> {detailError}
                </p>
              )}
              <EvaluationResults
                detail={detail}
                loading={detailLoading}
                onOpenAnnotations={() => setTab("annotate")}
              />
            </div>
          )}

          {tab === "annotate" && (
            <div className="evaluation-panel-body annotation-panel">
              <div className="evaluation-panel-heading">
                <div>
                  <span className="context">Image-specific regions</span>
                  <h2>Annotations</h2>
                </div>
                <span
                  className={
                    "state " + (annotationStatus === "approved" ? "good" : "")
                  }
                  data-testid="annotation-status"
                >
                  {annotationStatus === "approved" ? "Approved" : "Draft"}
                </span>
              </div>

              {referenceUnsupported && (
                <p className="form-error" role="alert">
                  <AlertTriangle size={14} /> Annotations require a supported
                  reference artifact.
                </p>
              )}

              {!referenceUnsupported && annotation && (
                <>
                  <div className="binding-chips">
                    <span>
                      Candidate{" "}
                      <code>{context.output.sha256.slice(0, 10)}</code> ·{" "}
                      {context.output.width} × {context.output.height}
                    </span>
                    <span>
                      Reference{" "}
                      <code>{reference.artifact_sha256.slice(0, 10)}</code> ·{" "}
                      {reference.width} × {reference.height}
                    </span>
                  </div>
                  <p className="mask-note">
                    <ShieldCheck size={14} />{" "}
                    {context.effective_mask_available
                      ? "Effective engine mask available: geometry uses a shared-mask consistency control, not an independent geometry measurement. Drawn silhouettes are stored for provenance/overlays."
                      : "No shared engine mask recorded: draw silhouettes on both images and material regions for image-specific evaluation. Annotations never transfer to a different image."}
                  </p>

                  {matchingAnnotations.length > 0 && (
                    <label className="field">
                      <span>Saved annotations for these images</span>
                      <select
                        aria-label="Saved annotation"
                        value={activeAnnotationId}
                        onChange={(event) => {
                          const record = matchingAnnotations.find(
                            (item) => item.id === event.target.value,
                          );
                          if (record) loadAnnotationRecord(record);
                          else newBlankAnnotation();
                        }}
                      >
                        <option value="">New / unsaved draft</option>
                        {matchingAnnotations.map((record) => (
                          <option key={record.id} value={record.id}>
                            {shortId(record.id)} · {record.status} ·{" "}
                            {record.updated_at.slice(0, 19).replace("T", " ")}
                          </option>
                        ))}
                      </select>
                    </label>
                  )}

                  <Section name="Silhouettes">
                    {(["reference", "candidate"] as const).map((side) => {
                      const polygon =
                        side === "reference"
                          ? annotation.reference_polygon
                          : annotation.candidate_polygon;
                      const disabled =
                        side === "reference" && !reference?.supported;
                      return (
                        <div className="annotation-side-row" key={side}>
                          <div>
                            <strong>
                              {side === "reference" ? "Reference" : "Candidate"}
                            </strong>
                            <small>
                              {polygon
                                ? `${polygon.outer.length} vertices · ${polygon.holes.length} ${polygon.holes.length === 1 ? "hole" : "holes"}`
                                : "Not drawn"}
                            </small>
                          </div>
                          <div className="annotation-side-actions">
                            <button
                              className="secondary-button"
                              disabled={disabled}
                              onClick={() => startPolygon("outer", side)}
                            >
                              {polygon ? "Redraw silhouette" : "Draw silhouette"}
                            </button>
                            <button
                              className="secondary-button"
                              disabled={
                                disabled ||
                                !polygon ||
                                polygon.holes.length >= MAX_HOLES
                              }
                              onClick={() => startPolygon("hole", side)}
                            >
                              Add hole
                            </button>
                            {polygon && (
                              <button
                                className="secondary-button"
                                aria-label={`Delete ${side} silhouette`}
                                onClick={() => deletePolygon(side)}
                              >
                                <Trash2 size={12} /> Delete
                              </button>
                            )}
                          </div>
                          {polygon && polygon.holes.length > 0 && (
                            <div className="annotation-holes">
                              {polygon.holes.map((_hole, index) => (
                                <button
                                  key={index}
                                  className="text-action"
                                  aria-label={`Delete ${side} hole ${index + 1}`}
                                  onClick={() => deleteHole(side, index)}
                                >
                                  Delete hole {index + 1} <Trash2 size={12} />
                                </button>
                              ))}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </Section>

                  <Section name="Material regions">
                    <div className="button-row">
                      <input
                        type="text"
                        aria-label="New region name"
                        placeholder="Region name (e.g. glaze)"
                        value={newRegionName}
                        onChange={(event) =>
                          setNewRegionName(event.target.value)
                        }
                      />
                      <button
                        className="secondary-button"
                        onClick={startNewPatch}
                        disabled={referenceUnsupported || !newRegionName.trim()}
                      >
                        <Plus size={13} /> Add region
                      </button>
                    </div>
                    {annotation.patches.length === 0 && (
                      <p className="section-help">
                        No material regions defined. Add a named region and draw
                        its corresponding reference and candidate boxes.
                      </p>
                    )}
                    {annotation.patches.map((patch) => (
                      <div className="patch-item" key={patch.name}>
                        <div className="patch-item-heading">
                          <strong>{patch.name}</strong>
                          <button
                            className="secondary-button"
                            aria-label={`Delete region ${patch.name}`}
                            onClick={() => deletePatch(patch.name)}
                          >
                            <Trash2 size={12} /> Delete
                          </button>
                        </div>
                        <div className="field-grid two">
                          {(["reference", "candidate"] as const).map((side) => (
                            <div className="patch-box-edit" key={side}>
                              <span>
                                {side === "reference"
                                  ? "Reference box (x0, y0, x1, y1)"
                                  : "Candidate box (x0, y0, x1, y1)"}
                              </span>
                              <div className="box-inputs">
                                {[0, 1, 2, 3].map((coordinate) => (
                                  <input
                                    key={coordinate}
                                    type="number"
                                    min={0}
                                    max={1}
                                    step={0.001}
                                    aria-label={`${patch.name} ${side} coordinate ${coordinate + 1}`}
                                    value={patch[side][coordinate]}
                                    onChange={(event) =>
                                      updatePatchBox(
                                        patch.name,
                                        side,
                                        coordinate,
                                        Number(event.target.value),
                                      )
                                    }
                                  />
                                ))}
                              </div>
                              <button
                                className="text-action"
                                onClick={() =>
                                  startRedrawPatch(patch.name, side)
                                }
                              >
                                Draw {side} box
                              </button>
                            </div>
                          ))}
                        </div>
                      </div>
                    ))}
                  </Section>

                  {tool &&
                    (tool.kind === "outer" || tool.kind === "hole") && (
                      <div className="drawing-bar" role="status">
                        <span>
                          Click the <strong>{tool.side}</strong> image to add
                          vertices ({drawingPoints.length} points; minimum 3).
                          Enter finishes, Escape cancels.
                        </span>
                        <div className="button-row">
                          <button
                            className="primary-button"
                            onClick={() => finishPolygon(drawingPoints)}
                            disabled={drawingPoints.length < 3}
                          >
                            Finish polygon
                          </button>
                          <button
                            className="secondary-button"
                            onClick={cancelTool}
                          >
                            Cancel
                          </button>
                        </div>
                      </div>
                    )}
                  {tool?.kind === "patch" && (
                    <div className="drawing-bar" role="status">
                      <span>
                        Drag a rectangle on the <strong>{tool.side}</strong>{" "}
                        image for "{tool.name}".
                      </span>
                      <div className="button-row">
                        <button
                          className="secondary-button"
                          onClick={cancelTool}
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  )}

                  <div className="annotation-save-row">
                    <button
                      className="secondary-button"
                      onClick={() => void saveDraft()}
                      disabled={savingState === "saving"}
                    >
                      Save draft
                    </button>
                    <button
                      className="primary-button"
                      onClick={() => void approveAnnotation()}
                      disabled={
                        savingState === "saving" || !hasAnnotationGeometry
                      }
                    >
                      Approve annotations
                    </button>
                    {annotation.status === "approved" && (
                      <button
                        className="secondary-button"
                        onClick={() => void setDraftStatus()}
                      >
                        Set to draft
                      </button>
                    )}
                    {annotation.id && (
                      <button
                        className="secondary-button"
                        aria-label="Delete annotation"
                        onClick={() => void deleteAnnotationRecord()}
                      >
                        Delete annotation
                      </button>
                    )}
                    <button
                      className="text-action"
                      onClick={newBlankAnnotation}
                    >
                      New annotation
                    </button>
                  </div>
                  <p className="section-help" data-testid="annotation-save-state">
                    {savingState === "saving"
                      ? "Saving draft…"
                      : savingState === "saved"
                        ? "Draft saved to local Studio state."
                        : savingState === "error"
                          ? "Draft kept locally; server save failed."
                          : "Changes auto-save as a draft after drawing stops. Editing approved geometry resets it to draft."}
                  </p>
                </>
              )}
              {annotationError && (
                <p className="form-error" role="alert">
                  <AlertTriangle size={14} /> {annotationError}
                </p>
              )}
            </div>
          )}

          {tab === "review" && (
            <div className="evaluation-panel-body">
              <HumanReviewForm
                checklist={featureChecklist}
                storageKey={`objectloom.studio.review-draft.v1:${context.run_id}:${reference?.artifact_key ?? "none"}:${reference?.artifact_sha256 ?? "none"}:${context.output.sha256}`}
                onSubmit={handleReviewSubmit}
                busy={submittingReview || activeJob}
                disabled={referenceUnsupported}
                disabledNote={
                  referenceUnsupported
                    ? "Select a supported reference artifact before saving a review."
                    : activeJob
                      ? "Wait for the active evaluation job to finish."
                      : null
                }
              />
            </div>
          )}
        </aside>
      </div>
    </main>
  );
}
