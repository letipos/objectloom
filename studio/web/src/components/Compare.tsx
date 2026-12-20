import { useState } from "react";
import { Columns2, SplitSquareHorizontal, Link2, Unlink } from "lucide-react";
import { engineLabel, reference, picture, type Run } from "../data";
import { Empty } from "./Common";
import { Viewport, ZoomBar, middle } from "./Viewport";
import { Slider } from "./ui/Slider";

export function Compare({ run }: { run: Run }) {
  const before = reference(run),
    after = picture(run, "output");
  const [zoom, setZoom] = useState(0),
    [center, setCenter] = useState(middle);
  const [wipe, setWipe] = useState(false),
    [position, setPosition] = useState(50);
  const [paired, setPaired] = useState(true),
    [second, setSecond] = useState(middle);
  const aligned =
    before &&
    after &&
    before.width === after.width &&
    before.height === after.height &&
    ["hybrid", "fidelity"].includes(run.kind);
  return (
    <main className="full-page compare-page">
      <div className="page-heading">
        <div>
          <div className="context">
            {run.title} / {engineLabel(run)}
          </div>
          <h1>Compare</h1>
        </div>
        <div className="segmented">
          <button aria-pressed={!wipe} onClick={() => setWipe(false)}>
            <Columns2 />
            Side by side
          </button>
          <button
            aria-pressed={wipe}
            disabled={!aligned}
            title={
              aligned
                ? "Compare aligned pixels"
                : "Wipe requires aligned composite frames"
            }
            onClick={() => setWipe(true)}
          >
            <SplitSquareHorizontal />
            Wipe
          </button>
        </div>
      </div>
      {!before || !after ? (
        <Empty
          title={
            !before && !after
              ? "Reference and output images missing"
              : !before
                ? "Reference image missing"
                : "Output image missing"
          }
        >
          {!before && !after
            ? "This record has neither a reference artifact nor an output artifact."
            : !before
              ? "This record has an output artifact but no reference artifact to compare with."
              : "This record has a reference artifact but no output artifact to compare."}
        </Empty>
      ) : (
        <>
          <div className={"compare-frames " + (wipe ? "single" : "")}>
            {!wipe && (
              <div className="compare-frame">
                <div className="frame-heading">
                  <span className="frame-letter">A</span>
                  <strong>Reference</strong>
                  <small>
                    {before.width} × {before.height}
                  </small>
                </div>
                <Viewport
                  id={run.id}
                  art={before}
                  label="Reference"
                  zoom={zoom}
                  center={center}
                  onCenter={setCenter}
                />
              </div>
            )}
            <div className="compare-frame">
              <div className="frame-heading">
                <span className="frame-letter">{wipe ? "A/B" : "B"}</span>
                <strong>{wipe ? "Reference / Output" : "Output"}</strong>
                <small>
                  {after.width} × {after.height}
                </small>
              </div>
              <Viewport
                id={run.id}
                art={after}
                label="Output"
                zoom={zoom}
                center={paired || wipe ? center : second}
                onCenter={paired || wipe ? setCenter : setSecond}
                wipe={wipe ? { key: before.key, position } : undefined}
              />
            </div>
          </div>
          <div className="compare-foot">
            {wipe ? (
              <div className="wipe-tool">
                Split{" "}
                <Slider
                  label="Wipe position"
                  value={position}
                  onChange={setPosition}
                />
                <code>{position}%</code>
              </div>
            ) : (
              <button
                className="link-toggle"
                aria-pressed={paired}
                onClick={() => {
                  setSecond(center);
                  setPaired(!paired);
                }}
              >
                {paired ? <Link2 size={15} /> : <Unlink size={15} />}{" "}
                {paired ? "Pan linked" : "Pan independent"}
              </button>
            )}
            <ZoomBar zoom={zoom} setZoom={setZoom} />
          </div>
        </>
      )}
    </main>
  );
}
