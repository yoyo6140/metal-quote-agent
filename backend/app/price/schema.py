from decimal import Decimal

from pydantic import BaseModel, Field

from .model import MaterialPrice


class ManualPrice(BaseModel):
    price_twd_per_g: Decimal = Field(gt=0)


def price_out(p: MaterialPrice) -> dict:
    return {
        "code": p.material.code, "name": p.material.name, "price_date": p.price_date.isoformat(),
        "price_twd_per_g": float(p.price_twd_per_g), "change_pct": float(p.change_pct) if p.change_pct is not None else None,
        "source": p.source, "is_stale": p.is_stale, "updated_at": p.updated_at.isoformat() if p.updated_at else None,
        "raw_price": float(p.raw_price) if p.raw_price is not None else None, "raw_unit": p.raw_unit,
    }
