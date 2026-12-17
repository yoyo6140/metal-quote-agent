"""報價與訂單合一。

狀態流程:待報價 → 待審核 → 已下單 → 生產中 → 已出貨 → 已交付
- 待報價、待審核:業務與經理都可修改單價與數量;核可(已下單)後鎖定。
- 待審核 → 已下單(核可)或已拒絕(終點)。
- 已下單、生產中可取消;已出貨後不可取消。
"""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from decimal import Decimal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..config import settings as app_settings
from ..db import get_db
from ..deps import current_user, manager_up
from ..models import Customer, Order, OrderItem, OrderStatusLog, Product, User
from ..serializers import order_out
from ..services import pricing
from ..services.clock import today_tw
from ..services.notify import bg_send, manager_emails

router = APIRouter(prefix="/api/orders", tags=["orders"])
D = Decimal

EDITABLE = ("待報價", "待審核")
# 核可之後由 PATCH /status 手動切換
TRANSITIONS = {
    "已下單": ["生產中", "已取消"],
    "生產中": ["已出貨", "已取消"],
    "已出貨": ["已交付"],
}


def next_statuses(o: Order) -> list[str]:
    return TRANSITIONS.get(o.status, [])


def load_order(db: Session, oid: int, user: User) -> Order:
    o = db.get(Order, oid)
    if not o or (user.role == "sales" and o.sales_id != user.id):
        raise HTTPException(404, "找不到單據")
    return o


def threshold(db: Session) -> Decimal:
    return D(pricing.get_settings(db)["alert_threshold"])


def out(db: Session, o: Order, user: User) -> dict:
    d = order_out(o, user, threshold(db))
    d["next_statuses"] = next_statuses(o)
    return d


def add_log(db: Session, o: Order, to: str, user: User, note: str | None = None, from_: str | None = ...) -> OrderStatusLog:  # type: ignore[assignment]
    log = OrderStatusLog(order_id=o.id, from_status=o.status if from_ is ... else from_, to_status=to, changed_by=user.id, note=note)
    db.add(log)
    return log


def recipients(db: Session, o: Order, with_customer: bool = True) -> list[str]:
    to = [o.sales.email, *manager_emails(db)]
    if with_customer and o.notify_customer and o.customer.email:
        to.append(o.customer.email)
    return to


class ItemIn(BaseModel):
    product_id: int
    qty: int = Field(gt=0)


class OrderIn(BaseModel):
    customer_id: int
    notify_customer: bool = False
    items: list[ItemIn] = Field(min_length=1)
    source: str = "manual"
    raw_input: str | None = None


@router.post("")
def create_order(body: OrderIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """新增報價單(狀態:待報價)。金額由後端依當日價格計算並鎖價。"""
    cust = db.get(Customer, body.customer_id)
    if not cust:
        raise HTTPException(404, "找不到客戶")
    st = pricing.get_settings(db)
    prices = pricing.latest_prices(db, today_tw())
    if not prices:
        raise HTTPException(409, "尚無金屬價格,請先更新價格")
    o = Order(order_no="TMP", sales_id=user.id, customer_id=cust.id, source=body.source, raw_input=body.raw_input,
              notify_customer=bool(body.notify_customer and cust.email),
              price_date=max(p.price_date for p in prices.values()), status="待報價")
    total = D(0)
    for it in body.items:
        prod = db.get(Product, it.product_id)
        if not prod or not prod.is_active:
            raise HTTPException(404, f"商品 {it.product_id} 不存在或已停用")
        try:
            calc = pricing.price_item(prod, it.qty, prices, st)
        except ValueError as e:
            raise HTTPException(409, str(e))
        unit = calc["system_unit_price"]
        lt = pricing.line_total(unit, it.qty)
        total += lt
        o.items.append(OrderItem(product_id=prod.id, qty=it.qty, final_unit_price=unit,
                                 final_margin=pricing.margin_of(unit, calc["total_cost"]), line_total=lt, **calc))
    o.total_amount = total
    db.add(o)
    db.flush()
    o.order_no = f"O{today_tw():%Y%m%d}-{o.id:04d}"
    add_log(db, o, "待報價", user, "新增報價單", from_=None)
    db.commit()
    db.refresh(o)
    return out(db, o, user)


@router.get("")
def list_orders(
    q: str | None = None,
    status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """列表(預設每頁 12 筆)。q 可搜單號、客戶、業務、商品名稱;日期區間以建立日期(台灣時間)計。"""
    conds = []
    if user.role == "sales":
        conds.append(Order.sales_id == user.id)
    if status:
        conds.append(Order.status == status)
    tz = ZoneInfo(app_settings.timezone)
    if date_from:
        conds.append(Order.created_at >= datetime.combine(date_from, time.min, tzinfo=tz))
    if date_to:
        conds.append(Order.created_at < datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=tz))
    if q and q.strip():
        like = f"%{q.strip()}%"
        conds.append(or_(
            Order.order_no.ilike(like),
            Order.customer.has(Customer.name.ilike(like)),
            Order.sales.has(User.name.ilike(like)),
            Order.items.any(OrderItem.product.has(Product.name.ilike(like))),
        ))
    total = db.scalar(select(func.count()).select_from(Order).where(*conds)) or 0
    rows = db.scalars(select(Order).where(*conds).order_by(Order.id.desc()).offset((page - 1) * page_size).limit(page_size))
    thr = threshold(db)
    return {"items": [order_out(o, user, thr, detail=False) for o in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/{oid}")
def get_order(oid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return out(db, load_order(db, oid, user), user)


class ItemPatch(BaseModel):
    qty: int | None = Field(default=None, gt=0)
    unit_price: Decimal | None = Field(default=None, gt=0)


@router.patch("/{oid}/items/{item_id}")
def patch_item(oid: int, item_id: int, body: ItemPatch, db: Session = Depends(get_db), user: User = Depends(current_user)):
    o = load_order(db, oid, user)
    if o.status not in EDITABLE:
        raise HTTPException(409, "只有待報價、待審核的單據可修改")
    it = next((i for i in o.items if i.id == item_id), None)
    if not it:
        raise HTTPException(404, "找不到明細")
    if body.qty is None and body.unit_price is None:
        raise HTTPException(422, "請提供數量或單價")
    if body.qty is not None and body.qty != it.qty:
        it.qty = body.qty
        # 改數量:依新數量重算建議單價(沿用鎖定的成本與基準毛利)
        disc = pricing.volume_discount(it.qty, pricing.get_settings(db))
        it.volume_discount = disc
        it.system_unit_price = pricing.q(it.total_cost / (1 - (it.base_margin - disc)), "0.01")
        it.final_unit_price = it.system_unit_price
    if body.unit_price is not None:
        it.final_unit_price = pricing.q(body.unit_price, "0.01")
    it.final_margin = pricing.margin_of(it.final_unit_price, it.total_cost)
    it.line_total = pricing.line_total(it.final_unit_price, it.qty)
    o.total_amount = sum((i.line_total for i in o.items), D(0))
    db.commit()
    return out(db, o, user)


@router.post("/{oid}/submit")
def submit(oid: int, bg: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """業務確認客戶要買:待報價 → 待審核,通知經理。"""
    o = load_order(db, oid, user)
    if o.status != "待報價":
        raise HTTPException(409, "只有待報價的單據可送審")
    log = add_log(db, o, "待審核", user, "客戶確認要買,送審")
    o.status = "待審核"
    db.commit()
    bg.add_task(bg_send, manager_emails(db), f"[待審核] {o.order_no}",
                f"業務 {o.sales.name} 送審了 {o.order_no}(客戶:{o.customer.name}),合計 NT${o.total_amount:,.0f},請審核。", log.id)
    return out(db, o, user)


@router.post("/{oid}/approve")
def approve(oid: int, bg: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(manager_up)):
    """核可即下單:待審核 → 已下單,價格與數量鎖定。"""
    o = load_order(db, oid, user)
    if o.status != "待審核":
        raise HTTPException(409, "只有待審核的單據可核可")
    log = add_log(db, o, "已下單", user, "經理核可")
    o.status, o.reviewed_by, o.reviewed_at = "已下單", user.id, datetime.now(timezone.utc)
    db.commit()
    bg.add_task(bg_send, recipients(db, o), f"[已下單] {o.order_no}",
                f"{user.name} 已核可 {o.order_no}(客戶:{o.customer.name}),合計 NT${o.total_amount:,.0f},狀態為「已下單」。", log.id)
    return out(db, o, user)


class RejectIn(BaseModel):
    reason: str = Field(min_length=1)


@router.post("/{oid}/reject")
def reject(oid: int, body: RejectIn, bg: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(manager_up)):
    """拒絕:待審核 → 已拒絕(終點),需填原因,只通知業務。"""
    o = load_order(db, oid, user)
    if o.status != "待審核":
        raise HTTPException(409, "只有待審核的單據可拒絕")
    reason = body.reason.strip()
    log = add_log(db, o, "已拒絕", user, reason)
    o.status, o.reviewed_by, o.reviewed_at, o.reject_reason = "已拒絕", user.id, datetime.now(timezone.utc), reason
    db.commit()
    bg.add_task(bg_send, [o.sales.email], f"[已拒絕] {o.order_no}", f"{user.name} 拒絕了 {o.order_no}。原因:{reason}", log.id)
    return out(db, o, user)


class StatusIn(BaseModel):
    status: str
    note: str | None = None


@router.patch("/{oid}/status")
def change_status(oid: int, body: StatusIn, bg: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """核可後的狀態手動切換(已下單 → 生產中 → 已出貨 → 已交付,已出貨前可取消)。"""
    o = load_order(db, oid, user)
    if body.status not in next_statuses(o):
        raise HTTPException(409, f"不能從「{o.status}」切換到「{body.status}」")
    log = add_log(db, o, body.status, user, body.note)
    old, o.status = o.status, body.status
    db.commit()
    bg.add_task(bg_send, recipients(db, o), f"[訂單狀態] {o.order_no}:{body.status}",
                f"訂單 {o.order_no}(客戶:{o.customer.name})由「{old}」切換為「{body.status}」,操作者:{user.name}。備註:{body.note or '無'}", log.id)
    db.refresh(o)
    return out(db, o, user)
