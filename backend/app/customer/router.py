from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..common.db import get_db
from ..common.deps import current_user
from ..user.model import User
from .model import Customer
from .schema import CustomerIn, customer_out

router = APIRouter(prefix="/api/customers", tags=["customers"])


@router.get("")
def list_customers(q: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(12, ge=1, le=100),
                   db: Session = Depends(get_db), user: User = Depends(current_user)):
    """客戶列表:可用名稱搜尋(不分大小寫、部分符合),新的在前,預設每頁 12 筆。"""
    conds = [Customer.name.ilike(f"%{q.strip()}%")] if q and q.strip() else []
    total = db.scalar(select(func.count()).select_from(Customer).where(*conds)) or 0
    rows = db.scalars(select(Customer).where(*conds).order_by(Customer.id.desc()).offset((page - 1) * page_size).limit(page_size))
    return {"items": [customer_out(c) for c in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/options")
def customer_options(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """下拉選單用:全部客戶(不分頁)。"""
    return [customer_out(c) for c in db.scalars(select(Customer).order_by(Customer.name))]


@router.post("")
def create_customer(body: CustomerIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = Customer(**body.model_dump(), created_by=user.id)
    db.add(c)
    db.commit()
    return customer_out(c)


@router.put("/{cid}")
def update_customer(cid: int, body: CustomerIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = db.get(Customer, cid)
    if not c:
        raise HTTPException(404, "找不到客戶")
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    db.commit()
    return customer_out(c)
