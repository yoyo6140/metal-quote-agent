from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..common.db import get_db
from ..common.deps import admin_only, current_user
from ..user.model import User
from .model import Product, ProductAlias, ProductMaterial
from .schema import ProductIn, product_out

router = APIRouter(prefix="/api/products", tags=["products"])
admin_router = APIRouter(prefix="/api/admin", tags=["admin-products"], dependencies=[Depends(admin_only)])


@router.get("")
def search_products(q: str = "", db: Session = Depends(get_db), user: User = Depends(current_user)):
    prods = list(db.scalars(select(Product).where(Product.is_active.is_(True)).order_by(Product.id)))
    q = q.strip().lower()
    if q:
        # 先找名稱或別名包含關鍵字的;都沒有才反過來找「關鍵字包含別名」的,否則打完整商品名也會多撈到別名較短的其他商品
        hit = [p for p in prods if q in p.name.lower() or any(q in a.alias.lower() for a in p.aliases)]
        prods = hit or [p for p in prods if any(a.alias.lower() in q for a in p.aliases)]
    return [product_out(p) for p in prods]


# ---- 管理端(僅 admin) ----
def apply_product(db: Session, p: Product, b: ProductIn) -> None:
    if len({m.material_id for m in b.materials}) != len(b.materials):
        raise HTTPException(422, "配料金屬不可重複")
    for k in ("name", "processing_fee", "base_margin", "is_active"):
        setattr(p, k, getattr(b, k))
    p.materials.clear()
    p.aliases.clear()
    db.flush()
    p.materials.extend(ProductMaterial(material_id=m.material_id, grams=m.grams) for m in b.materials)
    p.aliases.extend(ProductAlias(alias=a) for a in dict.fromkeys(x.strip() for x in b.aliases) if a)


@admin_router.get("/products")
def list_products(db: Session = Depends(get_db)):
    return [product_out(p, admin=True) for p in db.scalars(select(Product).order_by(Product.id))]


@admin_router.post("/products")
def create_product(body: ProductIn, db: Session = Depends(get_db)):
    p = Product()
    db.add(p)
    apply_product(db, p, body)
    db.commit()
    return product_out(p, admin=True)


@admin_router.put("/products/{pid}")
def update_product(pid: int, body: ProductIn, db: Session = Depends(get_db)):
    p = db.get(Product, pid)
    if not p:
        raise HTTPException(404, "找不到商品")
    apply_product(db, p, body)
    db.commit()
    return product_out(p, admin=True)


@admin_router.delete("/products/{pid}")
def delete_product(pid: int, db: Session = Depends(get_db)):
    p = db.get(Product, pid)
    if not p:
        raise HTTPException(404, "找不到商品")
    try:
        db.delete(p)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "此商品已有報價紀錄,無法刪除,請改為停用")
    return {"ok": True}
