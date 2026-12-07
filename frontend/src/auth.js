// Session storage for the clinician JWT. localStorage lets a logout in one tab
// reach the other open tabs through the window "storage" event (see App.jsx).
const TOKEN_KEY = "curasense.session.token";
const CLINICIAN_KEY = "curasense.session.clinician";

export function saveSession(token, clinician) {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(CLINICIAN_KEY, JSON.stringify(clinician ?? null));
}

export function loadSession() {
  const token = localStorage.getItem(TOKEN_KEY);
  if (!token) return null;
  return { token, clinician: readClinician() };
}

export function updateClinician(clinician) {
  localStorage.setItem(CLINICIAN_KEY, JSON.stringify(clinician ?? null));
}

function readClinician() {
  try {
    const stored = localStorage.getItem(CLINICIAN_KEY);
    return stored ? JSON.parse(stored) : null;
  } catch {
    return null;
  }
}

export function clearSession() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(CLINICIAN_KEY);
}

// True for the keys this module owns, plus a full localStorage.clear() (null).
export function isSessionStorageKey(key) {
  return key === TOKEN_KEY || key === CLINICIAN_KEY || key === null;
}

export function isSessionValid(session) {
  if (!session?.token) return false;
  const claims = decodeToken(session.token);
  return Boolean(claims && typeof claims.exp === "number" && claims.exp * 1000 > Date.now());
}

// Display-only decode. The API is the authority on a token; this only lets the
// UI notice an expired token before making a request that would 401.
export function decodeToken(token) {
  try {
    const segment = token.split(".")[1];
    if (!segment) return null;
    const base64 = segment.replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64 + "=".repeat((4 - (base64.length % 4)) % 4);
    const binary = atob(padded);
    const bytes = Uint8Array.from(binary, (char) => char.charCodeAt(0));
    return JSON.parse(new TextDecoder().decode(bytes));
  } catch {
    return null;
  }
}

export function displayName(clinician) {
  if (!clinician) return "Clinician";
  return clinician.full_name?.trim() || clinician.email || "Clinician";
}
