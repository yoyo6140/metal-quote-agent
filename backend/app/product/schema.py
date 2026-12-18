from decimal import Decimal

from pydantic import BaseModel, Field

from .model import Product


class MatIn(BaseModel):
    material_id: int
    grams: int = Field(ge=1)  # 1 件用幾公克(整數)


class ProductIn(BaseModel):
    name: str = Field(min_length=1)
    processing_fee: Decimal = Field(ge=0)
    base_margin: Decimal = Field(ge=0, lt=1)
    is_active: bool = True
    materials: list[MatIn] = Field(min_length=1)
    aliases: list[str] = []


def f(x):
    return float(x) if x is not None else None


def product_out(p: Product, admin: bool = False) -> dict:
    out = {"id": p.id, "name": p.name, "aliases": sorted(a.alias for a in p.aliases)}
    if admin:
        out.update(
            processing_fee=f(p.processing_fee),
            base_margin=f(p.base_margin), is_active=p.is_active,
            materials=[{"material_id": m.material_id, "code": m.material.code, "name": m.material.name, "grams": m.grams} for m in p.materials],
        )
    return out
