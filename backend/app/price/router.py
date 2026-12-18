from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..common.clock import today_tw
from ..common.db import get_db
from ..common.deps import admin_only, current_user
from ..setting.service import get_settings
from ..user.model import User
from .model import Material, MaterialPrice
from .schema import ManualPrice, price_out
from .service import latest_prices, refresh_prices, set_manual_price

router = APIRouter(prefix="/api/prices", tags=["prices"])
admin_router = APIRouter(prefix="/api/admin", tags=["admin-prices"], dependencies=[Depends(admin_only)])


@router.get("/today")
def today(db: Session = Depends(get_db), user: User = Depends(current_user)):
    prices = latest_prices(db)
    mats = list(db.scalars(select(Material).order_by(Material.id)))
    thr = float(Decimal(get_settings(db)["alert_threshold"]))
    out = []
    for m in mats:
        p = prices.get(m.id)
        if p:
            d = price_out(p)
            d["alert"] = d["change_pct"] is not None and abs(d["change_pct"]) > thr
            out.append(d)
    return out


@router.get("/history")
def history(material: str, days: int = 30, db: Session = Depends(get_db), user: User = Depends(current_user)):
    m = db.scalars(select(Material).where(Material.code == material.upper())).first()
    if not m:
        raise HTTPException(404, "找不到金屬")
    since = date.today() - timedelta(days=max(1, min(days, 365)))
    rows = db.scalars(
        select(MaterialPrice).where(MaterialPrice.material_id == m.id, MaterialPrice.price_date >= since).order_by(MaterialPrice.price_date)
    )
    return [price_out(p) for p in rows]


# ---- 管理端(僅 admin) ----
@admin_router.post("/prices/refresh")
def refresh(db: Session = Depends(get_db)):
    return {"messages": refresh_prices(db, today_tw(), force=True)}


@admin_router.put("/prices/{material}/{on}")
def manual_price(material: str, on: date, body: ManualPrice, db: Session = Depends(get_db)):
    m = db.scalars(select(Material).where(Material.code == material.upper())).first()
    if not m:
        raise HTTPException(404, "找不到金屬")
    return price_out(set_manual_price(db, m, on, body.price_twd_per_g))


@admin_router.get("/materials")
def materials(db: Session = Depends(get_db)):
    return [{"id": m.id, "code": m.code, "name": m.name, "source_type": m.source_type} for m in db.scalars(select(Material).order_by(Material.id))]
