import { useEffect, useState } from "react";
import { Outlet, useNavigate } from "react-router-dom";
import * as api from "../api";
import { clearSession, loadSession, saveSession } from "../auth";
import { ModelInfoContext } from "../modelInfo";
import Sidebar from "./Sidebar";
import TopBar from "./TopBar";

export default function AppShell() {
  const navigate = useNavigate();
  const [model, setModel] = useState({ version: null, phase: null });
  const [menuOpen, setMenuOpen] = useState(false);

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

  // A locally unexpired token is not proof that the account still exists.
  // Verify it with the API once per shell mount and refresh the display name.
  useEffect(() => {
    let cancelled = false;
    const session = loadSession();
    if (!session?.token) return undefined;

    api
      .me(session.token)
      .then((clinician) => {
        if (!cancelled) saveSession(session.token, clinician);
      })
      .catch((failure) => {
        if (cancelled || failure.status !== 401) return;
        clearSession();
        navigate("/login", { replace: true, state: { expired: true } });
      });

    return () => {
      cancelled = true;
    };
  }, [navigate]);

  return (
    <ModelInfoContext.Provider value={model}>
      <div className="app-shell">
        <Sidebar open={menuOpen} onNavigate={() => setMenuOpen(false)} />
        {menuOpen && (
          <button
            type="button"
            className="sidebar-backdrop"
            aria-label="Close navigation"
            onClick={() => setMenuOpen(false)}
          />
        )}
        <div className="app-main">
          <TopBar onOpenMenu={() => setMenuOpen(true)} />
          <main className="app-content">
            <Outlet />
          </main>
        </div>
      </div>
    </ModelInfoContext.Provider>
  );
}
