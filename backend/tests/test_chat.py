"""AI 助理:工具的權限與統計、每日次數上限。不呼叫模型,不需要 API 金鑰。"""
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.chat import tools
from app.chat.router import use_quota
from app.common.config import settings
from app.common.db import SessionLocal
from app.user.model import User


def user_id(username: str) -> int:
    with SessionLocal() as db:
        return db.scalar(select(User.id).where(User.username == username))


def ctx(username: str):
    """模擬 ADK 的 ToolContext:工具只用到 state 裡的 user_id。"""
    return SimpleNamespace(state={"user_id": user_id(username)})


def listed(client, headers) -> list[dict]:
    return client.get("/api/orders", params={"page_size": 100}, headers=headers).json()["items"]


@pytest.mark.parametrize("username", ["sales", "manager"])
def test_order_stats_matches_order_list(client, login, username):
    stats = tools.order_stats(ctx(username), group_by="customer")
    orders = listed(client, login(username))
    assert stats["order_count"] == len(orders) == sum(g["count"] for g in stats["groups"])
    expected = sum((Decimal(str(o["total_amount"])) for o in orders), Decimal(0))
    assert Decimal(str(stats["total_amount"])) == expected
    by_customer = {g["name"]: g["count"] for g in stats["groups"]}
    for o in orders:
        assert o["customer_name"] in by_customer


def test_order_stats_sales_sees_less_than_manager():
    assert tools.order_stats(ctx("sales"))["order_count"] < tools.order_stats(ctx("manager"))["order_count"]


def test_order_stats_rejects_bad_group_by():
    assert "error" in tools.order_stats(ctx("manager"), group_by="product")


def test_tool_get_order_respects_permission(client, login):
    other = next(o for o in listed(client, login("manager")) if o["sales_name"] != "林業務")
    assert tools.get_order(other["id"], ctx("sales")) == {"error": "找不到單據"}
    assert tools.get_order(other["id"], ctx("manager"))["id"] == other["id"]


def test_cost_in_tool_result_follows_role(client, login):
    oid = listed(client, login("sales"))[0]["id"]  # 業務自己的單,經理也看得到
    sales_view = tools.get_order(oid, ctx("sales"))
    manager_view = tools.get_order(oid, ctx("manager"))
    assert "total_cost" not in sales_view and "margin_pct" not in sales_view
    assert all("unit_cost" not in i and "margin_pct" not in i for i in sales_view["items"])
    assert manager_view["margin_pct"].endswith("%") and "total_cost" in manager_view
    assert all(i["margin_pct"].endswith("%") for i in manager_view["items"])


def test_pct_rounds_half_up():
    assert tools._pct(0.17995) == "18.0%"
    assert tools._pct(0.05) == "5.0%"


def test_search_products_not_found_lists_everything():
    r = tools.search_products("螺絲", ctx("sales"))
    assert r["matched"] is False and len(r["all_products"]) == 10


def test_daily_quota(monkeypatch):
    monkeypatch.setattr(settings, "chat_daily_limit", 2)
    with SessionLocal() as db:
        user = db.get(User, user_id("manager02"))  # 用其他測試沒用到的帳號,次數從 0 開始
        assert use_quota(db, user) == 1
        assert use_quota(db, user) == 0
        with pytest.raises(HTTPException) as e:
            use_quota(db, user)
        assert e.value.status_code == 429


def test_quota_zero_means_unlimited(monkeypatch):
    monkeypatch.setattr(settings, "chat_daily_limit", 0)
    with SessionLocal() as db:
        assert use_quota(db, db.get(User, user_id("sales03"))) is None


def test_order_cost_summary_manager_only(client, login):
    assert "error" in tools.order_cost_summary(ctx("sales"))

    r = tools.order_cost_summary(ctx("manager"))
    open_orders = [o for o in listed(client, login("manager")) if o["status"] not in tools.CLOSED]
    assert r["order_count"] == len(open_orders)
    assert Decimal(str(r["total_amount"])) == sum((Decimal(str(o["total_amount"])) for o in open_orders), Decimal(0))
    # 各商品加總 = 整體(成本四捨五入到分,容許 1 分誤差)
    assert abs(sum(p["cost"] for p in r["by_product"]) - r["total_cost"]) < 0.02
    assert sum(p["amount"] for p in r["by_product"]) == r["total_amount"]
    assert r["margin_pct"].endswith("%") and r["materials"] and all(m["grams"] > 0 for m in r["materials"])

    with_closed = tools.order_cost_summary(ctx("manager"), include_closed=True)
    assert with_closed["order_count"] == r["order_count"] + r["excluded_closed"]
