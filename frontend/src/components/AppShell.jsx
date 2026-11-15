import { useEffect, useState } from "react";
import { Outlet } from "react-router-dom";
import * as api from "../api";
import { ModelInfoContext } from "../modelInfo";
import Sidebar from "./Sidebar";
import TopBar from "./TopBar";

export default function AppShell() {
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
