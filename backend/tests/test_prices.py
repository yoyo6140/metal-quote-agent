"""抓價:不連網,替換掉抓取函式。"""
from datetime import timedelta
from decimal import Decimal as D

from sqlalchemy import select

from app.common.clock import today_tw
from app.common.db import SessionLocal
from app.price import service
from app.price.model import Material, MaterialPrice


def test_inherited_manual_price_does_not_block_refresh(monkeypatch):
    """昨天手動改價、今天第一次抓價失敗時沿用舊價,之後 API 恢復要能更新;今天手動輸入的價格則不被覆蓋。"""
    def down(sym):
        raise RuntimeError("API 無回應")

    on = today_tw() + timedelta(days=30)  # 用未來日期,不影響其他測試的今日價格
    with SessionLocal() as db:
        gold = db.scalar(select(Material).where(Material.code == "AU"))

        def row():
            return db.scalar(select(MaterialPrice).where(MaterialPrice.material_id == gold.id, MaterialPrice.price_date == on))

        try:
            service.set_manual_price(db, gold, on - timedelta(days=1), D("3333"))
            monkeypatch.setattr(service, "_fetch_raw", down)
            service.refresh_prices(db, on, only_api=True)
            assert row().is_stale and row().price_twd_per_g == D("3333")
            monkeypatch.setattr(service, "_fetch_raw", lambda sym: D("4000"))
            service.refresh_prices(db, on, only_api=True)
            assert (row().source, row().is_stale) == ("api", False) and row().price_twd_per_g != D("3333")
            service.set_manual_price(db, gold, on, D("3500"))
            service.refresh_prices(db, on, force=True, only_api=True)
            assert row().source == "manual" and row().price_twd_per_g == D("3500")
        finally:
            for p in db.scalars(select(MaterialPrice).where(MaterialPrice.price_date >= on - timedelta(days=1))):
                db.delete(p)
            db.commit()
