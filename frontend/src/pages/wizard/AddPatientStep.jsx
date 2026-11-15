import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight, Info, UserPlus } from "lucide-react";
import WizardLayout from "../../wizard/WizardLayout";
import { useWizard } from "../../wizard/WizardContext";
import { CLINICAL_FIELDS, PATIENT_FIELDS } from "../../wizard/draft";

function FieldControl({ field, value, error, onChange, onBlur }) {
  const common = {
    id: `field-${field.name}`,
    name: field.name,
    value,
    onChange: (event) => onChange(field.name, event.target.value),
    onBlur: () => onBlur(field.name),
    "aria-invalid": Boolean(error),
  };

  return (
    <label className={`field${error ? " field--invalid" : ""}`}>
      <span className="field-label">
        {field.label}
        {field.unit && <span className="field-unit"> ({field.unit})</span>}
      </span>

      {field.type === "select" ? (
        <select className="input" {...common}>
          <option value="">Select…</option>
          {field.options.map((option) => (
            <option key={option} value={option}>
              {option}
            </option>
          ))}
        </select>
      ) : (
        <input
          className="input"
          type={field.type}
          inputMode={field.type === "number" ? "decimal" : undefined}
          step={field.type === "number" ? (field.integer ? 1 : "any") : undefined}
          min={field.min}
          max={field.max}
          maxLength={field.maxLength}
          placeholder={field.placeholder}
          autoComplete={field.autoComplete}
          {...common}
        />
      )}

      {error && <span className="field-error">{error}</span>}
    </label>
  );
}

export default function AddPatientStep() {
  const navigate = useNavigate();
  const {
    draft,
    draftErrors,
    draftValid,
    setField,
    completeStep,
    mode,
  } = useWizard();
  const [touched, setTouched] = useState({});

  function handleBlur(name) {
    setTouched((previous) => ({ ...previous, [name]: true }));
  }

  function errorFor(name) {
    const message = draftErrors[name];
    if (!message) return undefined;
    if (touched[name]) return message;
    // Out-of-range values surface immediately; "required" waits for blur.
    return String(draft[name] ?? "").trim() ? message : undefined;
  }

  function handleNext() {
    if (!draftValid) return;
    completeStep(1);
    navigate("/wizard/confirm");
  }

  return (
    <WizardLayout
      icon={UserPlus}
      title="Add Patient"
      subtitle="Record the bedside context and the clinical measurements for this time step."
      actions={
        <>
          <span className="form-hint">
            {draftValid
              ? "All fields valid."
              : "Complete all required fields to continue."}
          </span>
          <div className="wizard-actions-right">
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleNext}
              disabled={!draftValid}
            >
              Next: Confirm Details
              <ArrowRight size={15} aria-hidden="true" />
            </button>
          </div>
        </>
      }
    >
      {mode === "existing" && (
        <div className="banner">
          <Info size={16} aria-hidden="true" />
          <span>
            This form is prefilled from a stored patient. Confirming records a
            new state at the current time.
          </span>
        </div>
      )}

      <section className="card">
        <div className="card-head">
          <h2 className="card-title">Patient Info</h2>
        </div>
        <div className="field-grid">
          {PATIENT_FIELDS.map((field) => (
            <FieldControl
              key={field.name}
              field={field}
              value={draft[field.name]}
              error={errorFor(field.name)}
              onChange={setField}
              onBlur={handleBlur}
            />
          ))}
        </div>
      </section>

      <section className="card">
        <div className="card-head">
          <h2 className="card-title">Clinical Measurements</h2>
        </div>
        <div className="field-grid">
          {CLINICAL_FIELDS.map((field) => (
            <FieldControl
              key={field.name}
              field={field}
              value={draft[field.name]}
              error={errorFor(field.name)}
              onChange={setField}
              onBlur={handleBlur}
            />
          ))}
        </div>
      </section>
    </WizardLayout>
  );
}
