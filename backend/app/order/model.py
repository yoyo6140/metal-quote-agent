from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..common.db import Base
from ..customer.model import Customer
from ..product.model import Product
from ..user.model import User

Money = Numeric(18, 4)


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
