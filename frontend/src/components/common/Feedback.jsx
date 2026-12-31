import { Link } from "react-router-dom";

export function Loading({ label = "Loading…", rows = 0 }) {
  if (rows) {
    return (
      <div className="p-4" aria-busy="true" aria-live="polite">
        <span className="visually-hidden">{label}</span>
        {Array.from({ length: rows }).map((_, i) => (
          <div key={i} className="skeleton mb-3" style={{ width: `${90 - i * 9}%`, height: 16 }} />
        ))}
      </div>
    );
  }
  return (
    <div className="state-box" role="status" aria-live="polite">
      <span className="spinner-tc mb-3" />
      <p className="mb-0">{label}</p>
    </div>
  );
}

export function ErrorState({ error, onRetry, title = "Unable to load data" }) {
  const msg = error?.message || "An unexpected error occurred.";
  return (
    <div className="state-box" role="alert">
      <i className={`bi ${error?.network ? "bi-wifi-off" : "bi-exclamation-octagon"}`} aria-hidden="true" />
      <h3>{error?.status === 403 ? "Access denied" : title}</h3>
      <p>{msg}</p>
      <div className="d-flex gap-2 justify-content-center">
        {onRetry && <button className="btn btn-ghost btn-sm" onClick={onRetry}><i className="bi bi-arrow-clockwise me-1" />Retry</button>}
        {(error?.status === 404 || error?.status === 405) && <Link className="btn btn-ghost btn-sm" to="/diagnostics">API diagnostics</Link>}
      </div>
    </div>
  );
}

export function EmptyState({ icon = "bi-inbox", title, children, action }) {
  return (
    <div className="state-box">
      <i className={`bi ${icon}`} aria-hidden="true" />
      <h3>{title}</h3>
      {children && <p>{children}</p>}
      {action}
    </div>
  );
}

export function FormAlert({ error, type = "danger" }) {
  if (!error) return null;
  const fields = typeof error === "object" ? Object.entries(error.fields || {}).filter(([, v]) => v) : [];
  return (
    <div className={`alert alert-${type} d-flex gap-2`} role="alert">
      <i className="bi bi-exclamation-triangle mt-1" aria-hidden="true" />
      <div>
        {typeof error === "string" ? error : error.message}
        {fields.length > 0 && <ul className="mb-0 mt-1 ps-3 small">{fields.map(([k, v]) => <li key={k}><span className="mono">{k}</span>: {v}</li>)}</ul>}
      </div>
    </div>
  );
}

export function Unsupported({ title, children }) {
  return (
    <div className="alert alert-info d-flex gap-2 mb-0">
      <i className="bi bi-info-circle mt-1" aria-hidden="true" />
      <div><strong>{title}</strong><div className="small opacity-75">{children}</div></div>
    </div>
  );
}
