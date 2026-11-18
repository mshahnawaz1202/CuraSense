import { useState } from "react";
import { Link } from "react-router-dom";
import { HeartPulse } from "lucide-react";
import logoUrl from "../assets/logo.png";

// A text lockup is rendered if the supplied image ever fails to load, so no
// screen can show a broken image.
const LOGO_SRC = logoUrl;

function Fallback() {
  return (
    <span className="logo-fallback">
      <span className="logo-fallback-mark">
        <HeartPulse size={20} />
      </span>
      <span className="logo-fallback-text">
        <span className="logo-fallback-name">CuraSense</span>
        <span className="logo-fallback-sub">Enhancing Survival</span>
      </span>
    </span>
  );
}

// Sidebar lockup: the original brand image at full color, with a whitened
// copy masked over the wordmark region — the navy text pixels in the source
// artwork are illegible on the navy sidebar otherwise.
function SidebarLockup() {
  return (
    <span className="logo-lockup-stack">
      <img
        className="logo-image logo-image--color"
        src={LOGO_SRC}
        alt="CuraSense — Enhancing Survival through Temporal Sepsis Intelligence"
      />
      <img
        className="logo-image logo-image--text"
        src={LOGO_SRC}
        alt=""
        aria-hidden="true"
      />
    </span>
  );
}

export default function Logo({ variant = "auth", to }) {
  const [failed, setFailed] = useState(false);
  const className = `logo logo--${variant}`;

  const content =
    variant === "sidebar" ? (
      <SidebarLockup />
    ) : failed ? (
      <Fallback />
    ) : (
      <img
        className="logo-image"
        src={LOGO_SRC}
        alt="CuraSense — Enhancing Survival through Temporal Sepsis Intelligence"
        onError={() => setFailed(true)}
      />
    );

  if (to) {
    return (
      <Link className={className} to={to} aria-label="CuraSense home">
        {content}
      </Link>
    );
  }
  return <span className={className}>{content}</span>;
}
