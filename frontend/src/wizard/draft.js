// Wizard form definition, validation and payload construction.
//
// Ranges mirror backend/app/schemas.py (which in turn mirror the database CHECK
// constraints), so the UI rejects the same values the API would reject. The
// draft keeps every value as a string for controlled inputs; conversion happens
// once, in toStatePayload().

export const PATIENT_FIELDS = [
  {
    name: "full_name",
    label: "Patient name",
    type: "text",
    placeholder: "e.g. Ali Hassan",
    maxLength: 120,
    autoComplete: "name",
  },
  {
    name: "bed_number",
    label: "Bed number",
    type: "text",
    placeholder: "e.g. ICU-04",
    maxLength: 32,
    autoComplete: "off",
  },
  {
    name: "patient_id",
    label: "MRN / MIMIC ID",
    type: "number",
    min: 1,
    max: 2147483647,
    integer: true,
    placeholder: "e.g. 318",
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
  },
  {
    name: "sex",
    label: "Sex",
    type: "select",
    options: ["Female", "Male", "Other"],
  },
  {
    name: "weight_kg",
    label: "Weight",
    type: "number",
    min: 1,
    max: 400,
    unit: "kg",
    placeholder: "e.g. 78.5",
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
  },
  {
    name: "heart_rate",
    label: "Heart rate",
    type: "number",
    min: 20,
    max: 250,
    unit: "bpm",
    placeholder: "e.g. 108",
  },
  {
    name: "lactate",
    label: "Lactate",
    type: "number",
    min: 0.1,
    max: 30,
    unit: "mmol/L",
    placeholder: "e.g. 3.2",
  },
  {
    name: "urine_output",
    label: "Urine output",
    type: "number",
    min: 0,
    max: 2000,
    unit: "mL/hr",
    placeholder: "e.g. 22",
  },
  {
    name: "creatinine",
    label: "Creatinine",
    type: "number",
    min: 0.1,
    max: 25,
    unit: "mg/dL",
    placeholder: "e.g. 1.4",
  },
];

export const ALL_FIELDS = [...PATIENT_FIELDS, ...CLINICAL_FIELDS];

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
    bed_number: patient.bed_number,
    patient_id: patient.patient_id,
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
