import {
  Aperture,
  Columns2,
  Grid2X2,
  ScanLine,
  SlidersHorizontal,
} from "lucide-react";
import type { LabWorkspace, Workspace } from "../data";

const TOOLS: {
  id: LabWorkspace;
  title: string;
  note: string;
  icon: typeof Aperture;
}[] = [
  {
    id: "Studio",
    title: "Studio",
    note: "Inspect runs, artifacts and run parameters.",
    icon: Aperture,
  },
  {
    id: "New Generation",
    title: "New Generation",
    note: "Single-run engine workspace with all technical controls.",
    icon: SlidersHorizontal,
  },
  {
    id: "Compare",
    title: "Compare",
    note: "Side-by-side and aligned reference comparison.",
    icon: Columns2,
  },
  {
    id: "Gallery",
    title: "Gallery",
    note: "Browse the local run archive.",
    icon: Grid2X2,
  },
  {
    id: "Evidence",
    title: "Evidence",
    note: "Annotations, preservation checks and M4 human review records.",
    icon: ScanLine,
  },
];

export function Lab({
  go,
}: {
  go: (v: Workspace, id?: string) => void;
}) {
  return (
    <main className="lab-page">
      <div className="lab-head">
        <div>
          <div className="context">Advanced engineering workspaces</div>
          <h1>Lab</h1>
        </div>
      </div>
      <div className="lab-grid">
        {TOOLS.map((tool) => {
          const Icon = tool.icon;
          return (
            <button
              key={tool.id}
              className="lab-card"
              aria-label={tool.title}
              onClick={() => go(tool.id)}
            >
              <span className="lab-card-icon">
                <Icon size={18} />
              </span>
              <strong>{tool.title}</strong>
              <span>{tool.note}</span>
            </button>
          );
        })}
      </div>
    </main>
  );
}
