import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  Ban,
  Check,
  ChevronLeft,
  ChevronRight,
  Columns2,
  FileImage,
  Image as ImageIcon,
  LoaderCircle,
  Plus,
  RefreshCw,
  ScanLine,
  ShieldCheck,
  X,
} from "lucide-react";
import {
  errorMessage,
  pretty,
  uploadUrl,
  type Collection,
  type CollectionCandidate,
  type CollectionDecisionRecord,
  type Evidence,
  type Workspace,
} from "../data";
import { Empty, Photo } from "./Common";
import { ExportPanel } from "./ExportPanel";
import {
  ChecklistFields,
  DecisionChecklistSummary,
  checklistPayload,
  emptyChecklist,
  type ChecklistState,
} from "./ReviewChecklist";
import { Viewport, ZoomBar, middle, type Center } from "./Viewport";

const MODE_LABELS: Record<string, string> = {
  style_consistent: "Style-consistent",
  scene_guided: "Scene-guided",
  scene_locked: "Scene-locked",
};

const STATUS_LABELS: Record<string, string> = {
  pending: "Pending",
  queued: "Queued",
  running: "Generating",
  succeeded: "Ready",
  failed: "Failed",
  cancelled: "Cancelled",
  partial: "Partial",
};

function statusClass(status: string) {
  if (status === "succeeded") return "good";
  if (status === "failed" || status === "cancelled") return "bad";
  if (status === "queued" || status === "running") return "active";
  return "";
}

function formatElapsed(milliseconds: number): string {
  const totalSeconds = Math.max(0, Math.round(milliseconds / 1000));
  if (totalSeconds < 60) return `${totalSeconds}s`;
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${minutes}m ${String(seconds).padStart(2, "0")}s`;
}

function candidateElapsedMs(candidate: CollectionCandidate, now: number) {
  if (!candidate.started_at) return null;
  const started = Date.parse(candidate.started_at);
  if (!Number.isFinite(started)) return null;
  if (candidate.status === "running" || candidate.status === "queued") {
    return Math.max(0, now - started);
  }
  if (!candidate.finished_at) return null;
  const finished = Date.parse(candidate.finished_at);
  if (!Number.isFinite(finished)) return null;
  return Math.max(0, finished - started);
}

function candidateStatusLabel(candidate: CollectionCandidate) {
  return STATUS_LABELS[candidate.status] ?? pretty(candidate.status);
}

function latestDecision(collection: Collection, candidateId: string): CollectionDecisionRecord | null {
  const records = (collection.decisions ?? []).filter(
    (decision) => decision.candidate_id === candidateId,
  );
  return records.length ? records[records.length - 1] : null;
}

async function responseError(response: Response, fallback: string) {
  const data: unknown = await response.json().catch(() => null);
  return errorMessage(data, fallback);
}

export function Review({
  selectedId,
  fixtureMode = false,
  go,
  onRunsChanged,
}: {
  selectedId?: string | null;
  fixtureMode?: boolean;
  go: (v: Workspace, id?: string) => void;
  onRunsChanged: () => Promise<unknown>;
}) {
  const [collections, setCollections] = useState<Collection[]>([]);
  const [loadingList, setLoadingList] = useState(true);
  const [selected, setSelected] = useState<Collection | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [selectedCandidateId, setSelectedCandidateId] = useState("");
  const [zoom, setZoom] = useState(0);
  const [center, setCenter] = useState<Center>(middle);
  const [reviewer, setReviewer] = useState(() => {
    try {
      return localStorage.getItem("objectloom.collection.reviewer") ?? "";
    } catch {
      return "";
    }
  });
  const [reason, setReason] = useState("");
  const [checklist, setChecklist] = useState<ChecklistState>(() =>
    emptyChecklist(),
  );
  const [decisionBusy, setDecisionBusy] = useState(false);
  const [decisionError, setDecisionError] = useState<string | null>(null);
  const [regenBusy, setRegenBusy] = useState(false);
  const [regenError, setRegenError] = useState<string | null>(null);
  const [cloudRegenAck, setCloudRegenAck] = useState(false);
  const [cloudRegenTransferAck, setCloudRegenTransferAck] = useState(false);
  const [cloudRegenMax, setCloudRegenMax] = useState("");
  const [evidence, setEvidence] = useState<Evidence[]>([]);
  const [evidenceLoading, setEvidenceLoading] = useState(false);
  const [evidenceError, setEvidenceError] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const runSignatureRef = useRef("");

  const refreshList = useCallback(async (signal?: AbortSignal) => {
    try {
      const response = await fetch("/api/v1/collections", { signal });
      if (!response.ok) {
        throw new Error(await responseError(response, "Collections unavailable."));
      }
      const data = (await response.json()) as Collection[];
      setCollections(data);
      return data;
    } catch (error) {
      if (!signal?.aborted) {
        setDetailError(
          error instanceof Error ? error.message : "Collections unavailable.",
        );
      }
      return null;
    } finally {
      if (!signal?.aborted) setLoadingList(false);
    }
  }, []);

  const activeId = selectedId ?? collections[0]?.id;
  const selectedActive = selected?.status === "queued" || selected?.status === "running";

  useEffect(() => {
    const controller = new AbortController();
    void refreshList(controller.signal);
    const timer = window.setInterval(() => {
      if (!activeId) void refreshList();
    }, 1500);
    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, [activeId, refreshList]);

  const refreshDetail = useCallback(async (id: string, signal?: AbortSignal) => {
    const response = await fetch(`/api/v1/collections/${encodeURIComponent(id)}`, { signal });
    if (!response.ok) {
      throw new Error(await responseError(response, "Collection unavailable."));
    }
    return (await response.json()) as Collection;
  }, []);

  useEffect(() => {
    if (!activeId) {
      setSelected(null);
      return;
    }
    const controller = new AbortController();
    refreshDetail(activeId, controller.signal)
      .then((data) => {
        setSelected(data);
        setDetailError(null);
        setCollections((current) =>
          current.some((item) => item.id === data.id)
            ? current.map((item) => (item.id === data.id ? data : item))
            : [data, ...current],
        );
      })
      .catch((error) => {
        if (!controller.signal.aborted) {
          setDetailError(error instanceof Error ? error.message : "Collection unavailable.");
        }
      });
    return () => controller.abort();
  }, [activeId, refreshDetail]);

  useEffect(() => {
    if (!activeId || !selectedActive) return;
    const controller = new AbortController();
    const timer = window.setInterval(() => {
      refreshDetail(activeId, controller.signal)
        .then((data) => {
          setSelected(data);
          setCollections((current) =>
            current.map((item) => (item.id === data.id ? data : item)),
          );
        })
        .catch(() => undefined);
    }, 400);
    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, [activeId, selectedActive, refreshDetail]);

  useEffect(() => {
    if (!selected) {
      setSelectedCandidateId("");
      return;
    }
    if (
      !selectedCandidateId ||
      !selected.candidates.some((item) => item.id === selectedCandidateId)
    ) {
      const preferred =
        selected.candidates.find((item) => item.status === "succeeded") ??
        selected.candidates[0];
      setSelectedCandidateId(preferred?.id ?? "");
    }
  }, [selected, selectedCandidateId]);

  const candidate =
    selected?.candidates.find((item) => item.id === selectedCandidateId) ?? null;
  const candidateIndex = selected
    ? selected.candidates.findIndex((item) => item.id === selectedCandidateId)
    : -1;

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (!selected || event.altKey || event.ctrlKey || event.metaKey) return;
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      const target = event.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return;
      }
      const current = selected.candidates.findIndex(
        (item) => item.id === selectedCandidateId,
      );
      if (current < 0) return;
      const nextIndex =
        event.key === "ArrowRight"
          ? Math.min(selected.candidates.length - 1, current + 1)
          : Math.max(0, current - 1);
      if (nextIndex !== current) {
        event.preventDefault();
        setSelectedCandidateId(selected.candidates[nextIndex].id);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [selected, selectedCandidateId]);

  useEffect(() => {
    setZoom(0);
    setCenter(middle);
    setReason("");
    setChecklist(emptyChecklist());
    setDecisionError(null);
    setRegenError(null);
    setCloudRegenAck(false);
    setCloudRegenTransferAck(false);
    setCloudRegenMax("");
  }, [candidate?.id]);

  useEffect(() => {
    try {
      if (reviewer) localStorage.setItem("objectloom.collection.reviewer", reviewer);
    } catch {
      // best-effort local preference
    }
  }, [reviewer]);

  useEffect(() => {
    if (!selected) return;
    const signature = selected.candidates.map((item) => item.run_id ?? "").join("|");
    if (signature && signature !== runSignatureRef.current) {
      runSignatureRef.current = signature;
      void onRunsChanged();
    }
  }, [selected, onRunsChanged]);

  useEffect(() => {
    if (!candidate?.run_id || candidate.status !== "succeeded") {
      setEvidence([]);
      setEvidenceError(null);
      return;
    }
    const controller = new AbortController();
    setEvidenceLoading(true);
    setEvidenceError(null);
    fetch(`/api/v1/runs/${encodeURIComponent(candidate.run_id)}/evaluations`, {
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok) {
          throw new Error(await responseError(response, "Evaluation records unavailable."));
        }
        return (await response.json()) as Evidence[];
      })
      .then(setEvidence)
      .catch((error) => {
        if (!controller.signal.aborted) {
          setEvidenceError(
            error instanceof Error ? error.message : "Evaluation records unavailable.",
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setEvidenceLoading(false);
      });
    return () => controller.abort();
  }, [candidate?.run_id, candidate?.status]);

  async function saveDecision(decision: "approved" | "rejected") {
    if (!selected || !candidate) return;
    setDecisionError(null);
    const name = reviewer.trim();
    if (!name) {
      setDecisionError("Enter a reviewer identity before saving a decision.");
      return;
    }
    if (decision === "rejected" && !reason.trim()) {
      setDecisionError("Describe the rejection reason before saving a decision.");
      return;
    }
    setDecisionBusy(true);
    try {
      const checklistValue = checklistPayload(checklist);
      const response = await fetch(
        `/api/v1/collections/${encodeURIComponent(selected.id)}/candidates/${encodeURIComponent(candidate.id)}/decision`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            decision,
            reviewer: name,
            reason: reason.trim(),
            ...(checklistValue ? { review_checklist: checklistValue } : {}),
          }),
        },
      );
      if (!response.ok) {
        throw new Error(await responseError(response, "Decision could not be saved."));
      }
      const updated = (await response.json()) as Collection;
      setSelected(updated);
      setCollections((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      setReason("");
      setChecklist(emptyChecklist());
    } catch (error) {
      setDecisionError(error instanceof Error ? error.message : "Decision could not be saved.");
    } finally {
      setDecisionBusy(false);
    }
  }

  async function regenerate() {
    if (!selected || !candidate) return;
    setRegenError(null);
    const body: Record<string, unknown> = {
      expected_candidate_sha256: candidate.output_sha256 ?? null,
    };
    if (candidate.backend === "cloud") {
      const needed = candidate.estimated_usd || 0.009;
      if (!cloudRegenAck) {
        setRegenError("Authorize the new cloud cost before regenerating.");
        return;
      }
      if (candidate.requires_reference_transfer && !cloudRegenTransferAck) {
        setRegenError("Authorize reference transfer before regenerating this cloud candidate.");
        return;
      }
      if ((Number(cloudRegenMax) || 0) + 1e-9 < needed) {
        setRegenError(`Max authorized USD must cover USD ${needed.toFixed(4)}.`);
        return;
      }
      body.cloud_cost_authorization = {
        provider: "bfl",
        acknowledged: true,
        max_authorized_usd: Number(cloudRegenMax) || needed,
        reference_transfer_acknowledged:
          candidate.requires_reference_transfer && cloudRegenTransferAck,
      };
    }
    setRegenBusy(true);
    try {
      const response = await fetch(
        `/api/v1/collections/${encodeURIComponent(selected.id)}/candidates/${encodeURIComponent(candidate.id)}/regenerate`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
      );
      if (!response.ok) {
        throw new Error(await responseError(response, "Candidate could not be regenerated."));
      }
      const updated = (await response.json()) as Collection;
      setSelected(updated);
      setCollections((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      const appended = updated.candidates[updated.candidates.length - 1];
      if (appended) setSelectedCandidateId(appended.id);
    } catch (error) {
      setRegenError(
        error instanceof Error ? error.message : "Candidate could not be regenerated.",
      );
    } finally {
      setRegenBusy(false);
    }
  }

  if (!activeId) {
    return loadingList ? (
      <Empty title="Opening review…" />
    ) : (
      <Empty title="Nothing to review yet">
        <span>Create a collection to compare candidates and record an identity decision.</span>
        <button className="primary-button" onClick={() => go("Create")}>
          <Plus size={15} /> Create collection
        </button>
      </Empty>
    );
  }
  if (!selected) {
    return detailError ? (
      <Empty title="Collection unavailable">
        <span>{detailError}</span>
        <button className="secondary-button" onClick={() => go("Collections")}>
          <ArrowLeft size={14} /> Collections
        </button>
      </Empty>
    ) : (
      <Empty title="Opening review…" />
    );
  }

  const decision = candidate ? latestDecision(selected, candidate.id) : null;
  const decisionHistory = candidate
    ? (selected.decisions ?? []).filter((item) => item.candidate_id === candidate.id)
    : [];
  const canCompare =
    candidate?.status === "succeeded" &&
    !!candidate.run_id &&
    !!candidate.output_width &&
    !!candidate.output_height;
  const candidateArt = {
    key: "output",
    width: candidate?.output_width ?? 1,
    height: candidate?.output_height ?? 1,
  };
  const reference = selected.plan.reference;
  const originalDims = `${reference.original_width || reference.width} × ${reference.original_height || reference.height}`;
  const workingDims = `${reference.normalized_width || reference.width} × ${reference.normalized_height || reference.height}`;
  const reviewed = selected.candidates.map((item) => ({
    candidate: item,
    decision: latestDecision(selected, item.id),
  }));
  const approvedCount = reviewed.filter(
    (item) => item.decision?.decision === "approved",
  ).length;
  const rejectedCount = reviewed.filter(
    (item) => item.decision?.decision === "rejected",
  ).length;
  const unreviewedCount = reviewed.length - approvedCount - rejectedCount;
  const readyCount = selected.candidates.filter(
    (item) => item.status === "succeeded",
  ).length;
  const linkedSuccessors = candidate
    ? selected.candidates.filter(
        (item) => item.regenerated_from === candidate.id,
      )
    : [];
  const collectionStarted = selected.started_at
    ? Date.parse(selected.started_at)
    : NaN;
  const collectionElapsed =
    selectedActive && Number.isFinite(collectionStarted)
      ? formatElapsed(Math.max(0, now - collectionStarted))
      : null;
  const candidateTimer = candidate
    ? candidateElapsedMs(candidate, now)
    : null;
  const candidateIndexLabel =
    candidateIndex >= 0 ? candidateIndex + 1 : 0;
  const hasPrevCandidate = candidateIndex > 0;
  const hasNextCandidate =
    !!selected && candidateIndex >= 0 && candidateIndex < selected.candidates.length - 1;
  function selectCandidateByOffset(offset: number) {
    if (!selected || candidateIndex < 0) return;
    const nextIndex = candidateIndex + offset;
    if (nextIndex < 0 || nextIndex >= selected.candidates.length) return;
    setSelectedCandidateId(selected.candidates[nextIndex].id);
  }

  return (
    <main className="review-page">
      <header className="review-header">
        <button className="text-action review-back" onClick={() => go("Collections")}>
          <ArrowLeft size={14} /> Collections
        </button>
        <div className="review-header-title">
          <div className="context">
            Review · {selected.plan.scene.name} · v{selected.plan.scene.version} ·{" "}
            {MODE_LABELS[selected.plan.scene.mode] ?? selected.plan.scene.mode}
          </div>
          <h1>{selected.name || "Untitled collection"}</h1>
          <p>
            Reference metadata · {reference.display_name} ·{" "}
            {originalDims === workingDims
              ? originalDims
              : `original ${originalDims} → working ${workingDims}`}
          </p>
        </div>
        <div className="review-header-meta">
          <span className={`state ${statusClass(selected.status)}`}>
            {STATUS_LABELS[selected.status] ?? pretty(selected.status)}
            {collectionElapsed ? ` · ${collectionElapsed}` : ""}
          </span>
          {fixtureMode && <span className="state fixture-state">Fixture output</span>}
          <span className="review-review-counts">
            <strong>{approvedCount} approved</strong>
            <span> · {unreviewedCount} unreviewed</span>
            {rejectedCount > 0 && <span> · {rejectedCount} rejected</span>}
          </span>
          <span className="context">
            {readyCount} / {selected.candidates.length} ready
          </span>
        </div>
      </header>

      <div className="review-workbench">
        <section className="review-main" aria-label="Candidate comparison">
          <div className="review-compare-toolbar">
            <div className="review-compare-title">
              <span className="context">
                Candidate {candidate?.id ?? "—"} · {candidateIndexLabel} /{" "}
                {selected.candidates.length}
              </span>
              <strong>
                {candidate
                  ? `${candidate.label} · ${candidate.method_label}`
                  : "Select a candidate"}
              </strong>
            </div>
            <div className="review-compare-actions">
              {candidate && (
                <span
                  className={`state candidate-status ${statusClass(candidate.status)}`}
                  title="Elapsed time is measured from recorded job timestamps"
                >
                  {candidateStatusLabel(candidate)}
                  {candidateTimer != null
                    ? ` · ${formatElapsed(candidateTimer)}`
                    : ""}
                </span>
              )}
              <div className="review-candidate-nav" aria-label="Candidate navigation">
                <button
                  type="button"
                  aria-label="Previous candidate"
                  title="Previous candidate (←)"
                  disabled={!hasPrevCandidate}
                  onClick={() => selectCandidateByOffset(-1)}
                >
                  <ChevronLeft size={14} />
                </button>
                <button
                  type="button"
                  aria-label="Next candidate"
                  title="Next candidate (→)"
                  disabled={!hasNextCandidate}
                  onClick={() => selectCandidateByOffset(1)}
                >
                  <ChevronRight size={14} />
                </button>
              </div>
              {canCompare && <ZoomBar zoom={zoom} setZoom={setZoom} />}
            </div>
          </div>
          {candidate && canCompare ? (
            <div className="review-compare-frames">
              <div className="review-compare-pane">
                <div className="frame-heading">
                  <span className="frame-letter">A</span>
                  <strong>Reference</strong>
                  <small>
                    {reference.width} × {reference.height}
                  </small>
                </div>
                <Viewport
                  id={selected.id}
                  art={{ key: "reference", width: reference.width, height: reference.height }}
                  label="Reference"
                  zoom={zoom}
                  center={center}
                  onCenter={setCenter}
                  src={uploadUrl(reference.upload_id)}
                />
              </div>
              <div className="review-compare-pane">
                <div className="frame-heading">
                  <span className="frame-letter">B</span>
                  <strong>Candidate</strong>
                  <small>
                    {candidate.output_width} × {candidate.output_height}
                  </small>
                </div>
                <Viewport
                  id={candidate.run_id || ""}
                  art={candidateArt}
                  label="Candidate"
                  zoom={zoom}
                  center={center}
                  onCenter={setCenter}
                />
              </div>
            </div>
          ) : (
            <div className="review-compare-waiting">
              {candidate?.status === "failed" ? (
                <>
                  <AlertTriangle size={24} />
                  <strong>Generation failed</strong>
                  <p>{candidate.error?.message ?? "No candidate artifact."}</p>
                </>
              ) : candidate?.status === "succeeded" ? (
                <>
                  <AlertTriangle size={24} />
                  <strong>Output artifact unavailable</strong>
                  <p>The candidate completed without a verifiable image artifact.</p>
                </>
              ) : (
                <>
                  {candidate?.status === "cancelled" ? (
                    <Ban size={24} />
                  ) : (
                    <LoaderCircle size={24} />
                  )}
                  <strong>
                    {candidate?.status === "cancelled"
                      ? "Candidate cancelled"
                      : candidate?.status === "pending"
                        ? "Waiting for the active candidate"
                        : "Generating candidate"}
                  </strong>
                  <p>
                    {candidate?.status === "pending"
                      ? "Waiting for the active candidate to finish."
                      : "The generated photograph appears here when complete."}
                  </p>
                  {candidate && candidateTimer != null && (
                    <p className="review-elapsed">
                      Elapsed {formatElapsed(candidateTimer)}
                    </p>
                  )}
                </>
              )}
            </div>
          )}

          <div
            className="review-filmstrip"
            aria-label="Candidate filmstrip"
            aria-keyshortcuts="ArrowLeft ArrowRight"
          >
            {selected.candidates.map((item) => {
              const itemDecision = latestDecision(selected, item.id);
              const itemTimer = candidateElapsedMs(item, now);
              const decisionLabel = itemDecision
                ? itemDecision.decision === "approved"
                  ? "Approved"
                  : "Rejected"
                : "Unreviewed";
              return (
                <button
                  key={item.id}
                  type="button"
                  className={
                    "review-film-item " +
                    (candidate?.id === item.id ? "selected " : "") +
                    (itemDecision ? itemDecision.decision : "unreviewed")
                  }
                  aria-pressed={candidate?.id === item.id}
                  aria-label={`Candidate ${item.id} ${item.label} ${decisionLabel}`}
                  onClick={() => setSelectedCandidateId(item.id)}
                >
                  <span className="review-film-thumb">
                    {item.run_id && item.status === "succeeded" ? (
                      <Photo id={item.run_id} role="output" thumb alt="" loading="lazy" />
                    ) : (
                      <span className="collection-placeholder">
                        {item.status === "failed" ? (
                          <AlertTriangle size={15} />
                        ) : item.status === "cancelled" ? (
                          <Ban size={15} />
                        ) : (
                          <LoaderCircle size={15} />
                        )}
                      </span>
                    )}
                  </span>
                  <span className="review-film-meta">
                    <strong>{item.id}</strong>
                    <small>
                      {candidateStatusLabel(item)}
                      {itemTimer != null ? ` · ${formatElapsed(itemTimer)}` : ""}
                    </small>
                    <span
                      className={
                        "review-decision-badge " +
                        (itemDecision ? itemDecision.decision : "unreviewed")
                      }
                    >
                      {decisionLabel}
                    </span>
                  </span>
                </button>
              );
            })}
          </div>
        </section>

        <aside className="review-side" aria-label="Review actions and evidence">
          {candidate && (
            <>
              <section className="review-action-card review-action-dock">
                <div className="review-action-head">
                  <div>
                    <span className="context">Candidate {candidate.id}</span>
                    <h2>{candidate.label}</h2>
                  </div>
                  <span
                    className={`state review-decision-state ${
                      decision
                        ? decision.decision === "approved"
                          ? "good approved"
                          : "bad rejected"
                        : "unreviewed"
                    }`}
                  >
                    {decision
                      ? decision.decision === "approved"
                        ? "Approved"
                        : "Rejected"
                      : "Unreviewed"}
                  </span>
                </div>
                <p className="review-scope-note">
                  Hash-bound identity review. Not commercial publication approval.
                </p>
                {decision && (
                  <div className="review-latest-decision">
                    <strong>
                      {decision.decision === "approved"
                        ? "Approved identity review"
                        : "Rejected identity review"}
                    </strong>
                    <small>
                      {decision.reviewer} · {decision.created_at}
                    </small>
                    {decision.reason && <p>{decision.reason}</p>}
                    <DecisionChecklistSummary decision={decision} />
                  </div>
                )}
                {candidate.status === "succeeded" ? (
                  <>
                    <ChecklistFields value={checklist} onChange={setChecklist} />
                    <label className="field compact">
                      <span>Reviewer</span>
                      <input
                        aria-label="Collection reviewer identity"
                        placeholder="Name or reviewer ID"
                        value={reviewer}
                        onChange={(event) => setReviewer(event.target.value)}
                      />
                    </label>
                    <label className="field compact">
                      <span>Reason / notes</span>
                      <textarea
                        aria-label="Collection review reason"
                        rows={2}
                        placeholder="Required for rejection"
                        value={reason}
                        onChange={(event) => setReason(event.target.value)}
                      />
                    </label>
                    {decisionError && (
                      <p className="form-error" role="alert">
                        <AlertTriangle size={13} /> {decisionError}
                      </p>
                    )}
                    <div className="review-actions-row">
                      <button
                        className="primary-button approve"
                        disabled={decisionBusy}
                        onClick={() => void saveDecision("approved")}
                      >
                        <Check size={14} /> Approve
                      </button>
                      <button
                        className="secondary-button reject"
                        disabled={decisionBusy}
                        onClick={() => void saveDecision("rejected")}
                      >
                        <X size={14} /> Reject
                      </button>
                      <button
                        className="secondary-button"
                        disabled={regenBusy || candidate.deterministic}
                        onClick={() => void regenerate()}
                      >
                        <RefreshCw size={14} />{" "}
                        {regenBusy ? "Adding…" : "Regenerate"}
                      </button>
                    </div>
                    {candidate.deterministic && (
                      <p className="section-help">
                        Deterministic composite candidates cannot be regenerated.
                      </p>
                    )}
                    {candidate.backend === "cloud" && (
                      <details className="cloud-regen-panel compact-details">
                        <summary>Cloud re-authorization</summary>
                        <label className="checkbox-row">
                          <input
                            type="checkbox"
                            aria-label="Authorize regenerated candidate cloud cost"
                            checked={cloudRegenAck}
                            onChange={(event) => setCloudRegenAck(event.target.checked)}
                          />
                          Authorize new cloud cost (USD{" "}
                          {(candidate.estimated_usd || 0.009).toFixed(4)})
                        </label>
                        {candidate.requires_reference_transfer && (
                          <label className="checkbox-row">
                            <input
                              type="checkbox"
                              aria-label="Authorize regenerated candidate reference transfer"
                              checked={cloudRegenTransferAck}
                              onChange={(event) =>
                                setCloudRegenTransferAck(event.target.checked)
                              }
                            />
                            Authorize reference transfer to BFL
                          </label>
                        )}
                        <label className="field compact">
                          <span>Max authorized USD</span>
                          <input
                            type="number"
                            step="0.001"
                            aria-label="Max authorized regenerate USD"
                            value={cloudRegenMax}
                            onChange={(event) => setCloudRegenMax(event.target.value)}
                          />
                        </label>
                      </details>
                    )}
                    {regenError && (
                      <p className="form-error" role="alert">
                        <AlertTriangle size={13} /> {regenError}
                      </p>
                    )}
                  </>
                ) : candidate.status === "failed" ? (
                  <div className="failed-recovery">
                    <p className="section-help">
                      {candidate.error?.message ??
                        "Generation failed before producing an artifact."}
                    </p>
                    <p className="section-help">
                      Retry appends a new candidate and preserves this failed run
                      unchanged.
                    </p>
                    <div className="review-actions-row">
                      <button
                        className="primary-button"
                        disabled={regenBusy || candidate.deterministic}
                        onClick={() => void regenerate()}
                      >
                        <RefreshCw size={14} />{" "}
                        {regenBusy ? "Adding…" : "Retry as new candidate"}
                      </button>
                    </div>
                    {candidate.deterministic && (
                      <p className="section-help">
                        Deterministic composite candidates cannot be retried.
                      </p>
                    )}
                    {candidate.backend === "cloud" && (
                      <details className="cloud-regen-panel compact-details">
                        <summary>Cloud re-authorization</summary>
                        <label className="checkbox-row">
                          <input
                            type="checkbox"
                            aria-label="Authorize regenerated candidate cloud cost"
                            checked={cloudRegenAck}
                            onChange={(event) => setCloudRegenAck(event.target.checked)}
                          />
                          Authorize new cloud cost (USD{" "}
                          {(candidate.estimated_usd || 0.009).toFixed(4)})
                        </label>
                        {candidate.requires_reference_transfer && (
                          <label className="checkbox-row">
                            <input
                              type="checkbox"
                              aria-label="Authorize regenerated candidate reference transfer"
                              checked={cloudRegenTransferAck}
                              onChange={(event) =>
                                setCloudRegenTransferAck(event.target.checked)
                              }
                            />
                            Authorize reference transfer to BFL
                          </label>
                        )}
                        <label className="field compact">
                          <span>Max authorized USD</span>
                          <input
                            type="number"
                            step="0.001"
                            aria-label="Max authorized regenerate USD"
                            value={cloudRegenMax}
                            onChange={(event) => setCloudRegenMax(event.target.value)}
                          />
                        </label>
                      </details>
                    )}
                    {regenError && (
                      <p className="form-error" role="alert">
                        <AlertTriangle size={13} /> {regenError}
                      </p>
                    )}
                  </div>
                ) : (
                  <p className="section-help">
                    Review actions become available when generation produces a verifiable artifact.
                  </p>
                )}
                {decisionHistory.length > 1 && (
                  <details className="decision-history">
                    <summary>Decision history ({decisionHistory.length})</summary>
                    <ul>
                      {decisionHistory.map((item) => (
                        <li key={item.id}>
                          <span>
                            {item.decision} · {item.reviewer} · {item.created_at}
                          </span>
                          {item.reason && <small>{item.reason}</small>}
                        </li>
                      ))}
                    </ul>
                  </details>
                )}
              </section>

              <div className="review-side-scroll">
              <ExportPanel collection={selected} className="compact" />
              <section className="review-side-section review-evidence-section">
                <div className="review-side-heading">
                  <span className="context">Evidence</span>
                  <button
                    className="text-action"
                    onClick={() => {
                      if (candidate.run_id) go("Evidence", candidate.run_id);
                    }}
                  >
                    <ScanLine size={13} /> Evidence workspace
                  </button>
                </div>
                {evidenceLoading ? (
                  <p className="section-help">Reading evidence records…</p>
                ) : evidenceError ? (
                  <p className="form-error">
                    <AlertTriangle size={13} /> {evidenceError}
                  </p>
                ) : evidence.length ? (
                  <div className="review-evidence-list">
                    {evidence.map((item) => (
                      <div key={item.id} className="review-evidence-row">
                        <span className="e-icon">
                          {item.preservation === "verified" ? (
                            <ShieldCheck size={14} />
                          ) : (
                            <FileImage size={14} />
                          )}
                        </span>
                        <div>
                          <strong>
                            {item.preservation === "verified"
                              ? "Verified opaque-pixel preservation"
                              : item.preservation === "failed"
                                ? "Preservation failure"
                                : "No verified preservation invariant"}
                          </strong>
                          <small>
                            Binding {item.binding} · Review {item.review} ·{" "}
                            {item.metrics.length} exploratory metric
                            {item.metrics.length === 1 ? "" : "s"}
                          </small>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="section-help">
                    No evaluation evidence recorded yet. Existing M4 evidence only;
                    no calibrated aggregate identity score is available.
                  </p>
                )}
                <p className="section-help evidence-scope-note">
                  Exact opaque-pixel preservation applies only to Fidelity/Hybrid
                  with an effective mask and does not prove complete semantic
                  product identity or absence of additional objects outside the
                  protected region.
                </p>
              </section>

              <section className="review-side-section review-glance">
                <div className="review-side-heading">
                  <span className="context">Candidate</span>
                  {candidate.run_id && (
                    <div className="review-links">
                      <button className="text-action" onClick={() => go("Studio", candidate.run_id || undefined)}>
                        <ImageIcon size={13} /> Studio
                      </button>
                      <button className="text-action" onClick={() => go("Compare", candidate.run_id || undefined)}>
                        <Columns2 size={13} /> Compare
                      </button>
                    </div>
                  )}
                </div>
                <dl className="review-glance-grid">
                  <div>
                    <dt>Status</dt>
                    <dd>
                      {candidateStatusLabel(candidate)}
                      {candidateTimer != null
                        ? ` · ${formatElapsed(candidateTimer)} elapsed`
                        : ""}
                    </dd>
                  </div>
                  <div>
                    <dt>Method</dt>
                    <dd>{candidate.method_label}</dd>
                  </div>
                  <div>
                    <dt>Model</dt>
                    <dd>
                      {candidate.model
                        ? candidate.model.split("/").pop()
                        : candidate.deterministic
                          ? "Deterministic"
                          : "Local CPU"}
                    </dd>
                  </div>
                  <div>
                    <dt>Seed / steps</dt>
                    <dd>
                      {candidate.model === "flux-3.1-image"
                        ? "None (not sent)"
                        : `${candidate.seed ?? "—"} · ${candidate.steps ?? "—"}`}
                    </dd>
                  </div>
                  <div>
                    <dt>Output</dt>
                    <dd>
                      {candidate.output_width && candidate.output_height
                        ? `${candidate.output_width} × ${candidate.output_height}`
                        : "—"}
                    </dd>
                  </div>
                  {candidate.regenerated_from && (
                    <div>
                      <dt>Recovery lineage</dt>
                      <dd>
                        New candidate from{" "}
                        <button
                          type="button"
                          className="inline-link"
                          onClick={() =>
                            setSelectedCandidateId(candidate.regenerated_from || "")
                          }
                        >
                          {candidate.regenerated_from}
                        </button>
                        ; original preserved
                      </dd>
                    </div>
                  )}
                  {linkedSuccessors.length > 0 && (
                    <div>
                      <dt>Subsequent candidates</dt>
                      <dd className="lineage-list">
                        {linkedSuccessors.map((item) => (
                          <button
                            type="button"
                            key={item.id}
                            className="inline-link"
                            onClick={() => setSelectedCandidateId(item.id)}
                          >
                            {item.id} · {candidateStatusLabel(item)}
                          </button>
                        ))}
                      </dd>
                    </div>
                  )}
                </dl>
              </section>

              <details className="review-provenance">
                <summary>Provenance &amp; technical details</summary>
                <dl>
                  <div>
                    <dt>Run ID</dt>
                    <dd>
                      <code>{candidate.run_id ?? "Not generated"}</code>
                    </dd>
                  </div>
                  <div>
                    <dt>Candidate SHA-256</dt>
                    <dd>
                      <code>{candidate.output_sha256 ?? "Unavailable"}</code>
                    </dd>
                  </div>
                  <div>
                    <dt>Plan hash</dt>
                    <dd>
                      <code>{selected.plan.plan_hash}</code>
                    </dd>
                  </div>
                  <div>
                    <dt>Model / backend</dt>
                    <dd>
                      {candidate.model ?? "—"} · {candidate.backend}
                    </dd>
                  </div>
                  <div>
                    <dt>Quantization</dt>
                    <dd>{candidate.quantization?.toUpperCase() ?? "—"}</dd>
                  </div>
                  {candidate.model === "flux-3.1-image" && (
                    <div>
                      <dt>Controls</dt>
                      <dd>
                        FLUX 3.1 Image Quality · mode quality · no seed, steps
                        or guidance controls (not sent)
                      </dd>
                    </div>
                  )}
                  {candidate.cost?.provider_request_id && (
                    <div>
                      <dt>Provider request ID</dt>
                      <dd>
                        <code>{candidate.cost.provider_request_id}</code>
                      </dd>
                    </div>
                  )}
                  <div>
                    <dt>Scene / mode</dt>
                    <dd>
                      {candidate.scene_name} v{candidate.scene_version} ·{" "}
                      {MODE_LABELS[candidate.scene_mode] ?? candidate.scene_mode}
                    </dd>
                  </div>
                  {selected.plan.scene.mode === "scene_locked" &&
                    selected.plan.background?.fit_preview && (
                      <div>
                        <dt>Locked background fit</dt>
                        <dd>
                          {selected.plan.background.fit_preview.policy ===
                          "unchanged_matching_dimensions"
                            ? "Dimensions match the working reference canvas; pixels used unchanged"
                            : `Centered cover-crop ${selected.plan.background.fit_preview.source_size[0]}×${selected.plan.background.fit_preview.source_size[1]} → ${selected.plan.background.fit_preview.target_size[0]}×${selected.plan.background.fit_preview.target_size[1]}; ${(selected.plan.background.fit_preview.cropped_source_area_fraction * 100).toFixed(2)}% of source area cropped; no stretching`}
                        </dd>
                      </div>
                    )}
                  {selected.plan.scene.mode === "style_consistent" && (
                    <div>
                      <dt>Empty-scene prompt contract</dt>
                      <dd>
                        {selected.plan.scene.scene_only_compiled_prompt
                          ? "Explicit scene-only (objectloom.scene_only_brief.v1)"
                          : "Not defined for this scene"}
                      </dd>
                    </div>
                  )}
                  <div>
                    <dt>Reference</dt>
                    <dd>
                      {reference.display_name} · {originalDims} → working {workingDims}
                    </dd>
                  </div>
                  <div>
                    <dt>Reference hashes</dt>
                    <dd>
                      original {reference.original_sha256?.slice(0, 16) ?? "—"}… · working{" "}
                      {reference.sha256.slice(0, 16)}…
                    </dd>
                  </div>
                  {candidate.regenerated_from && (
                    <div>
                      <dt>Lineage</dt>
                      <dd>
                        New candidate from {candidate.regenerated_from}; original preserved.
                      </dd>
                    </div>
                  )}
                  {candidate.cost && (
                    <div>
                      <dt>Cost</dt>
                      <dd>
                        {candidate.cost.status ? pretty(candidate.cost.status) : "Recorded"} ·{" "}
                        {candidate.cost.provider === "bfl"
                          ? `${candidate.cost.actual_provider_credits ?? candidate.cost.estimated_credits ?? "—"} credits · USD ${
                              candidate.cost.actual_cost_usd ??
                              candidate.cost.estimated_usd ??
                              "—"
                            }`
                          : "Local · USD 0.00 direct"}
                      </dd>
                    </div>
                  )}
                  <div>
                    <dt>Collection ID</dt>
                    <dd>
                      <code>{selected.id}</code>
                    </dd>
                  </div>
                </dl>
              </details>
              </div>
            </>
          )}
        </aside>
      </div>
    </main>
  );
}
