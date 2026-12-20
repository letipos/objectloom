import { ImageOff, FileImage, LoaderCircle } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { img, type Run, cover } from "../data";

type PhotoStatus = "loading" | "loaded" | "error";

export function Photo({
  id,
  role,
  thumb = false,
  alt = "",
  className,
  loading,
}: {
  id: string;
  role: string;
  thumb?: boolean;
  alt?: string;
  className?: string;
  loading?: "eager" | "lazy";
}) {
  const url = img(id, role, thumb);
  const imgRef = useRef<HTMLImageElement | null>(null);
  const [state, setState] = useState<{ url: string; status: PhotoStatus }>({
    url: "",
    status: "loading",
  });
  useEffect(() => {
    setState({ url, status: "loading" });
  }, [url]);
  // Cached or preloaded images can already be complete before React attaches
  // the load listener; reconcile once the image element is mounted.
  useEffect(() => {
    if (state.url !== url || state.status !== "loading") return;
    const element = imgRef.current;
    if (element?.complete) {
      setState({
        url,
        status: element.naturalWidth > 0 ? "loaded" : "error",
      });
    }
  }, [state, url]);
  const status = state.url === url ? state.status : "loading";
  if (status === "error") {
    return (
      <span
        className={"image-error photo-error " + (className ?? "")}
        role="img"
        aria-label={alt ? `${alt} failed to load` : "Image failed to load"}
      >
        <ImageOff size={18} /> Image failed to load
      </span>
    );
  }
  return (
    <span
      className={"photo photo-" + status + " " + (className ?? "")}
      role={status === "loading" ? "status" : undefined}
      aria-busy={status === "loading"}
    >
      {status === "loading" && (
        <span className="photo-state">
          <LoaderCircle size={16} />
          <span>Loading image…</span>
        </span>
      )}
      <img
        ref={imgRef}
        className="photo-img"
        src={url}
        alt={alt}
        draggable={false}
        loading={loading}
        aria-hidden={status === "loading" ? true : undefined}
        onLoad={() => setState({ url, status: "loaded" })}
        onError={() => setState({ url, status: "error" })}
      />
    </span>
  );
}
export function Thumb({ run }: { run: Run }) {
  const a = cover(run);
  return a ? (
    <Photo id={run.id} role={a.key} thumb loading="lazy" />
  ) : (
    <span
      className="image-missing image-missing-compact"
      role="img"
      aria-label="No preview recorded"
      title="No preview recorded"
    >
      <ImageOff size={16} />
    </span>
  );
}
export function Section({
  name,
  children,
}: {
  name: string;
  children: ReactNode;
}) {
  return (
    <section className="ins-section">
      <h3>{name}</h3>
      {children}
    </section>
  );
}
export function Row({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <div className="kv">
      <span>{label}</span>
      <span>{children}</span>
    </div>
  );
}
export function Empty({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="empty">
      <FileImage size={25} />
      <h2>{title}</h2>
      <p>{children}</p>
    </div>
  );
}
