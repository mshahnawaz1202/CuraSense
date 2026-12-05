// Session storage for the clinician JWT. sessionStorage (not localStorage) so
// closing the tab ends the session, matching the Logout_spec in Login_singup.txt.
const TOKEN_KEY = "curasense.session.token";
const CLINICIAN_KEY = "curasense.session.clinician";

export function saveSession(token, clinician) {
  sessionStorage.setItem(TOKEN_KEY, token);
  sessionStorage.setItem(CLINICIAN_KEY, JSON.stringify(clinician ?? null));
}

export function loadSession() {
  const token = sessionStorage.getItem(TOKEN_KEY);
  if (!token) return null;
  return { token, clinician: readClinician() };
}

export function updateClinician(clinician) {
  sessionStorage.setItem(CLINICIAN_KEY, JSON.stringify(clinician ?? null));
}

function readClinician() {
  try {
    const stored = sessionStorage.getItem(CLINICIAN_KEY);
    return stored ? JSON.parse(stored) : null;
  } catch {
    return null;
  }
}

export function clearSession() {
  sessionStorage.removeItem(TOKEN_KEY);
  sessionStorage.removeItem(CLINICIAN_KEY);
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
