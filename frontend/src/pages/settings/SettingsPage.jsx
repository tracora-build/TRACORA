import { useState } from "react";
import QRCode from "qrcode";
import { call } from "../../services/api.js";
import { EP } from "../../services/endpoints.js";
import { session } from "../../services/session.js";
import { useAuth } from "../../context/AuthContext.jsx";
import { PageHeader, Panel, Tabs, KeyValue, StatusBadge } from "../../components/common/Ui.jsx";
import { FormAlert, Unsupported } from "../../components/common/Feedback.jsx";
import { Field, PasswordField, fieldError } from "../../components/forms/Field.jsx";
import Modal from "../../components/common/Modal.jsx";
import { displayName, f, fmtDate, roleOf, validatePassword } from "../../utils/helpers.js";
import { notify } from "../../scripts/toast.js";

export default function SettingsPage() {
  const [tab, setTab] = useState("profile");
  return (
    <>
      <PageHeader eyebrow="Account" title="Settings & security" subtitle="Manage your profile, credentials and multi-factor authentication." />
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "profile", label: "Profile", icon: "bi-person" }, { id: "security", label: "Password & session", icon: "bi-key" }, { id: "mfa", label: "Two-factor (MFA)", icon: "bi-phone" }, { id: "notifications", label: "Notifications", icon: "bi-bell" }]} />
      {tab === "profile" && <Profile />}
      {tab === "security" && <Security />}
      {tab === "mfa" && <Mfa />}
      {tab === "notifications" && <Panel title="Notifications"><Unsupported title="Not supported by the backend">No notification-preferences route was identified among the backend route modules, so no controls are offered. Nothing is stored client-side as a substitute.</Unsupported></Panel>}
    </>
  );
}

function Profile() {
  const { user, refreshUser } = useAuth();
  const [name, setName] = useState(f(user, "full_name", "name") || "");
  const [busy, setBusy] = useState(false); const [error, setError] = useState(null);
  const save = async (e) => {
    e.preventDefault();
    if (name.trim().length < 2) { setError("Enter your full name."); return; }
    setBusy(true); setError(null);
    try { await call(EP.users.updateMe, { data: { full_name: name.trim() } }); await refreshUser(); notify.success("Profile updated."); }
    catch (err) { setError(err); } finally { setBusy(false); }
  };
  return (
    <div className="row g-3">
      <div className="col-lg-6"><Panel title="Account"><KeyValue items={[["Name", displayName(user)], ["Email", f(user, "email")], ["Role", <StatusBadge value={roleOf(user)} tone="info" />], ["MFA", typeof user?.mfa_enabled === "boolean" ? <StatusBadge value={user.mfa_enabled ? "enabled" : "off"} tone={user.mfa_enabled ? "ok" : "warn"} /> : undefined], ["Member since", fmtDate(f(user, "created_at"))]]} /></Panel></div>
      <div className="col-lg-6"><Panel title="Edit profile"><form onSubmit={save} noValidate><FormAlert error={error} />
        <Field label="Full name" value={name} onChange={(e) => setName(e.target.value)} error={fieldError(error, "full_name", "name")} />
        <button className="btn btn-primary" disabled={busy}>{busy ? "Saving…" : "Save profile"}</button></form></Panel></div>
    </div>
  );
}

function Security() {
  const { logout } = useAuth();
  const [form, setForm] = useState({ current: "", next: "", confirm: "" });
  const [local, setLocal] = useState({}); const [error, setError] = useState(null); const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  const submit = async (e) => {
    e.preventDefault();
    const errs = {};
    if (!form.current) errs.current = "Enter your current password.";
    const p = validatePassword(form.next); if (p) errs.next = p;
    if (form.next !== form.confirm) errs.confirm = "Passwords do not match.";
    setLocal(errs); setError(null);
    if (Object.keys(errs).length) return;
    setBusy(true);
    try { await call(EP.auth.changePassword, { data: { current_password: form.current, new_password: form.next } }); notify.success("Password changed."); setForm({ current: "", next: "", confirm: "" }); }
    catch (err) { setError(err); } finally { setBusy(false); }
  };
  return (
    <div className="row g-3">
      <div className="col-lg-6"><Panel title="Change password"><form onSubmit={submit} noValidate><FormAlert error={error} />
        <PasswordField label="Current password" name="current" value={form.current} onChange={set("current")} error={local.current || fieldError(error, "current_password")} />
        <PasswordField label="New password" name="next" meter autoComplete="new-password" value={form.next} onChange={set("next")} error={local.next || fieldError(error, "new_password", "password")} />
        <PasswordField label="Confirm new password" name="confirm" autoComplete="new-password" value={form.confirm} onChange={set("confirm")} error={local.confirm} />
        <button className="btn btn-primary" disabled={busy}>{busy ? "Updating…" : "Update password"}</button></form></Panel></div>
      <div className="col-lg-6"><Panel title="Current session">
        <KeyValue items={[["Signed in", fmtDate(session.startedAt())], ["Storage", "Tab-scoped (sessionStorage); cleared on close"], ["Inactivity sign-out", "30 minutes (client-side convenience)"]]} />
        <div className="mt-3"><Unsupported title="No multi-device session list">The backend route modules show no session-management endpoint, so other sessions cannot be listed or revoked from here.</Unsupported></div>
        <button className="btn btn-danger-soft mt-3" onClick={() => logout()}><i className="bi bi-box-arrow-right me-2" />Sign out of this session</button>
      </Panel></div>
    </div>
  );
}

const asDataUri = (s) => (!s ? null : s.startsWith("data:") ? s : `data:image/png;base64,${s}`);

function RecoveryCodes({ codes, onDone }) {
  const text = codes.join("\n");
  const download = () => { const url = URL.createObjectURL(new Blob([text + "\n"], { type: "text/plain" })); const a = document.createElement("a"); a.href = url; a.download = "tracora-recovery-codes.txt"; a.click(); setTimeout(() => URL.revokeObjectURL(url), 500); };
  return (
    <div>
      <div className="alert alert-warning small"><i className="bi bi-exclamation-triangle me-2" />Store these single-use recovery codes somewhere safe. They are shown <strong>only once</strong>.</div>
      <div className="recovery-grid mb-3">{codes.map((c) => <code key={c}>{c}</code>)}</div>
      <div className="d-flex gap-2 flex-wrap"><button className="btn btn-ghost btn-sm" data-copy={text}><i className="bi bi-copy me-1" />Copy all</button><button className="btn btn-ghost btn-sm" onClick={download}><i className="bi bi-download me-1" />Download .txt</button>{onDone && <button className="btn btn-primary btn-sm ms-auto" onClick={onDone}>I have saved them</button>}</div>
    </div>
  );
}

function Mfa() {
  const { user, refreshUser, stepUp } = useAuth();
  const enabled = typeof user?.mfa_enabled === "boolean" ? user.mfa_enabled : undefined;
  const [setup, setSetup] = useState(null); const [qr, setQr] = useState(null);
  const [code, setCode] = useState(""); const [busy, setBusy] = useState(false); const [error, setError] = useState(null);
  const [codes, setCodes] = useState(null);
  const [dlg, setDlg] = useState(null); // 'setup' | 'disable' | 'recovery'
  const [pw, setPw] = useState(""); const [dcode, setDcode] = useState(""); const [dErr, setDErr] = useState(null); const [dBusy, setDBusy] = useState(false);

  const begin = async () => {
    setDlg("setup");
    setPw("");
    setDcode("");
    setDErr(null);
  };
  const activate = async (e) => {
    e.preventDefault();
    if (!/^\d{6}$/.test(code.trim())) { setError("Enter the 6-digit code from your authenticator app."); return; }
    setBusy(true); setError(null);
    try {
      const d = (await call(EP.mfa.enable, { data: { code: code.trim() } })).data; const s = d?.data || d;
      notify.success("MFA enabled — confirmed by the server.");
      const rc = f(s, "recovery_codes", "backup_codes") || f(setup, "recovery_codes", "backup_codes");
      setSetup(null); setQr(null); setCode(""); if (Array.isArray(rc) && rc.length) setCodes(rc);
      await refreshUser();
    } catch (err) { setError(err); } finally { setBusy(false); }
  };
  const confirmDialog = async (e) => {
    e.preventDefault(); setDBusy(true); setDErr(null);
    try {
      if (!pw) throw new Error("Enter your current password.");
      await stepUp(pw, dcode, false);

      if (dlg === "setup") {
        const d = (await call(EP.mfa.setup)).data;
        const s = d?.data || d;
        const uri = f(s, "provisioning_uri", "otpauth_uri", "otpauth_url", "uri", "qr_uri");
        setSetup(s);
        setQr(uri ? await QRCode.toDataURL(uri, { margin: 1, width: 220 }) : asDataUri(f(s, "qr_code", "qr_code_base64", "qr", "qrcode")));
      } else {
        const d = (await call(dlg === "disable" ? EP.mfa.disable : EP.mfa.recoveryCodes)).data;
        const s = d?.data || d;
      if (dlg === "disable") { notify.success("MFA disabled."); await refreshUser(); }
      else { const rc = f(s, "recovery_codes", "backup_codes"); if (Array.isArray(rc)) setCodes(rc); else notify.info("Server responded without codes."); }
      }
      setDlg(null); setPw(""); setDcode("");
    } catch (err) { setDErr(err); } finally { setDBusy(false); }
  };

  if (codes) return <Panel title="Recovery codes"><RecoveryCodes codes={codes} onDone={() => setCodes(null)} /></Panel>;
  const secret = f(setup, "secret", "totp_secret", "key");

  return (
    <div className="row g-3">
      <div className="col-lg-7">
        <Panel title="Authenticator app (TOTP)" actions={enabled !== undefined && <StatusBadge value={enabled ? "enabled" : "not enabled"} tone={enabled ? "ok" : "warn"} />}>
          {!setup ? (
            <>
              <p className="text-muted-tc">Add a second factor to protect access to evidence and case data. Use any TOTP authenticator app.</p>
              <FormAlert error={error} />
              {enabled === undefined && <div className="alert alert-info small">The API did not report your current MFA state; both actions are available and the server will accept or reject them.</div>}
              <div className="d-flex flex-wrap gap-2">
                {enabled !== true && <button className="btn btn-primary" onClick={begin} disabled={busy}><i className="bi bi-qr-code me-2" />{busy ? "Starting…" : "Set up MFA"}</button>}
                {enabled !== false && <button className="btn btn-ghost" onClick={() => setDlg("recovery")}><i className="bi bi-life-preserver me-2" />Regenerate recovery codes</button>}
                {enabled !== false && <button className="btn btn-danger-soft" onClick={() => setDlg("disable")}>Disable MFA</button>}
              </div>
            </>
          ) : (
            <form onSubmit={activate} noValidate>
              <ol className="small text-muted-tc ps-3"><li>Scan the QR code (or enter the key manually) in your authenticator app.</li><li>Enter the 6-digit code it generates to confirm.</li></ol>
              <div className="d-flex flex-wrap gap-4 align-items-center mb-3">
                {qr ? <div className="qr-box"><img src={qr} alt="MFA enrolment QR code" width="200" height="200" /></div> : <div className="alert alert-warning small mb-0">The server returned no QR payload; use the manual key below if provided.</div>}
                {secret && <div><div className="form-label">Manual entry key</div><code className="mono d-block p-2" style={{ background: "var(--tc-bg-2)", border: "1px solid var(--tc-line-2)", borderRadius: 6, userSelect: "all", wordBreak: "break-all" }}>{secret}</code></div>}
              </div>
              <FormAlert error={error} />
              <Field label="Verification code" className="" value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric" autoComplete="one-time-code" placeholder="000000" style={{ maxWidth: 220 }} />
              <div className="d-flex gap-2"><button className="btn btn-primary" disabled={busy}>{busy ? "Verifying…" : "Enable MFA"}</button><button type="button" className="btn btn-ghost" onClick={() => { setSetup(null); setQr(null); setCode(""); setError(null); }}>Cancel</button></div>
            </form>
          )}
        </Panel>
      </div>
      <div className="col-lg-5"><Panel title="About recovery codes"><p className="small text-muted-tc mb-0">Recovery codes let you sign in if you lose your authenticator. They are issued by the backend when MFA is enabled and can be used once each. TRACORA never stores them in the browser.</p></Panel></div>
      <Modal open={!!dlg} onClose={() => setDlg(null)} title={dlg === "setup" ? "Confirm MFA setup" : dlg === "disable" ? "Disable two-factor authentication" : "Regenerate recovery codes"}
        footer={<><button className="btn btn-ghost" onClick={() => setDlg(null)}>Cancel</button><button form="mfa-dlg" className={`btn ${dlg === "disable" ? "btn-danger-soft" : "btn-primary"}`} disabled={dBusy}>{dBusy ? "Working…" : "Confirm"}</button></>}>
        <form id="mfa-dlg" onSubmit={confirmDialog}>
          <FormAlert error={dErr} />
          <PasswordField label="Current password" name="pw" value={pw} onChange={(e) => setPw(e.target.value)} />
          {dlg !== "setup" && <Field label="Authenticator code" value={dcode} onChange={(e) => setDcode(e.target.value)} inputMode="numeric" autoComplete="one-time-code" required />}
        </form>
      </Modal>
    </div>
  );
}
