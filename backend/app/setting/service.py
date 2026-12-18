"""定價設定:資料庫沒有的項目用預設值。"""
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from .model import PricingSetting

DEFAULT_SETTINGS = {
    "alert_threshold": "0.03",
    "discount_tiers": json.dumps([[1, "0"], [100, "0.02"], [1000, "0.05"], [5000, "0.08"]]),
}


def get_settings(db: Session) -> dict[str, str]:
    rows = {r.key: r.value for r in db.scalars(select(PricingSetting))}
    return {**DEFAULT_SETTINGS, **rows}
