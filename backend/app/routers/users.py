"""使用者管理。admin 可新增、編輯經理與業務;manager 只能新增、編輯業務;不能新增 admin。"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import manager_up
from ..models import User
from ..security import hash_password
from ..serializers import user_out

router = APIRouter(prefix="/api/admin/users", tags=["users"])

# 每個角色能管理(新增、編輯、刪除)的對象角色
MANAGEABLE = {"admin": {"manager", "sales"}, "manager": {"sales"}}


class UserIn(BaseModel):
    name: str = Field(min_length=1)
    username: str = Field(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    email: str | None = None
    role: str = Field(pattern="^(manager|sales)$")
    is_active: bool = True
    password: str | None = Field(default=None, min_length=6)


def check_target(me: User, role: str) -> None:
    if role not in MANAGEABLE.get(me.role, set()):
        raise HTTPException(403, "權限不足,無法管理此角色的帳號")


@router.get("")
def list_users(me: User = Depends(manager_up), db: Session = Depends(get_db)):
    rows = db.scalars(select(User).order_by(User.id))
    # admin 看得到所有人(admin 列僅供檢視);manager 只看得到自己能管理的業務
    return [user_out(u) for u in rows if me.role == "admin" or u.role in MANAGEABLE["manager"]]


@router.post("")
def create_user(body: UserIn, me: User = Depends(manager_up), db: Session = Depends(get_db)):
    check_target(me, body.role)
    if not body.password:
        raise HTTPException(422, "新增使用者需要密碼")
    u = User(name=body.name, username=body.username, email=(body.email or "").strip() or None, role=body.role,
             is_active=body.is_active, password_hash=hash_password(body.password))
    db.add(u)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "帳號或信箱已被使用")
    return user_out(u)


@router.put("/{uid}")
def update_user(uid: int, body: UserIn, me: User = Depends(manager_up), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "找不到使用者")
    check_target(me, u.role)  # 現有角色要在自己能管理的範圍(含:不能編輯自己、不能編輯 admin)
    check_target(me, body.role)  # 改成的角色也要在範圍內(不能升到 admin)
    u.name, u.username, u.email, u.role, u.is_active = body.name, body.username, (body.email or "").strip() or None, body.role, body.is_active
    if body.password:
        u.password_hash = hash_password(body.password)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "帳號或信箱已被使用")
    return user_out(u)


@router.delete("/{uid}")
def delete_user(uid: int, me: User = Depends(manager_up), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "找不到使用者")
    check_target(me, u.role)
    try:
        db.delete(u)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "此使用者已有報價或訂單紀錄,無法刪除,請改為停用")
    return {"ok": True}
