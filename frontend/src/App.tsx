import { HashRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext.jsx";
import { GuestOnly, RequireAdmin, RequireAuth } from "./routes/guards.jsx";
import AuthLayout from "./layouts/AuthLayout.jsx";
import AppLayout from "./layouts/AppLayout.jsx";
import LoginPage from "./pages/auth/LoginPage.jsx";
import RegisterPage from "./pages/auth/RegisterPage.jsx";
import { VerifyEmailPage, ForgotPasswordPage, ResetPasswordPage } from "./pages/auth/RecoveryPages.jsx";
import DashboardPage from "./pages/dashboard/DashboardPage.jsx";
import CasesPage from "./pages/cases/CasesPage.jsx";
import CaseDetailPage from "./pages/cases/CaseDetailPage.jsx";
import AcceptInvitationPage from "./pages/cases/AcceptInvitationPage.jsx";
import EvidencePage from "./pages/evidence/EvidencePage.jsx";
import AcquirePage from "./pages/evidence/AcquirePage.jsx";
import EvidenceDetailPage from "./pages/evidence/EvidenceDetailPage.jsx";
import CustodyPage from "./pages/custody/CustodyPage.jsx";
import AuditPage from "./pages/audit/AuditPage.jsx";
import ReportsPage from "./pages/reports/ReportsPage.jsx";
import InvestigatorsPage from "./pages/investigators/InvestigatorsPage.jsx";
import InvestigatorProfilePage from "./pages/investigators/InvestigatorProfilePage.jsx";
import { AdminHome, UsersPage, SecurityPage, DiagnosticsPage } from "./pages/admin/AdminPages.jsx";
import SettingsPage from "./pages/settings/SettingsPage.jsx";
import { EmptyState } from "./components/common/Feedback.jsx";

// HashRouter: the production build is a single static index.html, so deep links must not need server rewrites.
export default function App() {
  return (
    <HashRouter>
      <AuthProvider>
        <Routes>
          <Route element={<GuestOnly />}>
            <Route element={<AuthLayout />}>
              <Route path="/login" element={<LoginPage />} />
              <Route path="/register" element={<RegisterPage />} />
              <Route path="/forgot-password" element={<ForgotPasswordPage />} />
            </Route>
          </Route>
          {/* Public so the backend contract can be checked even when sign-in is impossible */}
          <Route path="/diagnostics" element={<div className="p-3 p-md-4" style={{ maxWidth: 1200, margin: "0 auto" }}><DiagnosticsPage /><a href="#/login" className="small">← Back to sign in</a></div>} />
          {/* Token-driven flows work whether or not a session exists */}
          <Route element={<AuthLayout />}>
            <Route path="/verify-email" element={<VerifyEmailPage />} />
            <Route path="/reset-password" element={<ResetPasswordPage />} />
          </Route>

          <Route element={<RequireAuth />}>
            <Route element={<AppLayout />}>
              <Route index element={<DashboardPage />} />
              <Route path="/cases" element={<CasesPage />} />
              <Route path="/cases/:id" element={<CaseDetailPage />} />
              <Route path="/invitations/accept" element={<AcceptInvitationPage />} />
              <Route path="/evidence" element={<EvidencePage />} />
              <Route path="/evidence/acquire" element={<AcquirePage />} />
              <Route path="/evidence/:id" element={<EvidenceDetailPage />} />
              <Route path="/custody" element={<CustodyPage />} />
              <Route path="/audit" element={<AuditPage />} />
              <Route path="/reports" element={<ReportsPage />} />
              <Route path="/investigators" element={<InvestigatorsPage />} />
              <Route path="/investigators/:id" element={<InvestigatorProfilePage />} />
              <Route path="/settings" element={<SettingsPage />} />
              <Route element={<RequireAdmin />}>
                <Route path="/admin" element={<AdminHome />} />
                <Route path="/admin/users" element={<UsersPage />} />
                <Route path="/admin/security" element={<SecurityPage />} />
                <Route path="/admin/diagnostics" element={<DiagnosticsPage />} />
              </Route>
              <Route path="*" element={<EmptyState icon="bi-signpost-split" title="Page not found">That route does not exist in TRACORA.</EmptyState>} />
            </Route>
          </Route>
          <Route path="*" element={<Navigate to="/login" replace />} />
        </Routes>
      </AuthProvider>
    </HashRouter>
  );
}
