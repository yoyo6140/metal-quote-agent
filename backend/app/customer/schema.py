from pydantic import BaseModel

from .model import Customer


class CustomerIn(BaseModel):
    name: str
    email: str | None = None
    phone: str | None = None
    note: str | None = None


def customer_out(c: Customer) -> dict:
    return {"id": c.id, "name": c.name, "email": c.email, "phone": c.phone, "note": c.note}
