import { useState } from "react";
import { ChevronRight, CircleDashed, FileImage, ShieldCheck } from "lucide-react";
import type { EvaluationDetail, HumanReviewRecord, Metric } from "../data";
import { pretty, shortId } from "../data";
import { Photo } from "./Common";

const GEOMETRY_NAMES = new Set([
  "frame_iou",
  "bbox_normalized_iou",
  "bbox_isotropic_normalized_iou",
  "bbox_anisotropic_normalized_iou",
  "relative_aspect_error",
  "reference_bbox_aspect_ratio",
  "candidate_bbox_aspect_ratio",
]);

function metricValue(metric: Metric) {
  if (metric.value == null) return "Unavailable";
  const formatted = metric.value.toFixed(4);
  return metric.unit ? `${formatted} ${metric.unit}` : formatted;
}

function statusLabel(status: string) {
  return pretty(status);
}

function MetricRow({ metric, label }: { metric: Metric; label?: string }) {
  const details = [
    ["Definition", metric.definition],
    ["Method", metric.method],
    ["Applicability", metric.applicability],
    ["Limitations", metric.limitation],
  ].filter((entry): entry is [string, string] => Boolean(entry[1]));
  return (
    <div className="eval-metric-row">
      <div className="eval-metric-main">
        <div>
          <strong>{label ?? pretty(metric.name)}</strong>
        </div>
        <span className="eval-metric-value">{metricValue(metric)}</span>
        <span className={`state ${metric.status === "missing" ? "" : "good"}`}>
          {statusLabel(metric.status)}
        </span>
      </div>
      {details.length > 0 && (
        <details className="eval-metric-details">
          <summary>Definition &amp; limitations</summary>
          <dl>
            {details.map(([term, description]) => (
              <div key={term}>
                <dt>{term}</dt>
                <dd>{description}</dd>
              </div>
            ))}
          </dl>
        </details>
      )}
    </div>
  );
}

function humanDecision(review: HumanReviewRecord, valid: boolean) {
  if (!valid) {
    if (review.review_type && review.review_type !== "human_expert") {
      return `Not reviewed — recorded '${review.review_type}' observation is not a human expert review.`;
    }
    return "Not reviewed — recorded review is not bound to this candidate or has no binary decision.";
  }
  if (review.unacceptable_identity_change === false)
    return "No unacceptable identity change observed.";
  if (review.unacceptable_identity_change === true)
    return "Unacceptable identity change observed.";
  return "Not reviewed.";
}

function HumanAssessment({ detail }: { detail: EvaluationDetail }) {
  const review = detail.human_review;
  if (!review) {
    return (
      <div className="evidence-row">
        <div className="e-icon">
          <CircleDashed />
        </div>
        <div>
          <h2>Human assessment</h2>
          <p>
            <strong>Not reviewed.</strong> No human expert review is bound to
            this evaluation.
          </p>
        </div>
        <span className="state">Not reviewed</span>
      </div>
    );
  }
  const decision = humanDecision(review, detail.human_review_valid);
  const state =
    detail.human_review_valid && review.unacceptable_identity_change === false
      ? "No identity failure"
      : detail.human_review_valid &&
          review.unacceptable_identity_change === true
        ? "Identity failure"
        : "Not reviewed";
  const scores: [string, number | null | undefined][] = [
    ["Geometry fidelity", review.geometry],
    ["Color fidelity", review.color],
    ["Texture fidelity", review.texture],
    ["Detail fidelity", review.distinctive_details],
    ["Creative adherence", review.creative_adherence],
    ["Photorealism (optional)", review.photorealism],
  ];
  const features = Object.entries(review.feature_ratings ?? {});
  return (
    <div className="evidence-row wide">
      <div className="e-icon">
        <ShieldCheck />
      </div>
      <div>
        <h2>Human assessment</h2>
        <p>
          <strong>{decision}</strong>
        </p>
        {review.rater_id && (
          <p>
            Reviewer {review.rater_id}
            {review.timestamp_utc ? ` · ${review.timestamp_utc}` : ""}
            {review.review_type ? ` · ${review.review_type}` : ""}
          </p>
        )}
        {review.unacceptable_identity_change === true &&
          review.identity_failure_reason && (
            <p>
              <strong>Reason:</strong> {review.identity_failure_reason}
            </p>
          )}
        {detail.human_review_valid && (
          <div className="review-scores">
            {scores.map(([label, value]) => (
              <div key={label}>
                <span>{label}</span>
                <strong>{value == null ? "Not scored" : `${value} / 5`}</strong>
              </div>
            ))}
          </div>
        )}
        {features.length > 0 && (
          <details className="review-features">
            <summary>Product feature checklist</summary>
            <ul>
              {features.map(([name, rating]) => (
                <li key={name}>
                  <span>{name}</span>
                  <strong>{pretty(rating.status ?? "unreviewed")}</strong>
                  {rating.evidence && <small>{rating.evidence}</small>}
                </li>
              ))}
            </ul>
          </details>
        )}
        {review.notes && <p>Notes: {review.notes}</p>}
      </div>
      <span className={`state ${state !== "Not reviewed" ? "good" : ""}`}>
        {state}
      </span>
    </div>
  );
}

export function EvaluationResults({
  detail,
  loading,
  onOpenAnnotations,
}: {
  detail: EvaluationDetail | null;
  loading: boolean;
  onOpenAnnotations?: () => void;
}) {
  const [overlay, setOverlay] = useState("");
  if (loading) {
    return (
      <div className="evaluation-empty">
        <FileImage size={24} />
        <h2>Reading evaluation record…</h2>
      </div>
    );
  }
  if (!detail) {
    return (
      <div className="evaluation-empty">
        <FileImage size={24} />
        <h2>No evaluation recorded</h2>
        <p>
          No evaluation record is selected for this run yet. Draw annotations
          for image-specific measurements, or run an evaluation using the
          verified preservation evidence where available.
        </p>
        {onOpenAnnotations && (
          <button className="secondary-button" onClick={onOpenAnnotations}>
            Open annotation workspace <ChevronRight size={13} />
          </button>
        )}
      </div>
    );
  }
  const metrics = detail.metrics ?? [];
  const byName = new Map(metrics.map((m) => [m.name, m]));
  const shared = metrics.filter((m) => m.status === "shared_mask_control");
  const geometry = metrics.filter(
    (m) =>
      GEOMETRY_NAMES.has(m.name) && m.status !== "shared_mask_control",
  );
  const color = metrics.filter(
    (m) => m.name === "mean_delta_e00" || m.name.startsWith("delta_e00_"),
  );
  const texture = metrics.filter(
    (m) =>
      m.name === "mean_texture_gradient_error" ||
      m.name.startsWith("texture_grad_rms_"),
  );
  const grouped = new Set<string>([
    "pixel_preservation_invariant",
    ...shared.map((m) => m.name),
    ...geometry.map((m) => m.name),
    ...color.map((m) => m.name),
    ...texture.map((m) => m.name),
  ]);
  const other = metrics.filter((m) => !grouped.has(m.name));
  const preservation = detail.verified_preservation as
    | {
        invariant_satisfied?: boolean;
        opaque_pixels?: number;
        opaque_rgb_mismatch_pixels?: number;
        opaque_max_channel_error?: number;
        opaque_coverage?: number;
      }
    | null
    | undefined;
  const preservationMetric = byName.get("pixel_preservation_invariant");
  const overlays = detail.overlays ?? [];
  const activeOverlay = overlays.includes(overlay) ? overlay : overlays[0] ?? "";
  const annotation = detail.annotations;

  return (
    <div className="evaluation-results">
      <div className="evaluation-job-meta">
        <span className="context">
          Evaluation {shortId(detail.id)} · {statusLabel(detail.status)}
        </span>
        <span className={`state ${detail.binding === "matched" ? "good" : ""}`}>
          Binding {detail.binding}
        </span>
      </div>

      <div className="evidence-row">
        <div className="e-icon">
          <ShieldCheck />
        </div>
        <div>
          <h2>Opaque RGB preservation</h2>
          {preservation ? (
            <>
              <p>
                {preservation.invariant_satisfied
                  ? "Verified exact opaque-pixel preservation against the saved reference and effective mask."
                  : "The recorded opaque-pixel preservation invariant failed."}
              </p>
              <div className="values">
                <div>
                  <strong>
                    {preservation.opaque_pixels?.toLocaleString() ?? "—"}
                  </strong>
                  <small>Opaque pixels</small>
                </div>
                <div>
                  <strong>
                    {preservation.opaque_rgb_mismatch_pixels?.toLocaleString() ??
                      "—"}
                  </strong>
                  <small>RGB mismatches</small>
                </div>
                <div>
                  <strong>
                    {preservation.opaque_max_channel_error != null
                      ? String(preservation.opaque_max_channel_error)
                      : "—"}
                  </strong>
                  <small>Max channel error</small>
                </div>
                <div>
                  <strong>
                    {typeof preservation.opaque_coverage === "number"
                      ? `${(preservation.opaque_coverage * 100).toFixed(1)}%`
                      : "—"}
                  </strong>
                  <small>Opaque coverage · whole image</small>
                </div>
              </div>
              <p className="eval-metric-limit">
                Whole-image coverage divides opaque foreground pixels by all
                pixels in the image. It is not coverage of the nontransparent
                mask.
              </p>
              {preservationMetric?.limitation && (
                <p className="eval-metric-limit">
                  {preservationMetric.limitation}
                </p>
              )}
            </>
          ) : (
            <p>
              Unavailable — exact opaque-pixel preservation applies to
              Fidelity and Hybrid compositions with an effective engine mask.
              {preservationMetric?.limitation
                ? ` ${preservationMetric.limitation}`
                : ""}
            </p>
          )}
        </div>
        <span
          className={
            "state " +
            (preservation
              ? preservation.invariant_satisfied
                ? "good"
                : ""
              : "")
          }
        >
          {preservation
            ? preservation.invariant_satisfied
              ? "Verified"
              : "Failed"
            : "Unavailable"}
        </span>
      </div>

      <div className="evidence-row wide">
        <div className="e-icon">
          <CircleDashed />
        </div>
        <div>
          <h2>Shared-mask consistency controls</h2>
          <p>
            {shared.length
              ? "These geometry values reuse the engine's effective mask for both images. They are pipeline consistency controls, not independent geometry measurements."
              : "No shared-mask control recorded. Geometry relies on annotated silhouettes or is unavailable."}
          </p>
          {shared.map((metric) => (
            <MetricRow key={metric.name} metric={metric} />
          ))}
        </div>
        <span className="state">{shared.length ? "Control" : "Unavailable"}</span>
      </div>

      <div className="evidence-row wide">
        <div className="e-icon">
          <FileImage />
        </div>
        <div>
          <h2>Geometry proxies</h2>
          <p>
            Exploratory silhouette measurements with explicit applicability and
            annotation status. They do not classify identity.
          </p>
          {geometry.length ? (
            geometry.map((metric) => (
              <MetricRow key={metric.name} metric={metric} />
            ))
          ) : (
            <p className="eval-metric-limit">
              No independent geometry proxies recorded for this evaluation.
            </p>
          )}
        </div>
      </div>

      <div className="evidence-row wide">
        <div className="e-icon">
          <FileImage />
        </div>
        <div>
          <h2>Per-region CIEDE2000</h2>
          <p>
            Median CIELAB color differences for corresponding annotated
            material regions. Draft annotations remain exploratory.
          </p>
          {color.map((metric) => (
            <MetricRow
              key={metric.name}
              metric={metric}
              label={
                metric.name === "mean_delta_e00"
                  ? "Mean ΔE₀₀"
                  : `ΔE₀₀ · ${metric.name.replace("delta_e00_", "")}`
              }
            />
          ))}
        </div>
      </div>

      <div className="evidence-row wide">
        <div className="e-icon">
          <FileImage />
        </div>
        <div>
          <h2>Texture proxies</h2>
          <p>
            Resolution-normalized luminance gradient RMS proxies for
            corresponding regions. Sensitive to focus, lighting, scale and
            compression.
          </p>
          {texture.map((metric) => (
            <MetricRow
              key={metric.name}
              metric={metric}
              label={
                metric.name === "mean_texture_gradient_error"
                  ? "Mean texture gradient error"
                  : `Texture RMS · ${metric.name.replace("texture_grad_rms_", "")}`
              }
            />
          ))}
        </div>
      </div>

      {other.length > 0 && (
        <div className="evidence-row wide">
          <div className="e-icon">
            <FileImage />
          </div>
          <div>
            <h2>Other measurements</h2>
            {other.map((metric) => (
              <MetricRow key={metric.name} metric={metric} />
            ))}
          </div>
        </div>
      )}

      <HumanAssessment detail={detail} />

      <div className="evidence-row wide">
        <div className="e-icon">
          <FileImage />
        </div>
        <div>
          <h2>Annotation provenance</h2>
          {annotation &&
          (annotation.annotation_id ||
            annotation.candidate_sha256 ||
            annotation.reference_sha256 ||
            Object.keys(annotation.patches ?? {}).length > 0 ||
            annotation.reference_polygon ||
            annotation.candidate_polygon) ? (
            <div className="eval-provenance">
              <span>
                Annotation{" "}
                <code>{annotation.annotation_id?.slice(0, 12) ?? "—"}</code>
              </span>
              <span>
                Mask status: <strong>{annotation.mask_status ?? "missing"}</strong>
              </span>
              <span>
                Patches status:{" "}
                <strong>{annotation.patches_status ?? "missing"}</strong>
              </span>
              <span>
                Same viewpoint:{" "}
                <strong>{annotation.same_viewpoint ? "yes" : "no"}</strong>
              </span>
              <span>
                Candidate SHA-256:{" "}
                <code title={annotation.candidate_sha256 ?? ""}>
                  {annotation.candidate_sha256?.slice(0, 12) ?? "unbound"}
                </code>
              </span>
              <span>
                Reference SHA-256:{" "}
                <code title={annotation.reference_sha256 ?? ""}>
                  {annotation.reference_sha256?.slice(0, 12) ?? "unbound"}
                </code>
              </span>
              <span>
                Binding: <strong>{detail.annotations_binding}</strong>
              </span>
            </div>
          ) : (
            <p>
              No annotation regions were attached to this evaluation. Metrics
              that require annotations are explicitly unavailable above.
            </p>
          )}
        </div>
      </div>

      <div className="evidence-row wide">
        <div className="e-icon">
          <FileImage />
        </div>
        <div>
          <h2>Diagnostic overlays</h2>
          {overlays.length ? (
            <>
              <div className="overlay-controls">
                <select
                  aria-label="Diagnostic overlay"
                  value={activeOverlay}
                  onChange={(event) => setOverlay(event.target.value)}
                >
                  {overlays.map((item) => (
                    <option key={item} value={item}>
                      {pretty(item.replace("diagnostic_overlay_", ""))}
                    </option>
                  ))}
                </select>
              </div>
              <div className="overlay-grid">
                {overlays.map((item) => (
                  <figure key={item}>
                    <Photo
                      className="overlay-photo"
                      id={detail.id}
                      role={item}
                      thumb
                      alt={`Recorded diagnostic overlay ${item}`}
                    />
                    <figcaption>
                      {pretty(item.replace("diagnostic_overlay_", ""))}
                    </figcaption>
                  </figure>
                ))}
              </div>
            </>
          ) : (
            <p>
              <CircleDashed size={14} /> No diagnostic overlays recorded.
            </p>
          )}
        </div>
      </div>

      <div className="evidence-row wide">
        <div className="e-icon">
          <ShieldCheck />
        </div>
        <div>
          <h2>Metric definitions, applicability & limitations</h2>
          <details className="evaluation-definitions">
            <summary>Show all metric definitions, applicability &amp; limitations</summary>
            <table className="metrics">
              <thead>
                <tr>
                  <th>Metric</th>
                  <th>Value</th>
                  <th>Status</th>
                  <th>Definition / applicability / limitation</th>
                </tr>
              </thead>
              <tbody>
                {metrics.map((metric) => (
                  <tr key={metric.name}>
                    <td>{pretty(metric.name)}</td>
                    <td>{metricValue(metric)}</td>
                    <td>{statusLabel(metric.status)}</td>
                    <td>
                      {[
                        metric.definition,
                        metric.applicability,
                        metric.limitation,
                      ]
                        .filter(Boolean)
                        .join(" · ") || metric.method}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
          <p className="eval-disclaimer">
            Measurements are transparent mathematical proxies and explicit human
            judgments kept separate. No combined identity score or automated
            identity approval is claimed.
          </p>
        </div>
      </div>
    </div>
  );
}
