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
