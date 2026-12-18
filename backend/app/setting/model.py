from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..common.db import Base


class PricingSetting(Base):
    __tablename__ = "pricing_settings"
    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
