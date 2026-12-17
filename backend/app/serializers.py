from decimal import Decimal

from .deps import can_see_cost
from .models import Customer, Order, Product, Quote, QuoteItem, User
from .services.pricing import alert_materials, margin_of

D = Decimal


def f(x):
    return float(x) if x is not None else None


def user_out(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "is_active": u.is_active}


def customer_out(c: Customer) -> dict:
    return {"id": c.id, "name": c.name, "email": c.email, "phone": c.phone, "note": c.note}


def product_out(p: Product, admin: bool = False) -> dict:
    out = {"id": p.id, "name": p.name, "aliases": sorted(a.alias for a in p.aliases)}
    if admin:
        out.update(
            unit_weight_g=f(p.unit_weight_g), loss_rate=f(p.loss_rate), processing_fee=f(p.processing_fee),
            base_margin=f(p.base_margin), is_active=p.is_active,
            materials=[{"material_id": m.material_id, "code": m.material.code, "name": m.material.name, "ratio": f(m.ratio)} for m in p.materials],
        )
    return out


def item_out(it: QuoteItem, user: User) -> dict:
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


def quote_out(qt: Quote, user: User, threshold: Decimal = D("0.03"), detail: bool = True) -> dict:
    alerts: dict[str, dict] = {}
    stale = False
    for it in qt.items:
        for a in alert_materials(it.price_snapshot, threshold):
            alerts[a["name"]] = a
        stale = stale or any(m.get("is_stale") for m in it.price_snapshot.get("materials", []))
    out = {
        "id": qt.id, "quote_no": qt.quote_no, "status": qt.status, "source": qt.source,
        "sales_id": qt.sales_id, "sales_name": qt.sales.name, "price_date": qt.price_date.isoformat(),
        "total_amount": f(qt.total_amount), "created_at": qt.created_at.isoformat() if qt.created_at else None,
        "reviewed_at": qt.reviewed_at.isoformat() if qt.reviewed_at else None, "reject_reason": qt.reject_reason,
        "alerts": list(alerts.values()), "price_stale": stale,
    }
    if detail:
        out["raw_input"] = qt.raw_input
        out["items"] = [item_out(i, user) for i in qt.items]
        if can_see_cost(user):
            cost = sum((i.total_cost * i.qty for i in qt.items), D(0))
            out["total_cost"] = f(cost)
            out["total_margin"] = f(margin_of(qt.total_amount, cost)) if qt.total_amount else 0.0
    return out


def order_out(o: Order, user: User, detail: bool = True) -> dict:
    out = {
        "id": o.id, "order_no": o.order_no, "quote_id": o.quote_id, "quote_no": o.quote.quote_no,
        "customer_id": o.customer_id, "customer_name": o.customer.name, "status": o.status,
        "total_amount": f(o.total_amount), "notify_customer": o.notify_customer,
        "sales_name": o.quote.sales.name, "created_at": o.created_at.isoformat() if o.created_at else None,
    }
    if detail:
        out["items"] = [item_out(i, user) for i in o.quote.items]
        out["logs"] = [
            {"from_status": l.from_status, "to_status": l.to_status, "changed_by": l.changed_by,
             "note": l.note, "changed_at": l.changed_at.isoformat() if l.changed_at else None, "email_sent": l.email_sent}
            for l in o.logs
        ]
    return out
