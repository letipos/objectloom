import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, Download } from "lucide-react";
import {
  errorMessage,
  type Collection,
  type CollectionExportPlan,
} from "../data";

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function ExportPanel({
  collection,
  className = "",
}: {
  collection: Collection;
  className?: string;
}) {
  const [plan, setPlan] = useState<CollectionExportPlan | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [exported, setExported] = useState<string | null>(null);

  const revision = useMemo(
    () =>
      JSON.stringify({
        status: collection.status,
        decisions: (collection.decisions ?? []).map((item) => [
          item.id,
          item.candidate_id,
          item.decision,
        ]),
        candidates: collection.candidates.map((item) => [
          item.id,
          item.status,
          item.run_id,
          item.output_sha256,
        ]),
      }),
    [collection],
  );

  const loadPlan = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      try {
        const response = await fetch(
          `/api/v1/collections/${encodeURIComponent(collection.id)}/export/plan`,
          { signal },
        );
        const data: unknown = await response.json().catch(() => null);
        if (!response.ok) {
          throw new Error(
            errorMessage(data, "Approved export plan could not be loaded."),
          );
        }
        if (!signal?.aborted) {
          setPlan(data as CollectionExportPlan);
        }
      } catch (err) {
        if (!signal?.aborted) {
          setError(
            err instanceof Error
              ? err.message
              : "Approved export plan could not be loaded.",
          );
        }
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [collection.id],
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadPlan(controller.signal);
    return () => controller.abort();
  }, [loadPlan, revision]);

  async function downloadExport() {
    if (!plan || !plan.can_export || busy) return;
    setBusy(true);
    setDownloadError(null);
    setExported(null);
    try {
      const response = await fetch(
        `/api/v1/collections/${encodeURIComponent(collection.id)}/export`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            expected_snapshot_hash: plan.snapshot_hash,
          }),
        },
      );
      if (!response.ok) {
        const data: unknown = await response.json().catch(() => null);
        throw new Error(
          errorMessage(data, "Approved export could not be created."),
        );
      }
      const blob = await response.blob();
      const disposition = response.headers.get("Content-Disposition") ?? "";
      const match = disposition.match(/filename="?([^";]+)"?/i);
      const filename =
        match?.[1] ?? `objectloom-export-${collection.id.slice(0, 8)}.zip`;
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setExported(filename);
      await loadPlan();
    } catch (err) {
      setDownloadError(
        err instanceof Error
          ? err.message
          : "Approved export could not be created.",
      );
    } finally {
      setBusy(false);
    }
  }

  const exclusions = plan?.exclusions ?? [];
  return (
    <section
      className={"export-panel " + className}
      aria-label="Approved export"
    >
      <div className="export-head">
        <div>
          <span className="context">Approved export</span>
          <strong>
            {loading
              ? "Checking approved candidates…"
              : plan
                ? `${plan.eligible_count} eligible approved candidate${plan.eligible_count === 1 ? "" : "s"}`
                : "Export unavailable"}
          </strong>
        </div>
        {plan && (
          <span className={`state ${plan.can_export ? "good" : ""}`}>
            {plan.can_export ? "Ready" : "No eligible"}
          </span>
        )}
      </div>
      {error ? (
        <p className="form-error" role="alert">
          <AlertTriangle size={13} /> {error}
        </p>
      ) : plan ? (
        <>
          <p className="export-summary">
            {plan.state}
            {plan.eligible_count > 0
              ? ` · Estimated image payload ${formatBytes(plan.estimated_image_payload_bytes)} · sanitized evidence included`
              : ""}
          </p>
          {exclusions.length > 0 && (
            <details className="export-exclusions">
              <summary>
                Excluded candidates ({exclusions.length})
              </summary>
              <ul>
                {exclusions.map((item) => (
                  <li key={item.candidate_id}>
                    <strong>{item.candidate_id}</strong> · {item.reason_code} ·{" "}
                    {item.reason}
                  </li>
                ))}
              </ul>
            </details>
          )}
          <p className="export-scope" title={plan.disclaimer}>
            Identity-review export only. Does not authorize commercial
            publication.
          </p>
          <button
            className="primary-button export-button"
            disabled={!plan.can_export || busy || loading}
            title={!plan.can_export ? plan.state : undefined}
            onClick={() => void downloadExport()}
          >
            <Download size={14} />{" "}
            {busy ? "Preparing export…" : "Export approved images"}
          </button>
          {exported && (
            <p className="section-help" role="status">
              Downloaded {exported}. Image bytes remain identical to approved
              run outputs.
            </p>
          )}
          {downloadError && (
            <p className="form-error" role="alert">
              <AlertTriangle size={13} /> {downloadError}
            </p>
          )}
        </>
      ) : null}
    </section>
  );
}
