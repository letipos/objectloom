import { useState } from "react";
import { ArrowUpRight, Search, X, ImageOff } from "lucide-react";
import {
  cover,
  engineLabel,
  isGeneration,
  pretty,
  shortId,
  time,
  type Run,
} from "../data";
import { Empty, Photo } from "./Common";

export function Gallery({
  runs,
  select,
}: {
  runs: Run[];
  select: (r: Run) => void;
}) {
  const [filter, setFilter] = useState("Generations"),
    [query, setQuery] = useState("");
  const visible = runs
    .filter((r) =>
      filter === "Notebook"
        ? r.kind === "legacy"
        : filter === "Other"
          ? r.kind === "unknown"
          : isGeneration(r) &&
            (filter === "Generations" || r.kind === filter.toLowerCase()),
    )
    .filter((r) =>
      (r.id + " " + r.title + " " + engineLabel(r))
        .toLowerCase()
        .includes(query.toLowerCase()),
    );
  return (
    <main className="full-page gallery-page">
      <div className="page-heading">
        <div>
          <div className="context">Local archive</div>
          <h1>Gallery</h1>
        </div>
        <label className="search">
          <Search size={15} />
          <input
            aria-label="Search archive"
            placeholder="Search runs"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          {query && (
            <button aria-label="Clear search" onClick={() => setQuery("")}>
              <X size={14} />
            </button>
          )}
        </label>
      </div>
      <div className="gallery-tools">
        <div className="filter-list">
          {[
            "Generations",
            "Fidelity",
            "Creative",
            "Hybrid",
            "Notebook",
            ...(runs.some((r) => r.kind === "unknown") ? ["Other"] : []),
          ].map((f) => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              aria-pressed={filter === f}
            >
              {f}
            </button>
          ))}
        </div>
        <span className="mono">
          {visible.length} {visible.length === 1 ? "run" : "runs"}
        </span>
      </div>
      {!visible.length ? (
        <Empty title="No matching runs">
          <button
            className="text-action"
            onClick={() => {
              setQuery("");
              setFilter("Generations");
            }}
          >
            Clear filters
          </button>
        </Empty>
      ) : (
        <div className="contact-sheet">
          {visible.map((r) => {
            const a = cover(r);
            return (
              <button
                key={r.id}
                className="contact"
                title={r.title}
                onClick={() => select(r)}
              >
                <div className="contact-photo">
                  {a ? (
                    <Photo
                      id={r.id}
                      role={a.key}
                      thumb
                      alt={r.title}
                      loading="lazy"
                    />
                  ) : (
                    <span className="image-missing">
                      <ImageOff size={18} /> No preview recorded
                    </span>
                  )}
                  <span className="open-image">
                    <ArrowUpRight size={16} />
                  </span>
                </div>
                <div className="contact-caption">
                  <div className="context">
                    {pretty(r.kind)} <span>/</span>{" "}
                    {r.started ? time(r) + " UTC" : "Undated"}
                  </div>
                  <strong>{r.title}</strong>
                  <div className="contact-meta">
                    <span>{engineLabel(r)}</span>
                    <code>{shortId(r.id)}</code>
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      )}
    </main>
  );
}
