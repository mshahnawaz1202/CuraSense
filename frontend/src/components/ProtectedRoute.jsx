import { Navigate, useLocation } from "react-router-dom";
import { clearSession, isSessionValid, loadSession } from "../auth";

// Renders its children only when sessionStorage holds an unexpired JWT.
// Otherwise the clinician is sent to /login, remembering where they were going.
export default function ProtectedRoute({ children }) {
  const location = useLocation();
  const session = loadSession();

  if (!isSessionValid(session)) {
    const expired = Boolean(session?.token);
    clearSession();
    return (
      <Navigate
        to="/login"
        replace
        state={{ from: location.pathname, expired }}
      />
    );
  }

  return children;
}
