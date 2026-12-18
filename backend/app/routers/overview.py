"""總覽:當月統計、各狀態張數、通知一覽。業務只看到自己的單據。"""
from datetime import datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..deps import current_user
from ..models import Order, OrderStatusLog, User
from ..services.clock import today_tw

router = APIRouter(prefix="/api/overview", tags=["overview"])

CARD_STATUSES = ["待審核", "已下單", "生產中", "已出貨", "已交付"]
ORDERED = ["已下單", "生產中", "已出貨", "已交付"]  # 已成立的訂單(核可之後)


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


@router.get("/notifications")
def notifications(page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100),
                  db: Session = Depends(get_db), user: User = Depends(current_user)):
    """通知一覽:每次單據狀態變更一筆(也就是系統寄出通知的事件),新的在前。"""
    stmt = select(OrderStatusLog, Order).join(Order, Order.id == OrderStatusLog.order_id).where(*scope(user))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(stmt.order_by(OrderStatusLog.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    names = {u.id: u.name for u in db.scalars(select(User).where(User.id.in_({lg.changed_by for lg, _ in rows})))}
    return {
        "total": total, "page": page, "page_size": page_size,
        "items": [{
            "id": lg.id, "order_id": o.id, "order_no": o.order_no, "customer_name": o.customer.name,
            "from_status": lg.from_status, "to_status": lg.to_status, "note": lg.note,
            "changed_by": names.get(lg.changed_by, ""), "email_sent": lg.email_sent,
            "changed_at": lg.changed_at.isoformat() if lg.changed_at else None,
        } for lg, o in rows],
    }
