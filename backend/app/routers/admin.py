import json
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import admin_only
from ..models import Material, PricingSetting, Product, ProductAlias, ProductMaterial, User
from ..security import hash_password
from ..serializers import product_out, user_out
from ..services import pricing
from ..services.prices import refresh_prices, set_manual_price
from .prices import price_out
from ..services.clock import today_tw

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(admin_only)])
D = Decimal


# ---- 價格 ----
@router.post("/prices/refresh")
def refresh(db: Session = Depends(get_db)):
    return {"messages": refresh_prices(db, today_tw(), force=True)}


class ManualPrice(BaseModel):
    price_twd_per_g: Decimal = Field(gt=0)


@router.put("/prices/{material}/{on}")
def manual_price(material: str, on: date, body: ManualPrice, db: Session = Depends(get_db)):
    m = db.scalars(select(Material).where(Material.code == material.upper())).first()
    if not m:
        raise HTTPException(404, "找不到金屬")
    return price_out(set_manual_price(db, m, on, body.price_twd_per_g))


@router.get("/materials")
def materials(db: Session = Depends(get_db)):
    return [{"id": m.id, "code": m.code, "name": m.name, "source_type": m.source_type} for m in db.scalars(select(Material).order_by(Material.id))]


# ---- 商品 ----
class MatIn(BaseModel):
    material_id: int
    grams: Decimal = Field(gt=0)  # 1 件用幾公克


class ProductIn(BaseModel):
    name: str = Field(min_length=1)
    loss_rate: Decimal = Field(ge=0, lt=1)
    processing_fee: Decimal = Field(ge=0)
    base_margin: Decimal = Field(ge=0, lt=1)
    is_active: bool = True
    materials: list[MatIn] = Field(min_length=1)
    aliases: list[str] = []


def apply_product(db: Session, p: Product, b: ProductIn) -> None:
    if len({m.material_id for m in b.materials}) != len(b.materials):
        raise HTTPException(422, "配料金屬不可重複")
    for k in ("name", "loss_rate", "processing_fee", "base_margin", "is_active"):
        setattr(p, k, getattr(b, k))
    p.materials.clear()
    p.aliases.clear()
    db.flush()
    p.materials.extend(ProductMaterial(material_id=m.material_id, grams=m.grams) for m in b.materials)
    p.aliases.extend(ProductAlias(alias=a) for a in dict.fromkeys(x.strip() for x in b.aliases) if a)


@router.get("/products")
def list_products(db: Session = Depends(get_db)):
    return [product_out(p, admin=True) for p in db.scalars(select(Product).order_by(Product.id))]


@router.post("/products")
def create_product(body: ProductIn, db: Session = Depends(get_db)):
    p = Product()
    db.add(p)
    apply_product(db, p, body)
    db.commit()
    return product_out(p, admin=True)


@router.put("/products/{pid}")
def update_product(pid: int, body: ProductIn, db: Session = Depends(get_db)):
    p = db.get(Product, pid)
    if not p:
        raise HTTPException(404, "找不到商品")
    apply_product(db, p, body)
    db.commit()
    return product_out(p, admin=True)


@router.delete("/products/{pid}")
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


# ---- 設定 ----
class SettingsIn(BaseModel):
    alert_threshold: Decimal = Field(gt=0, lt=1)
    discount_tiers: list[tuple[int, Decimal]]


@router.get("/settings")
def get_settings(db: Session = Depends(get_db)):
    s = pricing.get_settings(db)
    return {"alert_threshold": float(s["alert_threshold"]),
            "discount_tiers": [[m, float(d)] for m, d in json.loads(s["discount_tiers"])]}


@router.put("/settings")
def put_settings(body: SettingsIn, db: Session = Depends(get_db)):
    if not body.discount_tiers or body.discount_tiers[0][0] != 1:
        raise HTTPException(422, "折扣級距第一列必須從 1 件開始")
    vals = {"alert_threshold": str(body.alert_threshold),
            "discount_tiers": json.dumps([[m, str(d)] for m, d in body.discount_tiers])}
    for k, v in vals.items():
        row = db.get(PricingSetting, k)
        if row:
            row.value = v
        else:
            db.add(PricingSetting(key=k, value=v))
    db.commit()
    return get_settings(db)


# ---- 使用者 ----
class UserIn(BaseModel):
    name: str = Field(min_length=1)
    username: str = Field(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    email: str | None = None
    role: str = Field(pattern="^(admin|manager|sales)$")
    is_active: bool = True
    password: str | None = Field(default=None, min_length=6)


@router.get("/users")
def list_users(db: Session = Depends(get_db)):
    return [user_out(u) for u in db.scalars(select(User).order_by(User.id))]


@router.post("/users")
def create_user(body: UserIn, db: Session = Depends(get_db)):
    if not body.password:
        raise HTTPException(422, "新增使用者需要密碼")
    u = User(name=body.name, username=body.username, email=(body.email or '').strip() or None, role=body.role, is_active=body.is_active, password_hash=hash_password(body.password))
    db.add(u)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "帳號或信箱已被使用")
    return user_out(u)


@router.put("/users/{uid}")
def update_user(uid: int, body: UserIn, me: User = Depends(admin_only), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "找不到使用者")
    if u.role == "admin" and (body.role != "admin" or not body.is_active):
        raise HTTPException(409, "不能停用自己或降低自己的角色" if u.id == me.id else "不能停用或降級其他管理員")
    u.name, u.username, u.email, u.role, u.is_active = body.name, body.username, (body.email or '').strip() or None, body.role, body.is_active
    if body.password:
        u.password_hash = hash_password(body.password)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "帳號或信箱已被使用")
    return user_out(u)


@router.delete("/users/{uid}")
def delete_user(uid: int, me: User = Depends(admin_only), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "找不到使用者")
    if u.id == me.id:
        raise HTTPException(409, "不能刪除自己")
    try:
        db.delete(u)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "此使用者已有報價或訂單紀錄,無法刪除,請改為停用")
    return {"ok": True}
