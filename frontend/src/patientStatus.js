// Clinician-editable patient status. The same four values are accepted by the
// backend PATCH /patients/{id}/status route. New patients must have one chosen
// explicitly in Add Patient; the default below is only a display fallback for
// old or incomplete records.
export const PATIENT_STATUSES = [
  "Stable",
  "Monitoring",
  "Critical",
  "Discharged",
];

export const DEFAULT_PATIENT_STATUS = "Stable";

export function statusTone(status) {
  switch (status) {
    case "Critical":
      return "flag";
    case "Discharged":
      return "muted";
    case "Monitoring":
      return "neutral";
    case "Stable":
    default:
      return "safe";
  }
}
