"""報價計算引擎:所有金額只在這裡算,一律 Decimal + ROUND_HALF_UP。"""
import json
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import MaterialPrice, PricingSetting, Product

D = Decimal
DEFAULT_SETTINGS = {
    "alert_threshold": "0.03",
    "discount_tiers": json.dumps([[1, "0"], [100, "0.02"], [1000, "0.05"], [5000, "0.08"]]),
}


def q(x: Decimal, places: str) -> Decimal:
    return x.quantize(D(places), rounding=ROUND_HALF_UP)


def get_settings(db: Session) -> dict[str, str]:
    rows = {r.key: r.value for r in db.scalars(select(PricingSetting))}
    return {**DEFAULT_SETTINGS, **rows}


def volume_discount(qty: int, settings: dict[str, str]) -> Decimal:
    tiers = sorted(([int(m), D(str(d))] for m, d in json.loads(settings["discount_tiers"])), key=lambda t: t[0])
    disc = D(0)
    for min_qty, d in tiers:
        if qty >= min_qty:
            disc = d
    return disc


def latest_prices(db: Session, on: date | None = None) -> dict[int, MaterialPrice]:
    """每種金屬取不晚於 on 的最新一筆價格。"""
    stmt = select(MaterialPrice).order_by(MaterialPrice.material_id, MaterialPrice.price_date.desc())
    if on:
        stmt = stmt.where(MaterialPrice.price_date <= on)
    out: dict[int, MaterialPrice] = {}
    for p in db.scalars(stmt):
        out.setdefault(p.material_id, p)
    return out


def price_item(product: Product, qty: int, prices: dict[int, MaterialPrice], settings: dict[str, str]) -> dict:
    """依當日價格計算單項。回傳可直接寫入 QuoteItem 的欄位(未含 final_*)。"""
    material_sum = D(0)
    snapshot = []
    for pm in product.materials:
        p = prices.get(pm.material_id)
        if p is None:
            raise ValueError(f"缺少 {pm.material.name} 的價格")
        material_sum += product.unit_weight_g * pm.ratio * p.price_twd_per_g
        snapshot.append(
            {
                "code": pm.material.code,
                "name": pm.material.name,
                "ratio": str(pm.ratio),
                "price_twd_per_g": str(p.price_twd_per_g),
                "price_date": p.price_date.isoformat(),
                "source": p.source,
                "change_pct": str(p.change_pct) if p.change_pct is not None else None,
                "is_stale": p.is_stale,
            }
        )
    material_cost = q(material_sum * (1 + product.loss_rate), "0.0001")
    total_cost = q(material_cost + product.processing_fee, "0.0001")
    discount = volume_discount(qty, settings)
    margin = product.base_margin - discount
    unit = q(total_cost / (1 - margin), "0.01")
    return {
        "material_cost": material_cost,
        "total_cost": total_cost,
        "base_margin": product.base_margin,
        "volume_discount": discount,
        "system_unit_price": unit,
        "price_snapshot": {"materials": snapshot, "processing_fee": str(product.processing_fee), "loss_rate": str(product.loss_rate)},
    }


def line_total(unit_price: Decimal, qty: int) -> Decimal:
    return q(unit_price * qty, "1")


def margin_of(unit_price: Decimal, total_cost: Decimal) -> Decimal:
    if unit_price <= 0:
        return D(0)
    return q((unit_price - total_cost) / unit_price, "0.000001")


def alert_materials(snapshot: dict, threshold: Decimal) -> list[dict]:
    out = []
    for m in snapshot.get("materials", []):
        if m.get("change_pct") is not None and abs(D(m["change_pct"])) > threshold:
            out.append({"name": m["name"], "change_pct": m["change_pct"]})
    return out
