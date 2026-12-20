import { useEffect, useRef, useState } from "react";
import type { PointerEvent as ReactPointerEvent } from "react";
import { Photo } from "./Common";
import type { Center } from "./Viewport";

export type Point = [number, number];
export type Box = [number, number, number, number];
export type PolygonShape = { outer: Point[]; holes: Point[][] };
export type DrawingTool =
  | { kind: "outer" | "hole"; side: "reference" | "candidate" }
  | { kind: "patch"; side: "reference" | "candidate"; name: string }
  | null;

type Props = {
  side: "reference" | "candidate";
  id: string;
  role: string;
  alt: string;
  width: number;
  height: number;
  zoom: number;
  center: Center;
  onCenter: (c: Center) => void;
  polygon: PolygonShape | null;
  patches: { name: string; box: Box }[];
  tool: DrawingTool;
  editable: boolean;
  status: "draft" | "approved";
  drawingPoints?: Point[];
  onAddPoint?: (side: "reference" | "candidate", point: Point) => void;
  onPatchComplete?: (
    side: "reference" | "candidate",
    box: Box,
  ) => void;
  onVertexMove?: (
    side: "reference" | "candidate",
    which: "outer" | "hole",
    holeIndex: number,
    vertexIndex: number,
    point: Point,
  ) => void;
};

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

function pathFor(points: Point[]) {
  if (!points.length) return "";
  return (
    "M " +
    points.map(([x, y]) => `${x} ${y}`).join(" L ") +
    (points.length >= 3 ? " Z" : "")
  );
}

export function AnnotationViewport({
  side,
  id,
  role,
  alt,
  width,
  height,
  zoom,
  center,
  onCenter,
  polygon,
  patches,
  tool,
  editable,
  status,
  drawingPoints = [],
  onAddPoint,
  onPatchComplete,
  onVertexMove,
}: Props) {
  const area = useRef<HTMLDivElement>(null);
  const plane = useRef<HTMLDivElement>(null);
  const pan = useRef<{ x: number; y: number; center: Center } | null>(null);
  const vertexDrag = useRef<{
    which: "outer" | "hole";
    holeIndex: number;
    vertexIndex: number;
  } | null>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [boxDrag, setBoxDrag] = useState<{
    start: Point;
    current: Point;
  } | null>(null);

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
    Math.max(1, size.w - 32) / width,
    Math.max(1, size.h - 26) / height,
    1,
  );
  const scale = zoom || fit;
  const w = width * scale;
  const h = height * scale;
  const limit = clamp01;
  const dx = Math.max(0, w - size.w);
  const dy = Math.max(0, h - size.h);
  const canPan = dx > 0 || dy > 0;
  const activeHere = editable && tool && tool.side === side;
  const polygonTool =
    activeHere && (tool.kind === "outer" || tool.kind === "hole");
  const patchTool = activeHere && tool.kind === "patch";

  const normalize = (clientX: number, clientY: number): Point => {
    const rect = plane.current?.getBoundingClientRect();
    if (!rect || rect.width <= 0 || rect.height <= 0) return [0, 0];
    return [
      clamp01((clientX - rect.left) / rect.width),
      clamp01((clientY - rect.top) / rect.height),
    ];
  };

  const onPointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (event.button !== 0) return;
    if (polygonTool) {
      event.preventDefault();
      onAddPoint?.(side, normalize(event.clientX, event.clientY));
      return;
    }
    if (patchTool) {
      event.preventDefault();
      event.currentTarget.setPointerCapture(event.pointerId);
      const p = normalize(event.clientX, event.clientY);
      setBoxDrag({ start: p, current: p });
      return;
    }
    if (canPan) {
      event.currentTarget.setPointerCapture(event.pointerId);
      pan.current = {
        x: event.clientX,
        y: event.clientY,
        center,
      };
    }
  };

  const onPointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (boxDrag) {
      setBoxDrag({
        start: boxDrag.start,
        current: normalize(event.clientX, event.clientY),
      });
      return;
    }
    const p = pan.current;
    if (p) {
      onCenter({
        x: dx ? limit(p.center.x - (event.clientX - p.x) / dx) : center.x,
        y: dy ? limit(p.center.y - (event.clientY - p.y) / dy) : center.y,
      });
    }
  };

  const finishBox = (event?: ReactPointerEvent<HTMLDivElement>) => {
    if (boxDrag) {
      const end = event
        ? normalize(event.clientX, event.clientY)
        : boxDrag.current;
      const x0 = Math.min(boxDrag.start[0], end[0]);
      const y0 = Math.min(boxDrag.start[1], end[1]);
      const x1 = Math.max(boxDrag.start[0], end[0]);
      const y1 = Math.max(boxDrag.start[1], end[1]);
      setBoxDrag(null);
      if (x1 - x0 > 0.002 && y1 - y0 > 0.002) {
        onPatchComplete?.(side, [x0, y0, x1, y1]);
      }
      return;
    }
    pan.current = null;
  };

  const outerPath = polygon ? pathFor(polygon.outer) : "";
  const combinedPath = polygon
    ? [pathFor(polygon.outer), ...polygon.holes.map(pathFor)].join(" ")
    : "";
  const boxPreview = boxDrag
    ? ([
        Math.min(boxDrag.start[0], boxDrag.current[0]),
        Math.min(boxDrag.start[1], boxDrag.current[1]),
        Math.max(boxDrag.start[0], boxDrag.current[0]),
        Math.max(boxDrag.start[1], boxDrag.current[1]),
      ] as Box)
    : null;

  return (
    <div
      ref={area}
      className={
        "viewport annotation-viewport " + (canPan && !activeHere ? "can-pan" : "")
      }
      data-side={side}
      tabIndex={0}
      aria-label={`${side} annotation viewport`}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={finishBox}
      onPointerCancel={() => {
        setBoxDrag(null);
        pan.current = null;
      }}
    >
      {size.w > 0 && (
        <div
          ref={plane}
          className="image-plane annotation-plane"
          data-side={side}
          data-width={width}
          data-height={height}
          style={{
            width: w,
            height: h,
            left: w > size.w ? -center.x * dx : (size.w - w) / 2,
            top: h > size.h ? -center.y * dy : (size.h - h) / 2,
          }}
        >
          <Photo id={id} role={role} alt={alt} />
          <svg
            className="annotation-overlay"
            viewBox="0 0 1 1"
            preserveAspectRatio="none"
            aria-hidden="true"
          >
            {polygon && (
              <>
                <path
                  d={combinedPath}
                  className={`annotation-fill ${status}`}
                  fillRule="evenodd"
                  data-polygon={side}
                />
                <path
                  d={outerPath}
                  className={`annotation-outline ${status}`}
                  vectorEffect="non-scaling-stroke"
                />
                {polygon.holes.map((hole, index) => (
                  <path
                    key={index}
                    d={pathFor(hole)}
                    className="annotation-hole-outline"
                    vectorEffect="non-scaling-stroke"
                  />
                ))}
              </>
            )}
            {patches.map((patch) => (
              <rect
                key={patch.name}
                data-patch={patch.name}
                data-side={side}
                className={`annotation-patch ${status}`}
                x={patch.box[0]}
                y={patch.box[1]}
                width={patch.box[2] - patch.box[0]}
                height={patch.box[3] - patch.box[1]}
                vectorEffect="non-scaling-stroke"
              />
            ))}
            {drawingPoints.length > 0 && (
              <>
                <polyline
                  className="annotation-drawing-line"
                  points={drawingPoints.map(([x, y]) => `${x},${y}`).join(" ")}
                  fill="none"
                  vectorEffect="non-scaling-stroke"
                />
                {drawingPoints.map(([x, y], index) => (
                  <circle
                    key={index}
                    className="annotation-drawing-point"
                    cx={x}
                    cy={y}
                    r={0.009}
                    vectorEffect="non-scaling-stroke"
                  />
                ))}
              </>
            )}
            {boxPreview && (
              <rect
                className="annotation-drawing-box"
                x={boxPreview[0]}
                y={boxPreview[1]}
                width={boxPreview[2] - boxPreview[0]}
                height={boxPreview[3] - boxPreview[1]}
                vectorEffect="non-scaling-stroke"
              />
            )}
          </svg>
          {patches.map((patch) => (
            <span
              key={patch.name}
              className="annotation-patch-label"
              style={{
                left: `${patch.box[0] * 100}%`,
                top: `${patch.box[1] * 100}%`,
              }}
            >
              {patch.name}
            </span>
          ))}
          {editable &&
            polygon &&
            !polygonTool &&
            (
              [
                ["outer", 0, polygon.outer] as const,
                ...polygon.holes.map(
                  (hole, index) => ["hole", index, hole] as const,
                ),
              ] as const
            ).flatMap(([which, holeIndex, points]) =>
              points.map(([x, y], vertexIndex) => (
                <button
                  key={`${which}-${holeIndex}-${vertexIndex}`}
                  type="button"
                  className="annotation-vertex"
                  data-side={side}
                  data-which={which}
                  data-hole={holeIndex}
                  data-vertex={vertexIndex}
                  aria-label={`${side} ${which === "outer" ? "silhouette" : `hole ${holeIndex + 1}`} vertex ${vertexIndex + 1}`}
                  style={{ left: `${x * 100}%`, top: `${y * 100}%` }}
                  onPointerDown={(event) => {
                    if (event.button !== 0) return;
                    event.stopPropagation();
                    event.preventDefault();
                    event.currentTarget.setPointerCapture(event.pointerId);
                    vertexDrag.current = {
                      which,
                      holeIndex:
                        which === "hole" ? Number(holeIndex) : 0,
                      vertexIndex,
                    };
                  }}
                  onPointerMove={(event) => {
                    const drag = vertexDrag.current;
                    if (!drag) return;
                    event.stopPropagation();
                    const p = normalize(event.clientX, event.clientY);
                    onVertexMove?.(
                      side,
                      drag.which,
                      drag.holeIndex,
                      drag.vertexIndex,
                      p,
                    );
                  }}
                  onPointerUp={(event) => {
                    event.stopPropagation();
                    vertexDrag.current = null;
                  }}
                  onPointerCancel={(event) => {
                    event.stopPropagation();
                    vertexDrag.current = null;
                  }}
                  onDoubleClick={(event) => event.stopPropagation()}
                />
              )),
            )}
        </div>
      )}
    </div>
  );
}
