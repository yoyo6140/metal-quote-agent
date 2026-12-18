"""報價計算引擎(order/pricing.py):純計算,不需要資料庫。"""
import json
from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from app.order import pricing
from app.order.service import edit_item

SETTINGS = {"discount_tiers": json.dumps([[1, "0"], [100, "0.02"], [1000, "0.05"]])}


def make_product(grams: int, price: str, fee: str, margin: str):
    material = SimpleNamespace(code="FE", name="鐵")
    product = SimpleNamespace(materials=[SimpleNamespace(material_id=1, grams=grams, material=material)],
                              processing_fee=D(fee), base_margin=D(margin))
    prices = {1: SimpleNamespace(price_twd_per_g=D(price), price_date=date(2026, 12, 18), source="api",
                                 change_pct=None, is_stale=False)}
    return product, prices


def test_round_half_up():
    # 一律四捨五入(Python 預設的 round 是銀行家捨入,2.345 會變 2.34)
    assert pricing.q(D("2.345"), "0.01") == D("2.35")
    assert pricing.line_total(D("0.5"), 1) == D("1")


@pytest.mark.parametrize("qty, expected", [(1, "0"), (99, "0"), (100, "0.02"), (999, "0.02"), (1000, "0.05")])
def test_volume_discount_tiers(qty, expected):
    assert pricing.volume_discount(qty, SETTINGS) == D(expected)


def test_price_item():
    # 200 g × 0.02 = 4 元材料 + 15 元加工 = 19 元成本;500 件折扣 2%,毛利 20% → 18%
    product, prices = make_product(200, "0.02", "15", "0.20")
    r = pricing.price_item(product, 500, prices, SETTINGS)
    assert r["material_cost"] == D("4.0000")
    assert r["total_cost"] == D("19.0000")
    assert r["volume_discount"] == D("0.02")
    assert r["system_unit_price"] == D("23.17")  # 19 / 0.82 = 23.1707…
    assert pricing.line_total(r["system_unit_price"], 500) == D("11585")
    assert pricing.margin_of(D("23.17"), D("19")) == D("0.179974")


def test_missing_price_raises():
    product, _ = make_product(200, "0.02", "15", "0.20")
    with pytest.raises(ValueError):
        pricing.price_item(product, 1, {}, SETTINGS)


def test_edit_item_qty_recalculates_suggested_price():
    it = SimpleNamespace(qty=500, volume_discount=D("0.02"), system_unit_price=D("23.17"), final_unit_price=D("23.17"),
                         total_cost=D("19.0000"), base_margin=D("0.20"))
    r = edit_item(it, 1000, None, SETTINGS)  # 數量到 1000 → 折扣 5%,毛利 15%
    assert r["volume_discount"] == D("0.05")
    assert r["final_unit_price"] == D("22.35")  # 19 / 0.85 = 22.3529…
    assert r["line_total"] == D("22350")
    r = edit_item(it, None, D("25"), SETTINGS)  # 只改單價:數量與建議價不變
    assert (r["qty"], r["system_unit_price"], r["final_unit_price"]) == (500, D("23.17"), D("25.00"))
