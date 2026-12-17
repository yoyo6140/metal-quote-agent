from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user
from ..models import Order, OrderStatusLog, User
from ..serializers import order_out
from ..services.notify import bg_send, manager_emails

router = APIRouter(prefix="/api/orders", tags=["orders"])

# 已下單 → 生產中 → 已出貨 → 已交付;已出貨後不可取消
TRANSITIONS = {
    "已下單": ["生產中", "已取消"],
    "生產中": ["已出貨", "已取消"],
    "已出貨": ["已交付"],
    "已交付": [],
    "已取消": [],
}


def load_order(db: Session, oid: int, user: User) -> Order:
    o = db.get(Order, oid)
    if not o or (user.role == "sales" and o.quote.sales_id != user.id):
        raise HTTPException(404, "找不到訂單")
    return o


@router.get("")
def list_orders(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(Order).order_by(Order.id.desc()))
    return [order_out(o, user, detail=False) for o in rows if user.role != "sales" or o.quote.sales_id == user.id]


@router.get("/{oid}")
def get_order(oid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    o = load_order(db, oid, user)
    out = order_out(o, user)
    out["next_statuses"] = TRANSITIONS[o.status]
    return out


class StatusIn(BaseModel):
    status: str
    note: str | None = None


@router.patch("/{oid}/status")
def change_status(oid: int, body: StatusIn, bg: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(current_user)):
    o = load_order(db, oid, user)
    if body.status not in TRANSITIONS[o.status]:
        raise HTTPException(409, f"不能從「{o.status}」切換到「{body.status}」")
    old, o.status = o.status, body.status
    log = OrderStatusLog(order_id=o.id, from_status=old, to_status=body.status, changed_by=user.id, note=body.note)
    db.add(log)
    db.commit()
    to = [o.quote.sales.email, *manager_emails(db)] + ([o.customer.email] if o.notify_customer and o.customer.email else [])
    bg.add_task(bg_send, to, f"[訂單狀態] {o.order_no}:{body.status}",
                f"訂單 {o.order_no}(客戶:{o.customer.name})由「{old}」切換為「{body.status}」,操作者:{user.name}。備註:{body.note or '無'}", log.id)
    db.refresh(o)
    out = order_out(o, user)
    out["next_statuses"] = TRANSITIONS[o.status]
    return out
