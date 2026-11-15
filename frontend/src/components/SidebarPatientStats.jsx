import { RefreshCw } from "lucide-react";
import { formatDateTime } from "../format";
import { useWizard } from "../wizard/WizardContext";

function first(...values) {
  return values.find(
    (value) => value !== null && value !== undefined && value !== "",
  );
}

const VITALS = [
  { label: "MAP", field: "map_value", unit: "mmHg" },
  { label: "Heart rate", field: "heart_rate", unit: "bpm" },
  { label: "Lactate", field: "lactate", unit: "mmol/L" },
  { label: "Urine output", field: "urine_output", unit: "mL/hr" },
  { label: "Creatinine", field: "creatinine", unit: "mg/dL" },
];

export default function SidebarPatientStats() {
  const {
    patient,
    draft,
    recommendation,
    patientId,
    refreshing,
    refreshPatient,
    detailError,
  } = useWizard();

  const patientName = first(patient?.full_name, draft.full_name);
  const bed = first(patient?.bed_number, draft.bed_number);
  const mimicId = first(patient?.patient_id, draft.patient_id);
  const age = first(patient?.age, draft.age);
  const sex = first(patient?.sex, draft.sex);
  const weight = first(patient?.weight_kg, draft.weight_kg);
  const sepsisDay = first(patient?.sepsis_day, draft.sepsis_day);
  const sepsisHour = first(
    patient?.hours_post_triage,
    draft.hours_post_triage,
  );

  const demographics =
    age === undefined && sex === undefined && weight === undefined
      ? "Demographics not recorded"
      : `${age ?? "—"} / ${sex ?? "—"} · ${
          weight !== undefined ? `${weight} kg` : "—"
        }`;

  const sepsisClock =
    sepsisDay === undefined && sepsisHour === undefined
      ? "Sepsis clock not recorded"
      : `Sepsis Day ${sepsisDay ?? "—"} · Hour ${sepsisHour ?? "—"}`;

  const inference = recommendation?.created_at
    ? `Inference ${formatDateTime(recommendation.created_at)}`
    : "Inference not yet run";

  return (
    <section className="sidebar-patient" aria-label="Patient statistics">
      <div className="sidebar-patient-head">
        <p className="sidebar-patient-title">Patient Statistics</p>
        <button
          type="button"
          className="sidebar-patient-refresh"
          onClick={refreshPatient}
          disabled={patientId === null || refreshing}
          title={
            patientId === null
              ? "No stored state to refresh yet"
              : "Reload this patient's stored state and recommendation"
          }
        >
          <RefreshCw
            size={12}
            aria-hidden="true"
            className={refreshing ? "spin" : undefined}
          />
          <span className="sr-only">Refresh patient</span>
        </button>
      </div>

      <p className="sidebar-patient-name">
        {patientName ?? "Unnamed patient"}
      </p>
      <p className="sidebar-patient-id">
        Bed {bed ?? "—"} · ICU (MIMIC #{mimicId ?? "—"})
      </p>
      <p className="sidebar-patient-meta">{demographics}</p>
      <p className="sidebar-patient-meta">{sepsisClock}</p>

      <dl className="sidebar-vitals">
        {VITALS.map((vital) => {
          const value = draft[vital.field];
          return (
            <div className="sidebar-vital" key={vital.field}>
              <dt>{vital.label}</dt>
              <dd>
                {value === "" || value === undefined ? "—" : value}{" "}
                <span>{vital.unit}</span>
              </dd>
            </div>
          );
        })}
      </dl>

      <p className="sidebar-patient-inference" title={detailError || undefined}>
        {detailError ? "Refresh failed" : inference}
      </p>
    </section>
  );
}
