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

export function patientName(patient) {
  return patient?.full_name ?? "Unnamed patient";
}

// MRNs are six numeric digits. The stored bigint loses leading zeros, so pad
// every display (and the editable draft) back to the six-digit form.
export function formatMrn(patientId) {
  return String(patientId ?? "").padStart(6, "0");
}

export function sepsisCell(patient) {
  if (patient?.sepsis_day == null && patient?.hours_post_triage == null) {
    return "—";
  }
  return `Day ${patient?.sepsis_day ?? "—"} · Hour ${
    patient?.hours_post_triage ?? "—"
  }`;
}

export function lastAssessed(recommendation) {
  return recommendation?.created_at
    ? formatDateTime(recommendation.created_at)
    : "—";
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

// Provenance shown beside stored states (FR-01). Never guesses a source:
// unknown/absent values are displayed as such.
export function isMimicSource(sourceId) {
  return Boolean(sourceId && /^mimic/i.test(String(sourceId)));
}

export function sourceLabel(sourceId) {
  if (!sourceId) return "Source not recorded";
  if (isMimicSource(sourceId)) return "MIMIC-IV derived";
  if (String(sourceId).startsWith("manual")) return "Manual entry";
  return String(sourceId);
}

// De-identified dataset identifiers shown beside a MIMIC-derived state.
export function mimicProvenance(sourceId, context) {
  if (!isMimicSource(sourceId) || !context) return null;
  const parts = [];
  if (context.subject_id != null) parts.push(`subject ${context.subject_id}`);
  if (context.hadm_id != null) parts.push(`admission ${context.hadm_id}`);
  if (context.stay_id != null) parts.push(`stay ${context.stay_id}`);
  return parts.length ? parts.join(" · ") : null;
}

export function imputedFeatures(state) {
  if (Array.isArray(state?.imputed_features) && state.imputed_features.length) {
    return state.imputed_features;
  }
  const observed = state?.observed_features;
  if (!observed || typeof observed !== "object") return [];
  return Object.entries(observed)
    .filter(([, present]) => present === false)
    .map(([name]) => name);
}
