from decimal import Decimal

from pydantic import BaseModel, Field

from ..common.deps import can_see_cost
from ..user.model import User
from .model import Order, OrderItem
from .pricing import alert_materials, margin_of

D = Decimal


class ItemIn(BaseModel):
    product_id: int
    qty: int = Field(gt=0)


class OrderIn(BaseModel):
    customer_id: int
    notify_customer: bool = False
    items: list[ItemIn] = Field(min_length=1)
    source: str = "manual"
    raw_input: str | None = None


class PreviewIn(BaseModel):
    items: list[ItemIn] = Field(min_length=1)


class EditPreviewItem(BaseModel):
    item_id: int
    qty: int | None = Field(default=None, gt=0)
    unit_price: Decimal | None = Field(default=None, gt=0)


class EditPreviewIn(BaseModel):
    items: list[EditPreviewItem]


class ItemPatch(BaseModel):
    qty: int | None = Field(default=None, gt=0)
    unit_price: Decimal | None = Field(default=None, gt=0)


class RejectIn(BaseModel):
    reason: str = Field(min_length=1)


class StatusIn(BaseModel):
    status: str
    note: str | None = None


def f(x):
    return float(x) if x is not None else None


def item_out(it: OrderItem, user: User) -> dict:
    out = {
        "id": it.id, "product_id": it.product_id, "product_name": it.product.name, "qty": it.qty,
        "volume_discount": f(it.volume_discount), "system_unit_price": f(it.system_unit_price),
        "final_unit_price": f(it.final_unit_price), "line_total": f(it.line_total),
    }
    if can_see_cost(user):
        out.update(material_cost=f(it.material_cost), total_cost=f(it.total_cost),
                   base_margin=f(it.base_margin), final_margin=f(it.final_margin),
                   price_snapshot=it.price_snapshot)
    return out


def order_out(o: Order, user: User, threshold: Decimal = D("0.03"), detail: bool = True) -> dict:
    alerts: dict[str, dict] = {}
    stale = False
    for it in o.items:
        for a in alert_materials(it.price_snapshot, threshold):
            alerts[a["name"]] = a
        stale = stale or any(m.get("is_stale") for m in it.price_snapshot.get("materials", []))
    out = {
        "id": o.id, "order_no": o.order_no, "status": o.status, "source": o.source,
        "sales_id": o.sales_id, "sales_name": o.sales.name,
        "customer_id": o.customer_id, "customer_name": o.customer.name, "customer_email": o.customer.email,
        "notify_customer": o.notify_customer, "price_date": o.price_date.isoformat(),
        "total_amount": f(o.total_amount), "created_at": o.created_at.isoformat() if o.created_at else None,
        "reviewed_at": o.reviewed_at.isoformat() if o.reviewed_at else None, "reject_reason": o.reject_reason,
        "alerts": list(alerts.values()), "price_stale": stale,
    }
    if detail:
        out["raw_input"] = o.raw_input
        out["items"] = [item_out(i, user) for i in o.items]
        out["logs"] = [
            {"from_status": lg.from_status, "to_status": lg.to_status, "changed_by": lg.changed_by,
             "note": lg.note, "changed_at": lg.changed_at.isoformat() if lg.changed_at else None, "email_sent": lg.email_sent}
            for lg in o.logs
        ]
        if can_see_cost(user):
            cost = sum((i.total_cost * i.qty for i in o.items), D(0))
            out["total_cost"] = f(cost)
            out["total_margin"] = f(margin_of(o.total_amount, cost)) if o.total_amount else 0.0
    return out
