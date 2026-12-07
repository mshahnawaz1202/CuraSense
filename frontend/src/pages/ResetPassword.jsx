import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft, KeyRound, Loader2, ShieldAlert } from "lucide-react";
import * as api from "../api";
import { clearSession, loadSession } from "../auth";
import PasswordField from "../components/PasswordField";
import SuggestPassword from "../components/SuggestPassword";
import {
  generateStrongPassword,
  validatePassword,
} from "../validation";

export default function ResetPassword() {
  const navigate = useNavigate();
  const [form, setForm] = useState({
    old_password: "",
    new_password: "",
    confirm_password: "",
  });
  const [touched, setTouched] = useState({});
  const [suggested, setSuggested] = useState(() => generateStrongPassword());
  const [serverErrors, setServerErrors] = useState({});
  const [error, setError] = useState(null);
  const [locked, setLocked] = useState(false);
  const [busy, setBusy] = useState(false);

  const errors = {
    old_password: form.old_password ? null : "Old password is required.",
    new_password:
      validatePassword(form.new_password) ||
      (form.old_password && form.new_password === form.old_password
        ? "Old and new passwords cannot be same."
        : null),
    confirm_password: !form.confirm_password
      ? "Confirm new password is required."
      : form.confirm_password !== form.new_password
        ? "Password does not match."
        : null,
  };

  function fieldError(name) {
    if (serverErrors[name]) return serverErrors[name];
    if (!errors[name]) return undefined;
    if (touched[name]) return errors[name];
    return String(form[name] ?? "").trim() ? errors[name] : undefined;
  }

  function handleChange(event) {
    const { name, value } = event.target;
    setForm((previous) => ({ ...previous, [name]: value }));
    setServerErrors((previous) => ({ ...previous, [name]: undefined }));
    setError(null);
  }

  function handleBlur(event) {
    setTouched((previous) => ({ ...previous, [event.target.name]: true }));
  }

  function useSuggested() {
    setForm((previous) => ({
      ...previous,
      new_password: suggested,
      confirm_password: suggested,
    }));
    setServerErrors({});
    setTouched((previous) => ({
      ...previous,
      new_password: true,
      confirm_password: true,
    }));
  }

  function applyFailure(failure) {
    if (failure.status === 401) {
      setServerErrors({
        old_password: api.errorText(failure),
      });
      return;
    }
    if (failure.status === 429) {
      const message = api.errorText(failure);
      setLocked(true);
      setError(message);
      setServerErrors({ old_password: message });
      return;
    }

    const payloadErrors = failure.payload?.errors;
    if (Array.isArray(payloadErrors) && payloadErrors.length > 0) {
      const mapped = {};
      for (const item of payloadErrors) {
        const normalized = String(item.field ?? "").replace(/^body\./, "");
        if (normalized === "new_password") {
          mapped.new_password = item.message;
        } else if (normalized === "confirm_password") {
          mapped.confirm_password = item.message;
        } else if (normalized === "old_password") {
          mapped.old_password = item.message;
        } else {
          mapped.form = item.message;
        }
      }
      setServerErrors(mapped);
      if (mapped.form) setError(mapped.form);
      return;
    }

    setError(api.errorText(failure));
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setTouched({
      old_password: true,
      new_password: true,
      confirm_password: true,
    });

    if (locked) return;

    // Frontend rules mirror the API, including the exact new-password message.
    if (Object.values(errors).some(Boolean)) {
      setError("Please fix the highlighted fields before resetting the password.");
      return;
    }

    const token = loadSession()?.token;
    if (!token) {
      clearSession();
      navigate("/login", { replace: true, state: { expired: true } });
      return;
    }

    setBusy(true);
    setError(null);
    setServerErrors({});
    try {
      await api.resetPassword(
        {
          old_password: form.old_password,
          new_password: form.new_password,
          confirm_password: form.confirm_password,
        },
        token,
      );
      navigate("/dashboard", { replace: true });
    } catch (failure) {
      if (failure.status === 401 && !failure.payload?.errors) {
        // A 401 without field errors means the session itself expired.
        const message = api.errorText(failure);
        if (/old password/i.test(message) || /attempt/i.test(message)) {
          setServerErrors({ old_password: message });
        } else {
          clearSession();
          navigate("/login", { replace: true, state: { expired: true } });
        }
        return;
      }
      applyFailure(failure);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page reset-page">
      <header className="page-heading">
        <div>
          <p className="eyebrow">Clinician Account</p>
          <h1 className="page-title">Reset Password</h1>
          <p className="page-subtitle">
            Confirm your current password, then choose a new one. The eye toggle
            starts hidden, and the strength meter updates as you type.
          </p>
        </div>
        <Link className="btn btn-secondary" to="/dashboard">
          <ArrowLeft size={15} aria-hidden="true" />
          Back to Dashboard
        </Link>
      </header>

      <section className="card reset-card">
        <div className="card-head">
          <div>
            <h2 className="card-title">
              <span className="field-icon" aria-hidden="true">
                <KeyRound size={16} />
              </span>{" "}
              Change password
            </h2>
            <p className="card-subtitle">
              Two incorrect old-password attempts are allowed per day.
            </p>
          </div>
        </div>

        {error && (
          <div className="banner" role="alert">
            <ShieldAlert size={16} aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <form className="auth-form reset-form" onSubmit={handleSubmit} noValidate>
          <PasswordField
            id="reset-old-password"
            name="old_password"
            label="Old Password"
            value={form.old_password}
            onChange={handleChange}
            onBlur={handleBlur}
            error={fieldError("old_password")}
            autoComplete="current-password"
            disabled={locked || busy}
          />

          <PasswordField
            id="reset-new-password"
            name="new_password"
            label="New Password"
            value={form.new_password}
            onChange={handleChange}
            onBlur={handleBlur}
            error={fieldError("new_password")}
            autoComplete="new-password"
            meter
            disabled={locked || busy}
          />

          <PasswordField
            id="reset-confirm-password"
            name="confirm_password"
            label="Confirm New Password"
            value={form.confirm_password}
            onChange={handleChange}
            onBlur={handleBlur}
            error={fieldError("confirm_password")}
            autoComplete="new-password"
            disabled={locked || busy}
          />

          <SuggestPassword
            value={suggested}
            onGenerate={() => setSuggested(generateStrongPassword())}
            onUse={useSuggested}
          />

          <div className="reset-actions">
            <button
              type="submit"
              className="btn btn-primary"
              disabled={busy || locked}
            >
              {busy && <Loader2 size={15} className="spin" aria-hidden="true" />}
              {busy ? "Resetting…" : "Reset Password"}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
