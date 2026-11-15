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

export default function Logo({ variant = "topbar", to }) {
  const [failed, setFailed] = useState(false);
  const className = `logo logo--${variant}`;

  const content = failed ? (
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
