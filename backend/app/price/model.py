from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..common.db import Base


class Material(Base):
    __tablename__ = "materials"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(5), unique=True)  # AU/AG/CU/FE/W
    name: Mapped[str] = mapped_column(String(20))
    source_type: Mapped[str] = mapped_column(String(20))  # api / simulated


class PriceLog(Base):
    """管理員手動調價的紀錄(通知一覽的來源之一)。"""
    __tablename__ = "price_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"))
    price_date: Mapped[date] = mapped_column(Date)
    old_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    new_price: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    changed_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    material: Mapped["Material"] = relationship(lazy="selectin")


class MaterialPrice(Base):
    __tablename__ = "material_prices"
    __table_args__ = (UniqueConstraint("material_id", "price_date"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"))
    price_date: Mapped[date] = mapped_column(Date)
    raw_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    raw_unit: Mapped[str | None] = mapped_column(String(30), nullable=True)
    price_twd_per_g: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    change_pct: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    source: Mapped[str] = mapped_column(String(20))  # api / simulated / manual
    is_stale: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    material: Mapped[Material] = relationship(lazy="selectin")
