import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  CalendarDays,
  KeyRound,
  Loader2,
  LogOut,
  Mail,
  ShieldCheck,
  UserRound,
} from "lucide-react";
import * as api from "../api";
import { clearSession, loadSession, updateClinician } from "../auth";
import OtpInput from "../components/OtpInput";
import { displayName, formatDateTime, initials } from "../format";
import { validateEmail, validateFullName } from "../validation";

export default function Profile() {
  const navigate = useNavigate();
  const session = loadSession();
  const [clinician, setClinician] = useState(session?.clinician ?? null);
  const [leaving, setLeaving] = useState(false);

  const [nameValue, setNameValue] = useState(clinician?.full_name ?? "");
  const [nameState, setNameState] = useState({
    busy: false,
    error: null,
    success: null,
  });

  const [emailValue, setEmailValue] = useState("");
  const [otpValue, setOtpValue] = useState("");
  const [emailStage, setEmailStage] = useState("idle");
  const [emailNote, setEmailNote] = useState(null);
  const [emailState, setEmailState] = useState({
    busy: false,
    error: null,
    success: null,
  });

  function handleExpired() {
    clearSession();
    navigate("/login", { replace: true, state: { expired: true } });
  }

  async function handleLogout() {
    setLeaving(true);
    try {
      if (session?.token) await api.logout(session.token);
    } catch {
      // Tokens are stateless: a failed call still means drop the client copy.
    } finally {
      clearSession();
      navigate("/login", { replace: true });
    }
  }

  async function saveName(event) {
    event.preventDefault();
    const error = validateFullName(nameValue);
    if (error) {
      setNameState({ busy: false, error, success: null });
      return;
    }
    setNameState({ busy: true, error: null, success: null });
    try {
      const updated = await api.updateProfile(
        { full_name: nameValue.trim() },
        session?.token,
      );
      setClinician(updated);
      updateClinician(updated);
      setNameState({
        busy: false,
        error: null,
        success: "Full name updated.",
      });
    } catch (failure) {
      if (failure.status === 401) {
        handleExpired();
        return;
      }
      setNameState({
        busy: false,
        error: api.errorText(failure),
        success: null,
      });
    }
  }

  async function sendCode(event) {
    event.preventDefault();
    const error = validateEmail(emailValue);
    if (error) {
      setEmailState({ busy: false, error, success: null });
      return;
    }
    setEmailState({ busy: true, error: null, success: null });
    try {
      const started = await api.startEmailChange(
        { new_email: emailValue.trim() },
        session?.token,
      );
      setEmailStage("sent");
      setOtpValue("");
      setEmailNote(
        started.delivery === "console"
          ? "SMTP is not configured, so the code was written to the backend console log."
          : `A six-digit code was sent to ${started.email}.`,
      );
      setEmailState({ busy: false, error: null, success: null });
    } catch (failure) {
      if (failure.status === 401) {
        handleExpired();
        return;
      }
      setEmailState({
        busy: false,
        error: api.errorText(failure),
        success: null,
      });
    }
  }

  async function verifyCode(event) {
    event.preventDefault();
    if (!/^\d{6}$/.test(otpValue.trim())) {
      setEmailState({
        busy: false,
        error: "Enter the six-digit code.",
        success: null,
      });
      return;
    }
    setEmailState({ busy: true, error: null, success: null });
    try {
      const updated = await api.verifyEmailChange(
        { otp: otpValue.trim() },
        session?.token,
      );
      setClinician(updated);
      updateClinician(updated);
      setEmailStage("idle");
      setEmailValue("");
      setOtpValue("");
      setEmailNote(null);
      setEmailState({
        busy: false,
        error: null,
        success: "Email address updated.",
      });
    } catch (failure) {
      if (
        failure.status === 401 &&
        /authenticated|session token/i.test(String(failure.payload?.detail ?? ""))
      ) {
        handleExpired();
        return;
      }
      setEmailState({
        busy: false,
        error: api.errorText(failure),
        success: null,
      });
    }
  }

  return (
    <div className="page profile-page">
      <header className="page-heading">
        <div>
          <p className="eyebrow">Clinician Account</p>
          <h1 className="page-title">Profile</h1>
          <p className="page-subtitle">
            Your account details and security settings.
          </p>
        </div>
        <Link className="btn btn-secondary" to="/dashboard">
          <ArrowLeft size={15} aria-hidden="true" />
          Back to Dashboard
        </Link>
      </header>

      <div className="profile-grid">
        <section className="card profile-card">
          <div className="profile-hero">
            <span className="avatar avatar--lg" aria-hidden="true">
              {initials(clinician)}
            </span>
            <div>
              <h2 className="profile-name">{displayName(clinician)}</h2>
              <p className="profile-role">Clinician account</p>
              <span className="badge badge--safe">
                <ShieldCheck size={12} aria-hidden="true" />
                Verified session
              </span>
            </div>
          </div>

          <dl className="profile-details">
            <div className="profile-detail">
              <dt>
                <UserRound size={14} aria-hidden="true" />
                Full name
              </dt>
              <dd>{clinician?.full_name || "Not recorded"}</dd>
            </div>
            <div className="profile-detail">
              <dt>
                <Mail size={14} aria-hidden="true" />
                Email
              </dt>
              <dd>{clinician?.email || "Not recorded"}</dd>
            </div>
            <div className="profile-detail">
              <dt>
                <CalendarDays size={14} aria-hidden="true" />
                Member since
              </dt>
              <dd>{formatDateTime(clinician?.created_at)}</dd>
            </div>
            <div className="profile-detail">
              <dt>
                <ShieldCheck size={14} aria-hidden="true" />
                Clinician ID
              </dt>
              <dd>
                {clinician?.clinician_id != null
                  ? `CS-${String(clinician.clinician_id).padStart(2, "0")}`
                  : "—"}
              </dd>
            </div>
          </dl>
        </section>

        <section className="card profile-security">
          <div className="card-head">
            <div>
              <h2 className="card-title">Security</h2>
              <p className="card-subtitle">
                Manage the password used to sign in to CuraSense.
              </p>
            </div>
          </div>

          <button
            type="button"
            className="btn btn-primary btn-block"
            onClick={() => navigate("/profile/reset-password")}
          >
            <KeyRound size={15} aria-hidden="true" />
            Reset Password
          </button>

          <p className="profile-security-note">
            You can make two incorrect old-password attempts per day. After that,
            reset is locked until the next day.
          </p>

          <div className="profile-divider" aria-hidden="true" />

          <button
            type="button"
            className="btn btn-secondary btn-block"
            onClick={handleLogout}
            disabled={leaving}
          >
            {leaving ? (
              <Loader2 size={15} className="spin" aria-hidden="true" />
            ) : (
              <LogOut size={15} aria-hidden="true" />
            )}
            {leaving ? "Signing out…" : "Log out"}
          </button>
        </section>

        <section className="card profile-edit">
          <div className="card-head">
            <div>
              <h2 className="card-title">Account details</h2>
              <p className="card-subtitle">
                Update your name immediately, or change your email with a
                six-digit verification code sent to the new address.
              </p>
            </div>
          </div>

          <form className="profile-edit-form" onSubmit={saveName} noValidate>
            <div className="field">
              <label className="field-label" htmlFor="profile-full-name">
                Full name
              </label>
              <input
                id="profile-full-name"
                className="input"
                name="full_name"
                type="text"
                autoComplete="name"
                value={nameValue}
                onChange={(event) => {
                  setNameValue(event.target.value);
                  setNameState({ busy: false, error: null, success: null });
                }}
              />
              {nameState.error && (
                <span className="field-error" role="alert">
                  {nameState.error}
                </span>
              )}
              {nameState.success && (
                <span className="field-hint">{nameState.success}</span>
              )}
            </div>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={nameState.busy}
            >
              {nameState.busy && (
                <Loader2 size={15} className="spin" aria-hidden="true" />
              )}
              Save name
            </button>
          </form>

          <div className="profile-divider" aria-hidden="true" />

          <form className="profile-edit-form" onSubmit={sendCode} noValidate>
            <div className="field">
              <label className="field-label" htmlFor="profile-email">
                New email
              </label>
              <input
                id="profile-email"
                className="input"
                name="email"
                type="email"
                autoComplete="email"
                inputMode="email"
                placeholder={clinician?.email ?? "you@hospital.org"}
                value={emailValue}
                onChange={(event) => {
                  setEmailValue(event.target.value);
                  setEmailState({ busy: false, error: null, success: null });
                }}
              />
            </div>
            <button
              type="submit"
              className="btn btn-secondary"
              disabled={emailState.busy}
            >
              {emailState.busy && (
                <Loader2 size={15} className="spin" aria-hidden="true" />
              )}
              Send verification code
            </button>
          </form>

          {emailStage === "sent" && (
            <form className="profile-edit-form" onSubmit={verifyCode} noValidate>
              <div className="field">
                <label className="field-label" htmlFor="profile-email-otp">
                  Verification code
                </label>
                <OtpInput
                  id="profile-email-otp"
                  value={otpValue}
                  onChange={(next) => {
                    setOtpValue(next);
                    setEmailState({ busy: false, error: null, success: null });
                  }}
                  disabled={emailState.busy}
                />
                {emailNote && <span className="field-hint">{emailNote}</span>}
              </div>
              <button
                type="submit"
                className="btn btn-primary"
                disabled={emailState.busy}
              >
                {emailState.busy && (
                  <Loader2 size={15} className="spin" aria-hidden="true" />
                )}
                Verify and save email
              </button>
            </form>
          )}

          {emailState.error && (
            <p className="inline-error" role="alert">
              {emailState.error}
            </p>
          )}
          {emailState.success && (
            <p className="field-hint" role="status">
              {emailState.success}
            </p>
          )}
        </section>
      </div>
    </div>
  );
}
