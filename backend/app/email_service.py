"""Outbound email for the verified email-change and password-reset flows.

The app uses SMTP so it stays provider-neutral. Configuration lives in
``backend/.env``:

    SMTP_HOST=smtp.example.com
    SMTP_PORT=587
    SMTP_USERNAME=...
    SMTP_PASSWORD=...
    SMTP_FROM=CuraSense <no-reply@example.com>
    SMTP_USE_TLS=true
    SMTP_USE_SSL=false

Optional:

    FRONTEND_URL=https://curasense.example.com
    PUBLIC_BASE_URL=https://api.curasense.example.com

    When FRONTEND_URL is set, the email includes an "Open CuraSense" button
    pointing at this URL.

    When PUBLIC_BASE_URL is set, the email includes a "Copy Code" button that
    opens a small hosted page (serve ``copy-code.html`` as a static file at
    ``<PUBLIC_BASE_URL>/static/copy-code.html``) with a real, working
    click-to-copy button — email clients strip <script> tags, so no button
    inside the email body itself can copy anything; this is the standard
    workaround. The code travels in the URL *fragment*
    (``#code=123456``), which browsers never send to any server, so it never
    touches your access logs or gets consumed by email link-scanners.

    Either or both of these may be unset; the corresponding button is simply
    omitted and nothing else changes.

When SMTP is not configured the code is written to the backend log instead of
being sent, which keeps local development and demos usable without
credentials. ``EMAIL_OTP_DEBUG=true`` additionally returns the code to the
local UI; keep it off outside local development.

Email-client notes (why the markup looks the way it does)
-----------------------------------------------------------
- The one-time code is rendered as a single table-based "chip" rather than a
  row of ``display:inline-block`` spans. Outlook desktop (Word rendering
  engine) frequently breaks ``inline-block`` layouts; tables render
  consistently everywhere that matters (Gmail, Outlook desktop/web, Apple
  Mail, Yahoo, mobile mail apps).
- Email clients strip ``<script>`` tags, so a real "click to copy" button
  cannot run inside the email body itself. Instead the code is shown as a
  large, letter-spaced, monospace, ``user-select: all`` block: the user
  selects it (desktop) or taps-and-holds it (mobile) to copy. This is the
  same pattern used by most production OTP emails.
- A hidden "preheader" string puts the code into the inbox/notification
  preview text, so on many clients the person can read (and sometimes copy)
  the code without even opening the email.
"""

from __future__ import annotations

import html
import logging
import os
import smtplib
import ssl
from email.message import EmailMessage

from .db import load_env

logger = logging.getLogger("curasense.email")

_BRAND_NAME = "CuraSense"
_BRAND_TAGLINE = "Clinical Decision Support"
_ACCENT_COLOR = "#2563eb"
_CODE_EXPIRY_MINUTES = 10


class EmailDeliveryError(RuntimeError):
    """Raised when SMTP is configured but the message could not be delivered."""


def _env(name: str, default: str = "") -> str:
    load_env()
    return os.environ.get(name, default).strip()


def _bool_env(name: str, default: bool) -> bool:
    raw = _env(name)
    if not raw:
        return default
    return raw.lower() in {"1", "true", "yes", "on"}


def otp_debug_enabled() -> bool:
    """Whether a local demo may receive the code in the API response."""
    return _bool_env("EMAIL_OTP_DEBUG", False)


def _smtp_settings() -> dict[str, object] | None:
    host = _env("SMTP_HOST")
    if not host:
        return None

    raw_port = _env("SMTP_PORT", "587")
    try:
        port = int(raw_port)
    except ValueError:
        port = 587

    username = _env("SMTP_USERNAME")
    password = _env("SMTP_PASSWORD")
    sender = _env("SMTP_FROM") or username or "no-reply@curasense.local"

    use_ssl = _bool_env("SMTP_USE_SSL", port == 465)
    use_tls = _bool_env("SMTP_USE_TLS", not use_ssl)
    timeout_raw = _env("SMTP_TIMEOUT", "15")
    try:
        timeout = max(1, int(timeout_raw))
    except ValueError:
        timeout = 15

    return {
        "host": host,
        "port": port,
        "username": username,
        "password": password,
        "sender": sender,
        "use_ssl": use_ssl,
        "use_tls": use_tls,
        "timeout": timeout,
    }


def _deliver(settings: dict[str, object], message: EmailMessage) -> None:
    context = ssl.create_default_context()
    if settings["use_ssl"]:
        with smtplib.SMTP_SSL(
            str(settings["host"]),
            int(settings["port"]),
            timeout=int(settings["timeout"]),
            context=context,
        ) as smtp:
            if settings["username"]:
                smtp.login(str(settings["username"]), str(settings["password"]))
            smtp.send_message(message)
        return

    with smtplib.SMTP(
        str(settings["host"]),
        int(settings["port"]),
        timeout=int(settings["timeout"]),
    ) as smtp:
        smtp.ehlo()
        if settings["use_tls"]:
            smtp.starttls(context=context)
            smtp.ehlo()
        if settings["username"]:
            smtp.login(str(settings["username"]), str(settings["password"]))
        smtp.send_message(message)


def _preheader_html(preview_text: str) -> str:
    """Hidden preview text shown in the inbox list / notification, not the body.

    Padded with invisible characters so email clients don't accidentally pull
    in the next real line of body text as part of the preview.
    """
    padding = "&#8199;&zwnj;&nbsp;" * 40
    return (
        '<div style="display:none;max-height:0;overflow:hidden;'
        'mso-hide:all;font-size:1px;line-height:1px;color:#eef2f7;">'
        f"{html.escape(preview_text)}{padding}</div>"
    )


def _code_chip_html(code: str) -> str:
    """Outlook-safe, table-based, selectable one-time-code block."""
    spaced_code = html.escape(code)
    return f"""\
<table role="presentation" cellpadding="0" cellspacing="0" style="margin:4px auto 10px;">
  <tr>
    <td style="padding:16px 28px;border:1px solid #dbe3ef;border-radius:10px;
               background:#f8fafc;text-align:center;">
      <span style="-webkit-user-select:all;user-select:all;
                   font-family:Consolas,'Courier New',monospace;
                   font-size:30px;font-weight:700;letter-spacing:10px;
                   color:#0f172a;">{spaced_code}</span>
    </td>
  </tr>
</table>
"""


def _copy_code_button_html(public_base_url: str, code: str) -> str:
    """Button opening the hosted copy-code page (see module docstring).

    The code is placed in the URL *fragment* (after ``#``), not a query
    parameter: fragments are never transmitted to the server by the browser,
    so the code cannot appear in server access logs and cannot be consumed by
    automated email link-scanners that prefetch query-string links.
    """
    url = f"{public_base_url.rstrip('/')}/static/copy-code.html#code={code}"
    return f"""\
<table role="presentation" cellpadding="0" cellspacing="0" style="margin:0 auto 6px;">
  <tr>
    <td style="border-radius:8px;background:{_ACCENT_COLOR};">
      <a href="{html.escape(url)}"
         style="display:inline-block;padding:11px 28px;font-family:'Segoe UI',Arial,sans-serif;
                font-size:14px;font-weight:600;color:#ffffff;text-decoration:none;
                border-radius:8px;">
        Copy code
      </a>
    </td>
  </tr>
</table>
"""


def _cta_button_html(frontend_url: str) -> str:
    return f"""\
<table role="presentation" cellpadding="0" cellspacing="0" style="margin:18px auto 4px;">
  <tr>
    <td style="border-radius:8px;background:{_ACCENT_COLOR};">
      <a href="{html.escape(frontend_url)}"
         style="display:inline-block;padding:11px 24px;font-family:'Segoe UI',Arial,sans-serif;
                font-size:14px;font-weight:600;color:#ffffff;text-decoration:none;
                border-radius:8px;">
        Open {html.escape(_BRAND_NAME)}
      </a>
    </td>
  </tr>
</table>
"""


def _code_email(
    settings: dict[str, object],
    to_email: str,
    code: str,
    *,
    subject: str,
    heading: str,
    intro: str,
    ignore_note: str,
    recipient_name: str | None,
) -> EmailMessage:
    """Build a multipart (plain text + styled HTML) message for a one-time code."""
    greeting = f"Hello {recipient_name.strip()}," if recipient_name else "Hello,"
    frontend_url = _env("FRONTEND_URL")
    public_base_url = _env("PUBLIC_BASE_URL")

    copy_link_line = (
        f"Copy your code with one click: "
        f"{public_base_url.rstrip('/')}/static/copy-code.html#code={code}\n\n"
        if public_base_url
        else ""
    )
    text_body = (
        f"{greeting}\n\n"
        f"{intro}\n\n"
        f"Here is your {_BRAND_NAME} verification code: {code} "
        f"This code is valid for {_CODE_EXPIRY_MINUTES} minutes and can only be used once.\n\n"
        f"{copy_link_line}"
        f"{ignore_note}\n\n"
        f"Please don't share this code with anyone — we'll never ask for it by phone or email.\n\n"
        f"— {_BRAND_NAME}"
    )

    copy_button_html = (
        _copy_code_button_html(public_base_url, code) if public_base_url else ""
    )
    cta_html = _cta_button_html(frontend_url) if frontend_url else ""

    html_body = f"""\
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="color-scheme" content="light">
    <title>{html.escape(subject)}</title>
  </head>
  <body style="margin:0;padding:0;background:#eef2f7;">
    {_preheader_html(f"Your {_BRAND_NAME} code is {code}. Expires in {_CODE_EXPIRY_MINUTES} minutes.")}
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
           style="background:#eef2f7;padding:32px 12px;">
      <tr>
        <td align="center">
          <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
                 style="max-width:520px;background:#ffffff;border:1px solid #e2e8f0;
                        border-radius:16px;overflow:hidden;">
            <tr>
              <td style="padding:20px 28px;border-bottom:3px solid {_ACCENT_COLOR};
                         font-family:'Segoe UI',Arial,sans-serif;">
                <span style="font-size:18px;font-weight:700;color:#0f172a;">{html.escape(_BRAND_NAME)}</span>
                <span style="font-size:12px;color:#64748b;">&nbsp;&middot; {html.escape(_BRAND_TAGLINE)}</span>
              </td>
            </tr>
            <tr>
              <td style="padding:28px;font-family:'Segoe UI',Arial,sans-serif;">
                <h1 style="margin:0 0 14px;font-size:22px;line-height:1.3;color:#0f172a;">
                  {html.escape(heading)}
                </h1>
                <p style="margin:0 0 4px;font-size:14px;line-height:1.6;color:#475569;">
                  {html.escape(greeting)}
                </p>
                <p style="margin:0 0 20px;font-size:14px;line-height:1.6;color:#475569;">
                  {html.escape(intro)}
                </p>

                {_code_chip_html(code)}

                {copy_button_html}

                <p style="margin:0 0 20px;text-align:center;font-size:12px;
                          line-height:1.6;color:#64748b;">
                  {"Click \u201cCopy code\u201d above, or select the code, to copy it." if copy_button_html else "Tap and hold, or double-click, the code above to copy it."}
                </p>

                <p style="margin:0 0 12px;font-size:13px;line-height:1.6;color:#64748b;">
                  This code expires in {_CODE_EXPIRY_MINUTES} minutes.
                </p>
                <p style="margin:0;font-size:13px;line-height:1.6;color:#64748b;">
                  {html.escape(ignore_note)}
                </p>

                {cta_html}
              </td>
            </tr>
            <tr>
              <td style="padding:16px 28px;background:#f8fafc;border-top:1px solid #e2e8f0;
                         font-family:'Segoe UI',Arial,sans-serif;font-size:12px;
                         line-height:1.5;color:#94a3b8;">
                This is an automated message from {html.escape(_BRAND_NAME)}. Please do not reply.
              </td>
            </tr>
          </table>
        </td>
      </tr>
    </table>
  </body>
</html>
"""

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = str(settings["sender"])
    message["To"] = to_email
    message.set_content(text_body)
    message.add_alternative(html_body, subtype="html")
    return message


def send_verification_code(
    to_email: str,
    code: str,
    recipient_name: str | None = None,
) -> str:
    """Send one six-digit code and return ``"email"`` or ``"console"``.

    The console fallback is intentional: a development copy of CuraSense must
    remain usable without SMTP credentials. Configure SMTP for real delivery.
    """
    settings = _smtp_settings()
    if settings is None:
        logger.warning(
            "SMTP is not configured — email verification code for %s is %s. "
            "Set SMTP_HOST (and credentials) in backend/.env for real delivery.",
            to_email,
            code,
        )
        return "console"

    message = _code_email(
        settings,
        to_email,
        code,
        subject=f"{_BRAND_NAME} email verification code",
        heading="Confirm your new email address",
        intro=(
            f"Use the code below to confirm the new email address for your "
            f"{_BRAND_NAME} clinician account."
        ),
        ignore_note=(
            "If you did not request this change, you can ignore this email; "
            "your current email address stays unchanged."
        ),
        recipient_name=recipient_name,
    )

    try:
        _deliver(settings, message)
    except (smtplib.SMTPException, OSError) as exc:
        logger.exception("Could not send verification code to %s", to_email)
        raise EmailDeliveryError(str(exc)) from exc

    return "email"


def send_password_reset_code(
    to_email: str,
    code: str,
    recipient_name: str | None = None,
) -> str:
    """Send a forgotten-password code; mirrors ``send_verification_code``."""
    settings = _smtp_settings()
    if settings is None:
        logger.warning(
            "SMTP is not configured — password reset code for %s is %s. "
            "Set SMTP_HOST (and credentials) in backend/.env for real delivery.",
            to_email,
            code,
        )
        return "console"

    message = _code_email(
        settings,
        to_email,
        code,
        subject=f"{_BRAND_NAME} password reset code",
        heading="Reset your password",
        intro=(
            f"Use the code below to reset the password for your {_BRAND_NAME} "
            "clinician account."
        ),
        ignore_note=(
            "If you did not request this change, you can ignore this email; "
            "your password stays unchanged."
        ),
        recipient_name=recipient_name,
    )

    try:
        _deliver(settings, message)
    except (smtplib.SMTPException, OSError) as exc:
        logger.exception("Could not send password reset code to %s", to_email)
        raise EmailDeliveryError(str(exc)) from exc

    return "email"