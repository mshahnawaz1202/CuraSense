// Wizard form definition, validation and payload construction.
//
// Ranges mirror backend/app/schemas.py (which in turn mirror the database CHECK
// constraints), so the UI rejects the same values the API would reject. The
// draft keeps every value as a string for controlled inputs; conversion happens
// once, in toStatePayload().

import { PATIENT_STATUSES } from "../patientStatus";

export const PATIENT_FIELDS = [
  {
    name: "full_name",
    label: "Patient name",
    type: "text",
    placeholder: "e.g. Shah Nawaz",
    maxLength: 120,
    autoComplete: "name",
    icon: "user",
    lettersOnly: true,
    tip: "Enter the patient's full name exactly as it appears on the medical record.",
  },
  {
    name: "status",
    label: "Patient status",
    type: "select",
    options: PATIENT_STATUSES,
    icon: "activity",
    tip: "Your own clinical judgment for this patient. CuraSense never assigns a patient status automatically.",
  },
  {
    name: "bed_number",
    label: "Bed number",
    type: "text",
    prefix: "ICU-",
    placeholder: "e.g. 04",
    maxLength: 6,
    autoComplete: "off",
    icon: "bed",
    digitsOnly: true,
    tip: "The ICU bed or bay identifier. Only digits follow the fixed ICU- prefix.",
  },
  {
    name: "patient_id",
    label: "Medical record number (MRN)",
    type: "text",
    prefix: "#",
    placeholder: "e.g. 900001",
    maxLength: 6,
    icon: "hash",
    digitsOnly: true,
    mrnLength: 6,
    tip: "The unique six-digit medical record number assigned by the hospital. It links every assessment to the same patient.",
  },
  {
    name: "age",
    label: "Age",
    type: "number",
    min: 0,
    max: 120,
    integer: true,
    unit: "years",
    placeholder: "e.g. 64",
    icon: "cake",
    tip: "Patient age in completed years at the time of this assessment.",
  },
  {
    name: "sex",
    label: "Gender",
    type: "select",
    options: ["Female", "Male", "Other"],
    icon: "users",
    tip: "Recorded for context and analytics. It is not used to decide the treatment level.",
  },
  {
    name: "weight_kg",
    label: "Weight",
    type: "number",
    min: 1,
    max: 400,
    unit: "kg",
    placeholder: "e.g. 78.5",
    icon: "scale",
    tip: "Used to scale fluid volumes and vasopressor doses. Record the most recent measured weight in kilograms.",
  },
  {
    name: "sepsis_day",
    label: "Sepsis day",
    type: "number",
    min: 0,
    max: 365,
    integer: true,
    unit: "days",
    placeholder: "e.g. 2",
    icon: "calendar",
    tip: "Day of the current sepsis episode, where day 0 is the day of diagnosis.",
  },
  {
    name: "hours_post_triage",
    label: "Hour post-triage",
    type: "number",
    min: 0,
    max: 23,
    integer: true,
    unit: "hours",
    placeholder: "e.g. 6",
    icon: "clock",
    tip: "Whole hours since the patient was triaged, from 0 to 23. This anchors the measurement to the current ICU day.",
  },
];

export const CLINICAL_FIELDS = [
  {
    name: "map_value",
    label: "MAP",
    type: "number",
    min: 20,
    max: 200,
    unit: "mmHg",
    placeholder: "e.g. 62.5",
    icon: "gauge",
    tip: "Mean arterial pressure — the average arterial pressure across one heartbeat. Below 65 mmHg can mean organs are not getting enough blood flow.",
  },
  {
    name: "heart_rate",
    label: "Heart rate",
    type: "number",
    min: 20,
    max: 250,
    unit: "bpm",
    placeholder: "e.g. 108",
    icon: "heart",
    tip: "Beats per minute, measured at the bedside at the same time as the other values.",
  },
  {
    name: "lactate",
    label: "Lactate",
    type: "number",
    min: 0.1,
    max: 30,
    unit: "mmol/L",
    placeholder: "e.g. 3.2",
    icon: "flask",
    tip: "Blood lactate in mmol/L. A rising level can signal that tissues are not getting enough oxygen; above 2 mmol/L is usually treated as elevated.",
  },
  {
    name: "urine_output",
    label: "Urine output",
    type: "number",
    min: 0,
    max: 2000,
    unit: "mL/hr",
    placeholder: "e.g. 22",
    icon: "droplet",
    tip: "Urine produced over the last hour. Low output can be an early sign of reduced kidney perfusion.",
  },
  {
    name: "creatinine",
    label: "Creatinine",
    type: "number",
    min: 0.1,
    max: 25,
    unit: "mg/dL",
    placeholder: "e.g. 1.4",
    icon: "tube",
    tip: "Serum creatinine in mg/dL, a standard marker of kidney function.",
  },
];

export const ALL_FIELDS = [...PATIENT_FIELDS, ...CLINICAL_FIELDS];

// Presentation only: the Add Patient screen groups related fields so the form
// reads as three short conversations instead of one long wall of inputs.
export const FORM_GROUPS = [
  {
    key: "details",
    title: "Patient Details",
    description: "Who you are recording, and their baseline measurements.",
    icon: "user",
    fields: ["full_name", "status", "patient_id", "age", "sex", "weight_kg"],
  },
  {
    key: "admission",
    title: "Admission",
    description: "Where the patient is and how far into the episode they are.",
    icon: "bed",
    fields: ["bed_number", "sepsis_day", "hours_post_triage"],
  },
  {
    key: "clinical",
    title: "Clinical Measurements",
    description: "Bedside vital signs and laboratory values for this time step.",
    icon: "activity",
    fields: ["map_value", "heart_rate", "lactate", "urine_output", "creatinine"],
  },
];

const FIELD_BY_NAME = Object.fromEntries(
  ALL_FIELDS.map((field) => [field.name, field]),
);

export function emptyDraft() {
  return Object.fromEntries(ALL_FIELDS.map((field) => [field.name, ""]));
}

export function fieldByName(name) {
  return FIELD_BY_NAME[name] ?? null;
}

function numberLabel(value) {
  return Number(value).toLocaleString("en-US", { maximumFractionDigits: 2 });
}

// Reject characters the field does not accept before they reach the draft.
// Numeric inputs use type="text" so the browser's spinner arrows and the
// number input's "e"/"+" shortcuts are never available.
export function sanitizeFieldValue(field, rawValue) {
  if (!field) return rawValue;
  const raw = String(rawValue ?? "");

  if (field.digitsOnly) {
    const digits = raw.replace(/\D/g, "").slice(0, field.maxLength ?? 12);
    if (field.prefix === "ICU-") return digits ? `ICU-${digits}` : "";
    return digits;
  }

  if (field.lettersOnly) {
    return raw.replace(/[^A-Za-z .'-]/g, "");
  }

  if (field.type === "number") {
    if (field.integer) return raw.replace(/\D/g, "");
    const cleaned = raw.replace(/[^\d.]/g, "");
    const parts = cleaned.split(".");
    return parts.length > 2
      ? `${parts[0]}.${parts.slice(1).join("")}`
      : cleaned;
  }

  return raw;
}

// Returns { fieldName: message }. An empty object means the draft is valid.
export function validateDraft(draft) {
  const errors = {};

  for (const field of ALL_FIELDS) {
    const raw = draft[field.name];
    const text = typeof raw === "string" ? raw.trim() : "";

    if (!text) {
      errors[field.name] = `${field.label} is required.`;
      continue;
    }

    if (field.type === "select") {
      if (!field.options.includes(text)) {
        errors[field.name] = `Select a valid ${field.label.toLowerCase()}.`;
      }
      continue;
    }

    if (field.mrnLength) {
      if (!/^\d+$/.test(text)) {
        errors[field.name] = "MRN must contain digits only.";
      } else if (text.length !== field.mrnLength) {
        errors[field.name] = `MRN must be exactly ${field.mrnLength} digits.`;
      }
      continue;
    }

    if (field.prefix === "ICU-") {
      if (!/^ICU-\d+$/.test(text)) {
        errors[field.name] = "Bed number must contain only digits after ICU-.";
      }
      continue;
    }

    if (field.lettersOnly) {
      if (!/^[A-Za-z][A-Za-z .'-]*$/.test(text)) {
        errors[field.name] = `${field.label} must use English letters only.`;
      }
      if (field.maxLength && text.length > field.maxLength) {
        errors[field.name] = `Must be ${field.maxLength} characters or fewer.`;
      }
      continue;
    }

    if (field.type === "text") {
      if (field.maxLength && text.length > field.maxLength) {
        errors[field.name] = `Must be ${field.maxLength} characters or fewer.`;
      }
      continue;
    }

    const value = Number(text);
    if (!Number.isFinite(value)) {
      errors[field.name] = `${field.label} must be a number.`;
      continue;
    }
    if (field.integer && !Number.isInteger(value)) {
      errors[field.name] = `${field.label} must be a whole number.`;
      continue;
    }
    if (value < field.min || value > field.max) {
      errors[field.name] = `Must be between ${numberLabel(field.min)} and ${numberLabel(field.max)}.`;
    }
  }

  return errors;
}

export function isDraftValid(draft) {
  return Object.keys(validateDraft(draft)).length === 0;
}

// Signature used to avoid re-inserting a duplicate state when only the
// recommendation call failed and the clinician retries.
export function draftSignature(draft) {
  return JSON.stringify(
    ALL_FIELDS.map((field) => [field.name, String(draft[field.name] ?? "").trim()]),
  );
}

// True when every editable field still matches the stored patient. Used by the
// Edit Patient Details flow to decide between reusing the existing
// recommendation and generating a new one.
export function draftsEqual(left, right) {
  if (!left || !right) return false;
  return draftSignature(left) === draftSignature(right);
}

export function toStatePayload(draft, timestamp) {
  return {
    patient_id: Number(draft.patient_id),
    map_value: Number(draft.map_value),
    heart_rate: Number(draft.heart_rate),
    lactate: Number(draft.lactate),
    urine_output: Number(draft.urine_output),
    creatinine: Number(draft.creatinine),
    timestamp,
    additional_features: {
      full_name: draft.full_name.trim(),
      bed_number: draft.bed_number.trim(),
      age: Number(draft.age),
      sex: draft.sex,
      weight_kg: Number(draft.weight_kg),
      sepsis_day: Number(draft.sepsis_day),
      hours_post_triage: Number(draft.hours_post_triage),
    },
  };
}

// Prefill the Step 1 form from GET /patients or GET /patients/{id}. Missing
// values stay blank rather than being guessed.
export function prefillDraft(source) {
  const draft = emptyDraft();
  if (!source) return draft;

  const patient = source.patient ?? source;
  const state = source.latest_state ?? source.latestState ?? null;

  const values = {
    full_name: patient.full_name,
    status: patient.status,
    bed_number: patient.bed_number,
    // The database stores the MRN as a number, so a leading zero would be lost.
    // Restore the six-digit form so editing an existing patient keeps passing
    // the same exactly-six-digits rule used when adding one.
    patient_id:
      patient.patient_id != null
        ? String(patient.patient_id).padStart(6, "0")
        : null,
    age: patient.age,
    sex: patient.sex,
    weight_kg: patient.weight_kg,
    sepsis_day: patient.sepsis_day,
    hours_post_triage: patient.hours_post_triage,
    map_value: state?.map_value,
    heart_rate: state?.heart_rate,
    lactate: state?.lactate,
    urine_output: state?.urine_output,
    creatinine: state?.creatinine,
  };

  for (const [key, value] of Object.entries(values)) {
    if (value !== null && value !== undefined) {
      draft[key] = String(value);
    }
  }
  return draft;
}
