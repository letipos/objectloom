import { useState, useEffect } from "react";
import {
  Fingerprint,
  ScanLine,
  Layers2,
  UserRound,
  ShieldCheck,
  CircleDashed,
} from "lucide-react";
import {
  type Evidence as Record,
  type Run,
  read,
  pretty,
  shortId,
} from "../data";
import { Empty, Photo, Row, Section } from "./Common";

export function Evidence({ run }: { run: Run }) {
  const [records, setRecords] = useState<Record[] | null>(null),
    [error, setError] = useState(false),
    [index, setIndex] = useState(0);
  useEffect(() => {
    const c = new AbortController();
    read<Record[]>(
      "runs/" + encodeURIComponent(run.id) + "/evaluations",
      c.signal,
    )
      .then(setRecords)
      .catch(() => {
        if (!c.signal.aborted) setError(true);
      });
    return () => c.abort();
  }, [run.id]);
  const ev = records?.[index];
  const [overlay, setOverlay] = useState("");
  const metrics = ev?.metrics ?? [];
  const shared = metrics.filter((m) =>
    ["shared_mask_control", "verified_engine_artifact"].includes(m.status),
  );
  const exploratory = metrics.filter((m) => !shared.includes(m));
  const displayName = (k: string) =>
    k
      .replace("delta_e00_", "ΔE₀₀ · ")
      .replace("texture_grad_rms_", "Texture RMS · ")
      .replaceAll("_", " ");
  return (
    <main className="full-page evidence-page">
      <div className="page-heading">
        <div>
          <div className="context">Run {shortId(run.id)}</div>
          <h1>Evidence</h1>
        </div>
        {!!records?.length && (
          <label className="record-picker">
            Evaluation{" "}
            <select
              value={index}
              onChange={(e) => {
                setIndex(Number(e.target.value));
                setOverlay("");
              }}
            >
              {records.map((r, i) => (
                <option key={r.id} value={i}>
                  {shortId(r.id)}
                  {i === 0 ? " · Latest" : ""}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      {error ? (
        <Empty title="Evidence unavailable">
          The local evaluation archive could not be read.
        </Empty>
      ) : !records ? (
        <Empty title="Reading evaluation records…" />
      ) : !ev ? (
        <Empty title="No evaluation recorded">
          Human review and preservation evidence are unavailable for this run.
        </Empty>
      ) : (
        <div className="evidence-grid">
          <div className="measurements">
            <div className="evidence-row">
              <div className="e-icon">
                <ScanLine />
              </div>
              <div>
                <h2>Opaque RGB preservation</h2>
                <p>
                  {ev.preservation === "verified"
                    ? "Saved composite verified against its normalized reference and effective mask."
                    : ev.preservation === "failed"
                      ? "The recorded preservation check failed."
                      : "No verified pixel invariant for this evaluation."}
                </p>
                {ev.preservation !== "unavailable" && (
                  <div className="values">
                    <div>
                      <strong>{ev.opaque_pixels?.toLocaleString()}</strong>
                      <small>Opaque pixels</small>
                    </div>
                    <div>
                      <strong>{ev.mismatches?.toLocaleString()}</strong>
                      <small>RGB mismatches</small>
                    </div>
                  </div>
                )}
              </div>
              <span
                className={
                  "state " + (ev.preservation === "verified" ? "good" : "")
                }
              >
                {pretty(ev.preservation)}
              </span>
            </div>
            <div className="evidence-row">
              <div className="e-icon">
                <Layers2 />
              </div>
              <div>
                <h2>Shared-mask consistency</h2>
                <p>
                  {shared.length
                    ? "Geometry uses the same engine mask for both images."
                    : "No shared-mask control recorded."}
                </p>
                {shared.length > 0 && (
                  <div className="metric-short">
                    Frame IoU{" "}
                    <code>
                      {ev.binding === "matched"
                        ? (shared
                            .find((m) => m.name === "frame_iou")
                            ?.value?.toFixed(4) ?? "Unavailable")
                        : "Unavailable"}
                    </code>
                  </div>
                )}
              </div>
              <span className="state">
                {shared.length ? "Control" : "Unavailable"}
              </span>
            </div>
            <div className="evidence-row wide">
              <div className="e-icon">
                <Fingerprint />
              </div>
              <div>
                <h2>Exploratory measurements</h2>
                <p>
                  {ev.annotations === "missing"
                    ? "Historical values with unbound annotations."
                    : "Apparent color, texture and geometric similarity."}
                </p>
                <table className="metrics">
                  <thead>
                    <tr>
                      <th>Measurement</th>
                      <th>Value</th>
                      <th>Annotation</th>
                    </tr>
                  </thead>
                  <tbody>
                    {exploratory.map((m) => (
                      <tr key={m.name}>
                        <td
                          title={[m.method, m.limitation]
                            .filter(Boolean)
                            .join(" · ")}
                        >
                          {displayName(m.name)}
                        </td>
                        <td>
                          {ev.binding !== "matched" ||
                          ev.annotations === "mismatch" ||
                          m.value == null
                            ? "Unavailable"
                            : m.value.toFixed(4)}
                        </td>
                        <td>{pretty(m.status)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {!exploratory.length && <p>No measurements recorded.</p>}
              </div>
            </div>
          </div>
          <aside className="evidence-aside">
            <Section name="Human assessment">
              <div className="review-title">
                <UserRound size={18} />
                {ev.review === "unreviewed"
                  ? "Not reviewed"
                  : pretty(ev.review)}
              </div>
              <p>
                {ev.reviewer
                  ? "Reviewer · " + ev.reviewer
                  : "No candidate-bound human decision recorded."}
              </p>
              {ev.reason && <p>{ev.reason}</p>}
            </Section>
            <Section name="Evaluation provenance">
              <Row label="Image binding">{pretty(ev.binding)}</Row>
              <Row label="Annotation binding">{pretty(ev.annotations)}</Row>
              <Row label="Patches">{pretty(ev.patches)}</Row>
              <Row label="Candidate SHA-256">
                <code title={ev.candidate_hash ?? ""}>
                  {ev.candidate_hash?.slice(0, 10) ?? "Unavailable"}
                </code>
              </Row>
              {ev.definition && (
                <details>
                  <summary>
                    <ShieldCheck size={14} /> Recorded definition
                  </summary>
                  <p>{ev.definition}</p>
                  <p>Current engine criterion: effective alpha = 255.</p>
                </details>
              )}
            </Section>
            <Section name="Diagnostic overlays">
              {ev.overlays.length ? (
                <>
                  <select
                    aria-label="Diagnostic overlay"
                    value={overlay || ev.overlays[0]}
                    onChange={(e) => setOverlay(e.target.value)}
                  >
                    {ev.overlays.map((o) => (
                      <option key={o} value={o}>
                        {pretty(o.replace("diagnostic_overlay_", ""))}
                      </option>
                    ))}
                  </select>
                  <Photo
                    className="overlay-photo"
                    id={ev.id}
                    role={overlay || ev.overlays[0]}
                    thumb
                    alt="Recorded diagnostic overlay"
                  />
                </>
              ) : (
                <p>
                  <CircleDashed size={14} /> Unavailable
                </p>
              )}
            </Section>
          </aside>
        </div>
      )}
    </main>
  );
}
