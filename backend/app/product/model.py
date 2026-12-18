from decimal import Decimal

from sqlalchemy import Boolean, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..common.db import Base
from ..price.model import Material


class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    loss_rate: Mapped[Decimal] = mapped_column(Numeric(8, 6))
    processing_fee: Mapped[Decimal] = mapped_column(Numeric(12, 4))
    base_margin: Mapped[Decimal] = mapped_column(Numeric(8, 6))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    materials: Mapped[list["ProductMaterial"]] = relationship(cascade="all, delete-orphan", lazy="selectin")
    aliases: Mapped[list["ProductAlias"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class ProductMaterial(Base):
    __tablename__ = "product_materials"
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), primary_key=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), primary_key=True)
    grams: Mapped[Decimal] = mapped_column(Numeric(12, 4))  # 1 件用幾公克
    material: Mapped[Material] = relationship(lazy="selectin")


class ProductAlias(Base):
    __tablename__ = "product_aliases"
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), primary_key=True)
    alias: Mapped[str] = mapped_column(String(100), primary_key=True)
