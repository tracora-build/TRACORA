import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { Loading } from "../components/common/Feedback.jsx";

export function RequireAuth() {
  const { isAuthenticated, ready } = useAuth();
  const loc = useLocation();
  if (!ready) return <div className="vh-100 d-grid place-items-center" style={{ placeItems: "center" }}><Loading label="Restoring session…" /></div>;
  if (!isAuthenticated) return <Navigate to="/login" replace state={{ from: loc.pathname + loc.search }} />;
  return <Outlet />;
}

/** UX guard only — the backend remains the authorisation boundary. */
export function RequireAdmin() {
  const { isAdmin } = useAuth();
  if (!isAdmin) return <Navigate to="/" replace />;
  return <Outlet />;
}

export function GuestOnly() {
  const { isAuthenticated, ready } = useAuth();
  if (ready && isAuthenticated) return <Navigate to="/" replace />;
  return <Outlet />;
}
