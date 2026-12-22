"""報價與訂單合一。

狀態流程:待報價 → 待審核 → 已下單 → 生產中 → 已完成
- 待報價、待審核:業務與經理都可修改單價與數量;核可(已下單)後鎖定。
- 待審核 → 已下單(核可)或已拒絕(終點)。
- 已下單、生產中可取消;已完成後不可取消。
"""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from decimal import Decimal

from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from ..common.clock import today_tw
from ..common.config import settings as app_settings
from ..common.db import get_db
from ..common.deps import can_see_cost, current_user, manager_up
from ..customer.model import Customer
from ..overview.model import NotificationRead
from ..price.service import latest_prices
from ..product.model import Product
from ..setting.service import get_settings
from ..user.model import User
from .export import orders_xlsx
from .model import Order, OrderItem, OrderStatusLog
from .notify import bg_send, manager_emails
from .schema import ApproveIn, EditPreviewIn, ExportIn, ItemPatch, OrderIn, PreviewIn, RejectIn, StatusIn, order_out
from .service import build_item, edit_item, summarize

router = APIRouter(prefix="/api/orders", tags=["orders"])
D = Decimal

EDITABLE = ("待報價", "待審核")
# 核可之後由 PATCH /status 手動切換
TRANSITIONS = {
    "已下單": ["生產中", "已取消"],
    "生產中": ["已完成", "已取消"],
}


def next_statuses(o: Order) -> list[str]:
    return TRANSITIONS.get(o.status, [])


def load_order(db: Session, oid: int, user: User) -> Order:
    o = db.get(Order, oid)
    if not o or (user.role == "sales" and o.sales_id != user.id):
        raise HTTPException(404, "找不到單據")
    return o


def concession_args(it, user: User) -> tuple:
    """明細的讓利參數。目標毛利率等於透露成本,業務不可使用。"""
    if it.target_margin_pct is not None and not can_see_cost(user):
        raise HTTPException(403, "業務不能用毛利率讓利,請改用折扣 %")
    return it.discount_pct, it.target_margin_pct


def out(db: Session, o: Order, user: User) -> dict:
    d = order_out(o, user)
    d["next_statuses"] = next_statuses(o) if user.role != "sales" else []  # 已下單之後只有經理、主管能推進
    return d


def add_log(db: Session, o: Order, to: str, user: User, note: str | None = None, from_: str | None = ...) -> OrderStatusLog:  # type: ignore[assignment]
    log = OrderStatusLog(order_id=o.id, from_status=o.status if from_ is ... else from_, to_status=to, changed_by=user.id, note=note)
    db.add(log)
    return log


def notify_status(bg: BackgroundTasks, db: Session, o: Order, subject: str, body: str, log_id: int) -> None:
    """內部信寄業務與經理;有勾選通知客戶時另寄一封給客戶,不含操作者、備註與同事信箱。"""
    bg.add_task(bg_send, [o.sales.email, *manager_emails(db)], subject, body, log_id)
    if o.notify_customer and o.customer.email:
        bg.add_task(bg_send, [o.customer.email], f"訂單 {o.order_no} 狀態更新:{o.status}",
                    f"{o.customer.name} 您好:\n\n您的訂單 {o.order_no} 目前狀態為「{o.status}」,合計 NT${o.total_amount:,.0f}。\n如有疑問,請與您的業務 {o.sales.name} 聯絡。")


@router.post("/preview")
def preview_new(body: PreviewIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """新增表單的即時試算(不寫入):每列售價、數量折扣,以及(經理/主管)成本、毛利與原物料用量。"""
    st = get_settings(db)
    prices = latest_prices(db, today_tw())
    if not prices:
        raise HTTPException(409, "尚無金屬價格,請先更新價格")
    rows = []
    for i, it in enumerate(body.items):
        prod = db.get(Product, it.product_id)
        if not prod or not prod.is_active:
            raise HTTPException(404, f"商品 {it.product_id} 不存在或已停用")
        try:
            f = build_item(prod, it.qty, prices, st, *concession_args(it, user))
        except ValueError as e:
            raise HTTPException(409, str(e))
        rows.append({**f, "key": i, "product_name": prod.name, "qty": it.qty,
                     "materials": [{"code": m["code"], "name": m["name"], "grams": m["grams"]} for m in f["price_snapshot"]["materials"]]})
    return summarize(rows, can_see_cost(user))


@router.post("")
def create_order(body: OrderIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """新增報價單(狀態:待報價)。金額由後端依當日價格計算並鎖價。"""
    cust = db.get(Customer, body.customer_id)
    if not cust or cust.is_deleted:
        raise HTTPException(404, "找不到客戶")
    st = get_settings(db)
    prices = latest_prices(db, today_tw())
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
            fields = build_item(prod, it.qty, prices, st, *concession_args(it, user))
        except ValueError as e:
            raise HTTPException(409, str(e))
        total += fields["line_total"]
        o.items.append(OrderItem(product_id=prod.id, qty=it.qty, **fields))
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
    return {"items": [order_out(o, user, detail=False) for o in rows], "total": total, "page": page, "page_size": page_size}


@router.post("/export")
def export_orders(body: ExportIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """勾選的單據匯出 Excel(單據、明細兩個工作表)。業務只會匯出自己的單,且沒有成本與毛利欄位。"""
    conds = [Order.id.in_(body.ids)]
    if user.role == "sales":
        conds.append(Order.sales_id == user.id)
    orders = list(db.scalars(select(Order).where(*conds).order_by(Order.id.desc())))
    if not orders:
        raise HTTPException(404, "沒有可匯出的單據")
    name = f"報價與訂單_{today_tw():%Y%m%d}.xlsx"
    return Response(orders_xlsx(orders, user), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})


@router.get("/{oid}")
def get_order(oid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return out(db, load_order(db, oid, user), user)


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
    try:
        fields = edit_item(it, body.qty, body.unit_price, get_settings(db))
    except ValueError as e:
        raise HTTPException(409, str(e))
    for k, v in fields.items():
        setattr(it, k, v)
    o.total_amount = sum((i.line_total for i in o.items), D(0))
    db.commit()
    return out(db, o, user)


@router.post("/{oid}/preview")
def preview_edit(oid: int, body: EditPreviewIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """編輯中單據的即時試算(不寫入):帶入尚未儲存的數量或單價,回傳整張單的試算結果。"""
    o = load_order(db, oid, user)
    st = get_settings(db)
    edits = {e.item_id: e for e in body.items}
    rows = []
    for it in o.items:
        e = edits.get(it.id)
        try:
            r = edit_item(it, e.qty if e else None, e.unit_price if e else None, st)
        except ValueError as err:
            raise HTTPException(409, str(err))
        rows.append({**r, "key": it.id, "product_name": it.product.name, "total_cost": it.total_cost,
                     "materials": [{"code": m["code"], "name": m["name"], "grams": m["grams"]} for m in it.price_snapshot["materials"] if "grams" in m]})  # 舊單據的快照沒有公克數,略過
    return summarize(rows, can_see_cost(user))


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
    db.refresh(o)
    return out(db, o, user)


@router.post("/{oid}/cancel")
def cancel_quote(oid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """報價未成交:待報價 → 已取消(終點)。業務只能取消自己的單;不寄信。"""
    o = load_order(db, oid, user)
    if o.status != "待報價":
        raise HTTPException(409, "只有待報價的單據可取消;已送審的單請經理拒絕")
    add_log(db, o, "已取消", user, "報價未成交,取消")
    o.status = "已取消"
    db.commit()
    db.refresh(o)  # 重新載入,回傳的狀態紀錄才會包含這次取消
    return out(db, o, user)


@router.delete("/{oid}")
def delete_pending(oid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """刪除新增錯誤的待審核單(真的刪除,不留紀錄)。業務只能刪自己的單;核可後的單不可刪。"""
    o = load_order(db, oid, user)
    if o.status != "待審核":
        raise HTTPException(409, "只有待審核的單據可刪除")
    log_ids = [lg.id for lg in o.logs]
    if log_ids:
        db.execute(delete(NotificationRead).where(NotificationRead.log_id.in_(log_ids)))
    for lg in list(o.logs):
        db.delete(lg)
    db.delete(o)
    db.commit()
    return {"ok": True}


@router.post("/{oid}/approve")
def approve(oid: int, bg: BackgroundTasks, body: ApproveIn | None = None, db: Session = Depends(get_db), user: User = Depends(manager_up)):
    """核可即下單:待審核 → 已下單,價格與數量鎖定。"""
    o = load_order(db, oid, user)
    if o.status != "待審核":
        raise HTTPException(409, "只有待審核的單據可核可")
    if body and body.expected_total is not None and body.expected_total != o.total_amount:
        raise HTTPException(409, f"金額已被修改為 NT${o.total_amount:,.0f},請重新確認後再核可")
    log = add_log(db, o, "已下單", user, "經理核可")
    o.status, o.reviewed_by, o.reviewed_at = "已下單", user.id, datetime.now(timezone.utc)
    db.commit()
    notify_status(bg, db, o, f"[已下單] {o.order_no}",
                  f"{user.name} 已核可 {o.order_no}(客戶:{o.customer.name}),合計 NT${o.total_amount:,.0f},狀態為「已下單」。", log.id)
    db.refresh(o)
    return out(db, o, user)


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
    db.refresh(o)
    return out(db, o, user)


@router.patch("/{oid}/status")
def change_status(oid: int, body: StatusIn, bg: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(manager_up)):
    """核可後的狀態手動切換(已下單 → 生產中 → 已完成,已完成前可取消);僅 manager、admin。"""
    o = load_order(db, oid, user)
    if body.status not in next_statuses(o):
        raise HTTPException(409, f"不能從「{o.status}」切換到「{body.status}」")
    log = add_log(db, o, body.status, user, body.note)
    old, o.status = o.status, body.status
    db.commit()
    notify_status(bg, db, o, f"[訂單狀態] {o.order_no}:{body.status}",
                  f"訂單 {o.order_no}(客戶:{o.customer.name})由「{old}」切換為「{body.status}」,操作者:{user.name}。備註:{body.note or '無'}", log.id)
    db.refresh(o)
    return out(db, o, user)
