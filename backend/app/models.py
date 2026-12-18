from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

Money = Numeric(18, 4)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    username: Mapped[str] = mapped_column(String(50), unique=True)  # 登入帳號
    email: Mapped[str | None] = mapped_column(String(200), unique=True, nullable=True)  # 通知用信箱,與帳號分開
    role: Mapped[str] = mapped_column(String(20))  # admin / manager / sales
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    password_hash: Mapped[str] = mapped_column(String(200))


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(200), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class Material(Base):
    __tablename__ = "materials"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(5), unique=True)  # AU/AG/CU/FE/W
    name: Mapped[str] = mapped_column(String(20))
    source_type: Mapped[str] = mapped_column(String(20))  # api / simulated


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
    material: Mapped[Material] = relationship(lazy="selectin")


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


class PricingSetting(Base):
    __tablename__ = "pricing_settings"
    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[str] = mapped_column(Text)


class Order(Base):
    """報價與訂單合一:新增時為「待報價」,之後依狀態流程推進。"""
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_no: Mapped[str] = mapped_column(String(30), unique=True)
    sales_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    notify_customer: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(10), default="manual")  # ai / manual
    raw_input: Mapped[str | None] = mapped_column(Text, nullable=True)
    price_date: Mapped[date] = mapped_column(Date)
    total_amount: Mapped[Decimal] = mapped_column(Money, default=0)
    # 待報價 / 待審核 / 已下單 / 生產中 / 已出貨 / 已拒絕 / 已取消
    status: Mapped[str] = mapped_column(String(10), default="待報價")
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reject_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    sales: Mapped[User] = relationship(foreign_keys=[sales_id], lazy="selectin")
    customer: Mapped[Customer] = relationship(lazy="selectin")
    items: Mapped[list["OrderItem"]] = relationship(cascade="all, delete-orphan", lazy="selectin", order_by="OrderItem.id")
    logs: Mapped[list["OrderStatusLog"]] = relationship(lazy="selectin", order_by="OrderStatusLog.id")


class OrderItem(Base):
    __tablename__ = "order_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    qty: Mapped[int] = mapped_column(Integer)
    material_cost: Mapped[Decimal] = mapped_column(Money)
    total_cost: Mapped[Decimal] = mapped_column(Money)
    base_margin: Mapped[Decimal] = mapped_column(Numeric(8, 6))
    volume_discount: Mapped[Decimal] = mapped_column(Numeric(8, 6))
    system_unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    final_unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    final_margin: Mapped[Decimal] = mapped_column(Numeric(8, 6))
    line_total: Mapped[Decimal] = mapped_column(Numeric(18, 0))
    price_snapshot: Mapped[dict] = mapped_column(JSON)
    product: Mapped[Product] = relationship(lazy="selectin")


class OrderStatusLog(Base):
    __tablename__ = "order_status_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    from_status: Mapped[str | None] = mapped_column(String(10), nullable=True)
    to_status: Mapped[str] = mapped_column(String(10))
    changed_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    email_sent: Mapped[bool] = mapped_column(Boolean, default=False)


class NotificationRead(Base):
    """通知已讀紀錄:有一筆代表該使用者已讀該則(狀態變更)通知。"""
    __tablename__ = "notification_reads"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    log_id: Mapped[int] = mapped_column(ForeignKey("order_status_logs.id"), primary_key=True)
