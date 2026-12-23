import type { components } from "./api.generated";

export type Run = components["schemas"]["Run"];
export type Artifact = components["schemas"]["Artifact"];
export type Evidence = components["schemas"]["Evidence"];
export type UploadInfo = components["schemas"]["UploadInfo"];
export type BackgroundOption = components["schemas"]["BackgroundOption"];
export type Capabilities = components["schemas"]["Capabilities"];
export type GenerationJob = components["schemas"]["GenerationJob"];
export type GenerationRequest = components["schemas"]["GenerationRequest"];
export type Mode = NonNullable<GenerationRequest["mode"]>;
export type Metric = components["schemas"]["Metric"];
export type EvaluationContext = components["schemas"]["EvaluationContext"];
export type EvaluationDetail = components["schemas"]["EvaluationDetail"];
export type EvaluationJobRequest = components["schemas"]["EvaluationJobRequest"];
export type EvaluationImageInfo = components["schemas"]["EvaluationImageInfo"];
export type ReferenceOption = components["schemas"]["ReferenceOption"];
export type CandidateOutput = components["schemas"]["CandidateOutput"];
export type AnnotationRecord = components["schemas"]["AnnotationRecord"];
export type AnnotationDraftRequest = components["schemas"]["AnnotationDraftRequest"];
export type PolygonGeometry = components["schemas"]["PolygonGeometry"];
export type PatchPair = components["schemas"]["PatchPair"];
export type HumanReviewInput = components["schemas"]["HumanReviewInput"];
export type HumanReviewRecord = components["schemas"]["HumanReviewRecord"];
export type FeatureRatingInput = components["schemas"]["FeatureRatingInput"];
export type ScenePreset = components["schemas"]["ScenePreset"];
export type SceneModeSupport = components["schemas"]["SceneModeSupport"];
export type MethodOption = components["schemas"]["MethodOption"];
export type CollectionMethodSelection = components["schemas"]["CollectionMethodSelection"];
export type CollectionSceneInput = components["schemas"]["CollectionSceneInput"];
export type CollectionAdvancedInput = components["schemas"]["CollectionAdvancedInput"];
export type CollectionCloudAuthorization = components["schemas"]["CollectionCloudAuthorization"];
export type CollectionCreateRequest = components["schemas"]["CollectionCreateRequest"];
export type CollectionPlan = components["schemas"]["CollectionPlan"];
export type Collection = components["schemas"]["Collection"];
export type CollectionCandidate = components["schemas"]["CollectionCandidate"];
export type CollectionDecisionRecord = components["schemas"]["CollectionDecisionRecord"];
export type CollectionExportPlan = components["schemas"]["CollectionExportPlan"];
export type ReviewChecklist = components["schemas"]["ReviewChecklist"];
export type CollectionEvent = components["schemas"]["CollectionEvent"];
export type CollectionDecisionRequest = components["schemas"]["CollectionDecisionRequest"];
export type CollectionRegenerateRequest = components["schemas"]["CollectionRegenerateRequest"];
export type MainWorkspace = "Create" | "Collections" | "Review" | "Lab";
export type LabWorkspace =
  | "Studio"
  | "New Generation"
  | "Compare"
  | "Gallery"
  | "Evidence";
export type Workspace = MainWorkspace | LabWorkspace;
export const mainWorkspaces: MainWorkspace[] = [
  "Create",
  "Collections",
  "Review",
  "Lab",
];
export const labWorkspaces: LabWorkspace[] = [
  "Studio",
  "New Generation",
  "Compare",
  "Gallery",
  "Evidence",
];
export const workspaces: Workspace[] = [...mainWorkspaces, ...labWorkspaces];
export const shortId = (id: string) => id.split("-")[1] || id;
export const isGeneration = (r: Run) =>
  ["creative", "fidelity", "hybrid"].includes(r.kind);
export const img = (id: string, key: string, thumb = false) =>
  "/api/v1/runs/" +
  encodeURIComponent(id) +
  "/artifacts/" +
  encodeURIComponent(key) +
  (thumb ? "?preview=true" : "");
export const uploadUrl = (id: string) =>
  "/api/v1/uploads/" + encodeURIComponent(id);
export const pretty = (s: string) =>
  s.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
export const quantizationLabel = (q: string | null | undefined) => {
  if (!q) return "—";
  if (q.toLowerCase() === "bf16") return "BF16 · unverified";
  if (q.toLowerCase() === "q8") return "Q8 · validated default";
  return pretty(q);
};
export const engineLabel = (r: Run) =>
  r.backend === "cloud"
    ? "BFL Cloud"
    : r.backend === "local"
      ? "MFLUX Local"
      : pretty(r.kind);
export const picture = (r: Run, key: string) =>
  r.artifacts?.find((a) => a.key === key);
export const reference = (r: Run) =>
  r.artifacts?.find((a) => /^reference(_\d+)?$/.test(a.key));
export const cover = (r: Run) =>
  picture(r, "output") ??
  picture(r, "comparison") ??
  picture(r, "image") ??
  r.artifacts?.[0];
export const time = (r: Run) =>
  r.started
    ? new Date(r.started).toLocaleTimeString([], {
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
        timeZone: "UTC",
      })
    : "—";
export async function read<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch("/api/v1/" + path, { signal });
  if (!response.ok) throw new Error("The local archive could not be read.");
  return response.json();
}
export function errorMessage(data: unknown, fallback: string): string {
  if (data && typeof data === "object" && "detail" in data) {
    const detail = (data as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (
      detail &&
      typeof detail === "object" &&
      "message" in detail &&
      typeof (detail as { message: unknown }).message === "string"
    ) {
      return (detail as { message: string }).message;
    }
  }
  return fallback;
}
export function locationState() {
  const params = new URLSearchParams(location.hash.slice(1));
  const view = workspaces.find((v) => v === params.get("view")) ?? "Create";
  return {
    view,
    id: params.get("run"),
    collectionId: params.get("collection"),
  };
}
