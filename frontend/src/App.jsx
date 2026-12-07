import { useEffect } from "react";
import {
  BrowserRouter,
  Navigate,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from "react-router-dom";
import "./App.css";
import { clearSession, isSessionStorageKey, loadSession } from "./auth";
import AppShell from "./components/AppShell";
import ProtectedRoute from "./components/ProtectedRoute";
import ForgotPassword from "./pages/ForgotPassword";
import Login from "./pages/Login";
import PatientDashboard from "./pages/PatientDashboard";
import Profile from "./pages/Profile";
import ResetPassword from "./pages/ResetPassword";
import Signup from "./pages/Signup";
import AddPatientStep from "./pages/wizard/AddPatientStep";
import ConfirmStep from "./pages/wizard/ConfirmStep";
import CounterfactualStep from "./pages/wizard/CounterfactualStep";
import ExplanationStep from "./pages/wizard/ExplanationStep";
import RecommendationStep from "./pages/wizard/RecommendationStep";
import SimulationStep from "./pages/wizard/SimulationStep";
import WizardProvider from "./wizard/WizardProvider";

const PUBLIC_PATHS = new Set(["/login", "/signup", "/forgot-password"]);

// Logging out in one tab removes the token from localStorage. The browser only
// sends "storage" to the other tabs, so this listener clears their session and
// sends them to the login screen without waiting for a reload.
function SessionSync() {
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    function handleStorage(event) {
      if (!isSessionStorageKey(event.key)) return;
      if (loadSession()?.token) return;
      clearSession();
      if (!PUBLIC_PATHS.has(location.pathname)) {
        navigate("/login", { replace: true, state: { expired: true } });
      }
    }

    window.addEventListener("storage", handleStorage);
    return () => window.removeEventListener("storage", handleStorage);
  }, [location.pathname, navigate]);

  return null;
}

export default function App() {
  return (
    <BrowserRouter>
      <SessionSync />
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/signup" element={<Signup />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />

        <Route
          path="/"
          element={
            <ProtectedRoute>
              <WizardProvider>
                <AppShell />
              </WizardProvider>
            </ProtectedRoute>
          }
        >
          <Route index element={<Navigate to="/dashboard" replace />} />
          <Route path="dashboard" element={<PatientDashboard />} />
          <Route path="profile" element={<Profile />} />
          <Route path="profile/reset-password" element={<ResetPassword />} />
          <Route path="wizard/add" element={<AddPatientStep />} />
          <Route path="wizard/confirm" element={<ConfirmStep />} />
          <Route
            path="wizard/recommendation"
            element={<RecommendationStep />}
          />
          <Route
            path="wizard/counterfactual"
            element={<CounterfactualStep />}
          />
          <Route path="wizard/explanation" element={<ExplanationStep />} />
          <Route path="wizard/simulation" element={<SimulationStep />} />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
