"""Sends email through your own SMTP account. Set these environment variables to switch it on:."""
from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage


def configured() -> bool:
    return bool(os.environ.get("STEPFLOW_SMTP_HOST") and os.environ.get("STEPFLOW_SMTP_USER") and os.environ.get("STEPFLOW_SMTP_PASSWORD"))


def send(to: str, subject: str, body: str) -> bool:
    if not configured():
        return False
    msg = EmailMessage()
    msg["From"] = os.environ.get("STEPFLOW_SMTP_FROM") or os.environ["STEPFLOW_SMTP_USER"]
    msg["To"], msg["Subject"] = to, subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(os.environ["STEPFLOW_SMTP_HOST"], int(os.environ.get("STEPFLOW_SMTP_PORT", "587")), timeout=15) as s:
            s.starttls()
            s.login(os.environ["STEPFLOW_SMTP_USER"], os.environ["STEPFLOW_SMTP_PASSWORD"])
            s.send_message(msg)
        return True
    except Exception:
        return False


def send_email(to: str, subject: str, body: str) -> bool:
    """Sends the email; with no SMTP settings it prints it in the terminal instead (demo)."""
    if send(to, subject, body):
        return True
    if not configured():
        print(f"\n--- StepFlow email (SMTP not set up, shown here instead) ---\nTo: {to}\nSubject: {subject}\n{body}\n---")
    return False
