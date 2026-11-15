import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ChevronRight, Loader2, UserPlus, Users } from "lucide-react";
import * as api from "../api";
import { clearSession, loadSession } from "../auth";
import { demographic } from "../format";
import { useWizard } from "../wizard/WizardContext";
import { prefillDraft } from "../wizard/draft";
import { SafetyBadge } from "../components/StatusBadges";

function sepsisCell(patient) {
  if (patient.sepsis_day == null && patient.hours_post_triage == null) {
    return "—";
  }
  return `Day ${patient.sepsis_day ?? "—"} · Hour ${
    patient.hours_post_triage ?? "—"
  }`;
}

export default function PatientDashboard() {
  const navigate = useNavigate();
  const token = loadSession()?.token ?? "";
  const wizard = useWizard();

  const [patients, setPatients] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [actionError, setActionError] = useState(null);
  const [openingId, setOpeningId] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      setLoading(true);
      try {
        const data = await api.getPatients(token);
        if (!cancelled) {
          setPatients(data.patients ?? []);
          setError(null);
        }
      } catch (failure) {
        if (cancelled) return;
        if (failure.status === 401) {
          clearSession();
          navigate("/login", { replace: true, state: { expired: true } });
          return;
        }
        setError(api.errorText(failure));
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, [navigate, reloadKey, token]);

  function startNewPatient() {
    wizard.beginNew();
    navigate("/wizard/add");
  }

  async function openPatient(item) {
    setActionError(null);

    if (!item.latest_recommendation) {
      wizard.beginNew(prefillDraft(item));
      navigate("/wizard/add");
      return;
    }

    setOpeningId(item.patient.patient_id);
    try {
      const detail = await api.getPatientDetail(item.patient.patient_id, token);
      wizard.startExisting(item);
      wizard.hydrate(detail);
      navigate("/wizard/recommendation");
    } catch (failure) {
      if (failure.status === 401) {
        clearSession();
        navigate("/login", { replace: true, state: { expired: true } });
        return;
      }
      setActionError(api.errorText(failure));
    } finally {
      setOpeningId(null);
    }
  }

  const rows = patients ?? [];

  return (
    <div className="page">
      <header className="page-heading">
        <div>
          <p className="eyebrow">Clinical Overview</p>
          <h1 className="page-title">Patient Dashboard</h1>
          <p className="page-subtitle">
            Patients recorded in the CuraSense database, with the safety status
            of their most recent recommendation.
          </p>
        </div>
        <button
          type="button"
          className="btn btn-primary"
          onClick={startNewPatient}
        >
          <UserPlus size={16} aria-hidden="true" />
          Add New Patient
        </button>
      </header>

      {actionError && (
        <div className="banner" role="alert">
          <span>{actionError}</span>
        </div>
      )}

      {loading && (
        <div className="card loading-state">
          <Loader2 size={18} className="spin" aria-hidden="true" />
          <span>Loading patients…</span>
        </div>
      )}

      {!loading && error && (
        <div className="card">
          <div className="banner" role="alert">
            <span>{error}</span>
          </div>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => setReloadKey((key) => key + 1)}
          >
            Retry
          </button>
        </div>
      )}

      {!loading && !error && rows.length === 0 && (
        <div className="empty-state">
          <span className="empty-icon">
            <Users size={20} aria-hidden="true" />
          </span>
          <h2 className="empty-title">No patients yet — add your first patient</h2>
          <p className="empty-text">
            Patient records will appear here after a state has been recorded.
          </p>
          <button
            type="button"
            className="btn btn-primary"
            onClick={startNewPatient}
          >
            <UserPlus size={16} aria-hidden="true" />
            Add New Patient
          </button>
        </div>
      )}

      {!loading && !error && rows.length > 0 && (
        <div className="card table-card">
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Patient</th>
                  <th>Bed</th>
                  <th>MRN</th>
                  <th>Demographics</th>
                  <th>Sepsis Day / Hour</th>
                  <th>Status</th>
                  <th aria-label="Actions" />
                </tr>
              </thead>
              <tbody>
                {rows.map((item) => {
                  const patient = item.patient;
                  const recommendation = item.latest_recommendation;
                  return (
                    <tr key={patient.patient_id}>
                      <td className="cell-strong">
                        {patient.full_name ?? "Unnamed patient"}
                      </td>
                      <td>{patient.bed_number ?? "—"}</td>
                      <td className="cell-strong">#{patient.patient_id}</td>
                      <td>{demographic(patient)}</td>
                      <td className="cell-muted">{sepsisCell(patient)}</td>
                      <td>
                        {recommendation ? (
                          <SafetyBadge recommendation={recommendation} />
                        ) : (
                          <span className="badge badge--neutral">
                            No recommendation
                          </span>
                        )}
                      </td>
                      <td className="cell-action">
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => openPatient(item)}
                          disabled={openingId === patient.patient_id}
                        >
                          {openingId === patient.patient_id ? (
                            <Loader2
                              size={14}
                              className="spin"
                              aria-hidden="true"
                            />
                          ) : (
                            <ChevronRight size={14} aria-hidden="true" />
                          )}
                          View
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
