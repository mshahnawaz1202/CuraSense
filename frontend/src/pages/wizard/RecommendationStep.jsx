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
  const assessment = recommendation.assessment ?? null;
  const storedSafety = assessment?.safety ?? null;
  const imputed = recommendation.imputed_features ?? [];
  const missing = recommendation.missing_features ?? [];

  const hasBaseline = recommendation.safety_baseline !== "none";
  const isOod = Boolean(recommendation.is_ood);
  // Two independent checks: the level-jump guard looks only at the action,
  // while OOD looks at how familiar the patient state is to the model. An OOD
  // state must never present as a plain green "Safe" card.
  const safetyTone = hasBaseline ? (isOod ? "flag" : safety.tone) : "neutral";
  const safetyLabel = !hasBaseline
    ? "No baseline yet"
    : isOod
      ? safety.tone === "safe"
        ? "Caution — unfamiliar state"
        : "Flagged"
      : safety.label;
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
      subtitle="Suggested treatment levels for this patient."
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
              : "The level-jump check compares against the patient's previous recommendation. This is the first assessment for this patient, so there is nothing to compare yet; the check runs from the next assessment."}
          </p>
          {isOod && (
            <p className="rec-flag">
              This patient state is outside the model&apos;s training
              distribution (OOD score{" "}
              {Number(recommendation.ood_score).toFixed(2)} &gt; threshold{" "}
              {Number(recommendation.ood_threshold).toFixed(2)}).{" "}
              {safety.tone === "safe"
                ? "The level-jump check only compares action intensity with the previous recommendation — it has passed, but the policy value for this unfamiliar state is less reliable."
                : "The level-jump check also flagged this action."}
            </p>
          )}
          {!recommendation.is_safe && recommendation.flag_reason && (
            <p className="rec-flag">{recommendation.flag_reason}</p>
          )}
          {recommendation.was_replaced && (
            <p className="rec-caption">
              The policy candidate{" "}
              {recommendation.candidate_action_label ?? ""} exceeded the
              level-jump limit, so{" "}
              {recommendation.action_label} is the highest-valued action inside
              it.
            </p>
          )}
          {storedSafety && (
            <p className="rec-caption">
              Rule {storedSafety.rule_version} · limit{" "}
              {storedSafety.max_level_jump} levels · baseline{" "}
              {storedSafety.baseline_source === "previous_recommendation"
                ? "previous recommendation"
                : "none"}
              .
            </p>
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
              <p className="rec-status rec-status--neutral">Not stored</p>
              <p className="rec-caption">{confidence.title}</p>
            </>
          ) : (
            <>
              <p className={`rec-status rec-status--${confidence.tone}`}>
                {confidence.isOod ? "Low confidence — OOD" : confidence.label}
              </p>
              <p className="rec-caption">
                {confidence.isOod
                  ? `Raw decisiveness is ${confidence.label} after the OOD penalty, but this state is outside the training distribution: the score is not a calibrated probability and is not reliable here. Treat the recommendation with caution.`
                  : confidence.title}
              </p>
              <div className="badge-row">
                <span className="badge badge--neutral">
                  OOD score {Number(recommendation.ood_score).toFixed(2)}
                </span>
                <span className="badge badge--neutral">
                  threshold {Number(recommendation.ood_threshold).toFixed(2)}
                </span>
                {confidence.isOod && (
                  <span className="badge badge--flag">Out of distribution</span>
                )}
              </div>
              {imputed.length > 0 && (
                <p className="rec-flag">
                  Imputed at entry: {imputed.join(", ")}. The training rule
                  (previous value, else training median) was applied.
                </p>
              )}
              {missing.length > 0 && (
                <p className="rec-caption">
                  Missing measurements: {missing.join(", ")}.
                </p>
              )}
              <p className="rec-caption">
                Reference {recommendation.reference_version} · method{" "}
                {recommendation.confidence_method} · assessment{" "}
                {recommendation.assessment_status}.
              </p>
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
            value={
              <span className="summary-action">
                <strong>{recommendation.action_label}</strong>
                <span className="level-pill level-pill--iv">IV {iv}</span>
                <span className="level-pill level-pill--vaso">
                  Vaso {vaso}
                </span>
              </span>
            }
          />
          <SummaryItem
            label="Generated"
            value={formatDateTime(recommendation.created_at)}
          />
        </dl>
      </section>

      <section className="card card--soft rec-notes">
        <div className="card-head">
          <div>
            <h2 className="card-title">Reading this recommendation</h2>
            <p className="card-subtitle">
              Three quick checks before you review the alternatives.
            </p>
          </div>
        </div>
        <ol className="rec-steps">
          <li className="rec-step">
            <span className="rec-step-index" aria-hidden="true">
              1
            </span>
            <div className="rec-step-copy">
              <h3 className="rec-step-title">Fluid level {iv} of 4</h3>
              <p className="rec-step-text">
                {ivFluidRanges[iv]}. Higher levels mean a larger suggested
                fluid strategy; volume and rate are left to the clinician.
              </p>
            </div>
          </li>
          <li className="rec-step">
            <span className="rec-step-index" aria-hidden="true">
              2
            </span>
            <div className="rec-step-copy">
              <h3 className="rec-step-title">Vasopressor level {vaso} of 4</h3>
              <p className="rec-step-text">
                {vasoRanges[vaso]}. Higher levels mean a stronger suggested
                vasopressor strategy; drug choice and titration require
                clinician review.
              </p>
            </div>
          </li>
          <li className="rec-step">
            <span className="rec-step-index" aria-hidden="true">
              3
            </span>
            <div className="rec-step-copy">
              <h3 className="rec-step-title">Safety check</h3>
              <p className="rec-step-text">
                A simple level-jump guard compares this action with the
                patient&apos;s previous recommendation. It is not a clinically
                validated safety layer.
              </p>
            </div>
          </li>
        </ol>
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