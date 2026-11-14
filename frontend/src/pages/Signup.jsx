import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import * as api from "../api";

export default function Signup() {
  const navigate = useNavigate();
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    password: "",
    confirm: "",
  });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  function handleChange(event) {
    setForm({ ...form, [event.target.name]: event.target.value });
  }

  function validate() {
    if (form.password.length < 8) {
      return "Password must be at least 8 characters.";
    }
    // bcrypt hashes at most 72 bytes; the API rejects longer input outright.
    if (new TextEncoder().encode(form.password).length > 72) {
      return "Password must be at most 72 bytes.";
    }
    if (form.password !== form.confirm) {
      return "Passwords do not match.";
    }
    return null;
  }

  async function handleSubmit(event) {
    event.preventDefault();
    const problem = validate();
    if (problem) {
      setError(problem);
      return;
    }

    setError(null);
    setBusy(true);
    try {
      await api.signup({
        email: form.email.trim(),
        password: form.password,
        full_name: form.full_name.trim() || null,
      });
      navigate("/login", {
        replace: true,
        state: { email: form.email.trim().toLowerCase(), registered: true },
      });
    } catch (err) {
      setError(
        err.status === 409
          ? "An account with this email already exists."
          : api.errorText(err),
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-page">
      <div className="auth-card">
        <p className="auth-brand">CuraSense</p>
        <h1 className="auth-title">Create your account</h1>
        <p className="auth-subtitle">
          Clinician access to the research prototype.
        </p>

        {error && (
          <div className="alert alert-error" role="alert">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit}>
          <label className="field">
            <span>
              Full name <small>(optional)</small>
            </span>
            <input
              name="full_name"
              type="text"
              autoComplete="name"
              maxLength={255}
              value={form.full_name}
              onChange={handleChange}
            />
          </label>

          <label className="field">
            <span>Email</span>
            <input
              name="email"
              type="email"
              autoComplete="email"
              maxLength={255}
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
              autoComplete="new-password"
              minLength={8}
              value={form.password}
              onChange={handleChange}
              required
            />
            <small>At least 8 characters.</small>
          </label>

          <label className="field">
            <span>Confirm password</span>
            <input
              name="confirm"
              type="password"
              autoComplete="new-password"
              value={form.confirm}
              onChange={handleChange}
              required
            />
          </label>

          <button
            type="submit"
            className="button button-primary button-block"
            disabled={busy}
          >
            {busy ? "Creating account…" : "Create account"}
          </button>
        </form>

        <p className="auth-footer">
          Already registered? <Link to="/login">Sign in</Link>
        </p>
      </div>
    </main>
  );
}
