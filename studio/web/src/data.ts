import type { components } from "./api.generated";

export type Run = components["schemas"]["Run"];
export type Artifact = components["schemas"]["Artifact"];
export type Evidence = components["schemas"]["Evidence"];
export type Workspace = "Studio" | "Compare" | "Gallery" | "Evidence";
export const workspaces: Workspace[] = [
  "Studio",
  "Compare",
  "Gallery",
  "Evidence",
];
export const shortId = (id: string) => id.split("-")[1] || id;
export const isGeneration = (r: Run) =>
  ["creative", "fidelity", "hybrid"].includes(r.kind);
export const img = (id: string, key: string, thumb = false) =>
  "/api/v1/runs/" +
  encodeURIComponent(id) +
  "/artifacts/" +
  encodeURIComponent(key) +
  (thumb ? "?preview=true" : "");
export const pretty = (s: string) =>
  s.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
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
export function locationState() {
  const params = new URLSearchParams(location.hash.slice(1));
  const view = workspaces.find((v) => v === params.get("view")) ?? "Studio";
  return { view, id: params.get("run") };
}
