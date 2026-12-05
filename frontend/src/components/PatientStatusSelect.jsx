import { DEFAULT_PATIENT_STATUS, PATIENT_STATUSES, statusTone } from "../patientStatus";

// Select styled as the dashboard badge. It stays usable on mobile and from the
// patient view, and never opens the row itself.
export default function PatientStatusSelect({
  value,
  onChange,
  disabled = false,
  label = "Patient status",
}) {
  const current = value || DEFAULT_PATIENT_STATUS;
  return (
    <select
      className={`status-select status-select--${statusTone(current)}`}
      value={current}
      onChange={(event) => onChange?.(event.target.value)}
      onClick={(event) => event.stopPropagation()}
      disabled={disabled}
      aria-label={label}
    >
      {PATIENT_STATUSES.map((status) => (
        <option key={status} value={status}>
          {status}
        </option>
      ))}
    </select>
  );
}
