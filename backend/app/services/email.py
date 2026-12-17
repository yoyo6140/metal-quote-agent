import logging
import smtplib
from email.message import EmailMessage

from ..config import settings

log = logging.getLogger("email")


def send_email(to: list[str], subject: str, body: str) -> bool:
    """寄信;未設定 SMTP 時只寫 log 並回傳 False。呼叫端應放在背景工作。"""
    to = [t for t in dict.fromkeys(to) if t]
    if not to:
        return False
    if not (settings.smtp_user and settings.smtp_password):
        log.info("[email skipped: SMTP 未設定] to=%s subject=%s", to, subject)
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.smtp_user, ", ".join(to), subject
    msg.set_content(body)
    try:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=15) as s:
            s.login(settings.smtp_user, settings.smtp_password)
            s.send_message(msg)
        return True
    except Exception as e:  # noqa: BLE001
        log.error("send email failed: %s", e)
        return False
