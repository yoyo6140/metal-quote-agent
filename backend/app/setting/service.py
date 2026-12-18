"""定價設定:資料庫沒有的項目用預設值。"""
import json
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from .model import PricingSetting

ALERT_THRESHOLD = Decimal("0.03")  # 金屬單日漲跌超過 3% 就在單據上提醒(固定值,不開放設定)

DEFAULT_SETTINGS = {
    "discount_tiers": json.dumps([[1, "0"], [100, "0.02"], [1000, "0.05"], [5000, "0.08"]]),
}


def get_settings(db: Session) -> dict[str, str]:
    rows = {r.key: r.value for r in db.scalars(select(PricingSetting))}
    return {**DEFAULT_SETTINGS, **rows}
