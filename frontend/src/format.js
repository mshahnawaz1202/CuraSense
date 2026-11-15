// Display helpers. No data is invented here: missing values render as an em dash.

export function formatDateTime(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatShortTime(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleTimeString(undefined, {
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function initials(clinician) {
  const name = clinician?.full_name?.trim();
  if (name) {
    const parts = name.split(/\s+/).filter(Boolean);
    const letters = parts.slice(0, 2).map((part) => part[0]);
    return letters.join("").toUpperCase();
  }
  return (clinician?.email?.[0] ?? "C").toUpperCase();
}

export function displayName(clinician) {
  if (!clinician) return "Clinician";
  return clinician.full_name?.trim() || clinician.email || "Clinician";
}

export function demographic(patient) {
  if (!patient) return "Not recorded";
  const age = patient.age ?? "—";
  const sex = patient.sex ?? "—";
  const weight = patient.weight_kg != null ? `${patient.weight_kg} kg` : "—";
  if (patient.age == null && !patient.sex && patient.weight_kg == null) {
    return "Not recorded";
  }
  return `${age} / ${sex} · ${weight}`;
}

export function demographicFromDraft(draft) {
  if (!draft) return "Not recorded";
  const age = draft.age || "—";
  const sex = draft.sex || "—";
  const weight = draft.weight_kg ? `${draft.weight_kg} kg` : "—";
  if (!draft.age && !draft.sex && !draft.weight_kg) return "Not recorded";
  return `${age} / ${sex} · ${weight}`;
}

export function sepsisClock(patient) {
  if (!patient) return "Sepsis clock not recorded";
  const day = patient.sepsis_day;
  const hour = patient.hours_post_triage;
  if (day == null && hour == null) return "Sepsis clock not recorded";
  return `Sepsis Day ${day ?? "—"} · Hour ${hour ?? "—"} post-triage`;
}

export function sepsisClockFromDraft(draft) {
  if (!draft) return "Sepsis clock not recorded";
  if (!draft.sepsis_day && !draft.hours_post_triage) {
    return "Sepsis clock not recorded";
  }
  return `Sepsis Day ${draft.sepsis_day || "—"} · Hour ${
    draft.hours_post_triage || "—"
  } post-triage`;
}
