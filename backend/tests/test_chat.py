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


def ctx(username: str, said: str = ""):
    """模擬 ADK 的 ToolContext:工具用到 state 裡的 user_id,以及 session 裡使用者說過的話(said)。"""
    event = SimpleNamespace(author="user", content=SimpleNamespace(parts=[SimpleNamespace(text=said)]))
    return SimpleNamespace(state={"user_id": user_id(username)}, session=SimpleNamespace(events=[event]), user_content=None)


def listed(client, headers) -> list[dict]:
    return client.get("/api/orders", params={"page_size": 100}, headers=headers).json()["items"]


@pytest.mark.parametrize("username", ["sales", "manager"])
def test_order_stats_matches_order_list(client, login, username):
    stats = tools.order_stats(ctx(username), group_by="customer")
    orders = listed(client, login(username))
    assert stats["order_count"] == len(orders) == sum(g["count"] for g in stats["groups"])
    expected = sum((Decimal(str(o["total_amount"])) for o in orders), Decimal(0))
    assert Decimal(str(stats["all_amount"])) == expected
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
    open_orders = [o for o in listed(client, login("manager")) if o["status"] in tools.ORDERED]
    assert r["order_count"] == len(open_orders)
    assert Decimal(str(r["total_amount"])) == sum((Decimal(str(o["total_amount"])) for o in open_orders), Decimal(0))
    # 各商品加總 = 整體(成本四捨五入到分,容許 1 分誤差)
    assert abs(sum(p["cost"] for p in r["by_product"]) - r["total_cost"]) < 0.02
    assert sum(p["amount"] for p in r["by_product"]) == r["total_amount"]
    assert r["margin_pct"].endswith("%") and r["materials"] and all(m["grams"] > 0 for m in r["materials"])

    pending = tools.order_cost_summary(ctx("manager"), include_pending=True)
    assert pending["order_count"] > r["order_count"] and pending["excluded_count"] < r["excluded_count"]
    assert tools.order_cost_summary(ctx("manager"), status="已取消")["order_count"] > 0  # 指定狀態時照指定的算


def test_ai_month_amount_matches_overview(client, login):
    ov = client.get("/api/overview", headers=login("manager")).json()
    first = f"{ov['month']}-01"
    stats = tools.order_stats(ctx("manager"), date_from=first)
    assert (stats["ordered_count"], stats["ordered_amount"]) == (ov["month_orders"], ov["month_amount"])
    assert sum(g["ordered_amount"] for g in stats["groups"]) == ov["month_amount"]
    assert tools.order_cost_summary(ctx("manager"), date_from=first)["total_amount"] == ov["month_amount"]


def test_evaluate_price(client, login):
    o = client.post("/api/orders", json={"customer_id": 1, "items": [{"product_id": 4, "qty": 500}]}, headers=login("sales")).json()
    assert "error" in tools.evaluate_price(o["id"], ctx("sales"))
    r = tools.evaluate_price(o["id"], ctx("manager"))["items"][0]
    assert r["verdict"] == "達到正常售價" and r["diff_from_normal"] == 0
    assert r["today_unit_cost"] == r["locked_unit_cost"]  # 剛建立,金屬價相同
    normal = r["normal_unit_price"]
    url = f"/api/orders/{o['id']}/items/{o['items'][0]['id']}"
    client.patch(url, json={"unit_price": 20}, headers=login("manager"))
    r = tools.evaluate_price(o["id"], ctx("manager"))["items"][0]
    assert r["verdict"] == "低於正常售價" and r["normal_unit_price"] == normal
    assert r["diff_from_normal"] == round(20 - normal, 2) and r["diff_from_normal_pct"].startswith("-")
    client.patch(url, json={"unit_price": 10}, headers=login("manager"))
    assert "虧本" in tools.evaluate_price(o["id"], ctx("manager"))["items"][0]["verdict"]


def test_ai_has_no_direct_write_tools():
    names = {t.__name__ for t in tools.TOOLS}
    assert not names & {"create_order", "update_order_item", "submit_order"}
    assert {"preview_quote", "preview_item_change", "request_submit"} <= names


def count_orders() -> int:
    from sqlalchemy import func

    from app.order.model import Order
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(Order))


def capture_actions():
    lst: list = []
    return lst, tools.actions.set(lst)


def test_preview_quote_writes_nothing():
    before = count_orders()
    lst, token = capture_actions()
    try:
        r = tools.preview_quote(1, [tools.OrderLine(product_id=4, qty=500)], ctx("sales", "宏達電子 支架 500 件"))
    finally:
        tools.actions.reset(token)
    assert count_orders() == before  # 沒有寫入
    assert r["status"] == "待確認" and r["total_amount"] > 0
    assert lst and lst[0]["kind"] == "create" and lst[0]["total_amount"] == r["total_amount"]
    assert lst[0]["items"][0]["qty"] == 500


def test_preview_quote_rejects_bad_input():
    assert tools.preview_quote(99999, [tools.OrderLine(product_id=4, qty=1)], ctx("sales")) == {"error": "找不到客戶"}
    big = ctx("sales", "200萬件")
    assert "error" in tools.preview_quote(1, [tools.OrderLine(product_id=4, qty=2_000_000)], big)  # 超過數量上限


def test_preview_rejects_quantity_user_never_said():
    # 使用者只說「1000 萬的單」,AI 自己反推出 20 萬件 → 擋下
    r = tools.preview_quote(1, [tools.OrderLine(product_id=7, qty=200_000)], ctx("sales", "幫我開一張 1000 萬的訂單"))
    assert "error" in r and "200000" in r["error"]
    assert tools._user_numbers(ctx("sales", "支架 1,000 件、端子 2萬、鑽頭 1.5萬")) >= {1000, 20000, 15000}
    # 金額不能當數量:「20 萬的訂單」「價值 200 萬」「5000 元」
    said = tools._user_numbers(ctx("sales", "幫我開一張 20 萬的訂單,價值 200 萬,預算 5000 元,數量 800 件"))
    assert 800 in said and not {200000, 2000000, 5000} & said
    r = tools.preview_quote(1, [tools.OrderLine(product_id=1, qty=200_000)], ctx("sales", "台北連接器 銀銅電接點 開一張 20 萬的訂單"))
    assert "error" in r


def test_empty_prices_reported_clearly(monkeypatch):
    monkeypatch.setattr(tools, "prices_today", lambda db, user: [])
    assert "沒有今天的金屬價格" in tools.get_today_prices(ctx("sales"))["error"]


def test_preview_quote_concession():
    """讓利:幅度要是使用者說過的(「打95折」算讓 5%);業務不能用毛利率讓利;經理看得到讓利後毛利率。"""
    lst, token = capture_actions()
    try:
        said = "宏達電子 支架 500 件,打95折"
        r = tools.preview_quote(1, [tools.OrderLine(product_id=4, qty=500, discount_pct=5)], ctx("sales", said))
        item = r["items"][0]
        assert item["unit_price"] == round(item["normal_unit_price"] * 0.95, 2) and "margin_pct" not in item
        assert lst[0]["items"][0]["discount_pct"] == 5  # 建單時一併送出,由後端重算
        assert "error" in tools.preview_quote(1, [tools.OrderLine(product_id=4, qty=500, discount_pct=8)], ctx("sales", said))
        assert "error" in tools.preview_quote(1, [tools.OrderLine(product_id=4, qty=500, target_margin_pct=10)],
                                             ctx("sales", "支架 500 件 毛利 10%"))
        m = tools.preview_quote(1, [tools.OrderLine(product_id=4, qty=500, target_margin_pct=10)], ctx("manager", "支架 500 件 毛利降到 10%"))
        assert m["items"][0]["margin_pct"] == "10.0%"
    finally:
        tools.actions.reset(token)


def test_extra_discount_starts_from_current_price(client, login):
    """已打 95 折的單「再讓 3%」要從目前單價往下降,不可比原本高;「打 97 折」則是以正常價計。"""
    sales = login("sales")
    o = client.post("/api/orders", json={"customer_id": 1, "items": [{"product_id": 4, "qty": 500, "discount_pct": 5}]}, headers=sales).json()
    item = o["items"][0]
    now, normal = item["final_unit_price"], item["system_unit_price"]
    r = tools.preview_item_change(o["id"], item["id"], ctx("sales", "再讓 3%"), extra_discount_pct=3)
    assert abs(r["new_unit_price"] - now * 0.97) < 0.006
    r = tools.preview_item_change(o["id"], item["id"], ctx("sales", "改成 1000 件,再讓 3%"), qty=1000, extra_discount_pct=3)
    assert abs(r["new_unit_price"] - r["normal_unit_price"] * 0.95 * 0.97) < 0.02
    r = tools.preview_item_change(o["id"], item["id"], ctx("sales", "改打 97 折"), discount_pct=3)
    assert abs(r["new_unit_price"] - normal * 0.97) < 0.006 and "比目前單價高" in r["note"]
    assert "error" in tools.preview_item_change(o["id"], item["id"], ctx("sales", "便宜一點"), extra_discount_pct=3)


def test_preview_item_change_and_submit_follow_permission(client, login):
    other = next(o for o in listed(client, login("manager")) if o["sales_name"] != "林業務" and o["status"] == "待報價")
    assert tools.preview_item_change(other["id"], 1, ctx("sales", "改成 10 件"), qty=10) == {"error": "找不到單據"}
    assert tools.request_submit(other["id"], ctx("sales")) == {"error": "找不到單據"}

    detail = client.get(f"/api/orders/{other['id']}", headers=login("manager")).json()
    item = detail["items"][0]
    new_qty = item["qty"] + 1
    r = tools.preview_item_change(other["id"], item["id"], ctx("manager", f"數量改成 {new_qty}"), qty=new_qty)
    assert r["status"] == "待確認" and r["new_qty"] == item["qty"] + 1
    after = client.get(f"/api/orders/{other['id']}", headers=login("manager")).json()
    assert after["items"][0]["qty"] == item["qty"]  # 只試算,沒改到資料

    done = next(o for o in listed(client, login("manager")) if o["status"] == "已完成")
    assert tools.request_submit(done["id"], ctx("manager")) == {"error": "只有待報價的單據可送審"}
