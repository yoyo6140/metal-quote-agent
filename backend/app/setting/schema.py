from decimal import Decimal

from pydantic import BaseModel, Field


class SettingsIn(BaseModel):
    alert_threshold: Decimal = Field(gt=0, lt=1)
    discount_tiers: list[tuple[int, Decimal]]
