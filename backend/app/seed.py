"""建立資料表與展示資料。

- 基本資料(金屬、商品、帳號、客戶)逐表檢查,已有資料就略過。
- 整個資料庫是空的(連使用者都沒有)時,才額外建立:更多使用者、客戶、商品、固定金屬價格,
  以及涵蓋所有狀態的訂單與狀態紀錄。內容在 seed_data.py,統計結果見 gold/seed_stats.py。
"""
from datetime import datetime, timedelta
from decimal import Decimal as D
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from .chat import model as _chat_model  # noqa: F401  讓 create_all 建立 chat_usage
from .common.clock import today_tw
from .common.config import settings
from .common.db import Base, SessionLocal, engine
from .common.security import hash_password
from .customer.model import Customer
from .order.model import Order, OrderItem, OrderStatusLog
from .order.service import build_item, edit_item
from .overview import model as _overview_model  # noqa: F401  確保所有資料表都已註冊,create_all 才會建立
from .price.model import Material, MaterialPrice, PriceLog  # noqa: F401  (PriceLog 讓 create_all 建表)
from .price.service import SEED_MATERIALS, latest_prices
from .product.model import Product, ProductAlias, ProductMaterial
from .seed_data import (CUSTOMERS, DEMO_PASSWORD, EXTRA_CUSTOMERS, EXTRA_PRODUCTS, EXTRA_USERS, FLOWS, LOG_NOTES, ORDERS,
                        PRICES, PRODUCTS, USERS)
from .setting import model as _setting_model  # noqa: F401
from .setting.service import get_settings
from .user.model import User


def add_products(db: Session, rows, mats: dict[str, Material]) -> None:
    for name, grams, fee, margin, aliases in rows:
        p = Product(name=name, processing_fee=D(fee), base_margin=D(margin))
        p.materials = [ProductMaterial(material_id=mats[c].id, grams=g) for c, g in grams.items()]
        p.aliases = [ProductAlias(alias=a) for a in aliases]
        db.add(p)


def add_users(db: Session, rows) -> None:
    db.add_all(User(name=n, username=u, email=e, role=r, password_hash=hash_password(DEMO_PASSWORD)) for n, u, e, r in rows)


def add_customers(db: Session, rows) -> None:
    db.add_all(Customer(name=n, email=e, phone=p, note=note) for n, e, p, note in rows)


def add_prices(db: Session, mats: dict[str, Material]) -> None:
    """固定金屬價格:前天與昨天各一筆(最新價之後由每日排程更新)。"""
    today = today_tw()
    for code, (prev, latest) in PRICES.items():
        m = mats[code]
        prev_p, last_p = D(prev), D(latest)
        for on, price, change in ((today - timedelta(days=2), prev_p, None),
                                  (today - timedelta(days=1), last_p, ((last_p - prev_p) / prev_p).quantize(D("0.000001")))):
            db.add(MaterialPrice(material_id=m.id, price_date=on, price_twd_per_g=price, change_pct=change, source=m.source_type))
    db.flush()


def add_orders(db: Session) -> None:
    """依 seed_data.ORDERS 建立訂單:金額用固定價格經正式的計算邏輯算出,狀態紀錄依流程逐步寫入。"""
    users = {u.username: u for u in db.scalars(select(User))}
    customers = {c.name: c for c in db.scalars(select(Customer))}
    products = {p.name: p for p in db.scalars(select(Product))}
    st = get_settings(db)
    prices = latest_prices(db, today_tw())
    price_date = max(p.price_date for p in prices.values())
    now = datetime.now(ZoneInfo(settings.timezone))

    def clamp(t: datetime) -> datetime:  # 時間不可晚於現在
        return min(t, now - timedelta(minutes=1))

    for idx, (days_ago, sales_name, mgr_name, cust_name, items, flow, extra) in enumerate(ORDERS):
        sales, mgr, cust = users[sales_name], users[mgr_name], customers[cust_name]
        created = clamp((now - timedelta(days=days_ago)).replace(hour=9 + idx % 8, minute=(idx * 7) % 60, second=0, microsecond=0))
        steps = FLOWS[flow]
        o = Order(order_no="TMP", sales_id=sales.id, customer_id=cust.id, source="ai" if "ai" in extra else "manual",
                  raw_input=extra.get("ai"), notify_customer=bool(extra.get("notify") and cust.email),
                  price_date=price_date, status=steps[-1][0], created_at=created)
        for pname, qty in items:
            it = OrderItem(product_id=products[pname].id, qty=qty, **build_item(products[pname], qty, prices, st))
            if "adjust" in extra:  # 業務手動調整單價
                for k, v in edit_item(it, None, it.system_unit_price * D(extra["adjust"]), st).items():
                    setattr(it, k, v)
            o.items.append(it)
        o.total_amount = sum((i.line_total for i in o.items), D(0))
        if "reject" in extra:
            o.reject_reason = extra["reject"]
        db.add(o)
        db.flush()
        o.order_no = f"O{created:%Y%m%d}-{o.id:04d}"
        prev = None
        for to, role, minutes in steps:
            at = clamp(created + timedelta(minutes=minutes))
            actor = sales if role == "sales" else mgr
            note = LOG_NOTES.get(to) or extra.get("reject") or extra.get("cancel")
            db.add(OrderStatusLog(order_id=o.id, from_status=prev, to_status=to, changed_by=actor.id, note=note, changed_at=at))
            if to in ("已下單", "已拒絕") and o.reviewed_by is None:
                o.reviewed_by, o.reviewed_at = mgr.id, at
            prev = to
        db.flush()


def seed() -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        fresh = db.scalars(select(User)).first() is None  # 完全空的資料庫才建立額外展示資料
        if not db.scalars(select(Material)).first():
            db.add_all(Material(code=c, name=n, source_type=s) for c, n, s in SEED_MATERIALS)
            db.flush()
        mats = {m.code: m for m in db.scalars(select(Material))}
        if not db.scalars(select(Product)).first():
            add_products(db, PRODUCTS, mats)
        if fresh:
            add_users(db, USERS)
        if not db.scalars(select(Customer)).first():
            add_customers(db, CUSTOMERS)
        if fresh:
            add_products(db, EXTRA_PRODUCTS, mats)
            add_users(db, EXTRA_USERS)
            add_customers(db, EXTRA_CUSTOMERS)
            db.flush()
            if not db.scalars(select(MaterialPrice)).first():
                add_prices(db, mats)
                add_orders(db)
        db.commit()


if __name__ == "__main__":
    seed()
    print("seed done")
