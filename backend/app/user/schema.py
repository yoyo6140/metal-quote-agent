from pydantic import BaseModel, Field

from .model import User


class UserIn(BaseModel):
    name: str = Field(min_length=1)
    username: str = Field(min_length=4, max_length=12, pattern=r"^[A-Za-z0-9_.-]+$")
    email: str | None = None
    role: str = Field(pattern="^(manager|sales)$")
    is_active: bool = True
    password: str | None = Field(default=None, min_length=4, max_length=12)


def user_out(u: User) -> dict:
    return {"id": u.id, "name": u.name, "username": u.username, "email": u.email, "role": u.role, "is_active": u.is_active}
