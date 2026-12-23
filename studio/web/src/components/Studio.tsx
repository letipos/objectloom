import { useState } from "react";
import {
  ArrowUpRight,
  Aperture,
  ChevronRight,
  Columns2,
  Film,
  Focus,
  FolderOpen,
  Layers3,
  PanelRight,
  Plus,
  ScanLine,
  SlidersHorizontal,
  Image as ImageIcon,
} from "lucide-react";
import { Photo, Row, Section, Thumb, Empty } from "./Common";
import { Viewport, ZoomBar, middle } from "./Viewport";
import {
  cover,
  engineLabel,
  pretty,
  quantizationLabel,
  reference,
  shortId,
  time,
  type Run,
  type Workspace,
} from "../data";

type Props = { run: Run; runs: Run[]; go: (v: Workspace, id?: string) => void };
export function Studio({ run, runs, go }: Props) {
  const ref = reference(run);
  const [key, setKey] = useState(cover(run)?.key ?? "");
  const art = run.artifacts?.find((a) => a.key === key);
  const [zoom, setZoom] = useState(0),
    [center, setCenter] = useState(middle);
  const [inspector, setInspector] = useState(false);
  const selectArt = (k: string) => {
    setKey(k);
    setZoom(0);
    setCenter(middle);
  };
  return (
    <div className={"studio-grid " + (inspector ? "with-inspector" : "")}>
      <aside className="source-rail">
        <div className="rail-heading">
          <span>
            <Layers3 /> Sources
          </span>
          <span className="counter">
            {String(
              run.artifacts?.filter((a) => a.key.startsWith("reference"))
                .length ?? 0,
            ).padStart(2, "0")}
          </span>
        </div>
        {(run.artifacts ?? [])
          .filter((a) => a.key.startsWith("reference"))
          .map((a) => (
            <button
              key={a.key}
              className={"reference-tile " + (key === a.key ? "selected" : "")}
              onClick={() => selectArt(a.key)}
            >
              <Photo id={run.id} role={a.key} thumb alt="Source photograph" />
              <div>
                <strong>
                  {a === ref
                    ? (run.reference_name ?? pretty(a.key))
                    : pretty(a.key)}
                </strong>
                <small>
                  {a.width} × {a.height}
                </small>
              </div>
            </button>
          ))}
        {!ref && <p className="inset-note">No reference recorded.</p>}
        <div className="rail-heading history">
          <span>
            <Film /> Run archive
          </span>
          <span className="counter">
            {String(runs.length).padStart(2, "0")}
          </span>
        </div>
        <div className="history-list">
          {runs.map((r) => (
            <button
              className={"history-item " + (run.id === r.id ? "selected" : "")}
              aria-current={run.id === r.id ? "true" : undefined}
              key={r.id}
              title={r.title}
              onClick={() => go("Studio", r.id)}
            >
              <span className="thumb">
                <Thumb run={r} />
              </span>
              <span className="item-text">
                <strong>{r.title}</strong>
                <small>
                  {engineLabel(r)} <i>·</i> {time(r)}
                </small>
              </span>
            </button>
          ))}
        </div>
        <button className="rail-footer" onClick={() => go("Gallery")}>
          <FolderOpen size={15} /> Open gallery <ArrowUpRight size={14} />
        </button>
      </aside>
      <main className="central">
        <div className="view-heading">
          <div>
            <div className="context">
              <span className="sage-dot" />
              {pretty(run.kind)} <span>/</span>{" "}
              {engineLabel(run) === pretty(run.kind)
                ? "Composition"
                : engineLabel(run)}
            </div>
            <h1>{run.title}</h1>
          </div>
          <button
            className="mobile-inspector icon-btn"
            aria-label="Toggle inspector"
            onClick={() => setInspector(!inspector)}
          >
            <PanelRight size={17} />
          </button>
        </div>
        <div className="canvas-toolbar">
          <span className="tool-label">
            <Focus size={15} /> Image viewer
          </span>
          <select
            aria-label="Viewed artifact"
            value={key}
            onChange={(e) => selectArt(e.target.value)}
          >
            {run.artifacts?.map((a) => (
              <option key={a.key} value={a.key}>
                {pretty(a.key)}
              </option>
            ))}
          </select>
        </div>
        {art ? (
          <Viewport
            id={run.id}
            art={art}
            label={pretty(art.key)}
            zoom={zoom}
            center={center}
            onCenter={setCenter}
          />
        ) : (
          <Empty title="Image missing">
            This run has no viewable artifact recorded for the selected role.
          </Empty>
        )}
        <div className="canvas-footer">
          <span>
            <ImageIcon size={14} />
            {art ? art.width + " × " + art.height + " px" : "—"}
          </span>
          <ZoomBar zoom={zoom} setZoom={setZoom} />
        </div>
      </main>
      <aside className="inspector">
        <div className="rail-heading">
          <span>
            <SlidersHorizontal /> Inspector
          </span>
          <button
            className="mobile-inspector icon-btn"
            aria-label="Close inspector"
            onClick={() => setInspector(false)}
          >
            ×
          </button>
        </div>
        <Section name="Engine mode">
          <div className="mode-display">
            <Aperture size={20} />
            <div>
              <strong>{pretty(run.kind)}</strong>
              <small>
                {run.kind === "creative"
                  ? ref
                    ? "Reference-guided editing"
                    : "Text to image"
                  : run.kind === "hybrid"
                    ? "Scene composition"
                    : "Pixel-preserving composition"}
              </small>
            </div>
          </div>
        </Section>
        <Section name="Run parameters">
          {run.composition_backend ? (
            <Row label="Composition backend">{run.composition_backend}</Row>
          ) : (
            <Row label="Backend">
              {run.backend
                ? engineLabel(run)
                : run.kind === "creative"
                  ? "Unavailable"
                  : "Local CPU"}
            </Row>
          )}
          {run.scene_backend && (
            <Row label="Scene backend">{run.scene_backend}</Row>
          )}
          {run.model && (
            <Row label="Model">
              <span title={run.model}>
                {run.model.split("/").pop()?.replace("-mflux", "")}
              </span>
            </Row>
          )}
          {run.quantization && (
            <Row label="Quantization">
              {quantizationLabel(run.quantization)}
            </Row>
          )}
          {run.steps != null && <Row label="Steps">{run.steps}</Row>}
          {run.seed != null && <Row label="Seed">{run.seed}</Row>}
          {run.model === "flux-3.1-image" && (
            <Row label="Controls">
              None (no seed, steps or guidance sent)
            </Row>
          )}
          {run.background && (
            <Row label="Background">{pretty(run.background)}</Row>
          )}
          {run.background_origin_run_id && (
            <Row label="Background origin">
              {runs.some((r) => r.id === run.background_origin_run_id) ? (
                <button
                  className="inline-link"
                  onClick={() =>
                    go("Studio", run.background_origin_run_id || undefined)
                  }
                >
                  <code>{shortId(run.background_origin_run_id)}</code>
                </button>
              ) : (
                <code>{shortId(run.background_origin_run_id)}</code>
              )}
            </Row>
          )}
          {run.background_run_id && (
            <Row label="Background run">
              <button
                className="inline-link"
                onClick={() => go("Studio", run.background_run_id || undefined)}
              >
                <code>{shortId(run.background_run_id)}</code>
              </button>
            </Row>
          )}
          {run.shadow != null && (
            <Row label="Contact shadow">
              {run.shadow ? "Enabled" : "Disabled"}
            </Row>
          )}
          {(run.cost_status || run.cost_usd != null) && (
            <Row label="Cost">
              {run.cost_status ? pretty(run.cost_status) + " · " : ""}
              {run.provider_credits != null
                ? `${run.provider_credits} credits · `
                : ""}
              {run.cost_usd != null
                ? `USD ${run.cost_usd.toFixed(4)}`
                : "—"}
            </Row>
          )}
          {run.provider_request_id && (
            <Row label="Provider request">
              <code
                title={run.provider_request_id}
                style={{ overflowWrap: "anywhere" }}
              >
                {run.provider_request_id}
              </code>
            </Row>
          )}
          {run.opaque_coverage_of_image != null && (
            <Row label="Opaque coverage · whole image">
              {(run.opaque_coverage_of_image * 100).toFixed(1)}%
            </Row>
          )}
          {run.opaque_coverage_of_nontransparent_mask != null && (
            <Row label="Opaque coverage · nontransparent mask">
              {(run.opaque_coverage_of_nontransparent_mask * 100).toFixed(1)}%
            </Row>
          )}
          <Row label="Elapsed">
            {run.seconds != null
              ? run.seconds.toFixed(2) + " s"
              : "Unavailable"}
          </Row>
        </Section>
        {run.prompt && (
          <Section name="Creative brief">
            <p className="prompt">{run.prompt}</p>
          </Section>
        )}
        <Section name="Provenance">
          <Row label="Run ID">
            <code>{shortId(run.id)}</code>
          </Row>
          <Row label="Technical state">{pretty(run.status)}</Row>
          <div className="studio-actions">
            <button className="text-action" onClick={() => go("Compare")}>
              <Columns2 size={14} /> Compare with reference
              <ChevronRight size={14} />
            </button>
            <button className="text-action" onClick={() => go("Evidence")}>
              <ScanLine size={14} /> Inspect evidence
              <ChevronRight size={14} />
            </button>
          </div>
        </Section>
        <div className="generate">
          <button onClick={() => go("New Generation")}>
            <Plus size={14} /> New generation
          </button>
          <small>Configure a new run without changing this record</small>
        </div>
      </aside>
    </div>
  );
}
