"""總覽:當月統計、各狀態張數、通知一覽。業務只看到自己的單據。"""
from datetime import datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..common.clock import today_tw
from ..common.config import settings
from ..common.db import get_db
from ..common.deps import current_user
from ..order.model import Order, OrderStatusLog
from ..price.model import PriceLog
from ..user.model import User
from .model import NotificationRead, PriceLogRead

router = APIRouter(prefix="/api/overview", tags=["overview"])

CARD_STATUSES = ["待審核", "已下單", "生產中", "已完成"]
ORDERED = ["已下單", "生產中", "已完成"]  # 已成立的訂單(核可之後)


def scope(user: User) -> list:
    return [Order.sales_id == user.id] if user.role == "sales" else []


@router.get("")
def overview(db: Session = Depends(get_db), user: User = Depends(current_user)):
    tz = ZoneInfo(settings.timezone)
    first = today_tw().replace(day=1)
    start = datetime.combine(first, time.min, tzinfo=tz)
    nxt = first.replace(year=first.year + (first.month == 12), month=first.month % 12 + 1)
    end = datetime.combine(nxt, time.min, tzinfo=tz)
    cnt, amount = db.execute(
        select(func.count(), func.coalesce(func.sum(Order.total_amount), 0)).where(
            *scope(user), Order.status.in_(ORDERED), Order.created_at >= start, Order.created_at < end)
    ).one()
    rows = dict(db.execute(select(Order.status, func.count()).where(*scope(user)).group_by(Order.status)).all())
    return {
        "month": f"{first:%Y-%m}",
        "month_orders": cnt,
        "month_amount": float(Decimal(amount)),
        "status_counts": {s: rows.get(s, 0) for s in CARD_STATUSES},
    }


def visible_logs(user: User):
    return select(OrderStatusLog, Order).join(Order, Order.id == OrderStatusLog.order_id).where(*scope(user))


def unread_cond(user: User):
    """未讀:沒有已讀紀錄,且不是自己做的操作。"""
    read = select(NotificationRead.log_id).where(NotificationRead.user_id == user.id)
    return OrderStatusLog.id.not_in(read), OrderStatusLog.changed_by != user.id


def log_out(lg: OrderStatusLog, o: Order, names: dict[int, str], is_read: bool) -> dict:
    return {
        "kind": "order", "id": lg.id, "order_id": o.id, "order_no": o.order_no, "customer_name": o.customer.name,
        "from_status": lg.from_status, "to_status": lg.to_status, "note": lg.note,
        "changed_by": names.get(lg.changed_by, ""), "email_sent": lg.email_sent, "is_read": is_read,
        "changed_at": lg.changed_at.isoformat() if lg.changed_at else None,
    }


def price_log_out(pl: PriceLog, names: dict[int, str], is_read: bool) -> dict:
    return {
        "kind": "price", "id": pl.id, "material": pl.material.name, "price_date": pl.price_date.isoformat(),
        "old_price": float(pl.old_price) if pl.old_price is not None else None, "new_price": float(pl.new_price),
        "changed_by": names.get(pl.changed_by, ""), "is_read": is_read,
        "changed_at": pl.changed_at.isoformat() if pl.changed_at else None,
    }


def user_names(db: Session, ids) -> dict[int, str]:
    return {u.id: u.name for u in db.scalars(select(User).where(User.id.in_(set(ids))))}


def price_unread_cond(user: User):
    """手動調價通知:所有人都看得到;沒有已讀紀錄且不是自己調的才算未讀。"""
    read = select(PriceLogRead.log_id).where(PriceLogRead.user_id == user.id)
    return PriceLog.id.not_in(read), PriceLog.changed_by != user.id


def merged(db: Session, user: User, n: int, unread_only: bool) -> tuple[list[dict], int]:
    """合併「單據狀態變更」與「手動調價」兩種通知,新的在前。回傳最新 n 筆與總數。"""
    ostmt, pstmt = visible_logs(user), select(PriceLog)
    if unread_only:
        ostmt, pstmt = ostmt.where(*unread_cond(user)), pstmt.where(*price_unread_cond(user))
    total = (db.scalar(select(func.count()).select_from(ostmt.subquery())) or 0) + (db.scalar(select(func.count()).select_from(pstmt.subquery())) or 0)
    orows = db.execute(ostmt.order_by(OrderStatusLog.changed_at.desc(), OrderStatusLog.id.desc()).limit(n)).all()
    prows = list(db.scalars(pstmt.order_by(PriceLog.changed_at.desc(), PriceLog.id.desc()).limit(n)))
    oread = set(db.scalars(select(NotificationRead.log_id).where(NotificationRead.user_id == user.id, NotificationRead.log_id.in_([lg.id for lg, _ in orows]))))
    pread = set(db.scalars(select(PriceLogRead.log_id).where(PriceLogRead.user_id == user.id, PriceLogRead.log_id.in_([p.id for p in prows]))))
    names = user_names(db, [lg.changed_by for lg, _ in orows] + [p.changed_by for p in prows])
    items = [log_out(lg, o, names, lg.id in oread or lg.changed_by == user.id) for lg, o in orows]
    items += [price_log_out(p, names, p.id in pread or p.changed_by == user.id) for p in prows]
    items.sort(key=lambda x: x["changed_at"] or "", reverse=True)
    return items[:n], total


@router.get("/notifications")
def notifications(page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100),
                  db: Session = Depends(get_db), user: User = Depends(current_user)):
    """通知一覽:單據狀態變更與金屬手動調價,新的在前。"""
    items, total = merged(db, user, page * page_size, False)
    _, unread_count = merged(db, user, 1, True)
    return {"total": total, "unread": unread_count, "page": page, "page_size": page_size,
            "items": items[(page - 1) * page_size:]}


@router.get("/notifications/unread")
def unread(limit: int = Query(5, ge=1, le=20), db: Session = Depends(get_db), user: User = Depends(current_user)):
    """未讀數量與最新幾筆(給右上角小鈴鐺)。"""
    items, count = merged(db, user, limit, True)
    return {"count": count, "items": items}


@router.post("/notifications/read-all")
def mark_all_read(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """全部已讀:把自己看得到的所有未讀通知標為已讀。"""
    ids = db.scalars(select(OrderStatusLog.id).join(Order, Order.id == OrderStatusLog.order_id).where(*scope(user), *unread_cond(user)))
    db.add_all(NotificationRead(user_id=user.id, log_id=i) for i in list(ids))
    pids = db.scalars(select(PriceLog.id).where(*price_unread_cond(user)))
    db.add_all(PriceLogRead(user_id=user.id, log_id=i) for i in list(pids))
    db.commit()
    return {"ok": True}


@router.post("/notifications/price/{log_id}/read")
def mark_price_read(log_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not db.get(PriceLog, log_id):
        raise HTTPException(404, "找不到通知")
    if not db.get(PriceLogRead, (user.id, log_id)):
        db.add(PriceLogRead(user_id=user.id, log_id=log_id))
        db.commit()
    return {"ok": True}


@router.post("/notifications/{log_id}/read")
def mark_read(log_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    ok = db.execute(visible_logs(user).where(OrderStatusLog.id == log_id)).first()
    if not ok:
        raise HTTPException(404, "找不到通知")
    if not db.get(NotificationRead, (user.id, log_id)):
        db.add(NotificationRead(user_id=user.id, log_id=log_id))
        db.commit()
    return {"ok": True}
