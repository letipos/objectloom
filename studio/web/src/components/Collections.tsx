import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowUpRight,
  Ban,
  Check,
  CircleDashed,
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
  shortId,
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
  if (status === "running" || status === "queued") return "active";
  return "";
}

function candidateDecision(
  collection: Collection,
  candidateId: string,
): CollectionDecisionRecord | null {
  const records = (collection.decisions ?? []).filter(
    (decision) => decision.candidate_id === candidateId,
  );
  return records.length ? records[records.length - 1] : null;
}

async function responseError(response: Response, fallback: string) {
  const data: unknown = await response.json().catch(() => null);
  return errorMessage(data, fallback);
}

function CandidateMeta({
  collection,
  candidate,
  onSelectCandidate,
}: {
  collection: Collection;
  candidate: CollectionCandidate;
  onSelectCandidate: (id: string) => void;
}) {
  const successors = collection.candidates.filter(
    (item) => item.regenerated_from === candidate.id,
  );
  return (
    <dl className="candidate-meta">
      <div>
        <dt>Method</dt>
        <dd>
          {candidate.method_label}
          <small>
            {candidate.mode} · {candidate.backend}
          </small>
        </dd>
      </div>
      <div>
        <dt>Model / parameters</dt>
        <dd>
          {candidate.model
            ? candidate.model.split("/").pop()
            : candidate.deterministic
              ? "Deterministic composition"
              : "Local CPU"}
          <small>
            {candidate.model === "flux-3.1-image"
              ? "No seed/steps controls (not sent)"
              : [
                  candidate.quantization?.toUpperCase(),
                  candidate.seed != null ? `seed ${candidate.seed}` : null,
                  candidate.steps != null ? `${candidate.steps} steps` : null,
                ]
                  .filter(Boolean)
                  .join(" · ") || "Engine defaults"}
          </small>
        </dd>
      </div>
      <div>
        <dt>Scene</dt>
        <dd>
          {candidate.scene_name}
          <small>
            v{candidate.scene_version} ·{" "}
            {MODE_LABELS[candidate.scene_mode] ?? candidate.scene_mode}
          </small>
        </dd>
      </div>
      <div>
        <dt>Output</dt>
        <dd>
          {candidate.run_id ? (
            <code title={candidate.run_id}>{shortId(candidate.run_id)}</code>
          ) : (
            "Not generated yet"
          )}
          <small>
            {candidate.output_width && candidate.output_height
              ? `${candidate.output_width} × ${candidate.output_height} px`
              : candidate.width && candidate.height
                ? `${candidate.width} × ${candidate.height} px planned`
                : "—"}
          </small>
        </dd>
      </div>
      {candidate.output_sha256 && (
        <div>
          <dt>Immutable hash</dt>
          <dd>
            <code title={candidate.output_sha256}>
              {candidate.output_sha256.slice(0, 20)}…
            </code>
            <small>Decision binding · output.png</small>
          </dd>
        </div>
      )}
      {candidate.regenerated_from && (
        <div>
          <dt>Lineage</dt>
          <dd>
            Regenerated from{" "}
            <button
              className="inline-link"
              onClick={() =>
                onSelectCandidate(candidate.regenerated_from || "")
              }
            >
              {candidate.regenerated_from}
            </button>
            <small>Original candidate preserved unchanged</small>
          </dd>
        </div>
      )}
      {successors.length > 0 && (
        <div>
          <dt>Subsequent candidates</dt>
          <dd className="lineage-list">
            {successors.map((item) => (
              <button
                type="button"
                key={item.id}
                className="inline-link"
                onClick={() => onSelectCandidate(item.id)}
              >
                {item.id} · {STATUS_LABELS[item.status] ?? pretty(item.status)}
              </button>
            ))}
            <small>Linked recovery/regeneration attempts; originals preserved</small>
          </dd>
        </div>
      )}
      {candidate.cost && (
        <div>
          <dt>Direct cost</dt>
          <dd>
            {candidate.cost.status ? pretty(candidate.cost.status) : "Recorded"}
            <small>
              {candidate.cost.provider === "bfl"
                ? `${candidate.cost.actual_provider_credits ?? candidate.cost.estimated_credits ?? "—"} credits · USD ${
                    candidate.cost.actual_cost_usd ??
                    candidate.cost.estimated_usd ??
                    "—"
                  }`
                : "Local · USD 0.00 direct"}
            </small>
            {candidate.cost.provider_request_id && (
              <small>
                Provider request{" "}
                <code>{candidate.cost.provider_request_id}</code>
              </small>
            )}
          </dd>
        </div>
      )}
      {collection.plan.background?.fit_preview && candidate.scene_mode === "scene_locked" && (
        <div>
          <dt>Locked background fit</dt>
          <dd>
            {collection.plan.background.fit_preview.policy ===
            "unchanged_matching_dimensions"
              ? "Unchanged (matching dimensions)"
              : `Centered cover-crop · ${(collection.plan.background.fit_preview.cropped_source_area_fraction * 100).toFixed(2)}% source area cropped`}
            <small>
              {collection.plan.background.fit_preview.source_size[0]} ×{" "}
              {collection.plan.background.fit_preview.source_size[1]} →{" "}
              {collection.plan.background.fit_preview.target_size[0]} ×{" "}
              {collection.plan.background.fit_preview.target_size[1]} · aspect
              preserved, never stretched
            </small>
          </dd>
        </div>
      )}
    </dl>
  );
}

function EvidencePanel({
  evidence,
  loading,
  error,
  onOpenEvidence,
}: {
  evidence: Evidence[];
  loading: boolean;
  error: string | null;
  onOpenEvidence: () => void;
}) {
  return (
    <section className="collection-review-section">
      <div className="review-section-head">
        <div>
          <span className="context">Scientific evidence</span>
          <h3>Available evaluation evidence</h3>
        </div>
        <button className="text-action" onClick={onOpenEvidence}>
          <ScanLine size={13} /> Evidence workspace
        </button>
      </div>
      {loading ? (
        <p className="section-help">Reading existing evaluation records…</p>
      ) : error ? (
        <p className="form-error">
          <AlertTriangle size={13} /> {error}
        </p>
      ) : evidence.length ? (
        <div className="collection-evidence-list">
          {evidence.map((item) => (
            <div className="collection-evidence-row" key={item.id}>
              <span className="e-icon">
                {item.preservation === "verified" ? (
                  <ShieldCheck size={15} />
                ) : (
                  <FileImage size={15} />
                )}
              </span>
              <div>
                <strong>
                  {item.preservation === "verified"
                    ? "Verified opaque-pixel preservation"
                    : item.preservation === "failed"
                      ? "Preservation check failed"
                      : "No verified preservation invariant"}
                </strong>
                <small>
                  Binding {item.binding} · Review {item.review} ·{" "}
                  {item.metrics.length} exploratory metric
                  {item.metrics.length === 1 ? "" : "s"}
                </small>
              </div>
              <span className={`state ${statusClass(item.review === "accepted" ? "succeeded" : item.review === "rejected" ? "failed" : "")}`}>
                {item.review === "unreviewed" ? "Not reviewed" : pretty(item.review)}
              </span>
            </div>
          ))}
          <p className="section-help">
            Recorded M4 evidence only. No aggregate identity score or calibrated
            semantic measure is available.
          </p>
        </div>
      ) : (
        <div className="collection-evidence-empty">
          <CircleDashed size={17} />
          <div>
            <strong>No evaluation evidence recorded yet</strong>
            <p>
              Open the Evidence workspace to run the existing preservation and
              exploratory evaluation workflow. Review the whole image before
              approving identity. No aggregate identity score is available; a
              calibrated score is not yet implemented.
            </p>
          </div>
        </div>
      )}
      <p className="section-help evidence-scope-note">
        Exact opaque-pixel preservation is deterministic only for Fidelity/Hybrid
        with an effective engine mask; it does not prove complete semantic product
        identity or rule out additional objects outside the protected region.
      </p>
    </section>
  );
}

export function Collections({
  selectedId,
  mode = "collections",
  fixtureMode = false,
  openCollection,
  go,
  onRunsChanged,
}: {
  selectedId?: string | null;
  mode?: "collections" | "review";
  fixtureMode?: boolean;
  openCollection: (id: string) => void;
  go: (v: Workspace, id?: string) => void;
  onRunsChanged: () => Promise<unknown>;
}) {
  const [collections, setCollections] = useState<Collection[]>([]);
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState<string | null>(null);
  const [selected, setSelected] = useState<Collection | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [selectedCandidateId, setSelectedCandidateId] = useState<string>("");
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
  const [cancelBusy, setCancelBusy] = useState(false);
  const [evidence, setEvidence] = useState<Evidence[]>([]);
  const [evidenceLoading, setEvidenceLoading] = useState(false);
  const [evidenceError, setEvidenceError] = useState<string | null>(null);
  const runSignatureRef = useRef("");
  const activeId =
    selectedId ?? (mode === "review" ? collections[0]?.id : undefined);

  const refreshList = useCallback(async (signal?: AbortSignal) => {
    try {
      const response = await fetch("/api/v1/collections", { signal });
      if (!response.ok) {
        throw new Error(await responseError(response, "Collections unavailable."));
      }
      const data = (await response.json()) as Collection[];
      setCollections(data);
      setListError(null);
      return data;
    } catch (error) {
      if (!signal?.aborted) {
        setListError(
          error instanceof Error ? error.message : "Collections unavailable.",
        );
      }
      return null;
    } finally {
      if (!signal?.aborted) setListLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void refreshList(controller.signal);
    const timer = window.setInterval(() => {
      if (!activeId) void refreshList();
    }, 1200);
    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, [refreshList, activeId]);

  useEffect(() => {
    if (!activeId) {
      setSelected(null);
      setDetailError(null);
      return;
    }
    const controller = new AbortController();
    setDetailLoading(true);
    fetch(`/api/v1/collections/${encodeURIComponent(activeId)}`, {
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok) {
          throw new Error(
            await responseError(response, "Collection unavailable."),
          );
        }
        return (await response.json()) as Collection;
      })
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
          setDetailError(
            error instanceof Error ? error.message : "Collection unavailable.",
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setDetailLoading(false);
      });
    return () => controller.abort();
  }, [activeId, refreshList]);

  const selectedActive =
    selected?.status === "queued" || selected?.status === "running";
  useEffect(() => {
    if (!activeId || !selectedActive) return;
    const controller = new AbortController();
    const timer = window.setInterval(() => {
      fetch(`/api/v1/collections/${encodeURIComponent(activeId)}`, {
        signal: controller.signal,
      })
        .then(async (response) => {
          if (!response.ok) return null;
          return (await response.json()) as Collection;
        })
        .then((data) => {
          if (!data) return;
          setSelected(data);
          setCollections((current) =>
            current.some((item) => item.id === data.id)
              ? current.map((item) => (item.id === data.id ? data : item))
              : [data, ...current],
          );
        })
        .catch(() => undefined);
    }, 350);
    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, [activeId, selectedActive]);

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

  const selectedCandidate =
    selected?.candidates.find((item) => item.id === selectedCandidateId) ?? null;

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
  }, [selectedCandidate?.id]);

  useEffect(() => {
    try {
      if (reviewer) {
        localStorage.setItem("objectloom.collection.reviewer", reviewer);
      }
    } catch {
      // local preference persistence is best-effort
    }
  }, [reviewer]);

  // Refresh run archive when candidate run ids change so existing Studio,
  // Compare and Evidence workspaces can open the new runs immediately.
  useEffect(() => {
    if (!selected) return;
    const signature = selected.candidates
      .map((candidate) => candidate.run_id ?? "")
      .join("|");
    if (signature && signature !== runSignatureRef.current) {
      runSignatureRef.current = signature;
      void onRunsChanged();
    }
  }, [selected, onRunsChanged]);

  useEffect(() => {
    if (!selectedCandidate?.run_id || selectedCandidate.status !== "succeeded") {
      setEvidence([]);
      setEvidenceError(null);
      return;
    }
    const controller = new AbortController();
    const runId = selectedCandidate.run_id;
    setEvidenceLoading(true);
    setEvidenceError(null);
    fetch(`/api/v1/runs/${encodeURIComponent(runId)}/evaluations`, {
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok) {
          throw new Error(
            await responseError(response, "Evaluation records unavailable."),
          );
        }
        return (await response.json()) as Evidence[];
      })
      .then(setEvidence)
      .catch((error) => {
        if (!controller.signal.aborted) {
          setEvidenceError(
            error instanceof Error
              ? error.message
              : "Evaluation records unavailable.",
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setEvidenceLoading(false);
      });
    return () => controller.abort();
  }, [selectedCandidate?.run_id, selectedCandidate?.status]);

  async function approveOrReject(decision: "approved" | "rejected") {
    if (!selected || !selectedCandidate) return;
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
      const response = await fetch(
        `/api/v1/collections/${encodeURIComponent(selected.id)}/candidates/${encodeURIComponent(selectedCandidate.id)}/decision`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            decision,
            reviewer: name,
            reason: reason.trim(),
            ...(checklistPayload(checklist)
              ? { review_checklist: checklistPayload(checklist) }
              : {}),
          }),
        },
      );
      if (!response.ok) {
        throw new Error(
          await responseError(response, "The review decision could not be saved."),
        );
      }
      const updated = (await response.json()) as Collection;
      setSelected(updated);
      setCollections((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      setReason("");
      setChecklist(emptyChecklist());
    } catch (error) {
      setDecisionError(
        error instanceof Error
          ? error.message
          : "The review decision could not be saved.",
      );
    } finally {
      setDecisionBusy(false);
    }
  }

  async function regenerate() {
    if (!selected || !selectedCandidate) return;
    setRegenError(null);
    const body: Record<string, unknown> = {
      expected_candidate_sha256: selectedCandidate.output_sha256 ?? null,
    };
    if (selectedCandidate.backend === "cloud") {
      if (!cloudRegenAck) {
        setRegenError("Authorize the new cloud cost before regenerating.");
        return;
      }
      if (
        selectedCandidate.requires_reference_transfer &&
        !cloudRegenTransferAck
      ) {
        setRegenError(
          "Authorize product reference transfer before regenerating this cloud candidate.",
        );
        return;
      }
      const maxUsd = Number(cloudRegenMax) || 0;
      const needed = selectedCandidate.estimated_usd || 0.009;
      if (maxUsd + 1e-9 < needed) {
        setRegenError(
          `Max authorized USD must cover USD ${needed.toFixed(4)}.`,
        );
        return;
      }
      body.cloud_cost_authorization = {
        provider: "bfl",
        acknowledged: true,
        max_authorized_usd: maxUsd,
        reference_transfer_acknowledged:
          selectedCandidate.requires_reference_transfer &&
          cloudRegenTransferAck,
      };
    }
    setRegenBusy(true);
    try {
      const response = await fetch(
        `/api/v1/collections/${encodeURIComponent(selected.id)}/candidates/${encodeURIComponent(selectedCandidate.id)}/regenerate`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
      );
      if (!response.ok) {
        throw new Error(
          await responseError(response, "Candidate could not be regenerated."),
        );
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
        error instanceof Error
          ? error.message
          : "Candidate could not be regenerated.",
      );
    } finally {
      setRegenBusy(false);
    }
  }

  async function cancelCollection() {
    if (!selected) return;
    setCancelBusy(true);
    try {
      const response = await fetch(
        `/api/v1/collections/${encodeURIComponent(selected.id)}/cancel`,
        { method: "POST" },
      );
      if (!response.ok) {
        throw new Error(
          await responseError(response, "Collection could not be cancelled."),
        );
      }
      const updated = (await response.json()) as Collection;
      setSelected(updated);
      setCollections((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
    } catch (error) {
      setDetailError(
        error instanceof Error
          ? error.message
          : "Collection could not be cancelled.",
      );
    } finally {
      setCancelBusy(false);
    }
  }

  if (!activeId) {
    if (mode === "review") {
      return listLoading ? (
        <Empty title="Reading collections…" />
      ) : (
        <Empty title="Nothing to review yet">
          <span>Create a collection to inspect candidates and record a decision.</span>
          <button className="primary-button" onClick={() => go("Create")}>
            <Plus size={15} /> Create collection
          </button>
        </Empty>
      );
    }
    const selectedCount = collections.length;
    return (
      <main className="collections-page">
        <div className="collections-head">
          <div>
            <div className="context">Local collections</div>
            <h1>Collections</h1>
            <p>Photography sessions with immutable candidates and review records.</p>
          </div>
          <button className="primary-button" onClick={() => go("Create")}>
            <Plus size={15} /> Create collection
          </button>
        </div>
        {listError && (
          <div className="collection-banner error" role="alert">
            <AlertTriangle size={15} /> {listError}
          </div>
        )}
        {listLoading ? (
          <Empty title="Reading collections…" />
        ) : selectedCount === 0 ? (
          <Empty title="No collections yet">
            <span>
              Start with one product reference and a reusable photography scene.
            </span>
            <button
              className="primary-button"
              onClick={() => go("Create")}
            >
              <Plus size={15} /> Create collection
            </button>
          </Empty>
        ) : (
          <div className="collection-card-grid">
            {collections.map((collection) => {
              const done = collection.candidates.filter(
                (candidate) => candidate.status === "succeeded",
              ).length;
              const hero =
                collection.candidates.find(
                  (candidate) => candidate.status === "succeeded" && candidate.run_id,
                ) ?? collection.candidates[0];
              return (
                <button
                  key={collection.id}
                  className="collection-card"
                  onClick={() => openCollection(collection.id)}
                >
                  <div className="collection-card-image">
                    {hero?.run_id ? (
                      <Photo
                        id={hero.run_id}
                        role="output"
                        thumb
                        alt={hero.label}
                        loading="lazy"
                      />
                    ) : (
                      <span className="collection-placeholder">
                        {collection.status === "running" ? (
                          <LoaderCircle size={20} />
                        ) : (
                          <ImageIcon size={20} />
                        )}
                      </span>
                    )}
                    <span className={`state ${statusClass(collection.status)}`}>
                      {STATUS_LABELS[collection.status] ?? pretty(collection.status)}
                    </span>
                  </div>
                  <div className="collection-card-caption">
                    <div className="context">
                      {collection.plan.scene.name} ·{" "}
                      {MODE_LABELS[collection.plan.scene.mode] ??
                        collection.plan.scene.mode}
                    </div>
                    <strong>
                      {collection.name || "Untitled collection"}
                      <span className="collection-card-arrow">
                        <ArrowUpRight size={15} />
                      </span>
                    </strong>
                    <div className="collection-card-reference">
                      Reference · {collection.plan.reference.display_name}
                    </div>
                    <div className="collection-card-meta">
                      <span>
                        {done} / {collection.candidates.length} candidates ready
                      </span>
                      <code>{shortId(collection.id)}</code>
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </main>
    );
  }

  if (detailLoading && !selected) {
    return <Empty title="Opening collection…" />;
  }
  if (detailError && !selected) {
    return (
      <Empty title="Collection unavailable">
        <span>{detailError}</span>
        <button className="secondary-button" onClick={() => go("Collections")}>
          <ArrowLeft size={14} /> All collections
        </button>
      </Empty>
    );
  }
  if (!selected) return null;

  const candidate = selectedCandidate;
  const latestDecision = candidate
    ? candidateDecision(selected, candidate.id)
    : null;
  const decisionHistory = candidate
    ? (selected.decisions ?? []).filter((decision) => decision.candidate_id === candidate.id)
    : [];
  const plannedCount = selected.plan.candidate_count;
  const regeneratedCount = selected.candidates.filter(
    (item) => item.origin === "regenerated",
  ).length;
  const doneCount = selected.candidates.filter(
    (item) => item.status === "succeeded",
  ).length;
  const active = selected.status === "queued" || selected.status === "running";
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

  return (
    <main className="collection-detail-page">
      <div className="collection-detail-head">
        <div className="collection-detail-title">
          <button
            className="text-action collection-back"
            onClick={() => go("Collections")}
          >
            <ArrowLeft size={14} /> Collections
          </button>
          <div className="context">
            {mode === "review" ? "Review" : "Collection"} ·{" "}
            {selected.plan.scene.name}
          </div>
          <h1>{selected.name || "Untitled collection"}</h1>
          <p>
            {selected.plan.scene.name} · Version {selected.plan.scene.version} ·{" "}
            {MODE_LABELS[selected.plan.scene.mode] ?? selected.plan.scene.mode}
          </p>
        </div>
        <div className="collection-detail-actions">
          <span className={`state ${statusClass(selected.status)}`}>
            {STATUS_LABELS[selected.status] ?? pretty(selected.status)}
          </span>
          {active && (
            <button
              className="secondary-button"
              disabled={cancelBusy}
              onClick={() => void cancelCollection()}
            >
              <Ban size={14} /> {cancelBusy ? "Cancelling…" : "Cancel collection"}
            </button>
          )}
          <button className="secondary-button" onClick={() => go("Create")}>
            <Plus size={14} /> New collection
          </button>
        </div>
      </div>

      <div className="collection-overview-strip">
        <div className="overview-reference">
          <img
            src={uploadUrl(selected.plan.reference.upload_id)}
            alt={`Reference ${selected.plan.reference.display_name}`}
          />
          <div>
            <span className="context">Reference</span>
            <strong>{selected.plan.reference.display_name}</strong>
            <small>
              {selected.plan.reference.original_width &&
              (selected.plan.reference.original_width !==
                selected.plan.reference.width ||
                selected.plan.reference.original_height !==
                  selected.plan.reference.height)
                ? `Original ${selected.plan.reference.original_width} × ${selected.plan.reference.original_height} → working ${selected.plan.reference.width} × ${selected.plan.reference.height}`
                : `${selected.plan.reference.width} × ${selected.plan.reference.height}`}
            </small>
          </div>
        </div>
        <div className="overview-stat">
          <span className="context">Progress</span>
          <strong>
            {doneCount} / {selected.candidates.length} ready
          </strong>
          <small>
            {plannedCount} planned · {regeneratedCount} regenerated · sequential
          </small>
        </div>
        <div className="overview-stat">
          <span className="context">Plan</span>
          <code title={selected.plan.plan_hash}>
            {selected.plan.plan_hash.slice(0, 18)}…
          </code>
          <small>Immutable generation plan</small>
        </div>
        <div className="overview-stat">
          <span className="context">Direct cost</span>
          <strong>
            {selected.plan.estimated_usd > 0
              ? `USD ${selected.plan.estimated_usd.toFixed(4)} est.`
              : "USD 0.00 local"}
          </strong>
          <small>
            {selected.plan.estimated_usd > 0
              ? `${selected.plan.estimated_credits.toFixed(2)} BFL credits`
              : "No paid inference"}
          </small>
        </div>
      </div>

      <ExportPanel collection={selected} className="collection-export" />

      {detailError && (
        <div className="collection-banner error" role="alert">
          <AlertTriangle size={15} /> {detailError}
        </div>
      )}

      <div className="collection-workspace">
        <section className="collection-gallery-pane">
          <div className="collection-gallery-head">
            <div>
              <span className="context">Candidates</span>
              <h2>Collection gallery</h2>
            </div>
            {active && (
              <span className="collection-active-note">
                <LoaderCircle size={13} /> Generating next candidate sequentially{" "}
                {selected.current_candidate_id
                  ? `· ${selected.current_candidate_id}`
                  : ""}
              </span>
            )}
          </div>
          <div className="collection-candidate-grid">
            {selected.candidates.map((item) => {
              const decision = candidateDecision(selected, item.id);
              return (
                <button
                  key={item.id}
                  className={
                    "collection-candidate-card " +
                    (candidate?.id === item.id ? "selected " : "") +
                    (item.status === "failed" ? "failed" : "")
                  }
                  aria-pressed={candidate?.id === item.id}
                  onClick={() => setSelectedCandidateId(item.id)}
                >
                  <div className="collection-candidate-image">
                    {item.run_id && item.status === "succeeded" ? (
                      <Photo
                        id={item.run_id}
                        role="output"
                        alt={`${item.label} output`}
                        loading="lazy"
                      />
                    ) : (
                      <span className="collection-placeholder">
                        {item.status === "failed" ? (
                          <AlertTriangle size={20} />
                        ) : item.status === "queued" || item.status === "running" ? (
                          <LoaderCircle size={20} />
                        ) : item.status === "cancelled" ? (
                          <Ban size={20} />
                        ) : (
                          <ImageIcon size={20} />
                        )}
                        <small>
                          {STATUS_LABELS[item.status] ?? pretty(item.status)}
                        </small>
                      </span>
                    )}
                    <span className="candidate-index">{item.id}</span>
                    {item.origin === "regenerated" && (
                      <span className="candidate-origin">Regenerated</span>
                    )}
                  </div>
                  <div className="collection-candidate-caption">
                    <strong>{item.label}</strong>
                    <div className="collection-candidate-tags">
                      <span>{item.mode}</span>
                      <span>{item.backend}</span>
                      {item.seed != null && <span>seed {item.seed}</span>}
                      {fixtureMode && <span>fixture</span>}
                    </div>
                    {item.error && (
                      <p className="candidate-error">{item.error.message}</p>
                    )}
                    <div className="collection-candidate-bottom">
                      {decision ? (
                        <span
                          className={`state ${decision.decision === "approved" ? "good" : "bad"}`}
                        >
                          {decision.decision === "approved" ? "Approved" : "Rejected"}
                        </span>
                      ) : (
                        <span className="state">Unreviewed</span>
                      )}
                      <code>{item.run_id ? shortId(item.run_id) : item.status}</code>
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        </section>

        <aside className="collection-review-pane" aria-label="Candidate review">
          {!candidate ? (
            <Empty title="Select a candidate" />
          ) : (
            <>
              <div className="review-panel-head">
                <div>
                  <span className="context">Candidate {candidate.id}</span>
                  <h2>{candidate.label}</h2>
                </div>
                <span className={`state ${statusClass(candidate.status)}`}>
                  {STATUS_LABELS[candidate.status] ?? pretty(candidate.status)}
                </span>
              </div>

              {canCompare ? (
                <section className="collection-compare">
                  <div className="collection-compare-frames">
                    <div className="collection-compare-frame">
                      <div className="frame-heading">
                        <span className="frame-letter">A</span>
                        <strong>Reference</strong>
                        <small>
                          {selected.plan.reference.width} ×{" "}
                          {selected.plan.reference.height}
                        </small>
                      </div>
                      <Viewport
                        id={selected.id}
                        art={{
                          key: "reference",
                          width: selected.plan.reference.width,
                          height: selected.plan.reference.height,
                        }}
                        label="Reference"
                        zoom={zoom}
                        center={center}
                        onCenter={setCenter}
                        src={uploadUrl(selected.plan.reference.upload_id)}
                      />
                    </div>
                    <div className="collection-compare-frame">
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
                  <div className="collection-compare-toolbar">
                    <span className="context">Synchronized side-by-side zoom & pan</span>
                    <ZoomBar zoom={zoom} setZoom={setZoom} />
                  </div>
                </section>
              ) : (
                <div className="collection-candidate-waiting">
                  {candidate.status === "failed" ? (
                    <>
                      <AlertTriangle size={20} />
                      <strong>Generation failed</strong>
                      <p>{candidate.error?.message ?? "No candidate artifact."}</p>
                    </>
                  ) : candidate.status === "succeeded" ? (
                    <>
                      <AlertTriangle size={20} />
                      <strong>Output artifact unavailable</strong>
                      <p>The candidate completed without a verifiable image artifact.</p>
                    </>
                  ) : (
                    <>
                      {candidate.status === "cancelled" ? (
                        <Ban size={20} />
                      ) : (
                        <LoaderCircle size={20} />
                      )}
                      <strong>
                        {candidate.status === "cancelled"
                          ? "Candidate cancelled"
                          : "Candidate in queue"}
                      </strong>
                      <p>
                        {candidate.status === "pending"
                          ? "Waiting for the active candidate to finish."
                          : candidate.status === "cancelled"
                            ? "No image was produced for this candidate."
                            : "The candidate image appears here when generation completes."}
                      </p>
                    </>
                  )}
                </div>
              )}

              <section className="collection-review-section">
                <div className="review-section-head">
                  <div>
                    <span className="context">Provenance</span>
                    <h3>Candidate &amp; backend</h3>
                  </div>
                  {candidate.run_id && (
                    <div className="collection-run-links">
                      <button
                        className="text-action"
                        onClick={() => go("Studio", candidate.run_id || undefined)}
                      >
                        <ImageIcon size={13} /> Studio
                      </button>
                      <button
                        className="text-action"
                        onClick={() => go("Compare", candidate.run_id || undefined)}
                      >
                        <Columns2 size={13} /> Compare
                      </button>
                    </div>
                  )}
                </div>
                <CandidateMeta
                  collection={selected}
                  candidate={candidate}
                  onSelectCandidate={setSelectedCandidateId}
                />
              </section>

              <EvidencePanel
                evidence={evidence}
                loading={evidenceLoading}
                error={evidenceError}
                onOpenEvidence={() => {
                  if (candidate.run_id) go("Evidence", candidate.run_id);
                }}
              />

              <section className="collection-review-section">
                <div className="review-section-head">
                  <div>
                    <span className="context">Explicit human review</span>
                    <h3>Collection identity decision</h3>
                  </div>
                  {latestDecision ? (
                    <span
                      className={`state ${latestDecision.decision === "approved" ? "good" : "bad"}`}
                    >
                      {latestDecision.decision === "approved" ? "Approved" : "Rejected"}
                    </span>
                  ) : (
                    <span className="state">Unreviewed</span>
                  )}
                </div>
                <p className="section-help">
                  Hash-bound, append-only identity review. This is not commercial
                  publication approval.
                </p>
                {latestDecision && (
                  <div className="latest-decision">
                    <strong>
                      {latestDecision.decision === "approved"
                        ? "Approved identity review"
                        : "Rejected identity review"}
                    </strong>
                    <small>
                      {latestDecision.reviewer} · {latestDecision.created_at}
                    </small>
                    {latestDecision.reason && <p>{latestDecision.reason}</p>}
                    <DecisionChecklistSummary decision={latestDecision} />
                    <code title={latestDecision.candidate_sha256}>
                      {latestDecision.candidate_sha256.slice(0, 16)}…
                    </code>
                  </div>
                )}
                {decisionHistory.length > 1 && (
                  <details className="decision-history">
                    <summary>
                      Decision history ({decisionHistory.length})
                    </summary>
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
                {candidate.status === "succeeded" ? (
                  <>
                    <ChecklistFields value={checklist} onChange={setChecklist} />
                    <label className="field">
                      <span>Reviewer identity</span>
                      <input
                        aria-label="Collection reviewer identity"
                        placeholder="Name or reviewer ID"
                        value={reviewer}
                        onChange={(event) => setReviewer(event.target.value)}
                      />
                    </label>
                    <label className="field">
                      <span>Review notes / rejection reason</span>
                      <textarea
                        aria-label="Collection review reason"
                        rows={2}
                        placeholder="Required when rejecting; optional when approving"
                        value={reason}
                        onChange={(event) => setReason(event.target.value)}
                      />
                    </label>
                    {decisionError && (
                      <p className="form-error" role="alert">
                        <AlertTriangle size={13} /> {decisionError}
                      </p>
                    )}
                    <div className="decision-actions">
                      <button
                        className="primary-button approve"
                        disabled={decisionBusy}
                        onClick={() => void approveOrReject("approved")}
                      >
                        <Check size={14} /> Approve candidate
                      </button>
                      <button
                        className="secondary-button reject"
                        disabled={decisionBusy}
                        onClick={() => void approveOrReject("rejected")}
                      >
                        <X size={14} /> Reject candidate
                      </button>
                    </div>
                  </>
                ) : (
                  <p className="section-help">
                    Review becomes available after the candidate has a verifiable
                    output artifact.
                  </p>
                )}
              </section>

              <section className="collection-review-section regeneraton-section">
                <div className="review-section-head">
                  <div>
                    <span className="context">Regeneration</span>
                    <h3>Create a new candidate</h3>
                  </div>
                  <button
                    className="secondary-button"
                    disabled={
                      regenBusy ||
                      candidate.status === "pending" ||
                      candidate.status === "queued" ||
                      candidate.status === "running" ||
                      candidate.deterministic
                    }
                    onClick={() => void regenerate()}
                  >
                    <RefreshCw size={14} />{" "}
                    {regenBusy
                      ? "Adding candidate…"
                      : candidate.status === "failed"
                        ? "Retry as new candidate"
                        : "Regenerate as new candidate"}
                  </button>
                </div>
                <p className="section-help">
                  Appends a new candidate without overwriting the original. No
                  automatic paid retry or silent fallback.
                </p>
                {candidate.deterministic && (
                  <p className="section-help">
                    Deterministic composite candidates cannot be regenerated as
                    different outputs.
                  </p>
                )}
                {candidate.backend === "cloud" &&
                  candidate.status !== "pending" &&
                  candidate.status !== "queued" &&
                  candidate.status !== "running" && (
                    <div className="cloud-regen-panel">
                      <p className="section-help">
                        Regenerating this cloud candidate requires a fresh
                        explicit cost authorization.{" "}
                        {candidate.requires_reference_transfer &&
                          "Creative cloud regeneration also re-transmits the product reference."}
                      </p>
                      <label className="checkbox-row">
                        <input
                          type="checkbox"
                          aria-label="Authorize regenerated candidate cloud cost"
                          checked={cloudRegenAck}
                          onChange={(event) =>
                            setCloudRegenAck(event.target.checked)
                          }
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
                          Authorize product reference transfer to BFL
                        </label>
                      )}
                      <label className="field">
                        <span>Max authorized USD</span>
                        <input
                          type="number"
                          step="0.001"
                          min="0"
                          aria-label="Max authorized regenerate USD"
                          placeholder={(candidate.estimated_usd || 0.009).toFixed(4)}
                          value={cloudRegenMax}
                          onChange={(event) => setCloudRegenMax(event.target.value)}
                        />
                      </label>
                    </div>
                  )}
                {regenError && (
                  <p className="form-error" role="alert">
                    <AlertTriangle size={13} /> {regenError}
                  </p>
                )}
                {candidate.origin === "regenerated" &&
                  candidate.regenerated_from && (
                    <p className="section-help">
                      Lineage: new candidate from {candidate.regenerated_from}.
                    </p>
                  )}
              </section>
            </>
          )}
        </aside>
      </div>
    </main>
  );
}
