import { useState } from "react";
import { Link } from "react-router-dom";
import { call } from "../../services/api.js";
import { EP } from "../../services/endpoints.js";
import { Field, PasswordField, fieldError } from "../../components/forms/Field.jsx";
import { FormAlert } from "../../components/common/Feedback.jsx";
import { isEmail, validatePassword } from "../../utils/helpers.js";

export default function RegisterPage() {
  const [form, setForm] = useState({ full_name: "", email: "", password: "", confirm: "" });
  const [local, setLocal] = useState({});
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(null);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    const errs = {};
    if (form.full_name.trim().length < 2) errs.full_name = "Enter your full name.";
    if (!isEmail(form.email)) errs.email = "Enter a valid email address.";
    const pw = validatePassword(form.password); if (pw) errs.password = pw;
    if (form.password !== form.confirm) errs.confirm = "Passwords do not match.";
    setLocal(errs); setError(null);
    if (Object.keys(errs).length) return;
    setBusy(true);
    try {
      const res = await call(EP.auth.register, { data: { full_name: form.full_name.trim(), email: form.email.trim(), password: form.password } });
      setDone(res.data);
    } catch (err) { setError(err); } finally { setBusy(false); }
  };

  if (done) {
    return (
      <>
        <div className="eyebrow mb-2">Registration accepted</div>
        <h1>Check your email</h1>
        <p className="text-muted-tc">The server accepted your registration for <strong className="text-light">{form.email}</strong>. If email verification is enabled you must verify your address before signing in. An administrator may also need to activate the account.</p>
        <Link to="/login" className="btn btn-primary w-100">Continue to sign in</Link>
        <p className="small mt-3 mb-0"><Link to="/verify-email">I have a verification token</Link></p>
      </>
    );
  }

  return (
    <>
      <div className="eyebrow mb-2">New investigator</div>
      <h1>Create account</h1>
      <p className="text-muted-tc mb-4">Your role and case access are assigned by the platform, not self-selected.</p>
      <form onSubmit={submit} noValidate>
        <FormAlert error={error} />
        <Field label="Full name" autoComplete="name" value={form.full_name} onChange={set("full_name")} error={local.full_name || fieldError(error, "full_name", "name")} required />
        <Field label="Work email" type="email" autoComplete="email" value={form.email} onChange={set("email")} error={local.email || fieldError(error, "email")} required />
        <PasswordField label="Password" meter autoComplete="new-password" value={form.password} onChange={set("password")} error={local.password || fieldError(error, "password")} />
        <PasswordField label="Confirm password" name="confirm" autoComplete="new-password" value={form.confirm} onChange={set("confirm")} error={local.confirm} />
        <button className="btn btn-primary w-100" disabled={busy}>{busy ? "Creating account…" : "Create account"}</button>
      </form>
      <p className="mt-4 mb-0 small text-muted-tc">Already registered? <Link to="/login">Sign in</Link></p>
    </>
  );
}
