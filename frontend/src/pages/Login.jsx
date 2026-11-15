import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { Loader2 } from "lucide-react";
import * as api from "../api";
import { isSessionValid, loadSession, saveSession } from "../auth";
import Logo from "../components/Logo";

export default function Login() {
  const navigate = useNavigate();
  const location = useLocation();
  const [form, setForm] = useState({
    email: location.state?.email ?? "",
    password: "",
  });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const requested =
    typeof location.state?.from === "string" ? location.state.from : "";
  const from =
    requested && !requested.startsWith("/login") && !requested.startsWith("/signup")
      ? requested
      : "/dashboard";

  // Already signed in (e.g. the clinician navigated back to /login).
  if (isSessionValid(loadSession())) {
    return <Navigate to={from} replace />;
  }

  function handleChange(event) {
    setForm({ ...form, [event.target.name]: event.target.value });
  }

  async function handleSubmit(event) {
    event.preventDefault();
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
    <main className="auth-page">
      <section className="auth-card">
        <Logo variant="auth" />

        <h1 className="auth-title">Clinician Log In</h1>
        <p className="auth-subtitle">Access the CuraSense clinical dashboard.</p>

        {location.state?.registered && (
          <p className="auth-note">
            Account created. Log in with your new credentials.
          </p>
        )}
        {location.state?.expired && (
          <p className="auth-note">Your session has expired. Log in again.</p>
        )}
        {error && (
          <p className="inline-error" role="alert">
            {error}
          </p>
        )}

        <form className="auth-form" onSubmit={handleSubmit}>
          <label className="field">
            <span className="field-label">Email</span>
            <input
              className="input"
              name="email"
              type="email"
              autoComplete="email"
              value={form.email}
              onChange={handleChange}
              required
            />
          </label>

          <label className="field">
            <span className="field-label">Password</span>
            <input
              className="input"
              name="password"
              type="password"
              autoComplete="current-password"
              value={form.password}
              onChange={handleChange}
              required
            />
          </label>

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
