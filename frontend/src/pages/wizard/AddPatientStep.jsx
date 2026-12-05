import { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Activity,
  ArrowRight,
  BedDouble,
  Cake,
  CalendarDays,
  Clock,
  Droplet,
  FlaskConical,
  Gauge,
  Hash,
  HeartPulse,
  Info,
  Scale,
  TestTube,
  User,
  UserPlus,
  Users,
} from "lucide-react";
import WizardLayout from "../../wizard/WizardLayout";
import { useWizard } from "../../wizard/WizardContext";
import {
  FORM_GROUPS,
  fieldByName,
  sanitizeFieldValue,
} from "../../wizard/draft";

// One icon set shared by field labels and section headers.
const ICONS = {
  activity: Activity,
  bed: BedDouble,
  cake: Cake,
  calendar: CalendarDays,
  clock: Clock,
  droplet: Droplet,
  flask: FlaskConical,
  gauge: Gauge,
  hash: Hash,
  heart: HeartPulse,
  scale: Scale,
  tube: TestTube,
  user: User,
  users: Users,
};

function displayValue(field, value) {
  const text = String(value ?? "");
  if (field.prefix === "ICU-") return text.replace(/^ICU-/, "");
  if (field.prefix === "#") return text.replace(/^#/, "");
  return text;
}

function inputModeFor(field) {
  if (field.prefix === "ICU-" || field.prefix === "#") return "numeric";
  if (field.type !== "number") return undefined;
  return field.integer ? "numeric" : "decimal";
}

function FieldControl({ field, value, error, onChange, onBlur }) {
  const Icon = ICONS[field.icon];
  const usesPrefix = Boolean(field.prefix);
  const numeric = field.type === "number" || usesPrefix;

  const common = {
    id: `field-${field.name}`,
    name: field.name,
    value: usesPrefix ? displayValue(field, value) : value,
    onChange: (event) =>
      onChange(field.name, sanitizeFieldValue(field, event.target.value)),
    onBlur: () => onBlur(field.name),
    "aria-invalid": Boolean(error),
  };

  const control = (
    <input
      className="input"
      type={numeric ? "text" : field.type}
      inputMode={inputModeFor(field)}
      maxLength={field.maxLength}
      placeholder={field.placeholder}
      autoComplete={field.autoComplete}
      {...common}
    />
  );

  return (
    <label className={`field${error ? " field--invalid" : ""}`}>
      <span className="field-label">
        {Icon && (
          <span className="field-icon" aria-hidden="true">
            <Icon size={14} />
          </span>
        )}
        <span className="field-label-text">
          {field.label}
          {field.unit && <span className="field-unit"> ({field.unit})</span>}
        </span>
        {field.tip && (
          <span
            className="info-tip"
            tabIndex={0}
            role="note"
            aria-label={`${field.label}: ${field.tip}`}
            data-tip={field.tip}
          >
            <Info size={13} aria-hidden="true" />
          </span>
        )}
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
      ) : usesPrefix ? (
        <span className="input-prefix-group">
          <span className="input-prefix" aria-hidden="true">
            {field.prefix}
          </span>
          {control}
        </span>
      ) : (
        control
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
    hasChanges,
  } = useWizard();
  const [touched, setTouched] = useState({});
  const editing = mode === "existing";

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
    // Submit validation: reveal every outstanding error at once.
    if (!draftValid) {
      const allTouched = Object.fromEntries(
        Object.keys(draftErrors).map((name) => [name, true]),
      );
      setTouched((previous) => ({ ...previous, ...allTouched }));
      return;
    }
    completeStep(1);
    navigate("/wizard/confirm");
  }

  return (
    <WizardLayout
      icon={UserPlus}
      title={editing ? "Edit Patient Details" : "Add Patient"}
      subtitle={
        editing
          ? "Every field below is editable. Leaving them unchanged shows the existing recommendation; changing any value generates a new one."
          : "Record who the patient is, then add the bedside values for this time step."
      }
      actionsTop={
        <span
          className={`form-hint${draftValid ? " form-hint--ok" : ""}`}
          role="status"
        >
          {draftValid
            ? editing && hasChanges
              ? "Changes ready — confirming will generate a new recommendation."
              : editing
                ? "No changes yet — confirming will show the existing recommendation."
                : "Looks good — everything is ready to continue."
            : "Almost there! Please fill in the required fields."}
        </span>
      }
      actions={
        <div className="wizard-actions-right">
          <button
            type="button"
            className="btn btn-primary"
            onClick={handleNext}
          >
            Next: Confirm Details
            <ArrowRight size={15} aria-hidden="true" />
          </button>
        </div>
      }
    >
      {editing && (
        <div className="banner">
          <Info size={16} aria-hidden="true" />
          <span>
            Editing a stored patient. Any change creates a fresh patient state
            and a new policy recommendation.
          </span>
        </div>
      )}

      <div className="form-sections">
        {FORM_GROUPS.map((group) => {
          const GroupIcon = ICONS[group.icon];
          return (
            <section className="card form-section" key={group.key}>
              <header className="form-section-head">
                <span className="form-section-icon" aria-hidden="true">
                  <GroupIcon size={18} />
                </span>
                <div>
                  <h2 className="form-section-title">{group.title}</h2>
                  <p className="form-section-subtitle">{group.description}</p>
                </div>
              </header>

              <div className="field-grid">
                {group.fields.map((name) => {
                  const field = fieldByName(name);
                  if (!field) return null;
                  return (
                    <FieldControl
                      key={field.name}
                      field={field}
                      value={draft[field.name]}
                      error={errorFor(field.name)}
                      onChange={setField}
                      onBlur={handleBlur}
                    />
                  );
                })}
              </div>
            </section>
          );
        })}
      </div>
    </WizardLayout>
  );
}
