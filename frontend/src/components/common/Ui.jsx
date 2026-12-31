import { Link } from "react-router-dom";
import { toneOf } from "../../utils/helpers.js";

export function PageHeader({ eyebrow, title, subtitle, actions, crumbs }) {
  return (
    <header className="page-head">
      <div>
        {crumbs && (
          <nav className="crumbs mb-1" aria-label="Breadcrumb">
            {crumbs.map((c, i) => (
              <span key={i}>{i > 0 && <span className="mx-2">/</span>}{c.to ? <Link to={c.to}>{c.label}</Link> : c.label}</span>
            ))}
          </nav>
        )}
        {eyebrow && <div className="eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {actions && <div className="d-flex flex-wrap gap-2">{actions}</div>}
    </header>
  );
}

export function StatusBadge({ value, tone }) {
  if (value === undefined || value === null || value === "") return <span className="text-faint">—</span>;
  const t = tone || toneOf(value);
  return <span className={`status ${t ? `status-${t}` : ""}`}>{String(value).replace(/_/g, " ")}</span>;
}

export function HashChip({ value, full = false, label = "hash" }) {
  if (!value) return <span className="text-faint">—</span>;
  const v = String(value);
  const shown = full || v.length <= 20 ? v : `${v.slice(0, 10)}…${v.slice(-8)}`;
  return (
    <span className={`hash-chip ${full ? "hash-full" : ""}`} title={v}>
      <code>{shown}</code>
      <button type="button" data-copy={v} aria-label={`Copy ${label}`}><i className="bi bi-copy" aria-hidden="true" /></button>
    </span>
  );
}

export function Panel({ title, actions, children, flush, className = "" }) {
  return (
    <section className={`panel ${className}`}>
      {(title || actions) && (
        <div className="panel-head">
          {title && <h2>{title}</h2>}
          {actions && <div className="d-flex gap-2 align-items-center">{actions}</div>}
        </div>
      )}
      <div className={flush ? "panel-flush" : "panel-body"}>{children}</div>
    </section>
  );
}

export function Stat({ label, value, note, to }) {
  const body = (
    <div className="stat h-100">
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value ?? "—"}</div>
      {note && <div className="stat-note">{note}</div>}
    </div>
  );
  return to ? <Link to={to} className="d-block h-100">{body}</Link> : body;
}

export function KeyValue({ items }) {
  return (
    <dl className="kv">
      {items.filter(Boolean).map(([k, v]) => (
        <div key={k} style={{ display: "contents" }}>
          <dt>{k}</dt><dd>{v === undefined || v === null || v === "" ? <span className="text-faint">—</span> : v}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Raw record viewer — React escapes the text, so server data cannot inject markup. */
export function RawJson({ data, label = "Raw backend record" }) {
  return (
    <details>
      <summary className="small text-muted-tc mb-2" style={{ cursor: "pointer" }}>{label}</summary>
      <pre className="raw">{JSON.stringify(data, null, 2)}</pre>
    </details>
  );
}

export function Tabs({ tabs, value, onChange, label = "Sections" }) {
  return (
    <div className="tc-tabs" role="tablist" aria-label={label}>
      {tabs.map((t) => (
        <button key={t.id} role="tab" type="button" aria-selected={value === t.id} onClick={() => onChange(t.id)}>
          {t.icon && <i className={`bi ${t.icon} me-2`} aria-hidden="true" />}{t.label}
        </button>
      ))}
    </div>
  );
}

export function BrandMark({ size = 32 }) {
  return (
    <svg className="tc-brand-mark" width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden="true">
      <defs><linearGradient id="tcg" x1="0" y1="0" x2="32" y2="32"><stop stopColor="#38bdf8" /><stop offset="1" stopColor="#3b82f6" /></linearGradient></defs>
      <path d="M16 2 4 7v8c0 7.2 5 12.4 12 15 7-2.6 12-7.8 12-15V7L16 2Z" stroke="url(#tcg)" strokeWidth="1.8" fill="rgba(56,189,248,0.08)" />
      <path d="M10 12h12M16 12v10" stroke="url(#tcg)" strokeWidth="2.2" strokeLinecap="round" />
      <circle cx="16" cy="22.5" r="1.6" fill="#38bdf8" />
    </svg>
  );
}
