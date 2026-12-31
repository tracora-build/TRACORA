import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { call } from "../../services/api.js";
import { EP } from "../../services/endpoints.js";
import { Field, PasswordField, fieldError } from "../../components/forms/Field.jsx";
import { FormAlert, Loading } from "../../components/common/Feedback.jsx";
import { isEmail, validatePassword } from "../../utils/helpers.js";

export function VerifyEmailPage() {
  const [params] = useSearchParams();
  const urlToken = params.get("token") || "";
  const [token, setToken] = useState(urlToken);
  const [state, setState] = useState(urlToken ? "loading" : "idle");
  const [error, setError] = useState(null);
  const ran = useRef(false);

  const verify = async (t) => {
    setState("loading"); setError(null);
    try { await call(EP.auth.verifyEmail, { data: { token: t } }); setState("ok"); }
    catch (err) { setError(err); setState("error"); }
  };
  useEffect(() => { if (urlToken && !ran.current) { ran.current = true; verify(urlToken); } }, [urlToken]);

  return (
    <>
      <div className="eyebrow mb-2">Email verification</div>
      <h1>Verify your email</h1>
      {state === "loading" && <Loading label="Verifying with the server…" />}
      {state === "ok" && (<><div className="alert alert-success mt-3">The server confirmed your email address.</div><Link to="/login" className="btn btn-primary w-100">Sign in</Link></>)}
      {(state === "idle" || state === "error") && (
        <form className="mt-3" onSubmit={(e) => { e.preventDefault(); if (token.trim()) verify(token.trim()); }}>
          <FormAlert error={error} />
          <Field label="Verification token" className="" value={token} onChange={(e) => setToken(e.target.value)} hint="Paste the token from your verification email." required />
          <button className="btn btn-primary w-100" disabled={!token.trim()}>Verify email</button>
        </form>
      )}
      <p className="mt-4 mb-0 small"><Link to="/login">Back to sign in</Link></p>
    </>
  );
}

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [err, setErr] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    if (!isEmail(email)) { setErr("Enter a valid email address."); return; }
    setErr(""); setError(null); setBusy(true);
    try { await call(EP.auth.forgotPassword, { data: { email: email.trim() } }); setSent(true); }
    catch (er) { setError(er); } finally { setBusy(false); }
  };

  return (
    <>
      <div className="eyebrow mb-2">Account recovery</div>
      <h1>Reset password</h1>
      {sent ? (
        <>
          <div className="alert alert-success mt-3">Request submitted. If an account exists for that address, reset instructions will be sent.</div>
          <Link to="/reset-password" className="btn btn-ghost w-100 mb-2">I have a reset token</Link>
        </>
      ) : (
        <form className="mt-3" onSubmit={submit} noValidate>
          <FormAlert error={error} />
          <Field label="Email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} error={err} required />
          <button className="btn btn-primary w-100" disabled={busy}>{busy ? "Submitting…" : "Send reset instructions"}</button>
        </form>
      )}
      <p className="mt-4 mb-0 small"><Link to="/login">Back to sign in</Link></p>
    </>
  );
}

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const [token, setToken] = useState(params.get("token") || "");
  const [pw, setPw] = useState(""); const [confirm, setConfirm] = useState("");
  const [local, setLocal] = useState({}); const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false); const [done, setDone] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    const errs = {};
    if (!token.trim()) errs.token = "Reset token is required.";
    const p = validatePassword(pw); if (p) errs.pw = p;
    if (pw !== confirm) errs.confirm = "Passwords do not match.";
    setLocal(errs); setError(null);
    if (Object.keys(errs).length) return;
    setBusy(true);
    try { await call(EP.auth.resetPassword, { data: { token: token.trim(), new_password: pw } }); setDone(true); }
    catch (er) { setError(er); } finally { setBusy(false); }
  };

  return (
    <>
      <div className="eyebrow mb-2">Account recovery</div>
      <h1>Choose a new password</h1>
      {done ? (
        <><div className="alert alert-success mt-3">Password updated. You can now sign in.</div><Link to="/login" className="btn btn-primary w-100">Sign in</Link></>
      ) : (
        <form className="mt-3" onSubmit={submit} noValidate>
          <FormAlert error={error} />
          <Field label="Reset token" value={token} onChange={(e) => setToken(e.target.value)} error={local.token || fieldError(error, "token")} required />
          <PasswordField label="New password" meter autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} error={local.pw || fieldError(error, "password", "new_password")} />
          <PasswordField label="Confirm new password" name="confirm" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} error={local.confirm} />
          <button className="btn btn-primary w-100" disabled={busy}>{busy ? "Updating…" : "Update password"}</button>
        </form>
      )}
    </>
  );
}
