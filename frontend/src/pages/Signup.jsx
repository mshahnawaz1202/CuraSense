import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Loader2 } from "lucide-react";
import * as api from "../api";
import { saveSession } from "../auth";
import Logo from "../components/Logo";
import PasswordField from "../components/PasswordField";
import SuggestPassword from "../components/SuggestPassword";
import {
  FULL_NAME_PATTERN,
  generateStrongPassword,
  validateEmail,
  validateFullName,
  validatePassword,
} from "../validation";

function confirmError(password, confirm) {
  if (!confirm) return "Confirm password is required.";
  if (confirm !== password) return "Passwords do not match.";
  return null;
}

export default function Signup() {
  const navigate = useNavigate();
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    password: "",
    confirm: "",
  });
  const [touched, setTouched] = useState({});
  const [suggested, setSuggested] = useState(() => generateStrongPassword());
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const errors = {
    full_name: validateFullName(form.full_name),
    email: validateEmail(form.email),
    password: validatePassword(form.password),
    confirm: confirmError(form.password, form.confirm),
  };

  function visibleError(name) {
    if (!errors[name]) return undefined;
    if (touched[name]) return errors[name];
    return String(form[name] ?? "").trim() ? errors[name] : undefined;
  }

  function handleChange(event) {
    const { name, value } = event.target;
    setForm((previous) => ({
      ...previous,
      // Names are restricted to English characters as the clinician types.
      [name]:
        name === "full_name"
          ? value.replace(/[^A-Za-z .'-]/g, "")
          : value,
    }));
  }

  function handleBlur(event) {
    setTouched((previous) => ({ ...previous, [event.target.name]: true }));
  }

  function useSuggested() {
    setForm((previous) => ({
      ...previous,
      password: suggested,
      confirm: suggested,
    }));
    setTouched((previous) => ({
      ...previous,
      password: true,
      confirm: true,
    }));
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setTouched({
      full_name: true,
      email: true,
      password: true,
      confirm: true,
    });

    if (Object.values(errors).some(Boolean)) {
      setError("Please fix the highlighted fields before creating the account.");
      return;
    }
    if (!FULL_NAME_PATTERN.test(form.full_name.trim())) {
      setError("Full name must use English letters only.");
      return;
    }

    setError(null);
    setBusy(true);
    const email = form.email.trim().toLowerCase();
    let created = false;

    try {
      await api.signup({
        email,
        password: form.password,
        full_name: form.full_name.trim(),
      });
      created = true;

      // The signup contract returns the clinician, not a token, so log in to
      // take the clinician straight to the dashboard as specified.
      const session = await api.login({ email, password: form.password });
      saveSession(session.access_token, session.clinician);
      navigate("/dashboard", { replace: true });
    } catch (failure) {
      if (created) {
        navigate("/login", {
          replace: true,
          state: { email, registered: true },
        });
        return;
      }
      setError(
        failure.status === 409
          ? "An account with this email already exists."
          : api.errorText(failure),
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-page auth-page--signup">
      <section className="auth-card">
        <Logo variant="auth" />

        <h1 className="auth-title">Create Account</h1>
        <p className="auth-subtitle">
          Clinician access to the CuraSense dashboard.
        </p>

        {error && (
          <p className="inline-error" role="alert">
            {error}
          </p>
        )}

        <form className="auth-form" onSubmit={handleSubmit} noValidate>
          <div className={`field${visibleError("full_name") ? " field--invalid" : ""}`}>
            <label className="field-label" htmlFor="signup-name">
              Full name
            </label>
            <input
              id="signup-name"
              className="input"
              name="full_name"
              type="text"
              autoComplete="name"
              maxLength={120}
              value={form.full_name}
              onChange={handleChange}
              onBlur={handleBlur}
              aria-invalid={Boolean(visibleError("full_name"))}
              aria-describedby={
                visibleError("full_name") ? "signup-name-error" : undefined
              }
              required
            />
            {visibleError("full_name") && (
              <span className="field-error" id="signup-name-error" role="alert">
                {visibleError("full_name")}
              </span>
            )}
          </div>

          <div className={`field${visibleError("email") ? " field--invalid" : ""}`}>
            <label className="field-label" htmlFor="signup-email">
              Email
            </label>
            <input
              id="signup-email"
              className="input"
              name="email"
              type="email"
              autoComplete="email"
              inputMode="email"
              maxLength={255}
              value={form.email}
              onChange={handleChange}
              onBlur={handleBlur}
              aria-invalid={Boolean(visibleError("email"))}
              aria-describedby={
                visibleError("email") ? "signup-email-error" : undefined
              }
              required
            />
            {visibleError("email") ? (
              <span className="field-error" id="signup-email-error" role="alert">
                {visibleError("email")}
              </span>
            ) : (
              <span className="field-hint">Use a valid email address.</span>
            )}
          </div>

          <PasswordField
            id="signup-password"
            name="password"
            label="Password"
            value={form.password}
            onChange={handleChange}
            onBlur={handleBlur}
            error={visibleError("password")}
            autoComplete="new-password"
            meter
            hint="At least 8 characters, including a letter and a number."
          />

          <SuggestPassword
            value={suggested}
            onGenerate={() => setSuggested(generateStrongPassword())}
            onUse={useSuggested}
          />

          <PasswordField
            id="signup-confirm"
            name="confirm"
            label="Confirm password"
            value={form.confirm}
            onChange={handleChange}
            onBlur={handleBlur}
            error={visibleError("confirm")}
            autoComplete="new-password"
          />

          <button
            type="submit"
            className="btn btn-primary btn-block"
            disabled={busy}
          >
            {busy && <Loader2 size={15} className="spin" aria-hidden="true" />}
            {busy ? "Creating account…" : "Create Account"}
          </button>
        </form>

        <p className="auth-footer">
          Already have an account? <Link to="/login">Log in</Link>
        </p>
      </section>
    </main>
  );
}
