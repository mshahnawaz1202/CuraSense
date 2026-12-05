import { useNavigate } from "react-router-dom";
import { ArrowLeft, CircleCheck, Loader2 } from "lucide-react";
import RequireStep from "../../wizard/RequireStep";
import WizardLayout from "../../wizard/WizardLayout";
import { useWizard } from "../../wizard/WizardContext";
import {
  CLINICAL_FIELDS,
  PATIENT_FIELDS,
} from "../../wizard/draft";

function summaryValue(field, value) {
  if (!value) return "—";
  if (field.prefix === "#") return `#${value}`;
  return field.unit ? `${value} ${field.unit}` : value;
}

function SummaryCard({ title, fields, draft, onEdit }) {
  return (
    <section className="card">
      <div className="card-head">
        <h2 className="card-title">{title}</h2>
        <button type="button" className="btn-link" onClick={onEdit}>
          Edit
        </button>
      </div>
      <dl className="summary-grid">
        {fields.map((field) => (
          <div className="summary-item" key={field.name}>
            <dt className="eyebrow">{field.label}</dt>
            <dd className="summary-value">
              {summaryValue(field, draft[field.name])}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function ConfirmBody() {
  const navigate = useNavigate();
  const {
    draft,
    generateRecommendation,
    generating,
    generateError,
    mode,
    hasChanges,
    recommendation,
  } = useWizard();
  const editing = mode === "existing";
  const reuseExisting = editing && !hasChanges && Boolean(recommendation);

  async function handleConfirm() {
    const ok = await generateRecommendation();
    if (ok) navigate("/wizard/recommendation");
  }

  return (
    <WizardLayout
      icon={CircleCheck}
      title={editing ? "Confirm Patient Details" : "Confirm Details"}
      subtitle={
        editing
          ? reuseExisting
            ? "No values changed, so the existing recommendation will be shown without regenerating."
            : "Review the updated values before a fresh recommendation is generated."
          : "Check the recorded values before the policy is run."
      }
      actionsTop={
        <>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => navigate("/wizard/add")}
            disabled={generating}
          >
            <ArrowLeft size={15} aria-hidden="true" />
            Back
          </button>
          <div className="wizard-actions-right">
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleConfirm}
              disabled={generating}
            >
              {generating && (
                <Loader2 size={15} className="spin" aria-hidden="true" />
              )}
              {generating
                ? "Generating…"
                : reuseExisting
                  ? "View Existing Recommendation"
                  : editing
                    ? "Save Changes & Generate Recommendation"
                    : "Confirm & Generate Recommendation"}
            </button>
          </div>
        </>
      }
    >
      {generateError && (
        <div className="banner" role="alert">
          <span>{generateError}</span>
        </div>
      )}

      {editing && (
        <div className="banner banner--info">
          <CircleCheck size={16} aria-hidden="true" />
          <span>
            {reuseExisting
              ? "These values match the stored patient. The existing recommendation is reused; no new model request is sent."
              : "At least one value changed. Confirming stores a new patient state and asks the policy for a new recommendation."}
          </span>
        </div>
      )}

      <SummaryCard
        title="Patient Info"
        fields={PATIENT_FIELDS}
        draft={draft}
        onEdit={() => navigate("/wizard/add")}
      />
      <SummaryCard
        title="Clinical Measurements"
        fields={CLINICAL_FIELDS}
        draft={draft}
        onEdit={() => navigate("/wizard/add")}
      />

      <p className="footnote">
        Confirming stores a patient state at the current timestamp, then asks
        the frozen policy for a recommendation.
      </p>
    </WizardLayout>
  );
}

export default function ConfirmStep() {
  return (
    <RequireStep step={2} title="Confirm Details" icon={CircleCheck}>
      <ConfirmBody />
    </RequireStep>
  );
}
