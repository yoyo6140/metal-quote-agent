from decimal import Decimal

from .deps import can_see_cost
from .models import Customer, Order, OrderItem, Product, User
from .services.pricing import alert_materials, margin_of

D = Decimal


def f(x):
    return float(x) if x is not None else None


def user_out(u: User) -> dict:
    return {"id": u.id, "name": u.name, "username": u.username, "email": u.email, "role": u.role, "is_active": u.is_active}


def customer_out(c: Customer) -> dict:
    return {"id": c.id, "name": c.name, "email": c.email, "phone": c.phone, "note": c.note}


def product_out(p: Product, admin: bool = False) -> dict:
    out = {"id": p.id, "name": p.name, "aliases": sorted(a.alias for a in p.aliases)}
    if admin:
        out.update(
            loss_rate=f(p.loss_rate), processing_fee=f(p.processing_fee),
            base_margin=f(p.base_margin), is_active=p.is_active,
            materials=[{"material_id": m.material_id, "code": m.material.code, "name": m.material.name, "grams": f(m.grams)} for m in p.materials],
        )
    return out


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
