from sqlalchemy import select

from ..common.db import SessionLocal
from ..common.email import send_email
from ..user.model import User
from .model import OrderStatusLog


def manager_emails(db) -> list[str]:
    return [u.email for u in db.scalars(select(User).where(User.role.in_(["manager", "admin"]), User.is_active.is_(True), User.email.is_not(None)))]


def bg_send(to: list[str], subject: str, body: str, log_id: int | None = None) -> None:
    """背景寄信;有 log_id 時回寫 email_sent。"""
    ok = send_email(to, subject, body)
    if log_id:
        with SessionLocal() as db:
            row = db.get(OrderStatusLog, log_id)
            if row:
                row.email_sent = ok
                db.commit()
