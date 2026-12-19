import { useCallback, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import * as api from "../api";
import { clearSession, loadSession } from "../auth";
import { WizardContext } from "./WizardContext";
import {
  draftSignature,
  emptyDraft,
  isDraftValid,
  prefillDraft,
  toStatePayload,
  validateDraft,
} from "./draft";

function withStep(completed, step) {
  if (completed.includes(step)) return completed;
  return [...completed, step].sort((a, b) => a - b);
}

function patientUpdatePayload(draft) {
  return {
    patient_id: Number(draft.patient_id),
    full_name: String(draft.full_name ?? "").trim(),
    bed_number: String(draft.bed_number ?? "").trim(),
    age: Number(draft.age),
    sex: draft.sex,
    weight_kg: Number(draft.weight_kg),
    sepsis_day: Number(draft.sepsis_day),
    hours_post_triage: Number(draft.hours_post_triage),
  };
}

export default function WizardProvider({ children }) {
  const navigate = useNavigate();

  const [draft, setDraft] = useState(emptyDraft);
  const [mode, setMode] = useState("new"); // "new" | "existing"
  const [baselineSignature, setBaselineSignature] = useState(null);
  const [completed, setCompleted] = useState([]);
  const [patient, setPatient] = useState(null);
  const [patientId, setPatientId] = useState(null);
  const [stateId, setStateId] = useState(null);
  const [pending, setPending] = useState(null); // { stateId, signature }
  const [recommendation, setRecommendation] = useState(null);
  const [history, setHistory] = useState([]);
  const [states, setStates] = useState([]);
  const [dashboard, setDashboard] = useState(null);
  const [stateLoading, setStateLoading] = useState(false);
  const [detailError, setDetailError] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [generateError, setGenerateError] = useState(null);

  const beginNew = useCallback((prefill = null) => {
    setDraft(prefill ? { ...emptyDraft(), ...prefill } : emptyDraft());
    setMode("new");
    setBaselineSignature(null);
    setCompleted([]);
    setPatient(null);
    setPatientId(null);
    setStateId(null);
    setPending(null);
    setRecommendation(null);
    setHistory([]);
    setStates([]);
    setDashboard(null);
    setStateLoading(false);
    setDetailError(null);
    setGenerating(false);
    setGenerateError(null);
  }, []);

  // Called when "View" opens a patient. This is the Edit Patient Details flow:
  // every Add New Patient field is prefilled and editable.
  const startExisting = useCallback((item) => {
    const prefill = prefillDraft(item);
    setMode("existing");
    setDraft(prefill);
    setBaselineSignature(draftSignature(prefill));
    setCompleted([]);
    setPatient(item?.patient ?? null);
    setPatientId(item?.patient?.patient_id ?? null);
    setStateId(item?.latest_state?.state_id ?? null);
    setPending(null);
    setRecommendation(null);
    setHistory([]);
    setStates([]);
    setDashboard(null);
    setStateLoading(false);
    setDetailError(null);
    setGenerating(false);
    setGenerateError(null);
  }, []);

  // GET /patients/{id} carries the full action values and state history.
  const hydrate = useCallback((detail) => {
    if (!detail) return;
    const prefill = prefillDraft(detail);
    setPatient(detail.patient);
    setPatientId(detail.patient.patient_id);
    setDraft(prefill);
    setBaselineSignature(draftSignature(prefill));
    setRecommendation(detail.latest_recommendation ?? null);
    setHistory(detail.history ?? []);
    setStates(detail.history ?? []);
    if (detail.latest_state?.state_id != null) {
      setStateId(detail.latest_state.state_id);
    }
    setDashboard(null);
    setDetailError(null);
  }, []);

  const loadStoredStates = useCallback(async () => {
    const token = loadSession()?.token;
    if (!token) {
      clearSession();
      navigate("/login", {
        replace: true,
        state: { from: "/dashboard", expired: true },
      });
      return [];
    }
    try {
      const data = await api.getStoredStates(token);
      const next = data.states ?? [];
      setStates(next);
      return next;
    } catch (error) {
      if (error.status === 401) {
        clearSession();
        navigate("/login", { replace: true, state: { expired: true } });
        return [];
      }
      setDetailError(api.errorText(error));
      return [];
    }
  }, [navigate]);

  // Bind every wizard panel to one stored state (FR-29–FR-30). Results from
  // the previously selected state are cleared before the fetch so another
  // state's recommendation can never be painted while loading.
  const selectState = useCallback(
    async (nextStateId) => {
      const token = loadSession()?.token;
      if (!token) {
        clearSession();
        navigate("/login", {
          replace: true,
          state: { from: "/dashboard", expired: true },
        });
        return null;
      }
      setStateLoading(true);
      setDetailError(null);
      setGenerateError(null);
      setRecommendation(null);
      setDashboard(null);
      setPending(null);
      setStateId(nextStateId);
      try {
        const data = await api.getStateDashboard(nextStateId, token);
        setPatient(data.patient);
        setPatientId(data.patient.patient_id);
        const prefill = prefillDraft({
          patient: data.patient,
          latest_state: data.state,
        });
        setDraft(prefill);
        setBaselineSignature(draftSignature(prefill));
        setMode("existing");
        setHistory(data.history ?? []);
        setDashboard(data);
        setStateId(data.state.state_id);
        setRecommendation(data.recommendation ?? null);
        if (data.recommendation) {
          setCompleted([1, 2, 3, 4, 5, 6]);
        } else {
          setCompleted([1, 2]);
        }
        return data;
      } catch (error) {
        setRecommendation(null);
        setStateId(null);
        if (error.status === 401) {
          clearSession();
          navigate("/login", { replace: true, state: { expired: true } });
          return null;
        }
        setDetailError(api.errorText(error));
        return null;
      } finally {
        setStateLoading(false);
      }
    },
    [navigate],
  );

  // Generate a recommendation for an already-stored state without inserting
  // another patient state (used by the unassessed-state prompt).
  const generateForState = useCallback(async () => {
    const token = loadSession()?.token;
    if (stateId === null || !token) return false;
    setGenerating(true);
    setGenerateError(null);
    try {
      const created = await api.createRecommendation(stateId, token);
      setRecommendation(created);
      setCompleted([1, 2, 3, 4, 5, 6]);
      try {
        const data = await api.getStateDashboard(stateId, token);
        setDashboard(data);
        setHistory(data.history ?? []);
        if (data.recommendation) setRecommendation(data.recommendation);
      } catch {
        // The created recommendation is still valid if the refresh fails.
      }
      return true;
    } catch (error) {
      if (error.status === 401) {
        clearSession();
        navigate("/login", { replace: true, state: { expired: true } });
        return false;
      }
      setGenerateError(api.errorText(error));
      return false;
    } finally {
      setGenerating(false);
    }
  }, [navigate, stateId]);

  const setField = useCallback((name, value) => {
    setDraft((previous) => ({ ...previous, [name]: value }));
  }, []);

  const completeStep = useCallback((step) => {
    setCompleted((previous) => withStep(previous, step));
  }, []);

  const reset = useCallback(() => {
    beginNew(null);
  }, [beginNew]);

  const hasChanges =
    mode === "existing" &&
    baselineSignature !== null &&
    draftSignature(draft) !== baselineSignature;

  const generateRecommendation = useCallback(async () => {
    setGenerating(true);
    setGenerateError(null);

    const signature = draftSignature(draft);

    // Unchanged Edit Patient Details: show the stored recommendation as-is.
    if (
      mode === "existing" &&
      baselineSignature !== null &&
      signature === baselineSignature &&
      recommendation
    ) {
      setCompleted((previous) => withStep(withStep(previous, 1), 2));
      setGenerating(false);
      return true;
    }

    let currentStateId =
      pending && pending.signature === signature ? pending.stateId : null;

    try {
      const token = loadSession()?.token;
      if (!token) {
        clearSession();
        navigate("/login", {
          replace: true,
          state: { from: "/wizard/add", expired: true },
        });
        return false;
      }

      // Any changed patient detail updates the patient row first. Changing the
      // MRN moves the row (and its history) to the new identifier server-side.
      if (mode === "existing" && patientId !== null) {
        const updated = await api.updatePatient(
          patientId,
          patientUpdatePayload(draft),
          token,
        );
        setPatient(updated);
        setPatientId(updated.patient_id);
        setBaselineSignature(signature);
        // The old pending state belongs to the previous identifier.
        currentStateId = null;
        setPending(null);
      }

      if (currentStateId === null) {
        const created = await api.createPatientState(
          toStatePayload(draft, new Date().toISOString()),
          token,
        );
        currentStateId = created.state_id;
        setPending({ stateId: currentStateId, signature });
        setStateId(currentStateId);
      }

      // The status selected in Add Patient is authoritative. The state insert
      // may create the row with the schema default, so write the clinician's
      // explicit choice before generating the recommendation.
      const numericPatientId = Number(draft.patient_id);
      if (draft.status && draft.status !== patient?.status) {
        const updated = await api.updatePatientStatus(
          numericPatientId,
          draft.status,
          token,
        );
        setPatient(updated);
      }

      const result = await api.createRecommendation(currentStateId, token);
      setRecommendation(result);
      setPatientId(numericPatientId);
      setMode("new");
      setBaselineSignature(signature);
      setCompleted((previous) => withStep(withStep(previous, 1), 2));

      // The detail response adds bedside context and the state history used by
      // the trajectory chart. It is an enhancement: if it fails, the real
      // recommendation above is still shown.
      try {
        const detailToken = loadSession()?.token;
        if (detailToken) {
          const detail = await api.getPatientDetail(
            numericPatientId,
            detailToken,
          );
          setPatient(detail.patient);
          setDraft(prefillDraft(detail));
          setHistory(detail.history ?? []);
          setDetailError(null);
        }
      } catch (detailFailure) {
        if (detailFailure.status === 401) {
          clearSession();
          navigate("/login", { replace: true, state: { expired: true } });
        } else {
          setDetailError(api.errorText(detailFailure));
        }
      }

      return true;
    } catch (error) {
      if (error.status === 401) {
        clearSession();
        navigate("/login", {
          replace: true,
          state: { from: "/wizard/add", expired: true },
        });
        return false;
      }
      setGenerateError(api.errorText(error));
      return false;
    } finally {
      setGenerating(false);
    }
  }, [baselineSignature, draft, mode, navigate, patient, patientId, pending, recommendation]);

  const refreshPatient = useCallback(async () => {
    if (patientId === null) return;
    setRefreshing(true);
    setDetailError(null);
    try {
      const token = loadSession()?.token ?? "";
      const detail = await api.getPatientDetail(patientId, token);
      setPatient(detail.patient);
      setDraft(prefillDraft(detail));
      setHistory(detail.history ?? []);
      if (detail.latest_recommendation) {
        setRecommendation(detail.latest_recommendation);
      }
    } catch (error) {
      if (error.status === 401) {
        clearSession();
        navigate("/login", { replace: true, state: { expired: true } });
        return;
      }
      setDetailError(api.errorText(error));
    } finally {
      setRefreshing(false);
    }
  }, [navigate, patientId]);

  // Patient status is editable from the dashboard table and the patient view.
  const updateStatus = useCallback(
    async (nextStatus) => {
      const token = loadSession()?.token;
      if (patientId === null || !token) return null;
      try {
        const updated = await api.updatePatientStatus(
          patientId,
          nextStatus,
          token,
        );
        setPatient(updated);
        return updated;
      } catch (error) {
        if (error.status === 401) {
          clearSession();
          navigate("/login", { replace: true, state: { expired: true } });
          return null;
        }
        setDetailError(api.errorText(error));
        return null;
      }
    },
    [navigate, patientId],
  );

  const draftErrors = useMemo(() => validateDraft(draft), [draft]);
  const draftValid = isDraftValid(draft);

  // Linear guard: a route can only render once every earlier step is done.
  const isReady = useCallback(
    (step) => {
      switch (step) {
        case 1:
          return true;
        case 2:
          return draftValid;
        case 3:
          return (
            Boolean(recommendation) &&
            (completed.includes(2) || (mode === "existing" && !hasChanges))
          );
        case 4:
          return Boolean(recommendation) && completed.includes(3);
        case 5:
          return Boolean(recommendation) && completed.includes(4);
        case 6:
          return Boolean(recommendation) && completed.includes(5);
        default:
          return false;
      }
    },
    [completed, draftValid, hasChanges, mode, recommendation],
  );

  const value = useMemo(
    () => ({
      draft,
      draftErrors,
      draftValid,
      mode,
      hasChanges,
      completed,
      patient,
      patientId,
      stateId,
      recommendation,
      history,
      states,
      dashboard,
      stateLoading,
      detailError,
      refreshing,
      generating,
      generateError,
      beginNew,
      startExisting,
      hydrate,
      loadStoredStates,
      selectState,
      generateForState,
      setField,
      completeStep,
      reset,
      generateRecommendation,
      refreshPatient,
      updateStatus,
      isReady,
    }),
    [
      draft,
      draftErrors,
      draftValid,
      mode,
      hasChanges,
      completed,
      patient,
      patientId,
      stateId,
      recommendation,
      history,
      states,
      dashboard,
      stateLoading,
      detailError,
      refreshing,
      generating,
      generateError,
      beginNew,
      startExisting,
      hydrate,
      loadStoredStates,
      selectState,
      generateForState,
      setField,
      completeStep,
      reset,
      generateRecommendation,
      refreshPatient,
      updateStatus,
      isReady,
    ],
  );

  return <WizardContext.Provider value={value}>{children}</WizardContext.Provider>;
}
