import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import * as api from "../api";
import { clearSession, displayName, loadSession } from "../auth";

export default function TopBar() {
  const navigate = useNavigate();
  const [leaving, setLeaving] = useState(false);
  const session = loadSession();
  const clinician = session?.clinician ?? null;

  async function handleLogout() {
    setLeaving(true);
    try {
      if (session?.token) await api.logout(session.token);
    } catch {
      // Tokens are stateless: even a failed call means "drop it on this client".
    } finally {
      clearSession();
      navigate("/login", { replace: true });
    }
  }

  return (
    <header className="topbar">
      <Link className="brand" to="/dashboard">
        CuraSense <small>research prototype</small>
      </Link>
      <span className="topbar-spacer" />
      <div className="topbar-user">
        <strong>{displayName(clinician)}</strong>
        <span>{clinician?.email}</span>
      </div>
      <button
        type="button"
        className="button button-ghost"
        onClick={handleLogout}
        disabled={leaving}
      >
        {leaving ? "Signing out…" : "Log out"}
      </button>
    </header>
  );
}
