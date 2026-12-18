from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from ..common.db import Base


class NotificationRead(Base):
    """通知已讀紀錄:有一筆代表該使用者已讀該則(狀態變更)通知。"""
    __tablename__ = "notification_reads"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    log_id: Mapped[int] = mapped_column(ForeignKey("order_status_logs.id"), primary_key=True)


class PriceLogRead(Base):
    """手動調價通知的已讀紀錄。"""
    __tablename__ = "price_log_reads"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    log_id: Mapped[int] = mapped_column(ForeignKey("price_logs.id"), primary_key=True)
