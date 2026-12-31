import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext.jsx";
import { call } from "../../services/api.js";
import { EP } from "../../services/endpoints.js";
import { Field, PasswordField, fieldError } from "../../components/forms/Field.jsx";
import { FormAlert } from "../../components/common/Feedback.jsx";
import { isEmail } from "../../utils/helpers.js";
import { notify } from "../../scripts/toast.js";

export default function LoginPage() {
  const { login, verifyMfa } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const dest = loc.state?.from || "/";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [challenge, setChallenge] = useState(null);
  const [code, setCode] = useState("");
  const [recovery, setRecovery] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [local, setLocal] = useState({});

  const submitCreds = async (e) => {
    e.preventDefault();
    const errs = {};
    if (!isEmail(email)) errs.email = "Enter a valid email address.";
    if (!password) errs.password = "Password is required.";
    setLocal(errs); setError(null);
    if (Object.keys(errs).length) return;
    setBusy(true);
    try {
      const r = await login(email.trim(), password);
      if (r.status === "mfa") { setChallenge(r.challenge); return; }
      if (r.status === "unknown") { setError("The server accepted the request but returned no session. The login response format does not match src/services/endpoints.js / AuthContext expectations."); return; }
      nav(dest, { replace: true });
    } catch (err) { setError(err); } finally { setBusy(false); }
  };

  const submitMfa = async (e) => {
    e.preventDefault();
    if (!code.trim()) { setLocal({ code: "Enter the code." }); return; }
    setLocal({}); setError(null); setBusy(true);
    try { await verifyMfa(challenge, code, recovery); nav(dest, { replace: true }); }
    catch (err) { setError(err); } finally { setBusy(false); }
  };

  const resend = async () => {
    try { await call(EP.auth.resendVerification, { data: { email } }); notify.success("Verification request submitted to the server."); }
    catch (err) { notify.error(err.message); }
  };

  if (challenge) {
    return (
      <>
        <div className="eyebrow mb-2">Step 2 of 2</div>
        <h1>Two-factor verification</h1>
        <p className="text-muted-tc mb-4">{recovery ? "Enter one of your single-use recovery codes." : "Enter the 6-digit code from your authenticator app."}</p>
        <form onSubmit={submitMfa} noValidate>
          <FormAlert error={error} />
          <Field label={recovery ? "Recovery code" : "Authentication code"} value={code} onChange={(e) => setCode(e.target.value)}
            inputMode={recovery ? "text" : "numeric"} autoComplete="one-time-code" autoFocus maxLength={recovery ? 32 : 8}
            className="" error={local.code || fieldError(error, "code", "recovery_code")} />
          <button className="btn btn-primary w-100" disabled={busy}>{busy ? "Verifying…" : "Verify and sign in"}</button>
        </form>
        <div className="d-flex justify-content-between mt-3 small">
          <button className="btn btn-link p-0 small" onClick={() => { setRecovery(!recovery); setCode(""); setError(null); }}>{recovery ? "Use authenticator code" : "Use a recovery code"}</button>
          <button className="btn btn-link p-0 small text-faint" onClick={() => { setChallenge(null); setCode(""); setError(null); }}>Back</button>
        </div>
      </>
    );
  }

  const unverified = error && /verif/i.test(error.message || "");
  return (
    <>
      <div className="eyebrow mb-2">Secure sign-in</div>
      <h1>Welcome back</h1>
      <p className="text-muted-tc mb-4">Sign in to your investigation workspace.</p>
      <form onSubmit={submitCreds} noValidate>
        <FormAlert error={error} />
        {unverified && <div className="mb-3 small">Email not verified? <button type="button" className="btn btn-link p-0 small" onClick={resend}>Resend verification</button></div>}
        <Field label="Email" type="email" name="email" autoComplete="username" autoFocus value={email} onChange={(e) => setEmail(e.target.value)} error={local.email || fieldError(error, "email")} required />
        <PasswordField value={password} onChange={(e) => setPassword(e.target.value)} error={local.password || fieldError(error, "password")} />
        <div className="d-flex justify-content-end mb-3 small"><Link to="/forgot-password">Forgot password?</Link></div>
        <button className="btn btn-primary w-100" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
      </form>
      <p className="mt-4 mb-0 small text-muted-tc">No account? <Link to="/register">Register as an investigator</Link></p>
    </>
  );
}
