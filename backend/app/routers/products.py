from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user
from ..models import Product, User
from ..serializers import product_out

router = APIRouter(prefix="/api/products", tags=["products"])


@router.get("")
def search_products(q: str = "", db: Session = Depends(get_db), user: User = Depends(current_user)):
    prods = list(db.scalars(select(Product).where(Product.is_active.is_(True)).order_by(Product.id)))
    q = q.strip().lower()
    if q:
        prods = [p for p in prods if q in p.name.lower() or any(q in a.alias.lower() or a.alias.lower() in q for a in p.aliases)]
    return [product_out(p) for p in prods]
