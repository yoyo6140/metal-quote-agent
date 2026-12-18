from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..common.db import get_db
from ..common.deps import current_user, manager_up
from ..order.model import Order
from ..user.model import User
from .model import Customer
from .schema import CustomerIn, customer_out

router = APIRouter(prefix="/api/customers", tags=["customers"])


@router.get("")
def list_customers(q: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(12, ge=1, le=100),
                   db: Session = Depends(get_db), user: User = Depends(current_user)):
    """客戶列表:可用名稱搜尋(不分大小寫、部分符合),新的在前,預設每頁 12 筆。"""
    conds = [Customer.is_deleted.is_(False)]
    if q and q.strip():
        conds.append(Customer.name.ilike(f"%{q.strip()}%"))
    total = db.scalar(select(func.count()).select_from(Customer).where(*conds)) or 0
    rows = db.scalars(select(Customer).where(*conds).order_by(Customer.id.desc()).offset((page - 1) * page_size).limit(page_size))
    return {"items": [customer_out(c) for c in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/options")
def customer_options(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """下拉選單用:全部客戶(不分頁)。"""
    return [customer_out(c) for c in db.scalars(select(Customer).where(Customer.is_deleted.is_(False)).order_by(Customer.name))]


@router.post("")
def create_customer(body: CustomerIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = Customer(**body.model_dump(), created_by=user.id)
    db.add(c)
    db.commit()
    return customer_out(c)


@router.put("/{cid}")
def update_customer(cid: int, body: CustomerIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = db.get(Customer, cid)
    if not c or c.is_deleted:
        raise HTTPException(404, "找不到客戶")
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    db.commit()
    return customer_out(c)


CLOSED = ("已完成", "已拒絕", "已取消")  # 已結束的訂單


@router.delete("/{cid}")
def delete_customer(cid: int, db: Session = Depends(get_db), user: User = Depends(manager_up)):
    """刪除客戶(僅經理、主管):沒有訂單,或訂單都已結束才可刪除。為了保留歷史訂單,只是標記刪除,不會清掉資料。"""
    c = db.get(Customer, cid)
    if not c or c.is_deleted:
        raise HTTPException(404, "找不到客戶")
    open_orders = db.scalar(select(func.count()).select_from(Order).where(Order.customer_id == cid, Order.status.not_in(CLOSED))) or 0
    if open_orders:
        raise HTTPException(409, f"此客戶還有 {open_orders} 張未完成的訂單,無法刪除")
    c.is_deleted = True
    db.commit()
    return {"ok": True}
