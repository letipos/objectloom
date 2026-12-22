import { useEffect, useRef, useState } from "react";
import { Crosshair, Scan, ZoomIn } from "lucide-react";
import type { Artifact } from "../data";
import { Photo } from "./Common";

export type Center = { x: number; y: number };
export const middle = { x: 0.5, y: 0.5 };
export function ZoomBar({
  zoom,
  setZoom,
}: {
  zoom: number;
  setZoom: (z: number) => void;
}) {
  return (
    <div className="zoom">
      <ZoomIn size={14} />
      {[0, 1, 2].map((z) => (
        <button key={z} aria-pressed={zoom === z} onClick={() => setZoom(z)}>
          {z === 0 ? (
            <>
              <Scan size={12} /> Fit
            </>
          ) : (
            z * 100 + "%"
          )}
        </button>
      ))}
    </div>
  );
}
export function Viewport({
  id,
  art,
  label,
  zoom,
  center,
  onCenter,
  wipe,
  src,
}: {
  id: string;
  art: Artifact;
  label: string;
  zoom: number;
  center: Center;
  onCenter: (c: Center) => void;
  wipe?: { key: string; position: number };
  src?: string;
}) {
  const area = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number; center: Center } | null>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  useEffect(() => {
    const el = area.current;
    if (!el) return;
    const obs = new ResizeObserver(([entry]) =>
      setSize({ w: entry.contentRect.width, h: entry.contentRect.height }),
    );
    obs.observe(el);
    return () => obs.disconnect();
  }, []);
  const fit = Math.min(
    Math.max(1, size.w - 48) / art.width,
    Math.max(1, size.h - 38) / art.height,
    1,
  );
  const scale = zoom || fit;
  const w = art.width * scale,
    h = art.height * scale;
  const limit = (v: number) => Math.max(0, Math.min(1, v));
  const dx = Math.max(0, w - size.w),
    dy = Math.max(0, h - size.h);
  return (
    <div
      ref={area}
      className={"viewport " + (zoom ? "can-pan" : "")}
      tabIndex={0}
      aria-label={label + " image viewport"}
      onPointerDown={(e) => {
        if (zoom) {
          e.currentTarget.setPointerCapture(e.pointerId);
          drag.current = { x: e.clientX, y: e.clientY, center };
        }
      }}
      onPointerUp={() => {
        drag.current = null;
      }}
      onPointerCancel={() => {
        drag.current = null;
      }}
      onPointerMove={(e) => {
        const d = drag.current;
        if (d)
          onCenter({
            x: dx ? limit(d.center.x - (e.clientX - d.x) / dx) : center.x,
            y: dy ? limit(d.center.y - (e.clientY - d.y) / dy) : center.y,
          });
      }}
      onKeyDown={(e) => {
        if (
          zoom &&
          ["ArrowDown", "ArrowUp", "ArrowLeft", "ArrowRight"].includes(e.key)
        ) {
          e.preventDefault();
          onCenter({
            x: limit(
              center.x +
                (e.key === "ArrowRight"
                  ? 0.05
                  : e.key === "ArrowLeft"
                    ? -0.05
                    : 0),
            ),
            y: limit(
              center.y +
                (e.key === "ArrowDown"
                  ? 0.05
                  : e.key === "ArrowUp"
                    ? -0.05
                    : 0),
            ),
          });
        }
      }}
    >
      {size.w > 0 && (
        <div
          className="image-plane"
          style={{
            width: w,
            height: h,
            left: w > size.w ? -center.x * dx : (size.w - w) / 2,
            top: h > size.h ? -center.y * dy : (size.h - h) / 2,
          }}
        >
          {src ? (
            <img
              className="photo-img"
              src={src}
              alt={label}
              draggable={false}
            />
          ) : (
            <Photo id={id} role={art.key} alt={label} />
          )}
          {wipe && (
            <div
              className="wipe-layer"
              style={{
                clipPath: "inset(0 " + (100 - wipe.position) + "% 0 0)",
              }}
            >
              <Photo id={id} role={wipe.key} alt="Reference under wipe" />
            </div>
          )}
          {wipe && (
            <div className="wipe-line" style={{ left: wipe.position + "%" }}>
              <Crosshair size={16} />
            </div>
          )}
        </div>
      )}
    </div>
  );
}
