import type { CollectionDecisionRecord, ReviewChecklist as ApiReviewChecklist } from "../data";

export type ChecklistKey =
  | "shape_and_proportions"
  | "color_and_material_appearance"
  | "distinctive_surface_details"
  | "missing_or_additional_components";

export type ChecklistValue = "" | "consistent" | "concern";
export type ChecklistState = Record<ChecklistKey, ChecklistValue>;

export const REVIEW_CHECKLIST_FIELDS: { key: ChecklistKey; label: string }[] = [
  { key: "shape_and_proportions", label: "Shape and proportions" },
  { key: "color_and_material_appearance", label: "Color and material appearance" },
  { key: "distinctive_surface_details", label: "Distinctive surface details" },
  {
    key: "missing_or_additional_components",
    label: "Missing or additional product components",
  },
];

export function emptyChecklist(): ChecklistState {
  return {
    shape_and_proportions: "",
    color_and_material_appearance: "",
    distinctive_surface_details: "",
    missing_or_additional_components: "",
  };
}

export function checklistPayload(
  state: ChecklistState,
): ApiReviewChecklist | undefined {
  if (!Object.values(state).some((value) => value !== "")) return undefined;
  return {
    shape_and_proportions: state.shape_and_proportions || null,
    color_and_material_appearance:
      state.color_and_material_appearance || null,
    distinctive_surface_details: state.distinctive_surface_details || null,
    missing_or_additional_components:
      state.missing_or_additional_components || null,
  };
}

export function ChecklistFields({
  value,
  onChange,
}: {
  value: ChecklistState;
  onChange: (next: ChecklistState) => void;
}) {
  return (
    <details className="review-checklist compact-details">
      <summary>Optional observation checklist (qualitative)</summary>
      <p className="section-help">
        Optional human observations — not scientific scores and not required
        for a decision.
      </p>
      <div className="checklist-grid">
        {REVIEW_CHECKLIST_FIELDS.map((field) => (
          <label className="checklist-row" key={field.key}>
            <span>{field.label}</span>
            <select
              aria-label={`${field.label} observation`}
              value={value[field.key]}
              onChange={(event) =>
                onChange({
                  ...value,
                  [field.key]: event.target.value as ChecklistValue,
                })
              }
            >
              <option value="">Not assessed</option>
              <option value="consistent">Looks consistent</option>
              <option value="concern">Concern noted</option>
            </select>
          </label>
        ))}
      </div>
    </details>
  );
}

export function DecisionChecklistSummary({
  decision,
}: {
  decision: CollectionDecisionRecord;
}) {
  const checklist = decision.review_checklist;
  if (!checklist) return null;
  const entries = REVIEW_CHECKLIST_FIELDS.flatMap((field) => {
    const value = checklist[field.key];
    if (!value) return [];
    return [
      {
        key: field.key,
        label: field.label,
        value: value === "consistent" ? "Looks consistent" : "Concern noted",
      },
    ];
  });
  if (!entries.length) return null;
  return (
    <ul className="decision-checklist-summary">
      {entries.map((entry) => (
        <li key={entry.key}>
          <span>{entry.label}</span>
          <strong className={entry.value === "Concern noted" ? "concern" : ""}>
            {entry.value}
          </strong>
        </li>
      ))}
    </ul>
  );
}
