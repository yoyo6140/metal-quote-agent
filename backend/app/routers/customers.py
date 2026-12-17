from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user
from ..models import Customer, User
from ..serializers import customer_out

router = APIRouter(prefix="/api/customers", tags=["customers"])


class CustomerIn(BaseModel):
    name: str
    email: str | None = None
    phone: str | None = None
    note: str | None = None


@router.get("")
def list_customers(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return [customer_out(c) for c in db.scalars(select(Customer).order_by(Customer.id))]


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
