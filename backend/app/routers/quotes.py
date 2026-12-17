from datetime import date, datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings as app_settings
from ..db import get_db
from ..deps import current_user, manager_up
from ..models import Customer, Order, OrderStatusLog, Product, Quote, QuoteItem, User
from ..serializers import order_out, quote_out
from ..services import pricing
from ..services.notify import bg_send, manager_emails

router = APIRouter(prefix="/api/quotes", tags=["quotes"])
D = Decimal


def today_tw() -> date:
    return datetime.now(ZoneInfo(app_settings.timezone)).date()


def load_quote(db: Session, qid: int, user: User) -> Quote:
    qt = db.get(Quote, qid)
    if not qt or (user.role == "sales" and qt.sales_id != user.id):
        raise HTTPException(404, "找不到報價")
    return qt


def threshold(db: Session) -> Decimal:
    return D(pricing.get_settings(db)["alert_threshold"])


class ItemIn(BaseModel):
    product_id: int
    qty: int = Field(gt=0)


class QuoteIn(BaseModel):
    items: list[ItemIn] = Field(min_length=1)
    source: str = "manual"
    raw_input: str | None = None


def create_quote(db: Session, user: User, body: QuoteIn) -> Quote:
    st = pricing.get_settings(db)
    prices = pricing.latest_prices(db, today_tw())
    if not prices:
        raise HTTPException(409, "尚無金屬價格,請先更新價格")
    qt = Quote(quote_no="TMP", sales_id=user.id, source=body.source, raw_input=body.raw_input,
               price_date=max(p.price_date for p in prices.values()), status="待審核")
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
        qt.items.append(QuoteItem(product_id=prod.id, qty=it.qty, final_unit_price=unit,
                                  final_margin=pricing.margin_of(unit, calc["total_cost"]), line_total=lt, **calc))
    qt.total_amount = total
    db.add(qt)
    db.flush()
    qt.quote_no = f"Q{today_tw():%Y%m%d}-{qt.id:04d}"
    db.commit()
    return qt


@router.post("")
def post_quote(body: QuoteIn, bg: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(current_user)):
    qt = create_quote(db, user, body)
    bg.add_task(bg_send, manager_emails(db), f"[待審核] 報價 {qt.quote_no}",
                f"業務 {user.name} 建立了報價 {qt.quote_no},合計 NT${qt.total_amount:,.0f},請審核。")
    return quote_out(qt, user, threshold(db))


@router.get("")
def list_quotes(status: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    stmt = select(Quote).order_by(Quote.id.desc())
    if user.role == "sales":
        stmt = stmt.where(Quote.sales_id == user.id)
    if status:
        stmt = stmt.where(Quote.status == status)
    thr = threshold(db)
    return [quote_out(qt, user, thr, detail=False) for qt in db.scalars(stmt)]


@router.get("/{qid}")
def get_quote(qid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return quote_out(load_quote(db, qid, user), user, threshold(db))


class ItemPatch(BaseModel):
    qty: int | None = Field(default=None, gt=0)
    unit_price: Decimal | None = Field(default=None, gt=0)


@router.patch("/{qid}/items/{item_id}")
def patch_item(qid: int, item_id: int, body: ItemPatch, db: Session = Depends(get_db), user: User = Depends(current_user)):
    qt = load_quote(db, qid, user)
    if qt.status != "待審核":
        raise HTTPException(409, "只有待審核的報價可修改")
    it = next((i for i in qt.items if i.id == item_id), None)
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
    qt.total_amount = sum((i.line_total for i in qt.items), D(0))
    db.commit()
    return quote_out(qt, user, threshold(db))


@router.post("/{qid}/approve")
def approve(qid: int, bg: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(manager_up)):
    qt = load_quote(db, qid, user)
    if qt.status != "待審核":
        raise HTTPException(409, "只有待審核的報價可核可")
    qt.status, qt.reviewed_by, qt.reviewed_at = "已核可", user.id, datetime.now(timezone.utc)
    db.commit()
    bg.add_task(bg_send, [qt.sales.email], f"[已核可] 報價 {qt.quote_no}", f"{user.name} 已核可報價 {qt.quote_no},合計 NT${qt.total_amount:,.0f}。")
    return quote_out(qt, user, threshold(db))


class RejectIn(BaseModel):
    reason: str = Field(min_length=1)


@router.post("/{qid}/reject")
def reject(qid: int, body: RejectIn, bg: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(manager_up)):
    qt = load_quote(db, qid, user)
    if qt.status != "待審核":
        raise HTTPException(409, "只有待審核的報價可拒絕")
    qt.status, qt.reviewed_by, qt.reviewed_at, qt.reject_reason = "已拒絕", user.id, datetime.now(timezone.utc), body.reason.strip()
    db.commit()
    bg.add_task(bg_send, [qt.sales.email], f"[已拒絕] 報價 {qt.quote_no}", f"{user.name} 拒絕了報價 {qt.quote_no}。原因:{qt.reject_reason}")
    return quote_out(qt, user, threshold(db))


class ConvertIn(BaseModel):
    customer_id: int
    notify_customer: bool = False


@router.post("/{qid}/convert")
def convert(qid: int, body: ConvertIn, bg: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(current_user)):
    qt = load_quote(db, qid, user)
    if qt.status != "已核可":
        raise HTTPException(409, "只有已核可的報價可轉成訂單")
    cust = db.get(Customer, body.customer_id)
    if not cust:
        raise HTTPException(404, "找不到客戶")
    order = Order(order_no="TMP", quote_id=qt.id, customer_id=cust.id, total_amount=qt.total_amount,
                  status="已下單", created_by=user.id, notify_customer=bool(body.notify_customer and cust.email))
    db.add(order)
    db.flush()
    order.order_no = f"O{today_tw():%Y%m%d}-{order.id:04d}"
    qt.status = "已轉單"
    log = OrderStatusLog(order_id=order.id, from_status=None, to_status="已下單", changed_by=user.id, note="由報價轉成訂單")
    db.add(log)
    db.commit()
    to = [qt.sales.email, *manager_emails(db)] + ([cust.email] if order.notify_customer else [])
    bg.add_task(bg_send, to, f"[新訂單] {order.order_no}", f"報價 {qt.quote_no} 已轉成訂單 {order.order_no}(客戶:{cust.name}),合計 NT${order.total_amount:,.0f}。", log.id)
    db.refresh(order)
    return order_out(order, user)
