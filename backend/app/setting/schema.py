from decimal import Decimal

from pydantic import BaseModel


class SettingsIn(BaseModel):
    discount_tiers: list[tuple[int, Decimal]]
