from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user
from ..models import Material, MaterialPrice, User
from ..services.pricing import get_settings, latest_prices

router = APIRouter(prefix="/api/prices", tags=["prices"])


def price_out(p: MaterialPrice) -> dict:
    return {
        "code": p.material.code, "name": p.material.name, "price_date": p.price_date.isoformat(),
        "price_twd_per_g": float(p.price_twd_per_g), "change_pct": float(p.change_pct) if p.change_pct is not None else None,
        "source": p.source, "is_stale": p.is_stale,
        "raw_price": float(p.raw_price) if p.raw_price is not None else None, "raw_unit": p.raw_unit,
    }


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
