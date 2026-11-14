import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import * as api from "../api";
import { isSessionValid, loadSession, saveSession } from "../auth";

export default function Login() {
  const navigate = useNavigate();
  const location = useLocation();
  const [form, setForm] = useState({
    email: location.state?.email ?? "",
    password: "",
  });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const from =
    typeof location.state?.from === "string"
      ? location.state.from
      : "/dashboard";

  // Already signed in (e.g. the user navigated back to /login).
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
    } catch (err) {
      setError(
        err.status === 401 ? "Invalid email or password" : api.errorText(err),
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-page">
      <div className="auth-card">
        <p className="auth-brand">CuraSense</p>
        <h1 className="auth-title">Clinician sign in</h1>
        <p className="auth-subtitle">
          Research prototype — not medical advice.
        </p>

        {location.state?.registered && (
          <div className="alert alert-success">
            Account created. Sign in with your new credentials.
          </div>
        )}
        {location.state?.expired && (
          <div className="alert alert-error">
            Your session has expired. Please sign in again.
          </div>
        )}
        {error && (
          <div className="alert alert-error" role="alert">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit}>
          <label className="field">
            <span>Email</span>
            <input
              name="email"
              type="email"
              autoComplete="email"
              value={form.email}
              onChange={handleChange}
              required
            />
          </label>

          <label className="field">
            <span>Password</span>
            <input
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
            className="button button-primary button-block"
            disabled={busy}
          >
            {busy ? "Signing in…" : "Sign in"}
          </button>
        </form>

        <p className="auth-footer">
          No account yet? <Link to="/signup">Create one</Link>
        </p>
      </div>
    </main>
  );
}
