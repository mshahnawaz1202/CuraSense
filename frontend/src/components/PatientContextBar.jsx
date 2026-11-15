import { RefreshCw } from "lucide-react";
import { formatDateTime } from "../format";
import { useModelInfo } from "../modelInfo";
import { useWizard } from "../wizard/WizardContext";

function first(...values) {
  return values.find(
    (value) => value !== null && value !== undefined && value !== "",
  );
}

export default function PatientContextBar() {
  const { version } = useModelInfo();
  const {
    patient,
    draft,
    recommendation,
    patientId,
    refreshing,
    refreshPatient,
    detailError,
  } = useWizard();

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
      : `Sepsis Day ${sepsisDay ?? "—"} · Hour ${sepsisHour ?? "—"} post-triage`;

  const inference = recommendation?.created_at
    ? `Inference: ${formatDateTime(recommendation.created_at)} (Live)`
    : "Inference: not yet run";

  return (
    <div className="context-bar">
      <div className="context-left">
        <span className="pulse-dot" aria-hidden="true" />
        <span className="context-strong">
          Bed {bed ?? "—"} · ICU (MIMIC #{mimicId ?? "—"})
        </span>
        <span className="context-muted">{demographics}</span>
        <span className="context-pill">{sepsisClock}</span>
      </div>

      <div className="context-right">
        <span className="context-policy">
          POLICY ENGINE: DRL Policy{version ? ` · ${version}` : ""}
        </span>
        {detailError && (
          <span className="context-error" title={detailError}>
            Refresh failed
          </span>
        )}
        <button
          type="button"
          className="icon-button"
          onClick={refreshPatient}
          disabled={patientId === null || refreshing}
          title={
            patientId === null
              ? "No stored state to refresh yet"
              : "Reload this patient's stored state and recommendation"
          }
        >
          <RefreshCw
            size={13}
            aria-hidden="true"
            className={refreshing ? "spin" : undefined}
          />
          <span>{inference}</span>
        </button>
      </div>
    </div>
  );
}
