"""SMTP email delivery abstraction for password reset emails.

IMPORTANT:
- Never logs raw reset tokens or email credentials.
- Never pretends an email was sent when SMTP is not configured.
"""

from __future__ import annotations

from email.message import EmailMessage
import logging
import smtplib
import ssl

from app.config import get_settings

logger = logging.getLogger("twiggy.email")


class EmailDeliveryError(RuntimeError):
    """Raised when configured SMTP delivery fails."""


def is_smtp_configured() -> bool:
    """Return True only when all required SMTP environment variables are set."""
    s = get_settings()
    return bool(
        s.smtp_host.strip()
        and s.smtp_username.strip()
        and s.smtp_password.strip()
        and s.email_from.strip()
    )


def send_password_reset_email(
    *,
    to_email: str,
    recipient_name: str,
    reset_url: str,
    expires_minutes: int,
) -> bool:
    """Send a password reset email over SMTP with TLS.

    Returns True if delivered, False if SMTP is not configured.
    Never logs ``reset_url`` or credentials.
    """
    if not is_smtp_configured():
        logger.warning(
            "Password reset email not delivered: SMTP environment variables are not configured."
        )
        return False

    s = get_settings()
    msg = EmailMessage()
    msg["Subject"] = "Reset your Twiggy password"
    msg["From"] = s.email_from.strip()
    msg["To"] = to_email

    plain_body = (
        f"Hi {recipient_name},\n\n"
        f"We received a request to reset your Twiggy password.\n"
        f"Use the link below within {expires_minutes} minutes:\n\n"
        f"{reset_url}\n\n"
        f"If you did not request this, you can safely ignore this email.\n\n"
        f"— Twiggy Genie Team"
    )
    html_body = f"""<!doctype html>
<html>
  <body style="font-family:system-ui,-apple-system,Segoe UI,sans-serif;background:#faf7f2;padding:24px;color:#18181b;">
    <div style="max-width:480px;margin:0 auto;background:#ffffff;border:1px solid #e7e5e4;border-radius:16px;padding:28px;">
      <h2 style="margin:0 0 8px;color:#ea580c;">Twiggy</h2>
      <h3 style="margin:0 0 12px;font-size:20px;">Reset your password</h3>
      <p style="font-size:14px;line-height:1.6;color:#52525b;">
        Hi {recipient_name}, we received a request to reset your Twiggy password.
        This link expires in <strong>{expires_minutes} minutes</strong> and can only be used once.
      </p>
      <p style="margin:24px 0;">
        <a href="{reset_url}" style="display:inline-block;background:#ea580c;color:#ffffff;text-decoration:none;font-weight:700;padding:12px 22px;border-radius:12px;">
          Reset Password
        </a>
      </p>
      <p style="font-size:12px;color:#71717a;">
        If you did not request this, ignore this email — your password will remain unchanged.
      </p>
    </div>
  </body>
</html>"""

    msg.set_content(plain_body)
    msg.add_alternative(html_body, subtype="html")

    context = ssl.create_default_context()
    try:
        if s.smtp_port == 465:
            with smtplib.SMTP_SSL(s.smtp_host.strip(), s.smtp_port, context=context, timeout=15) as server:
                server.login(s.smtp_username.strip(), s.smtp_password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(s.smtp_host.strip(), s.smtp_port, timeout=15) as server:
                server.ehlo()
                server.starttls(context=context)
                server.ehlo()
                server.login(s.smtp_username.strip(), s.smtp_password)
                server.send_message(msg)
        logger.info("Password reset email dispatched via SMTP.")
        return True
    except Exception as exc:
        logger.error("SMTP password reset delivery failed (%s).", type(exc).__name__)
        raise EmailDeliveryError("Unable to deliver password reset email.") from exc
