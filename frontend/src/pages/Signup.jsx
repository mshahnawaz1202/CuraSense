import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Loader2 } from "lucide-react";
import * as api from "../api";
import { saveSession } from "../auth";
import Logo from "../components/Logo";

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
    if (!form.full_name.trim()) {
      return "Full name is required.";
    }
    if (form.password.length < 8) {
      return "Password must be at least 8 characters.";
    }
    if (!/[A-Za-z]/.test(form.password) || !/[0-9]/.test(form.password)) {
      return "Password must include at least one letter and one number.";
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
    <main className="auth-page">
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

        <form className="auth-form" onSubmit={handleSubmit}>
          <label className="field">
            <span className="field-label">Full name</span>
            <input
              className="input"
              name="full_name"
              type="text"
              autoComplete="name"
              maxLength={255}
              value={form.full_name}
              onChange={handleChange}
              required
            />
          </label>

          <label className="field">
            <span className="field-label">Email</span>
            <input
              className="input"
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
            <span className="field-label">Password</span>
            <input
              className="input"
              name="password"
              type="password"
              autoComplete="new-password"
              minLength={8}
              value={form.password}
              onChange={handleChange}
              required
            />
            <span className="field-hint">
              At least 8 characters, including a letter and a number.
            </span>
          </label>

          <label className="field">
            <span className="field-label">Confirm password</span>
            <input
              className="input"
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
