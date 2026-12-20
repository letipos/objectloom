import { ImageOff, FileImage } from "lucide-react";
import { useState, type ReactNode } from "react";
import { img, type Run, cover } from "../data";

export function Photo({
  id,
  role,
  thumb = false,
  alt = "",
  ...props
}: {
  id: string;
  role: string;
  thumb?: boolean;
  alt?: string;
  className?: string;
  loading?: "eager" | "lazy";
}) {
  const [failed, setFailed] = useState("");
  const url = img(id, role, thumb);
  return failed === url ? (
    <span className="image-error">
      <ImageOff size={18} /> Image unavailable
    </span>
  ) : (
    <img
      {...props}
      src={url}
      alt={alt}
      draggable={false}
      onError={() => setFailed(url)}
    />
  );
}
export function Thumb({ run }: { run: Run }) {
  const a = cover(run);
  return a ? (
    <Photo id={run.id} role={a.key} thumb loading="lazy" />
  ) : (
    <FileImage size={18} />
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
