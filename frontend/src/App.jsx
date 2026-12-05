import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import "./App.css";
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

export default function App() {
  return (
    <BrowserRouter>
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
