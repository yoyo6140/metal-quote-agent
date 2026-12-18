from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from ..common.db import Base


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    username: Mapped[str] = mapped_column(String(50), unique=True)  # 登入帳號
    email: Mapped[str | None] = mapped_column(String(200), unique=True, nullable=True)  # 通知用信箱,與帳號分開
    role: Mapped[str] = mapped_column(String(20))  # admin / manager / sales
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    password_hash: Mapped[str] = mapped_column(String(200))
