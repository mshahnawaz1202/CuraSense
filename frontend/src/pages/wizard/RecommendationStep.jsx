import { useNavigate } from "react-router-dom";
import {
  Activity,
  ArrowLeft,
  ArrowRight,
  Droplets,
  Shield,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Syringe,
} from "lucide-react";
import RequireStep from "../../wizard/RequireStep";
import WizardLayout from "../../wizard/WizardLayout";
import { useWizard } from "../../wizard/WizardContext";
import { confidenceState, safetyState } from "../../recommendation";
import PatientStatusSelect from "../../components/PatientStatusSelect";
import { formatDateTime, formatMrn, patientName } from "../../format";

// Mapped dosage ranges from the canonical 25-action space (see
// backend/db/migrations/002_seed_action_space.sql). These are the
// model-defined intensity categories — actual prescribed rates must be
// determined by the clinician in the EMR.
const ivFluidRanges = [
  "0 mL/hr (none)",
  "1-250 mL/hr crystalloid",
  "251-500 mL/hr crystalloid",
  "501-1000 mL/hr crystalloid",
  ">1000 mL/hr crystalloid",
]

const vasoRanges = [
  "0 (no vasopressor)",
  ">0 to 0.10 mcg/kg/min NE-equiv",
  ">0.10 to 0.20 mcg/kg/min NE-equiv",
  ">0.20 to 0.40 mcg/kg/min NE-equiv",
  ">0.40 mcg/kg/min NE-equiv",
]

function LevelBar({ level, tone = "teal" }) {
  return (
    <div
      className={`segments segments--${tone}`}
      aria-label={`Level ${level} of 4`}
    >
      {[0, 1, 2, 3, 4].map((index) => (
        <span
          key={index}
          className={`segment${index <= level ? " segment--on" : ""}`}
        />
      ))}
    </div>
  );
}

function SummaryItem({ label, value }) {
  return (
    <div className="assessment-item">
      <dt className="eyebrow">{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

function RecommendationBody() {
  const navigate = useNavigate();
  const {
    recommendation,
    mode,
    completeStep,
    patient,
    draft,
    patientId,
    updateStatus,
    detailError,
  } = useWizard();

  const safety = safetyState(recommendation);
  const confidence = confidenceState(recommendation);
  const iv = recommendation.iv_fluid_level;
  const vaso = recommendation.vasopressor_level;

  const hasBaseline = recommendation.safety_baseline !== "none";
  const safetyTone = hasBaseline ? safety.tone : "neutral";
  const safetyLabel = hasBaseline ? safety.label : "Awaiting baseline data";
  const SafetyIcon =
    safetyTone === "safe"
      ? ShieldCheck
      : safetyTone === "flag"
        ? ShieldAlert
        : Shield;

  const patientRef = patient ?? {};
  const mrn = patientRef.patient_id ?? draft.patient_id;
  const bed = patientRef.bed_number ?? draft.bed_number;
  const sepsisDay = patientRef.sepsis_day ?? draft.sepsis_day;
  const sepsisHour =
    patientRef.hours_post_triage ?? draft.hours_post_triage;

  function handleNext() {
    completeStep(3);
    navigate("/wizard/counterfactual");
  }

  return (
    <WizardLayout
      icon={Activity}
      title="Recommendation"
      subtitle="The policy's suggested fluid and vasopressor levels for this patient state."
      actionsTop={
        <>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() =>
              navigate(mode === "existing" ? "/dashboard" : "/wizard/confirm")
            }
          >
            <ArrowLeft size={15} aria-hidden="true" />
            Back
          </button>
          <div className="wizard-actions-right">
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleNext}
            >
              Next: View Alternatives (Counterfactual)
              <ArrowRight size={15} aria-hidden="true" />
            </button>
          </div>
        </>
      }
    >
      <div className="rec-grid">
        <article className="rec-card rec-card--iv">
          <header className="rec-card-head">
            <span className="rec-icon" aria-hidden="true">
              <Droplets size={18} />
            </span>
            <p className="rec-eyebrow">Recommended IV fluid</p>
          </header>
          <div className="rec-hero">
            <span className="rec-hero-value">{iv}</span>
            <span className="rec-hero-suffix">of 4</span>
          </div>
          <LevelBar level={iv} tone="teal" />
          <p className="rec-caption">
            Policy action {recommendation.action_label}. Infusion volume and rate
            are not returned by this build.
          </p>
          <p className="rec-dose-note">
            IV fluid range: {ivFluidRanges[iv]}
          </p>
        </article>

        <article className="rec-card rec-card--vaso">
          <header className="rec-card-head">
            <span className="rec-icon" aria-hidden="true">
              <Syringe size={18} />
            </span>
            <p className="rec-eyebrow">Recommended vasopressor</p>
          </header>
          <div className="rec-hero">
            <span className="rec-hero-value">{vaso}</span>
            <span className="rec-hero-suffix">of 4</span>
          </div>
          <LevelBar level={vaso} tone="blue" />
          <p className="rec-caption">
            Policy action {recommendation.action_label}. Drug dose and titration
            are not returned by this build.
          </p>
          <p className="rec-dose-note">
            Vasopressor range: {vasoRanges[vaso]}
          </p>
        </article>

        <article className={`rec-card rec-card--${safetyTone}`}>
          <header className="rec-card-head">
            <span className="rec-icon" aria-hidden="true">
              <SafetyIcon size={18} />
            </span>
            <p className="rec-eyebrow">Safety check</p>
          </header>
          <p className={`rec-status rec-status--${safetyTone}`}>
            {safetyLabel}
          </p>
          <p className="rec-caption">
            {hasBaseline
              ? "Level-jump check against this patient's previous recommendation."
              : "A second assessment gives this check a previous recommendation to compare against."}
          </p>
          {!recommendation.is_safe && recommendation.flag_reason && (
            <p className="rec-flag">{recommendation.flag_reason}</p>
          )}
        </article>

        <article className="rec-card rec-card--muted">
          <header className="rec-card-head">
            <span className="rec-icon" aria-hidden="true">
              <Sparkles size={18} />
            </span>
            <p className="rec-eyebrow">Model confidence</p>
          </header>
          {confidence.value === null ? (
            <>
              <p className="rec-status rec-status--neutral">Coming soon</p>
              <p className="rec-caption">
                Confidence scoring is not part of this build yet.
              </p>
            </>
          ) : (
            <>
              <p className={`rec-status rec-status--${confidence.tone}`}>
                {confidence.label}
              </p>
              <p className="rec-caption">{confidence.title}</p>
              {confidence.isOod && (
                <span className="badge badge--flag">Out of distribution</span>
              )}
            </>
          )}
        </article>
      </div>

      <section className="card assessment-summary">
        <div className="card-head">
          <div>
            <h2 className="card-title">Assessment Summary</h2>
            <p className="card-subtitle">
              The stored patient context and the action returned for this state.
            </p>
          </div>
          <div className="assessment-status">
            <span className="eyebrow">Patient status</span>
            <PatientStatusSelect
              value={patientRef.status}
              onChange={updateStatus}
              disabled={patientId === null}
            />
          </div>
        </div>

        {detailError && (
          <p className="inline-error">Status could not be updated: {detailError}</p>
        )}

        <dl className="assessment-grid">
          <SummaryItem label="Patient" value={patientName(patientRef)} />
          <SummaryItem label="MRN" value={`#${formatMrn(mrn)}`} />
          <SummaryItem label="Bed" value={bed || "—"} />
          <SummaryItem
            label="Sepsis day / hour"
            value={`Day ${sepsisDay || "—"} · Hour ${sepsisHour || "—"}`}
          />
          <SummaryItem
            label="Action"
            value={`${recommendation.action_label} · IV ${iv} · Vasopressor ${vaso}`}
          />
          <SummaryItem
            label="Generated"
            value={formatDateTime(recommendation.created_at)}
          />
        </dl>
      </section>

      <section className="card rec-notes">
        <div className="card-head">
          <div>
            <h2 className="card-title">Reading This Recommendation</h2>
            <p className="card-subtitle">
              Context for the two action levels before reviewing the alternatives.
            </p>
          </div>
        </div>
        <div className="rec-note-grid">
          <div className="rec-note">
            <h3>IV fluid level {iv} of 4</h3>
            <p>
              A higher level represents a larger suggested fluid strategy. The
              {ivFluidRanges[iv]}. The API does not return a volume or infusion
              rate, so the level is the complete output of this build.
            </p>
          </div>
          <div className="rec-note">
            <h3>Vasopressor level {vaso} of 4</h3>
            <p>
              A higher level represents a stronger suggested vasopressor
              strategy. {vasoRanges[vaso]}. Drug choice, dose and titration are
              outside the returned action and require clinician review.
            </p>
          </div>
          <div className="rec-note">
            <h3>Safety check</h3>
            <p>
              The basic check compares this action with the patient&apos;s
              previous recommendation. It is a simple level-jump guard, not a
              clinically validated safety layer.
            </p>
          </div>
        </div>
      </section>
    </WizardLayout>
  );
}

export default function RecommendationStep() {
  return (
    <RequireStep step={3} title="Recommendation" icon={Activity}>
      <RecommendationBody />
    </RequireStep>
  );
}