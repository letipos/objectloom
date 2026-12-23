import { useState, useEffect } from "react";
import { MotionConfig, motion, useReducedMotion } from "motion/react";
import {
  Images,
  ScanLine,
  SlidersHorizontal,
  Sparkles,
  HardDrive,
  ChevronDown,
  PanelLeft,
} from "lucide-react";
import { Gallery } from "./components/Gallery";
import { Studio } from "./components/Studio";
import { Compare } from "./components/Compare";
import { Evidence } from "./components/Evidence";
import { NewGeneration } from "./components/NewGeneration";
import { CreateCollection } from "./components/CreateCollection";
import { Collections } from "./components/Collections";
import { Review } from "./components/Review";
import { Lab } from "./components/Lab";
import { Empty, Photo } from "./components/Common";
import {
  type Capabilities,
  type MainWorkspace,
  type Run,
  type Workspace,
  labWorkspaces,
  mainWorkspaces,
  read,
  isGeneration,
  locationState,
  shortId,
  cover,
} from "./data";

const mainIcons: Record<MainWorkspace, typeof Sparkles> = {
  Create: Sparkles,
  Collections: Images,
  Review: ScanLine,
  Lab: SlidersHorizontal,
};

export default function App() {
  const [all, setAll] = useState<Run[]>([]),
    [loaded, setLoaded] = useState(false),
    [error, setError] = useState(false);
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null);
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
    fetch("/api/v1/capabilities", { signal: c.signal })
      .then((response) => (response.ok ? response.json() : null))
      .then((caps: Capabilities | null) => {
        if (caps) setCapabilities(caps);
      })
      .catch(() => undefined);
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
  const fixtureMode = capabilities ? capabilities.fixture_mode === true : null;
  const runtime = capabilities?.runtime_status ?? null;
  const localBackend = capabilities?.backends.find((b) => b.id === "local");
  const cloudBackend = capabilities?.backends.find((b) => b.id === "cloud");
  const localAvailable =
    runtime?.local_available ?? Boolean(localBackend?.enabled);
  const cloudStatus = runtime?.cloud_status ??
    (cloudBackend?.enabled ? "enabled" : "disabled_by_default");
  const cloudLabel =
    cloudStatus === "enabled"
      ? runtime?.cloud_models_available === false
        ? "cloud enabled · no compatible model"
        : "cloud enabled"
      : cloudStatus === "missing_credentials"
        ? "cloud opt-in · credentials missing"
        : cloudStatus === "no_models"
          ? "cloud enabled · no compatible model"
          : "cloud disabled";
  const runtimeHeader =
    fixtureMode === true
      ? "Fixture mode"
      : fixtureMode === false
        ? localAvailable
          ? "Real local inference"
          : "Real runtime"
        : "Local session";
  const runtimeFooter =
    fixtureMode === true
      ? "Fixture mode · synthetic preview"
      : fixtureMode === false
        ? `${localAvailable ? "Real local inference" : "Local backend unavailable"} · ${cloudLabel}`
        : "Local workspace";
  const runtimeTitle = [
    runtime?.local_reason,
    runtime?.cloud_reason,
    fixtureMode === false
      ? "Cloud availability does not authorize any reference transfer or paid operation."
      : null,
  ]
    .filter(Boolean)
    .join(" ");
  function go(view: Workspace, id = run?.id, collectionId?: string) {
    const params = new URLSearchParams({ view });
    if (view === "Review" || view === "Collections") {
      if (collectionId) params.set("collection", collectionId);
    } else if (
      view !== "New Generation" &&
      view !== "Create" &&
      view !== "Lab" &&
      id
    ) {
      params.set("run", id);
    }
    location.hash = params.toString();
    setRail(false);
  }
  function openMain(view: MainWorkspace) {
    if (view === "Review") {
      go("Review", undefined, loc.collectionId ?? undefined);
    } else {
      go(view);
    }
  }
  function openCollection(id: string) {
    location.hash = new URLSearchParams({
      view: "Collections",
      collection: id,
    }).toString();
    setRail(false);
  }
  async function refreshRuns() {
    try {
      const data = await read<Run[]>("runs", new AbortController().signal);
      setAll(data);
      return data;
    } catch {
      return null;
    }
  }
  async function handleGenerated(runId: string) {
    await refreshRuns();
    go("Studio", runId);
  }
  const view = loc.view;
  const isMain = mainWorkspaces.includes(view as MainWorkspace);
  const mainView: MainWorkspace = isMain
    ? (view as MainWorkspace)
    : "Lab";
  const inLab = labWorkspaces.includes(view as never) || view === "Lab";
  const legacy = run && !isGeneration(run);
  const artifact = run && cover(run);
  return (
    <MotionConfig reducedMotion="user">
      <div className={"app " + (showRail ? "show-rail" : "")}>
        <header className="appbar">
          <div className="wordmark">
            <img src="/field.svg" alt="" width="26" height="26" />
            <b>Objectloom</b>
            <i />
            <span>Studio</span>
          </div>
          <nav aria-label="Workspaces">
            {mainWorkspaces.map((v) => {
              const Icon = mainIcons[v];
              return (
                <button
                  key={v}
                  aria-current={mainView === v ? "page" : undefined}
                  onClick={() => openMain(v)}
                >
                  <Icon size={16} />
                  {v}
                </button>
              );
            })}
          </nav>
          <span className="local-tag" title={runtimeTitle || undefined}>
            <span className="sage-dot" />
            {runtimeHeader}
          </span>
        </header>
        {fixtureMode === true && (
          <div className="fixture-banner" role="status">
            <span className="sage-dot" />
            Fixture mode · synthetic outputs · no model inference or paid API
            calls
          </div>
        )}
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
            {inLab && (
              <div className="lab-bar" aria-label="Lab workspaces">
                <button
                  className={view === "Lab" ? "active" : ""}
                  aria-current={view === "Lab" ? "page" : undefined}
                  onClick={() => go("Lab")}
                >
                  Overview
                </button>
                {labWorkspaces.map((item) => (
                  <button
                    key={item}
                    className={view === item ? "active" : ""}
                    aria-current={view === item ? "page" : undefined}
                    onClick={() => go(item, run?.id)}
                  >
                    {item}
                  </button>
                ))}
              </div>
            )}
            {view !== "Gallery" &&
              view !== "New Generation" &&
              view !== "Create" &&
              view !== "Collections" &&
              view !== "Review" &&
              view !== "Lab" &&
              run && (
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
                    <strong title={run.title}>{run.title}</strong>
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
                          {r.title} · {shortId(r.id)}
                        </option>
                      ))}
                    </select>
                    <ChevronDown size={12} />
                  </label>
                </div>
              )}
            {view === "New Generation" && (
              <div className="project-strip generation-strip">
                <div>
                  <HardDrive size={14} />
                  <span>Local archive</span>
                  <em>/</em>
                  <strong>New generation</strong>
                </div>
                <span className="generation-strip-note">
                  Single-run engineering controls
                </span>
              </div>
            )}
            {view === "Create" ? (
              <CreateCollection
                openCollection={openCollection}
                onRunsChanged={refreshRuns}
              />
            ) : view === "Collections" ? (
              <Collections
                selectedId={loc.collectionId}
                mode="collections"
                fixtureMode={fixtureMode === true}
                openCollection={openCollection}
                go={go}
                onRunsChanged={refreshRuns}
              />
            ) : view === "Review" ? (
              <Review
                selectedId={loc.collectionId}
                fixtureMode={fixtureMode === true}
                go={go}
                onRunsChanged={refreshRuns}
              />
            ) : view === "Lab" ? (
              <Lab go={go} />
            ) : view === "Gallery" ? (
              <Gallery runs={all} select={(r) => go("Studio", r.id)} />
            ) : view === "New Generation" ? (
              <NewGeneration go={go} onGenerated={handleGenerated} />
            ) : !run ? (
              <Empty title="Same object. Infinite contexts.">
                Open a workspace from Lab or create a collection.
              </Empty>
            ) : view === "Evidence" ? (
              <Evidence key={run.id} run={run} onRunsChanged={refreshRuns} />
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
          <span title={runtimeTitle || undefined} data-testid="runtime-status">
            <span className="sage-dot" /> {runtimeFooter}
          </span>
          <span>Same object. Infinite contexts.</span>
        </footer>
      </div>
    </MotionConfig>
  );
}
