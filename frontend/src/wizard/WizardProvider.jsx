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

export default function WizardProvider({ children }) {
  const navigate = useNavigate();

  const [draft, setDraft] = useState(emptyDraft);
  const [mode, setMode] = useState("new"); // "new" | "existing"
  const [completed, setCompleted] = useState([]);
  const [patient, setPatient] = useState(null);
  const [patientId, setPatientId] = useState(null);
  const [stateId, setStateId] = useState(null);
  const [pending, setPending] = useState(null); // { stateId, signature }
  const [recommendation, setRecommendation] = useState(null);
  const [history, setHistory] = useState([]);
  const [detailError, setDetailError] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [generateError, setGenerateError] = useState(null);

  const beginNew = useCallback((prefill = null) => {
    setDraft(prefill ? { ...emptyDraft(), ...prefill } : emptyDraft());
    setMode("new");
    setCompleted([]);
    setPatient(null);
    setPatientId(null);
    setStateId(null);
    setPending(null);
    setRecommendation(null);
    setHistory([]);
    setDetailError(null);
    setGenerating(false);
    setGenerateError(null);
  }, []);

  // Called when "View" opens a patient that already has a recommendation.
  const startExisting = useCallback((item) => {
    setMode("existing");
    setDraft(prefillDraft(item));
    setCompleted([]);
    setPatient(item?.patient ?? null);
    setPatientId(item?.patient?.patient_id ?? null);
    setStateId(item?.latest_state?.state_id ?? null);
    setPending(null);
    setRecommendation(null);
    setHistory([]);
    setDetailError(null);
    setGenerating(false);
    setGenerateError(null);
  }, []);

  // GET /patients/{id} carries the full action values and state history.
  const hydrate = useCallback((detail) => {
    if (!detail) return;
    setPatient(detail.patient);
    setPatientId(detail.patient.patient_id);
    setDraft(prefillDraft(detail));
    setRecommendation(detail.latest_recommendation ?? null);
    setHistory(detail.history ?? []);
    setDetailError(null);
  }, []);

  const setField = useCallback((name, value) => {
    setDraft((previous) => ({ ...previous, [name]: value }));
  }, []);

  const completeStep = useCallback((step) => {
    setCompleted((previous) => withStep(previous, step));
  }, []);

  const reset = useCallback(() => {
    beginNew(null);
  }, [beginNew]);

  const generateRecommendation = useCallback(async () => {
    setGenerating(true);
    setGenerateError(null);

    const signature = draftSignature(draft);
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

      if (currentStateId === null) {
        const created = await api.createPatientState(
          toStatePayload(draft, new Date().toISOString()),
          token,
        );
        currentStateId = created.state_id;
        setPending({ stateId: currentStateId, signature });
        setStateId(currentStateId);
      }

      const result = await api.createRecommendation(currentStateId, token);
      const numericPatientId = Number(draft.patient_id);
      setRecommendation(result);
      setPatientId(numericPatientId);
      setMode("new");
      setCompleted((previous) => withStep(withStep(previous, 1), 2));

      // The detail response adds bedside context and the state history used by
      // the trajectory chart. It is an enhancement: if it fails, the real
      // recommendation above is still shown.
      try {
        const token = loadSession()?.token;
        if (token) {
          const detail = await api.getPatientDetail(numericPatientId, token);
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
  }, [draft, navigate, pending]);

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

  const draftErrors = useMemo(() => validateDraft(draft), [draft]);
  const draftValid = isDraftValid(draft);

  // Linear guard: a route can only render once every earlier step is done.
  const isReady = useCallback(
    (step) => {
      switch (step) {
        case 1:
          return true;
        case 2:
          return mode === "new" && draftValid;
        case 3:
          return Boolean(recommendation) &&
            (mode === "existing" || completed.includes(2));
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
    [completed, draftValid, mode, recommendation],
  );

  const value = useMemo(
    () => ({
      draft,
      draftErrors,
      draftValid,
      mode,
      completed,
      patient,
      patientId,
      stateId,
      recommendation,
      history,
      detailError,
      refreshing,
      generating,
      generateError,
      beginNew,
      startExisting,
      hydrate,
      setField,
      completeStep,
      reset,
      generateRecommendation,
      refreshPatient,
      isReady,
    }),
    [
      draft,
      draftErrors,
      draftValid,
      mode,
      completed,
      patient,
      patientId,
      stateId,
      recommendation,
      history,
      detailError,
      refreshing,
      generating,
      generateError,
      beginNew,
      startExisting,
      hydrate,
      setField,
      completeStep,
      reset,
      generateRecommendation,
      refreshPatient,
      isReady,
    ],
  );

  return <WizardContext.Provider value={value}>{children}</WizardContext.Provider>;
}
