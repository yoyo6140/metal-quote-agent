"""報價試算與明細計算:建單、改單、即時預覽共用同一套邏輯(金額只在後端算)。"""
from decimal import Decimal

from ..product.model import Product
from . import pricing
from .model import Order, OrderItem

D = Decimal


def build_item(prod: Product, qty: int, prices: dict, settings: dict[str, str],
               discount_pct=None, target_margin_pct=None) -> dict:
    """依當日價格算出一個明細的所有欄位(可直接 OrderItem(**fields))。缺價格時丟 ValueError。
    有讓利(discount_pct 或 target_margin_pct)時,建議單價維持正常售價,最終單價為讓利後價格。"""
    calc = pricing.price_item(prod, qty, prices, settings)
    unit = pricing.concession_price(calc["system_unit_price"], calc["total_cost"], discount_pct, target_margin_pct)
    pricing.check_price(unit, calc["total_cost"])
    return {**calc, "final_unit_price": unit, "final_margin": pricing.margin_of(unit, calc["total_cost"]),
            "line_total": pricing.line_total(unit, qty)}


def edit_item(it: OrderItem, qty: int | None, unit_price: Decimal | None, settings: dict[str, str]) -> dict:
    """已建單明細改數量或單價後的結果(不寫入)。
    單價明顯過低時丟 ValueError。
    改數量:依新數量重算建議單價(沿用鎖定的成本與基準毛利),並覆蓋最終單價;有給單價則再以單價為準。"""
    new_qty, disc, system, final = it.qty, it.volume_discount, it.system_unit_price, it.final_unit_price
    if qty is not None and qty != it.qty:
        new_qty = qty
        disc = pricing.volume_discount(qty, settings)
        system = pricing.q(it.total_cost / (1 - (it.base_margin - disc)), "0.01")
        final = system
    if unit_price is not None:
        final = pricing.q(unit_price, "0.01")
        pricing.check_price(final, it.total_cost)
    return {"qty": new_qty, "volume_discount": disc, "system_unit_price": system, "final_unit_price": final,
            "final_margin": pricing.margin_of(final, it.total_cost), "line_total": pricing.line_total(final, new_qty)}


def evaluate_order(o: Order, prices: dict) -> dict:
    """價格評估(只給經理、主管):目前單價與正常售價的差距、毛利率與標準毛利率的差距,
    以及用最新金屬價格重算的成本與毛利率(配方與加工費沿用單據快照,只換金屬價)。差距與判斷都在這裡算好。"""
    now = {p.material.code: p for p in prices.values()}
    items = []
    normal_total = today_cost_total = D(0)
    can_total = True
    for it in o.items:
        price, normal = it.final_unit_price, it.system_unit_price
        standard = it.base_margin - it.volume_discount
        mats = it.price_snapshot.get("materials", [])
        today_cost = None
        if mats and all("grams" in m and m["code"] in now for m in mats):  # 舊單據的快照可能沒有公克數
            material = pricing.q(sum((D(m["grams"]) * now[m["code"]].price_twd_per_g for m in mats), D(0)), "0.0001")
            today_cost = pricing.q(material + D(it.price_snapshot["processing_fee"]), "0.0001")
        if price < max(it.total_cost, today_cost or D(0)):
            verdict = "低於成本,會虧本"
        elif price < normal:
            verdict = "低於正常售價"
        else:
            verdict = "達到正常售價"
        normal_total += pricing.line_total(normal, it.qty)
        if today_cost is None:
            can_total = False
        else:
            today_cost_total += today_cost * it.qty
        items.append({
            "product_name": it.product.name, "qty": it.qty, "unit_price": price, "normal_unit_price": normal,
            "diff_from_normal": price - normal, "diff_from_normal_rate": pricing.q((price - normal) / normal, "0.000001"),
            "margin": it.final_margin, "standard_margin": standard, "margin_gap": it.final_margin - standard,
            "locked_unit_cost": it.total_cost, "today_unit_cost": today_cost,
            "today_margin": pricing.margin_of(price, today_cost) if today_cost is not None else None, "verdict": verdict,
        })
    return {
        "items": items, "total_amount": o.total_amount, "normal_total_amount": normal_total,
        "diff_total": o.total_amount - normal_total,
        "locked_total_cost": sum((i.total_cost * i.qty for i in o.items), D(0)),
        "today_total_cost": today_cost_total if can_total else None,
        "today_margin": pricing.margin_of(o.total_amount, today_cost_total) if can_total else None,
        "metal_price_date": min((p.price_date for p in now.values()), default=None),
        "metal_price_stale": any(p.is_stale for p in now.values()),
    }


def summarize(rows: list[dict], with_cost: bool) -> dict:
    """彙總試算結果。rows 每筆含 key、product_name、qty、volume_discount、system_unit_price、final_unit_price、
    final_margin、line_total、total_cost、materials(1 件各金屬公克數)。
    成本、毛利與原物料用量只在 with_cost 時回傳(業務看不到)。原物料用量 = 每件公克數 × 數量。"""
    items, usage = [], {}
    total_amount = total_cost = D(0)
    for r in rows:
        item = {k: float(r[k]) if isinstance(r[k], Decimal) else r[k]
                for k in ("key", "product_name", "qty", "volume_discount", "system_unit_price", "final_unit_price", "line_total")}
        total_amount += r["line_total"]
        total_cost += r["total_cost"] * r["qty"]
        if with_cost:
            item["total_cost"] = float(r["total_cost"])
            item["final_margin"] = float(r["final_margin"])
        items.append(item)
        for m in r["materials"]:
            u = usage.setdefault(m["code"], {"code": m["code"], "name": m["name"], "grams": D(0)})
            u["grams"] += D(m["grams"]) * r["qty"]
    out = {"items": items, "total_amount": float(total_amount)}
    if with_cost:
        out["total_cost"] = float(total_cost)
        out["total_margin"] = float(pricing.margin_of(total_amount, total_cost)) if total_amount else 0.0
        out["materials"] = [{**u, "grams": float(u["grams"])} for u in usage.values()]
    return out
