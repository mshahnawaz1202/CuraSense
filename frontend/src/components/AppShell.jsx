import { useEffect, useState } from "react";
import { Outlet, useLocation } from "react-router-dom";
import * as api from "../api";
import { ModelInfoContext } from "../modelInfo";
import PatientContextBar from "./PatientContextBar";
import Sidebar from "./Sidebar";
import TopBar from "./TopBar";

export default function AppShell() {
  const location = useLocation();
  const [model, setModel] = useState({ version: null, phase: null });
  const inWizard = location.pathname.startsWith("/wizard");

  useEffect(() => {
    let cancelled = false;

    async function loadHealth() {
      try {
        const health = await api.getHealth();
        if (!cancelled) {
          setModel({
            version: health.model_artifact ?? null,
            phase: health.phase ?? null,
          });
        }
      } catch {
        // The version is supplementary; the shell still works without it.
      }
    }

    loadHealth();
    return () => {
      cancelled = true;
    };
  }, []);

  // The context bar is a per-patient strip: hidden on the dashboard list and
  // shown on every wizard step (including while a patient is being added).
  const showContext = inWizard;

  return (
    <ModelInfoContext.Provider value={model}>
      <div className="app-shell">
        <Sidebar />
        <div className="app-main">
          <TopBar />
          {showContext && <PatientContextBar />}
          <main className="app-content">
            <Outlet />
          </main>
        </div>
      </div>
    </ModelInfoContext.Provider>
  );
}
