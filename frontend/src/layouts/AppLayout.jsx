import { Link, Outlet, useLocation } from "react-router-dom";
import Sidebar from "../components/navigation/Sidebar.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { displayName, initials, roleOf } from "../utils/helpers.js";
import { getApiBase } from "../services/session.js";

export default function AppLayout() {
  const { user, logout } = useAuth();
  const loc = useLocation();
  const name = displayName(user);
  const host = (() => { try { return new URL(getApiBase()).host; } catch { return getApiBase(); } })();

  return (
    <div className="tc-shell">
      <a href="#main" className="skip-link">Skip to content</a>
      <Sidebar />
      <div className="tc-main">
        <div className="tc-topbar">
          <button className="btn btn-ghost btn-icon d-lg-none" data-toggle-sidebar aria-label="Toggle navigation" aria-controls="tc-sidebar" aria-expanded="false"><i className="bi bi-list fs-5" /></button>
          <span className="tc-secure-pill d-none d-sm-inline-flex" title="Backend API endpoint this console is connected to"><span className="dot" />API · {host}</span>
          <div className="ms-auto dropdown">
            <button className="btn btn-ghost d-flex align-items-center gap-2 py-1" data-bs-toggle="dropdown" aria-expanded="false" aria-label="Account menu">
              <span className="tc-avatar">{initials(name)}</span>
              <span className="d-none d-md-flex flex-column text-start lh-sm">
                <span style={{ fontSize: "0.8rem" }}>{name}</span>
                <span className="mono text-faint" style={{ fontSize: "0.65rem" }}>{roleOf(user) || "role n/a"}</span>
              </span>
              <i className="bi bi-chevron-down small" />
            </button>
            <ul className="dropdown-menu dropdown-menu-end">
              <li><Link className="dropdown-item" to="/settings"><i className="bi bi-sliders me-2" />Settings & security</Link></li>
              <li><hr className="dropdown-divider" /></li>
              <li><button className="dropdown-item" onClick={() => logout()}><i className="bi bi-box-arrow-right me-2" />Sign out</button></li>
            </ul>
          </div>
        </div>
        <main id="main" className="tc-content" key={loc.pathname} tabIndex={-1}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
