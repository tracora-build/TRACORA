import { useState } from "react";
import { getApiBase, setApiBase } from "../../services/session.js";
import { refreshBaseUrl } from "../../services/api.js";
import { notify } from "../../scripts/toast.js";

/** Lets an operator point the UI at the correct API base URL (non-secret, stored in localStorage). */
export default function ConnectionSettings() {
  const [open, setOpen] = useState(false);
  const [url, setUrl] = useState(getApiBase());

  const save = (e) => {
    e.preventDefault();
    try { new URL(url); } catch { notify.error("Enter a full URL, e.g. http://localhost:5000/api/v1"); return; }
    setApiBase(url); refreshBaseUrl(); notify.success(`API base set to ${url}`); setOpen(false);
  };
  const reset = () => { setApiBase(""); refreshBaseUrl(); setUrl(getApiBase()); notify.info("API base reset to default"); };

  return (
    <div className="mt-4 pt-3" style={{ borderTop: "1px solid var(--tc-line)" }}>
      <button type="button" className="btn btn-link p-0 small text-faint" onClick={() => setOpen(!open)} aria-expanded={open}>
        <i className="bi bi-plug me-1" />API connection: <span className="mono">{getApiBase()}</span>
      </button>
      {open && (
        <form onSubmit={save} className="mt-2">
          <label htmlFor="api-base" className="form-label">API base URL</label>
          <input id="api-base" className="form-control form-control-sm mono" value={url} onChange={(e) => setUrl(e.target.value)} />
          <div className="form-text">Must include the API prefix the Flask app is mounted on. The backend must allow this origin via CORS.</div>
          <div className="d-flex gap-2 mt-2 align-items-center"><button className="btn btn-primary btn-sm">Save</button><button type="button" className="btn btn-ghost btn-sm" onClick={reset}>Reset</button><a className="small ms-auto" href="#/diagnostics">Run API diagnostics</a></div>
        </form>
      )}
    </div>
  );
}
