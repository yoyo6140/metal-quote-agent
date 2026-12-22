"""抓價:金/銀/銅走免費 API(每日 9、12、17 點更新當日價格),鐵/鎢模擬(每日一次);失敗沿用前一日並標記。"""
import logging
import random
from datetime import date
from decimal import Decimal

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from .model import Material, MaterialPrice

log = logging.getLogger("prices")
D = Decimal

USD_TWD = D("30")  # 匯率寫死:1 美元 = 30 新台幣
OZ_G = D("31.1035")
LB_G = D("453.592")
# gold-api.com 免費公開端點(無需金鑰);上線前需再確認額度與授權條款
API = "https://api.gold-api.com/price/{sym}"
API_META = {
    "AU": ("XAU", "USD/oz", OZ_G),
    "AG": ("XAG", "USD/oz", OZ_G),
    "CU": ("HG", "USD/lb", LB_G),
}
SIM_BASE = {"FE": D("0.02"), "W": D("1.5")}  # NT$/g 基準價
SIM_UNIT = "NT$/g"

SEED_MATERIALS = [
    ("AU", "金", "api"),
    ("AG", "銀", "api"),
    ("CU", "銅", "api"),
    ("FE", "鐵", "simulated"),
    ("W", "鎢", "simulated"),
]


def _fetch_raw(sym: str) -> Decimal:
    r = httpx.get(API.format(sym=sym), timeout=10)
    r.raise_for_status()
    return D(str(r.json()["price"]))


def _prev(db: Session, material_id: int, before: date) -> MaterialPrice | None:
    return db.scalars(
        select(MaterialPrice)
        .where(MaterialPrice.material_id == material_id, MaterialPrice.price_date < before)
        .order_by(MaterialPrice.price_date.desc())
        .limit(1)
    ).first()


def _change(new: Decimal, prev: MaterialPrice | None) -> Decimal | None:
    if prev is None or prev.price_twd_per_g == 0:
        return None
    return ((new - prev.price_twd_per_g) / prev.price_twd_per_g).quantize(D("0.000001"))


def refresh_prices(db: Session, on: date, force: bool = False, only_api: bool = False) -> list[str]:
    """更新 on 當日價格。手動價格優先,不被覆蓋。only_api 只更新 API 來源的金屬。回傳訊息列表。"""
    msgs = []
    for m in db.scalars(select(Material).order_by(Material.id)):
        if only_api and m.source_type != "api":
            continue
        row = db.scalars(select(MaterialPrice).where(MaterialPrice.material_id == m.id, MaterialPrice.price_date == on)).first()
        # 今天手動輸入的才保留;抓價失敗時沿用的前一日手動價(is_stale)要讓之後的抓價更新
        if row and row.source == "manual" and not row.is_stale:
            msgs.append(f"{m.code}: 手動價格,略過")
            continue
        if row and not row.is_stale and not force:
            msgs.append(f"{m.code}: 今日已更新")
            continue
        prev = _prev(db, m.id, on)
        raw = unit = None
        price = None
        source, stale = m.source_type, False
        if m.source_type == "api":
            sym, unit, grams = API_META[m.code]
            try:
                raw = _fetch_raw(sym)
                price = (raw / grams * USD_TWD).quantize(D("0.000001"))
            except Exception as e:  # noqa: BLE001
                log.warning("fetch %s failed: %s", m.code, e)
                msgs.append(f"{m.code}: 抓取失敗({e.__class__.__name__}),沿用前一日")
        else:
            base = prev.price_twd_per_g if prev else SIM_BASE[m.code]
            price = (base * (1 + D(str(round(random.uniform(-0.015, 0.015), 6))))).quantize(D("0.000001"))
            unit = SIM_UNIT
        if price is None:  # API 失敗
            if row and not row.is_stale:  # 今天已有抓到的價格就保留,不被前一日價格蓋掉
                msgs.append(f"{m.code}: 保留稍早抓到的價格")
                continue
            if prev is None:
                msgs.append(f"{m.code}: 無歷史價格可沿用")
                continue
            price, stale, source, raw, unit = prev.price_twd_per_g, True, prev.source, prev.raw_price, prev.raw_unit
        change = _change(price, prev)
        if row:
            row.raw_price, row.raw_unit, row.price_twd_per_g = raw, unit, price
            row.change_pct, row.source, row.is_stale = change, source, stale
        else:
            db.add(MaterialPrice(material_id=m.id, price_date=on, raw_price=raw, raw_unit=unit,
                                 price_twd_per_g=price, change_pct=change, source=source, is_stale=stale))
        if not stale:
            msgs.append(f"{m.code}: {price} NT$/g")
    db.commit()
    return msgs


def set_manual_price(db: Session, material: Material, on: date, price: Decimal) -> MaterialPrice:
    prev = _prev(db, material.id, on)
    row = db.scalars(select(MaterialPrice).where(MaterialPrice.material_id == material.id, MaterialPrice.price_date == on)).first()
    if row is None:
        row = MaterialPrice(material_id=material.id, price_date=on, price_twd_per_g=price, source="manual")
        db.add(row)
    row.price_twd_per_g, row.source, row.is_stale = price, "manual", False
    row.raw_price, row.raw_unit = None, None
    row.change_pct = _change(price, prev)
    db.commit()
    return row


def latest_prices(db: Session, on: date | None = None) -> dict[int, MaterialPrice]:
    """每種金屬取不晚於 on 的最新一筆價格。"""
    stmt = select(MaterialPrice).order_by(MaterialPrice.material_id, MaterialPrice.price_date.desc())
    if on:
        stmt = stmt.where(MaterialPrice.price_date <= on)
    out: dict[int, MaterialPrice] = {}
    for p in db.scalars(stmt):
        out.setdefault(p.material_id, p)
    return out
