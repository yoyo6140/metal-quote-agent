from datetime import date

from sqlalchemy import Date, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from ..common.db import Base


class ChatUsage(Base):
    """AI 助理每人每日使用次數(一則訊息算一次),用來限制 Gemini 額度被用光。"""
    __tablename__ = "chat_usage"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    count: Mapped[int] = mapped_column(default=0)
