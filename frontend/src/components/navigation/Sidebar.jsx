import { NavLink } from "react-router-dom";
import { BrandMark } from "../common/Ui.jsx";
import { useAuth } from "../../context/AuthContext.jsx";

const SECTIONS = [
  { label: "Operations", items: [
    { to: "/", icon: "bi-grid-1x2", text: "Dashboard", end: true },
    { to: "/cases", icon: "bi-folder2-open", text: "Cases" },
    { to: "/evidence", icon: "bi-hdd-stack", text: "Evidence" },
    { to: "/custody", icon: "bi-link-45deg", text: "Chain of custody" },
  ] },
  { label: "Assurance", items: [
    { to: "/audit", icon: "bi-journal-check", text: "Audit log" },
    { to: "/reports", icon: "bi-file-earmark-text", text: "Reports" },
    { to: "/investigators", icon: "bi-people", text: "Investigators" },
  ] },
  { label: "Administration", admin: true, items: [
    { to: "/admin", icon: "bi-shield-lock", text: "Admin console", end: true },
    { to: "/admin/users", icon: "bi-person-gear", text: "User management" },
    { to: "/admin/security", icon: "bi-activity", text: "Security monitoring" },
    { to: "/admin/diagnostics", icon: "bi-plug", text: "API diagnostics" },
  ] },
  { label: "Account", items: [{ to: "/settings", icon: "bi-sliders", text: "Settings & security" }] },
];

export default function Sidebar() {
  const { isAdmin } = useAuth();
  return (
    <>
      <aside className="tc-sidebar" id="tc-sidebar" aria-label="Primary">
        <div className="tc-brand">
          <BrandMark />
          <div><div className="tc-brand-name">TRACORA</div><div className="tc-brand-sub">Forensic command</div></div>
        </div>
        <nav className="tc-nav" aria-label="Main navigation">
          {SECTIONS.filter((s) => !s.admin || isAdmin).map((s) => (
            <div key={s.label}>
              <div className="tc-nav-label">{s.label}</div>
              {s.items.map((i) => (
                <NavLink key={i.to} to={i.to} end={i.end} className={({ isActive }) => (isActive ? "active" : "")}>
                  <i className={`bi ${i.icon}`} aria-hidden="true" />{i.text}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="tc-sidebar-foot">
          <i className="bi bi-shield-check me-1 text-info" />Access is enforced by the server.<br />Navigation is role-aware, not a security boundary.
        </div>
      </aside>
      <div className="tc-backdrop" aria-hidden="true" />
    </>
  );
}
