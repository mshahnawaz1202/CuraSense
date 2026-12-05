// Clinician-editable patient status. The same four values are accepted by the
// backend PATCH /patients/{id}/status route and default to "Stable".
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
