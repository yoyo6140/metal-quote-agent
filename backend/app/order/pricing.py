"""報價計算引擎:所有金額只在這裡算,一律 Decimal + ROUND_HALF_UP。"""
import json
from decimal import ROUND_HALF_UP, Decimal

from ..price.model import MaterialPrice
from ..product.model import Product

D = Decimal


def q(x: Decimal, places: str) -> Decimal:
    return x.quantize(D(places), rounding=ROUND_HALF_UP)


def volume_discount(qty: int, settings: dict[str, str]) -> Decimal:
    tiers = sorted(([int(m), D(str(d))] for m, d in json.loads(settings["discount_tiers"])), key=lambda t: t[0])
    disc = D(0)
    for min_qty, d in tiers:
        if qty >= min_qty:
            disc = d
    return disc


def price_item(product: Product, qty: int, prices: dict[int, MaterialPrice], settings: dict[str, str]) -> dict:
    """依當日價格計算單項。回傳可直接寫入 QuoteItem 的欄位(未含 final_*)。"""
    material_sum = D(0)
    snapshot = []
    for pm in product.materials:
        p = prices.get(pm.material_id)
        if p is None:
            raise ValueError(f"缺少 {pm.material.name} 的價格")
        material_sum += pm.grams * p.price_twd_per_g
        snapshot.append(
            {
                "code": pm.material.code,
                "name": pm.material.name,
                "grams": str(pm.grams),
                "price_twd_per_g": str(p.price_twd_per_g),
                "price_date": p.price_date.isoformat(),
                "source": p.source,
                "change_pct": str(p.change_pct) if p.change_pct is not None else None,
                "is_stale": p.is_stale,
            }
        )
    material_cost = q(material_sum, "0.0001")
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
        "price_snapshot": {"materials": snapshot, "processing_fee": str(product.processing_fee)},
    }


def concession_price(system_unit: Decimal, total_cost: Decimal, discount_pct=None, target_margin_pct=None) -> Decimal:
    """讓利後單價。discount_pct:正常售價再讓幾 %;target_margin_pct:毛利率降到幾 %(用成本反算)。都沒給就是正常售價。"""
    if target_margin_pct is not None:
        m = D(str(target_margin_pct)) / 100
        if not D(0) <= m < 1:
            raise ValueError("目標毛利率需介於 0% 到 100% 之間")
        return q(total_cost / (1 - m), "0.01")
    if discount_pct is not None:
        d = D(str(discount_pct)) / 100
        if not D(0) < d < 1:
            raise ValueError("讓利折扣需介於 0% 到 100% 之間")
        return q(system_unit * (1 - d), "0.01")
    return system_unit


def check_price(unit_price: Decimal, total_cost: Decimal) -> None:
    """擋下明顯打錯的單價(四捨五入後為 0,或毛利率低到超出 final_margin 欄位範圍)。訊息不透露成本,業務也看得到。"""
    if unit_price <= 0 or margin_of(unit_price, total_cost) <= -99:
        raise ValueError(f"單價 {unit_price} 過低,請確認是否輸入錯誤")


def line_total(unit_price: Decimal, qty: int) -> Decimal:
    return q(unit_price * qty, "1")


def margin_of(unit_price: Decimal, total_cost: Decimal) -> Decimal:
    if unit_price <= 0:
        return D(0)
    return q((unit_price - total_cost) / unit_price, "0.000001")
