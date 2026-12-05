import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { ArrowLeft, KeyRound, Loader2, MailCheck } from "lucide-react";
import * as api from "../api";
import { isSessionValid, loadSession } from "../auth";
import Logo from "../components/Logo";
import OtpInput from "../components/OtpInput";
import PasswordField from "../components/PasswordField";
import { validateEmail, validatePassword } from "../validation";

export default function ForgotPassword() {
  const navigate = useNavigate();
  const [step, setStep] = useState(1);
  const [email, setEmail] = useState("");
  const [otp, setOtp] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [form, setForm] = useState({ new_password: "", confirm_password: "" });
  const [touched, setTouched] = useState({});
  const [error, setError] = useState(null);
  const [note, setNote] = useState(null);
  const [busy, setBusy] = useState(false);

  if (isSessionValid(loadSession())) {
    return <Navigate to="/dashboard" replace />;
  }

  const emailError = validateEmail(email);
  const passwordErrors = {
    new_password: validatePassword(form.new_password),
    confirm_password: !form.confirm_password
      ? "Confirm new password is required."
      : form.confirm_password !== form.new_password
        ? "Password does not match."
        : null,
  };

  function visible(name, message) {
    if (!message) return undefined;
    if (touched[name]) return message;
    return String(form[name] ?? "").trim() ? message : undefined;
  }

  async function requestCode(event) {
    event?.preventDefault();
    if (emailError) {
      setError(emailError);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.forgotPassword({ email: email.trim() });
      setStep(2);
      setOtp("");
      setNote(
        "If that email belongs to a clinician account, a six-digit code is on its way. Enter it below to continue.",
      );
    } catch (failure) {
      setError(api.errorText(failure));
    } finally {
      setBusy(false);
    }
  }

  async function verifyCode(event) {
    event.preventDefault();
    if (!/^\d{6}$/.test(otp)) {
      setError("Enter the six-digit code.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const result = await api.verifyPasswordReset({
        email: email.trim(),
        otp,
      });
      setResetToken(result.reset_token);
      setStep(3);
      setNote(null);
    } catch (failure) {
      setError(api.errorText(failure));
    } finally {
      setBusy(false);
    }
  }

  async function savePassword(event) {
    event.preventDefault();
    setTouched({ new_password: true, confirm_password: true });
    if (Object.values(passwordErrors).some(Boolean)) {
      setError("Please fix the highlighted fields before saving the password.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.resetPasswordWithToken({
        reset_token: resetToken,
        new_password: form.new_password,
        confirm_password: form.confirm_password,
      });
      navigate("/login", { replace: true, state: { reset: true, email } });
    } catch (failure) {
      setError(api.errorText(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-page">
      <section className="auth-card">
        <Logo variant="auth" />
        <h1 className="auth-title">Forgot Password</h1>
        <p className="auth-subtitle">
          {step === 1 && "Enter the email address on your clinician account."}
          {step === 2 && "Enter the six-digit code sent to your email."}
          {step === 3 && "Choose a new password, then confirm it."}
        </p>

        {note && <p className="auth-note">{note}</p>}
        {error && (
          <p className="inline-error" role="alert">
            {error}
          </p>
        )}

        {step === 1 && (
          <form className="auth-form" onSubmit={requestCode} noValidate>
            <div className="field">
              <label className="field-label" htmlFor="forgot-email">
                Email
              </label>
              <input
                id="forgot-email"
                className="input"
                name="email"
                type="email"
                autoComplete="email"
                inputMode="email"
                value={email}
                onChange={(event) => {
                  setEmail(event.target.value);
                  setError(null);
                }}
                required
              />
            </div>
            <button
              type="submit"
              className="btn btn-primary btn-block"
              disabled={busy}
            >
              {busy && <Loader2 size={15} className="spin" aria-hidden="true" />}
              {busy ? "Sending code…" : "Send code"}
            </button>
          </form>
        )}

        {step === 2 && (
          <form className="auth-form" onSubmit={verifyCode} noValidate>
            <div className="field">
              <label className="field-label" htmlFor="forgot-otp">
                Six-digit code
              </label>
              <OtpInput
                id="forgot-otp"
                value={otp}
                onChange={(next) => {
                  setOtp(next);
                  setError(null);
                }}
                disabled={busy}
              />
            </div>
            <button
              type="submit"
              className="btn btn-primary btn-block"
              disabled={busy}
            >
              {busy && <Loader2 size={15} className="spin" aria-hidden="true" />}
              {busy ? "Verifying…" : "Verify code"}
            </button>
            <div className="auth-inline-action">
              <button
                type="button"
                className="field-link"
                onClick={requestCode}
                disabled={busy}
              >
                Resend code
              </button>
            </div>
          </form>
        )}

        {step === 3 && (
          <form className="auth-form" onSubmit={savePassword} noValidate>
            <PasswordField
              id="forgot-new-password"
              name="new_password"
              label="New Password"
              value={form.new_password}
              onChange={(event) =>
                setForm({ ...form, new_password: event.target.value })
              }
              onBlur={(event) =>
                setTouched({ ...touched, [event.target.name]: true })
              }
              error={visible("new_password", passwordErrors.new_password)}
              autoComplete="new-password"
              meter
            />
            <PasswordField
              id="forgot-confirm-password"
              name="confirm_password"
              label="Confirm New Password"
              value={form.confirm_password}
              onChange={(event) =>
                setForm({ ...form, confirm_password: event.target.value })
              }
              onBlur={(event) =>
                setTouched({ ...touched, [event.target.name]: true })
              }
              error={visible("confirm_password", passwordErrors.confirm_password)}
              autoComplete="new-password"
            />
            <button
              type="submit"
              className="btn btn-primary btn-block"
              disabled={busy}
            >
              {busy && <Loader2 size={15} className="spin" aria-hidden="true" />}
              {busy ? "Saving…" : "Save new password"}
            </button>
          </form>
        )}

        <p className="auth-footer">
          <Link to="/login">
            <ArrowLeft size={13} aria-hidden="true" /> Back to login
          </Link>
        </p>

        <p className="auth-footer auth-footer--muted">
          <KeyRound size={12} aria-hidden="true" /> Signed in already? Reset your
          password from Profile.
        </p>
        <p className="auth-footer auth-footer--muted">
          <MailCheck size={12} aria-hidden="true" /> Codes expire after 10 minutes.
        </p>
      </section>
    </main>
  );
}
