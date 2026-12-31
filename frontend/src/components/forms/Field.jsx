import { useId } from "react";

/** Labelled, accessible form field with inline validation message. */
export function Field({ label, error, hint, as = "input", children, className = "", required, ...props }) {
  const id = useId();
  const describedBy = [error && `${id}-err`, hint && `${id}-hint`].filter(Boolean).join(" ") || undefined;
  const Tag = as;
  const cls = `${as === "select" ? "form-select" : "form-control"} ${error ? "is-invalid" : ""}`;
  return (
    <div className={`mb-3 ${className}`}>
      <label htmlFor={id} className="form-label">{label}{required && <span className="text-danger ms-1" aria-hidden="true">*</span>}</label>
      <Tag id={id} className={cls} aria-invalid={!!error} aria-describedby={describedBy} required={required} {...props}>{children}</Tag>
      {error && <div id={`${id}-err`} className="invalid-feedback d-block">{error}</div>}
      {hint && !error && <div id={`${id}-hint`} className="form-text">{hint}</div>}
    </div>
  );
}

/** Password input with vanilla-JS show/hide and strength meter (see scripts/ui.js). */
export function PasswordField({ label = "Password", error, meter = false, value, onChange, autoComplete = "current-password", name = "password", required = true }) {
  const id = useId().replace(/:/g, "");
  return (
    <div className="mb-3">
      <label htmlFor={`pw-${id}`} className="form-label">{label}{required && <span className="text-danger ms-1" aria-hidden="true">*</span>}</label>
      <div className="input-group">
        <input id={`pw-${id}`} name={name} type="password" className={`form-control ${error ? "is-invalid" : ""}`} value={value} onChange={onChange}
          autoComplete={autoComplete} required={required} aria-invalid={!!error} data-strength={meter ? `#meter-${id}` : undefined} />
        <button type="button" className="btn btn-ghost" data-toggle-password={`#pw-${id}`} aria-label="Show or hide password" aria-pressed="false"><i className="bi bi-eye" /></button>
        {error && <div className="invalid-feedback d-block">{error}</div>}
      </div>
      {meter && (<><div className="strength" id={`meter-${id}`} data-level="0" aria-hidden="true"><span /></div><div className="strength-label" aria-live="polite" /></>)}
    </div>
  );
}

/** Pull a field-level server error out of an ApiError. */
export const fieldError = (err, ...names) => names.map((n) => err?.fields?.[n]).find(Boolean) || "";
