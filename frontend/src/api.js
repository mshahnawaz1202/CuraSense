// Single place that knows the API base URL and the documented error shape
// (docs/5. API.md): {detail, errors: [{field, message}]} on 422.
const API_BASE = (
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000"
).replace(/\/+$/, "");

function buildError(message, status, payload) {
  const error = new Error(message);
  error.status = status;
  error.payload = payload;
  return error;
}

// Flatten the API's validation errors into one readable line.
export function messageFromPayload(payload) {
  if (Array.isArray(payload?.errors) && payload.errors.length > 0) {
    return payload.errors
      .map((item) => `${item.field}: ${item.message}`)
      .join("; ");
  }
  if (typeof payload?.detail === "string") return payload.detail;
  return null;
}

export function errorText(error) {
  return messageFromPayload(error?.payload) || error?.message || "Request failed";
}

async function request(path, { method = "GET", body, token } = {}) {
  const headers = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = `Bearer ${token}`;

  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (cause) {
    // status 0 marks "the request never reached the API".
    throw buildError(`Network error: ${cause.message}`, 0, null);
  }

  const raw = await response.text();
  let payload = null;
  if (raw) {
    try {
      payload = JSON.parse(raw);
    } catch {
      payload = { raw };
    }
  }

  if (!response.ok) {
    throw buildError(
      messageFromPayload(payload) || `Request failed (${response.status})`,
      response.status,
      payload,
    );
  }
  return payload;
}

// ---------------------------------------------------------------------------
// Auth (Login_singup.txt / Phase 15)
// ---------------------------------------------------------------------------
export function signup(payload) {
  return request("/auth/signup", { method: "POST", body: payload });
}

export function login(payload) {
  return request("/auth/login", { method: "POST", body: payload });
}

export function me(token) {
  return request("/auth/me", { token });
}

export function logout(token) {
  return request("/auth/logout", { method: "POST", token });
}

export function resetPassword(payload, token) {
  return request("/auth/reset-password", {
    method: "POST",
    body: payload,
    token,
  });
}

export function updateProfile(payload, token) {
  return request("/auth/profile", { method: "PATCH", body: payload, token });
}

export function startEmailChange(payload, token) {
  return request("/auth/profile/email", {
    method: "POST",
    body: payload,
    token,
  });
}

export function verifyEmailChange(payload, token) {
  return request("/auth/profile/email/verify", {
    method: "POST",
    body: payload,
    token,
  });
}

export function forgotPassword(payload) {
  return request("/auth/forgot-password", { method: "POST", body: payload });
}

export function verifyPasswordReset(payload) {
  return request("/auth/forgot-password/verify", {
    method: "POST",
    body: payload,
  });
}

export function resetPasswordWithToken(payload) {
  return request("/auth/forgot-password/reset", {
    method: "POST",
    body: payload,
  });
}

// ---------------------------------------------------------------------------
// Dashboard
// ---------------------------------------------------------------------------
export function getDashboardStats(token) {
  return request("/dashboard/stats", { token });
}

export function getPatients(token) {
  return request("/patients", { token });
}

export function getPatientDetail(patientId, token) {
  return request(`/patients/${patientId}`, { token });
}

export function updatePatient(patientId, payload, token) {
  return request(`/patients/${patientId}`, {
    method: "PATCH",
    body: payload,
    token,
  });
}

export function updatePatientStatus(patientId, status, token) {
  return request(`/patients/${patientId}/status`, {
    method: "PATCH",
    body: { status },
    token,
  });
}

export function getStateDashboard(stateId, token) {
  return request(`/dashboard/${stateId}`, { token });
}

export function getStoredStates(token) {
  return request("/stored-states", { token });
}

export function getHealth() {
  return request("/health");
}

// ---------------------------------------------------------------------------
// Patient states and recommendations (clinician session required)
// ---------------------------------------------------------------------------
export function createPatientState(payload, token) {
  return request("/patient-states", { method: "POST", body: payload, token });
}

export function createRecommendation(stateId, token) {
  return request("/recommendations", {
    method: "POST",
    body: { state_id: stateId },
    token,
  });
}

// ---------------------------------------------------------------------------
// Persisted assessment, simulation and offline evaluation
// ---------------------------------------------------------------------------
export function getRecommendation(recommendationId, token) {
  return request(`/recommendations/${recommendationId}`, { token });
}

export function getAssessment(recommendationId, token) {
  return request(`/recommendations/${recommendationId}/assessment`, { token });
}

export function createSimulation(stateId, steps, token) {
  return request("/simulations", {
    method: "POST",
    body: { state_id: stateId, steps },
    token,
  });
}

export function getLatestSimulation(stateId, token) {
  return request(`/simulations?state_id=${encodeURIComponent(stateId)}`, {
    token,
  });
}

export function getSimulation(simulationId, token) {
  return request(`/simulations/${simulationId}`, { token });
}

export function getEvaluations(token, modelVersion) {
  const query = modelVersion
    ? `?model_version=${encodeURIComponent(modelVersion)}`
    : "";
  return request(`/evaluations${query}`, { token });
}
