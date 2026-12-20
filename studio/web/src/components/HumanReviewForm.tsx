import { useEffect, useState } from "react";
import { AlertTriangle, Save } from "lucide-react";
import type { FeatureRatingInput, HumanReviewInput } from "../data";

type ScoreKey =
  | "geometry"
  | "color"
  | "texture"
  | "distinctive_details"
  | "creative_adherence"
  | "photorealism";
type Decision = "" | "false" | "true";
type FeatureStatus =
  | "unreviewed"
  | "observed"
  | "missing"
  | "changed"
  | "uncertain";

type ReviewDraft = {
  rater_id: string;
  scores: Record<ScoreKey, string>;
  decision: Decision;
  failure_reason: string;
  features: Record<string, { status: FeatureStatus; evidence: string }>;
  notes: string;
};

const SCORE_FIELDS: {
  key: ScoreKey;
  label: string;
  hint: string;
}[] = [
  {
    key: "geometry",
    label: "Geometry fidelity",
    hint: "Shape, proportions, silhouette and parts",
  },
  {
    key: "color",
    label: "Color fidelity",
    hint: "Glaze hue, chroma and relative color relationships",
  },
  {
    key: "texture",
    label: "Texture fidelity",
    hint: "Surface finish, roughness and irregularities",
  },
  {
    key: "distinctive_details",
    label: "Detail fidelity",
    hint: "Painted motifs, bands, contour markings and distinctive details",
  },
  {
    key: "creative_adherence",
    label: "Creative adherence",
    hint: "Requested scene, lighting and placement",
  },
  {
    key: "photorealism",
    label: "Photorealism (optional)",
    hint: "Secondary dimension: lighting coherence, contact and artifacts",
  },
];

const SCORE_OPTIONS = [
  ["5", "5 · No visible discrepancy"],
  ["4", "4 · Minor discrepancy"],
  ["3", "3 · Material deviation"],
  ["2", "2 · Major discrepancy"],
  ["1", "1 · Failure"],
];

const EMPTY_SCORES: Record<ScoreKey, string> = {
  geometry: "",
  color: "",
  texture: "",
  distinctive_details: "",
  creative_adherence: "",
  photorealism: "",
};

function emptyDraft(checklist: string[]): ReviewDraft {
  const features: ReviewDraft["features"] = {};
  for (const name of checklist)
    features[name] = { status: "unreviewed", evidence: "" };
  return {
    rater_id: "",
    scores: { ...EMPTY_SCORES },
    decision: "",
    failure_reason: "",
    features,
    notes: "",
  };
}

function loadDraft(key: string, checklist: string[]): ReviewDraft {
  const base = emptyDraft(checklist);
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return base;
    const parsed = JSON.parse(raw) as Partial<ReviewDraft>;
    if (!parsed || typeof parsed !== "object") return base;
    const scores = { ...EMPTY_SCORES };
    for (const field of SCORE_FIELDS) {
      const value = parsed.scores?.[field.key];
      if (
        value === "" ||
        value === "1" ||
        value === "2" ||
        value === "3" ||
        value === "4" ||
        value === "5"
      )
        scores[field.key] = value;
    }
    const decision: Decision =
      parsed.decision === "false" || parsed.decision === "true"
        ? parsed.decision
        : "";
    const features: ReviewDraft["features"] = {};
    for (const name of checklist) {
      const stored = parsed.features?.[name];
      const status = stored?.status;
      features[name] = {
        status:
          status === "observed" ||
          status === "missing" ||
          status === "changed" ||
          status === "uncertain"
            ? status
            : "unreviewed",
        evidence:
          typeof stored?.evidence === "string" ? stored.evidence.slice(0, 500) : "",
      };
    }
    return {
      rater_id: typeof parsed.rater_id === "string" ? parsed.rater_id : "",
      scores,
      decision,
      failure_reason:
        typeof parsed.failure_reason === "string"
          ? parsed.failure_reason
          : "",
      features,
      notes: typeof parsed.notes === "string" ? parsed.notes : "",
    };
  } catch {
    return base;
  }
}

export function HumanReviewForm({
  checklist,
  storageKey,
  onSubmit,
  busy,
  disabled,
  disabledNote,
}: {
  checklist: string[];
  storageKey: string;
  onSubmit: (review: HumanReviewInput) => Promise<boolean>;
  busy: boolean;
  disabled?: boolean;
  disabledNote?: string | null;
}) {
  const [draft, setDraft] = useState<ReviewDraft>(() => loadDraft(storageKey, checklist));
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    setDraft(loadDraft(storageKey, checklist));
    setError(null);
    setNotice(null);
  }, [storageKey, checklist]);

  useEffect(() => {
    try {
      localStorage.setItem(storageKey, JSON.stringify(draft));
    } catch {
      // Review draft backup is best effort; server submission remains explicit.
    }
  }, [storageKey, draft]);

  const updateScore = (key: ScoreKey, value: string) =>
    setDraft((current) => ({
      ...current,
      scores: { ...current.scores, [key]: value },
    }));

  const updateFeature = (
    name: string,
    patch: Partial<{ status: FeatureStatus; evidence: string }>,
  ) =>
    setDraft((current) => ({
      ...current,
      features: {
        ...current.features,
        [name]: {
          status: current.features[name]?.status ?? "unreviewed",
          evidence: current.features[name]?.evidence ?? "",
          ...patch,
        },
      },
    }));

  async function save() {
    setError(null);
    setNotice(null);
    const rater = draft.rater_id.trim();
    if (!rater || rater.toLowerCase() === "unassigned") {
      setError("Enter a reviewer identity before saving an explicit review.");
      return;
    }
    if (draft.decision === "true" && !draft.failure_reason.trim()) {
      setError(
        "Describe the identity failure reason when unacceptable identity change is recorded.",
      );
      return;
    }
    const score = (value: string): number | null =>
      value ? Number(value) : null;
    const featureRatings: Record<string, FeatureRatingInput> = {};
    for (const name of checklist) {
      const feature = draft.features[name];
      featureRatings[name] = {
        status: feature?.status ?? "unreviewed",
        evidence: feature?.status === "unreviewed" ? "" : (feature?.evidence ?? ""),
      };
    }
    const payload: HumanReviewInput = {
      rater_id: rater,
      geometry: score(draft.scores.geometry),
      color: score(draft.scores.color),
      texture: score(draft.scores.texture),
      distinctive_details: score(draft.scores.distinctive_details),
      creative_adherence: score(draft.scores.creative_adherence),
      photorealism: score(draft.scores.photorealism),
      unacceptable_identity_change:
        draft.decision === "" ? null : draft.decision === "true",
      identity_failure_reason:
        draft.decision === "true" ? draft.failure_reason.trim() : "",
      feature_ratings: featureRatings,
      notes: draft.notes.trim(),
    };
    const ok = await onSubmit(payload);
    if (ok) {
      const reset = emptyDraft(checklist);
      setDraft(reset);
      try {
        localStorage.removeItem(storageKey);
      } catch {
        // ignore storage failures
      }
      setNotice(
        "Human review saved as a new candidate-bound evaluation record.",
      );
    }
  }

  return (
    <div className="human-review-form">
      <div className="evaluation-panel-heading">
        <div>
          <span className="context">Explicit M4 human rubric</span>
          <h2>Human review</h2>
        </div>
        <span className="state">New record</span>
      </div>
      <p className="section-help">
        All fields start unreviewed. Saving creates a new candidate-bound
        evaluation record; existing evaluation history stays unchanged. The
        reviewer identity and hashes are recorded by the server.
      </p>
      {disabled && disabledNote && (
        <p className="form-error" role="alert">
          <AlertTriangle size={14} /> {disabledNote}
        </p>
      )}
      <label className="field">
        <span>Reviewer identity</span>
        <input
          type="text"
          aria-label="Reviewer identity"
          placeholder="Name or reviewer ID"
          value={draft.rater_id}
          onChange={(event) =>
            setDraft((current) => ({
              ...current,
              rater_id: event.target.value,
            }))
          }
        />
      </label>

      <details className="advanced nested review-rubric-help">
        <summary>Existing M4 rating definitions</summary>
        <div className="advanced-body">
          <p>
            1 = failure · 2 = major discrepancy · 3 = material deviation · 4 =
            minor discrepancy · 5 = no visible discrepancy.
          </p>
          <p>
            Geometry: shape, proportions and silhouette. Color: glaze hue,
            chroma and relative color relationships. Texture: surface finish
            and irregularities. Detail: painted motifs, bands and distinctive
            details. Creative adherence: requested scene, lighting and
            placement. Photorealism is secondary (lighting coherence, contact,
            artifacts).
          </p>
        </div>
      </details>

      <div className="review-score-grid">
        {SCORE_FIELDS.map((field) => (
          <label className="field" key={field.key} title={field.hint}>
            <span>{field.label}</span>
            <select
              aria-label={field.label}
              value={draft.scores[field.key]}
              onChange={(event) => updateScore(field.key, event.target.value)}
            >
              <option value="">Not scored</option>
              {SCORE_OPTIONS.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        ))}
      </div>

      <fieldset className="review-decision">
        <legend>Unacceptable identity change</legend>
        <label>
          <input
            type="radio"
            name={`decision-${storageKey}`}
            value=""
            checked={draft.decision === ""}
            onChange={() =>
              setDraft((current) => ({ ...current, decision: "" }))
            }
          />
          <span>Not reviewed</span>
        </label>
        <label>
          <input
            type="radio"
            name={`decision-${storageKey}`}
            value="false"
            checked={draft.decision === "false"}
            onChange={() =>
              setDraft((current) => ({ ...current, decision: "false" }))
            }
          />
          <span>No unacceptable identity change observed</span>
        </label>
        <label>
          <input
            type="radio"
            name={`decision-${storageKey}`}
            value="true"
            checked={draft.decision === "true"}
            onChange={() =>
              setDraft((current) => ({ ...current, decision: "true" }))
            }
          />
          <span>Unacceptable identity change observed</span>
        </label>
      </fieldset>

      {draft.decision === "true" && (
        <label className="field">
          <span>Identity failure reason (required)</span>
          <textarea
            aria-label="Identity failure reason"
            rows={3}
            placeholder="Describe the observed identity-changing failure…"
            value={draft.failure_reason}
            onChange={(event) =>
              setDraft((current) => ({
                ...current,
                failure_reason: event.target.value,
              }))
            }
          />
        </label>
      )}

      <div className="review-feature-list">
        <h3>Product feature checklist</h3>
        <p className="section-help">
          Every feature starts unreviewed. Record only what you actually
          observe.
        </p>
        {checklist.map((name) => {
          const feature = draft.features[name] ?? {
            status: "unreviewed" as FeatureStatus,
            evidence: "",
          };
          return (
            <div className="review-feature-item" key={name}>
              <label className="field">
                <span>{name}</span>
                <select
                  aria-label={`Feature ${name} status`}
                  value={feature.status}
                  onChange={(event) =>
                    updateFeature(name, {
                      status: event.target.value as FeatureStatus,
                    })
                  }
                >
                  <option value="unreviewed">Unreviewed</option>
                  <option value="observed">Observed as expected</option>
                  <option value="missing">Missing</option>
                  <option value="changed">Changed</option>
                  <option value="uncertain">Uncertain</option>
                </select>
              </label>
              <label className="field">
                <span>Evidence (optional)</span>
                <input
                  type="text"
                  aria-label={`Feature ${name} evidence`}
                  value={feature.evidence}
                  disabled={feature.status === "unreviewed"}
                  placeholder={
                    feature.status === "unreviewed"
                      ? "Select a feature status first"
                      : "Optional observation"
                  }
                  onChange={(event) =>
                    updateFeature(name, { evidence: event.target.value })
                  }
                />
              </label>
            </div>
          );
        })}
      </div>

      <label className="field">
        <span>Notes</span>
        <textarea
          aria-label="Review notes"
          rows={3}
          placeholder="Optional reviewer notes…"
          value={draft.notes}
          onChange={(event) =>
            setDraft((current) => ({ ...current, notes: event.target.value }))
          }
        />
      </label>

      {error && (
        <p className="form-error" role="alert">
          <AlertTriangle size={14} /> {error}
        </p>
      )}
      {notice && (
        <p className="review-notice" role="status">
          {notice}
        </p>
      )}
      <div className="review-actions">
        <button
          className="primary-button"
          onClick={() => void save()}
          disabled={busy || disabled}
        >
          <Save size={14} /> {busy ? "Saving review…" : "Save human review"}
        </button>
      </div>
    </div>
  );
}
