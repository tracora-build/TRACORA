import { Link, Outlet } from "react-router-dom";
import { BrandMark } from "../components/common/Ui.jsx";
import ConnectionSettings from "../components/common/ConnectionSettings.jsx";

export default function AuthLayout() {
  return (
    <div className="auth-wrap">
      <aside className="auth-side">
        <div className="tc-brand p-0 border-0"><BrandMark size={40} /><div><div className="tc-brand-name">TRACORA</div><div className="tc-brand-sub">Digital forensic platform</div></div></div>
        <div>
          <div className="eyebrow mb-3">Evidence integrity · Chain of custody</div>
          <h2>Investigations you can defend.</h2>
          <ul className="auth-points">
            <li><i className="bi bi-fingerprint" /><span>SHA-256 evidence hashing with server-side integrity verification.</span></li>
            <li><i className="bi bi-link-45deg" /><span>Attributed custody history for every transfer and access event.</span></li>
            <li><i className="bi bi-shield-lock" /><span>Multi-factor authentication and a tamper-evident audit trail.</span></li>
          </ul>
        </div>
        <div className="mono text-faint">Authorised use only. Activity is logged.</div>
      </aside>
      <main className="auth-main" id="main">
        <div className="auth-card">
          <Link to="/login" className="d-lg-none d-flex align-items-center gap-2 mb-4 text-reset"><BrandMark /><span className="tc-brand-name">TRACORA</span></Link>
          <Outlet />
          <ConnectionSettings />
        </div>
      </main>
    </div>
  );
}
