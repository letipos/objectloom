import { useState, useEffect } from "react";
import { MotionConfig, motion, useReducedMotion } from "motion/react";
import {
  Aperture,
  Columns2,
  Grid2X2,
  ScanLine,
  HardDrive,
  ChevronDown,
  PanelLeft,
} from "lucide-react";
import { Gallery } from "./components/Gallery";
import { Studio } from "./components/Studio";
import { Compare } from "./components/Compare";
import { Evidence } from "./components/Evidence";
import { Empty, Photo } from "./components/Common";
import {
  type Run,
  type Workspace,
  workspaces,
  read,
  isGeneration,
  locationState,
  shortId,
  engineLabel,
  cover,
} from "./data";
const icons = [Aperture, Columns2, Grid2X2, ScanLine];

export default function App() {
  const [all, setAll] = useState<Run[]>([]),
    [loaded, setLoaded] = useState(false),
    [error, setError] = useState(false);
  const [loc, setLoc] = useState(locationState),
    [showRail, setRail] = useState(false);
  const reduce = useReducedMotion();
  useEffect(() => {
    const c = new AbortController();
    read<Run[]>("runs", c.signal)
      .then((data) => {
        setAll(data);
        setLoaded(true);
      })
      .catch(() => {
        if (!c.signal.aborted) setError(true);
      });
    const onHash = () => {
      setLoc(locationState());
      setRail(false);
    };
    window.addEventListener("hashchange", onHash);
    return () => {
      c.abort();
      window.removeEventListener("hashchange", onHash);
    };
  }, []);
  const runs = all.filter(isGeneration);
  const run =
    all.find((r) => r.id === loc.id) ??
    runs.find(
      (r) => r.kind === "creative" && r.backend === "cloud" && r.reference_name,
    ) ??
    runs[0];
  function go(view: Workspace, id = run?.id) {
    const params = new URLSearchParams({ view });
    if (id) params.set("run", id);
    location.hash = params.toString();
    setRail(false);
  }
  const view = loc.view;
  const legacy = run && !isGeneration(run);
  const artifact = run && cover(run);
  return (
    <MotionConfig reducedMotion="user">
      <div className={"app " + (showRail ? "show-rail" : "")}>
        <header className="appbar">
          <div className="wordmark">
            <img src="/loom.svg" alt="" />
            <b>Objectloom</b>
            <i />
            <span>Studio</span>
          </div>
          <nav aria-label="Workspaces">
            {workspaces.map((v, i) => {
              const Icon = icons[i];
              return (
                <button
                  key={v}
                  aria-current={view === v ? "page" : undefined}
                  onClick={() => go(v)}
                >
                  <Icon size={16} />
                  {v}
                </button>
              );
            })}
          </nav>
          <span className="local-tag">
            <span className="sage-dot" />
            Local session
          </span>
        </header>
        {error ? (
          <Empty title="Archive unavailable">
            <button onClick={() => location.reload()}>Reconnect</button>
          </Empty>
        ) : !loaded ? (
          <Empty title="Opening the local archive…" />
        ) : (
          <motion.div
            className="work-area"
            key={view}
            initial={reduce ? false : { opacity: 0.86 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.14 }}
          >
            {view !== "Gallery" && run && (
              <div className="project-strip">
                <div>
                  {view === "Studio" && !legacy && (
                    <button
                      className="mobile-rail icon-btn"
                      aria-label="Toggle source rail"
                      onClick={() => setRail(!showRail)}
                    >
                      <PanelLeft size={16} />
                    </button>
                  )}
                  <HardDrive size={14} />
                  <span>Local archive</span>
                  <em>/</em>
                  <strong>{run.reference_name ?? run.title}</strong>
                </div>
                <label className="run-picker">
                  <span>Selected run</span>
                  <select
                    aria-label="Selected run"
                    value={run.id}
                    onChange={(e) => go(view, e.target.value)}
                  >
                    {(legacy ? [run, ...runs] : runs).map((r) => (
                      <option key={r.id} value={r.id}>
                        {engineLabel(r)} · {shortId(r.id)}
                      </option>
                    ))}
                  </select>
                  <ChevronDown size={12} />
                </label>
              </div>
            )}
            {view === "Gallery" ? (
              <Gallery runs={all} select={(r) => go("Studio", r.id)} />
            ) : !run ? (
              <Empty title="Same object. Infinite contexts.">
                Open Studio from a project with historical runs to inspect its
                images.
              </Empty>
            ) : view === "Evidence" ? (
              <Evidence key={run.id} run={run} />
            ) : view === "Compare" ? (
              <Compare key={run.id} run={run} />
            ) : legacy ? (
              <main className="legacy">
                <h1>{run.title}</h1>
                {artifact ? (
                  <Photo
                    id={run.id}
                    role={artifact.key}
                    alt="Historical notebook preview"
                  />
                ) : (
                  <Empty title="No preview recorded" />
                )}
                <p>Historical record · Technical state {run.status}</p>
              </main>
            ) : (
              <Studio key={run.id} run={run} runs={runs} go={go} />
            )}
          </motion.div>
        )}
        <footer className="statusbar">
          <span>
            <span className="sage-dot" /> Read-only workspace
          </span>
          <span>Same object. Infinite contexts.</span>
        </footer>
      </div>
    </MotionConfig>
  );
}
