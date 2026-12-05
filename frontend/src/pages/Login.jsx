import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { Loader2 } from "lucide-react";
import * as api from "../api";
import { isSessionValid, loadSession, saveSession } from "../auth";
import Logo from "../components/Logo";
import PasswordField from "../components/PasswordField";
import { validateEmail } from "../validation";

export default function Login() {
  const navigate = useNavigate();
  const location = useLocation();
  const [form, setForm] = useState({
    email: location.state?.email ?? "",
    password: "",
  });
  const [touched, setTouched] = useState({});
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const requested =
    typeof location.state?.from === "string" ? location.state.from : "";
  const from =
    requested && !requested.startsWith("/login") && !requested.startsWith("/signup")
      ? requested
      : "/dashboard";

  const errors = {
    email: validateEmail(form.email),
    password: form.password ? null : "Password is required.",
  };

  function visibleError(name) {
    if (!errors[name]) return undefined;
    if (touched[name]) return errors[name];
    return String(form[name] ?? "").trim() ? errors[name] : undefined;
  }

  // Already signed in (e.g. the clinician navigated back to /login).
  if (isSessionValid(loadSession())) {
    return <Navigate to={from} replace />;
  }

  function handleChange(event) {
    setForm({ ...form, [event.target.name]: event.target.value });
  }

  function handleBlur(event) {
    setTouched((previous) => ({ ...previous, [event.target.name]: true }));
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setTouched({ email: true, password: true });

    if (Object.values(errors).some(Boolean)) {
      setError("Please enter a valid email and password.");
      return;
    }

    setError(null);
    setBusy(true);
    try {
      const session = await api.login({
        email: form.email.trim(),
        password: form.password,
      });
      saveSession(session.access_token, session.clinician);
      navigate(from, { replace: true });
    } catch (failure) {
      setError(
        failure.status === 401
          ? "Invalid email or password."
          : api.errorText(failure),
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-page auth-page--login">
      <section className="auth-card">
        <Logo variant="auth" />

        <h1 className="auth-title">Welcome Back</h1>
        <p className="auth-subtitle">
          Good to see you again. Sign in to pick up right where you left off.
        </p>

        {location.state?.registered && (
          <p className="auth-note">
            Account created. Log in with your new credentials.
          </p>
        )}
        {location.state?.expired && (
          <p className="auth-note">Your session has expired. Log in again.</p>
        )}
        {location.state?.reset && (
          <p className="auth-note">
            Password updated. Log in with your new password.
          </p>
        )}
        {error && (
          <p className="inline-error" role="alert">
            {error}
          </p>
        )}

        <form className="auth-form" onSubmit={handleSubmit} noValidate>
          <div className={`field${visibleError("email") ? " field--invalid" : ""}`}>
            <label className="field-label" htmlFor="login-email">
              Email
            </label>
            <input
              id="login-email"
              className="input"
              name="email"
              type="email"
              autoComplete="email"
              inputMode="email"
              value={form.email}
              onChange={handleChange}
              onBlur={handleBlur}
              aria-invalid={Boolean(visibleError("email"))}
              aria-describedby={
                visibleError("email") ? "login-email-error" : undefined
              }
              required
            />
            {visibleError("email") && (
              <span className="field-error" id="login-email-error" role="alert">
                {visibleError("email")}
              </span>
            )}
          </div>

          <PasswordField
            id="login-password"
            name="password"
            label="Password"
            value={form.password}
            onChange={handleChange}
            onBlur={handleBlur}
            error={visibleError("password")}
            autoComplete="current-password"
          />

          <div className="auth-inline-action">
            <button
              type="button"
              className="field-link"
              onClick={() => navigate("/forgot-password")}
            >
              Forgot password?
            </button>
          </div>

          <button
            type="submit"
            className="btn btn-primary btn-block"
            disabled={busy}
          >
            {busy && <Loader2 size={15} className="spin" aria-hidden="true" />}
            {busy ? "Logging in…" : "Log In"}
          </button>
        </form>

        <p className="auth-footer">
          Don&apos;t have an account? <Link to="/signup">Sign up</Link>
        </p>
      </section>
    </main>
  );
}
