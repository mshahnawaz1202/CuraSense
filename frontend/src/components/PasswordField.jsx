import { useState } from "react";
import { Eye, EyeOff } from "lucide-react";
import { passwordStrength } from "../validation";

// Password input with an explicit show/hide control. Visibility always starts
// hidden, matching the requirement that the eye toggle is off by default.
export default function PasswordField({
  id,
  name,
  label,
  value,
  onChange,
  onBlur,
  error,
  autoComplete = "new-password",
  placeholder = "",
  meter = false,
  hint,
  disabled = false,
}) {
  const [visible, setVisible] = useState(false);
  const strength = passwordStrength(value);
  const showMeter = meter && String(value ?? "").length > 0;
  const describedBy = error
    ? `${id}-error`
    : showMeter
      ? `${id}-strength`
      : undefined;

  return (
    <div className={`field${error ? " field--invalid" : ""}`}>
      <label className="field-label" htmlFor={id}>
        {label}
      </label>

      <div className="password-control">
        <input
          id={id}
          name={name}
          className="input password-input"
          type={visible ? "text" : "password"}
          value={value}
          onChange={onChange}
          onBlur={onBlur}
          autoComplete={autoComplete}
          placeholder={placeholder}
          disabled={disabled}
          aria-invalid={Boolean(error)}
          aria-describedby={describedBy}
        />
        <button
          type="button"
          className="password-toggle"
          onClick={() => setVisible((previous) => !previous)}
          aria-label={visible ? "Hide password" : "Show password"}
          aria-pressed={visible}
          disabled={disabled}
        >
          {visible ? (
            <EyeOff size={16} aria-hidden="true" />
          ) : (
            <Eye size={16} aria-hidden="true" />
          )}
        </button>
      </div>

      {showMeter && (
        <div
          className="password-strength"
          id={`${id}-strength`}
          aria-live="polite"
        >
          <div className="password-strength-bars" data-level={strength.score}>
            {[1, 2, 3, 4].map((step) => (
              <span
                key={step}
                className={`password-strength-bar${
                  step <= strength.score ? " is-on" : ""
                }`}
              />
            ))}
          </div>
          <span className="password-strength-label">{strength.label}</span>
        </div>
      )}

      {error ? (
        <span className="field-error" id={`${id}-error`} role="alert">
          {error}
        </span>
      ) : (
        hint && <span className="field-hint">{hint}</span>
      )}
    </div>
  );
}
