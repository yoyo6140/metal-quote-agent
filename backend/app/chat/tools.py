"""AI 可呼叫的工具。

每個工具都直接呼叫既有的 router 函式,並傳入「目前登入者」,
所以權限(業務只看自己的單、看不到成本毛利)與金額計算都和網頁操作完全相同,AI 沒有任何捷徑。
登入者由後端放進 session state(user_id),模型不能自己指定。
"""
import logging
import os
from contextvars import ContextVar
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from fastapi import BackgroundTasks, HTTPException
from google.adk.tools import ToolContext
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..common.db import SessionLocal
from ..customer.model import Customer
from ..customer.router import customer_out
from ..common.deps import can_see_cost
from ..order import router as orders
from ..order.model import Order
from ..order.pricing import margin_of
from ..order.schema import ItemPatch, OrderIn
from ..price.router import today as prices_today
from ..product.router import search_products as product_search
from ..user.model import User

log = logging.getLogger("chat.tools")

# 本次請求產生的報價卡;/api/chat 會設定,adk web 不設定(就不收集)
cards: ContextVar[list | None] = ContextVar("chat_cards", default=None)
# 本次請求業務的原始輸入,建單時寫進 raw_input
raw_input: ContextVar[str | None] = ContextVar("chat_raw_input", default=None)
# 需要使用者點選的候選(商品或客戶),前端會畫成按鈕
choices: ContextVar[list | None] = ContextVar("chat_choices", default=None)


def _offer(kind: str, rows: list[dict]) -> None:
    lst = choices.get()
    if lst is not None:
        lst.append({"kind": kind, "items": [{"id": r["id"], "name": r["name"]} for r in rows]})


class OrderLine(BaseModel):
    product_id: int = Field(description="商品 ID,必須來自 search_products 的結果")
    qty: int = Field(gt=0, description="數量(件)")


def _user(db, tc: ToolContext) -> User:
    uid = tc.state.get("user_id")
    if uid is not None:
        user = db.get(User, uid)
    else:  # 只有 adk web 本機除錯會走到這裡:用環境變數指定的展示帳號
        user = db.scalars(select(User).where(User.username == (os.getenv("CHAT_DEBUG_USER") or "sales"))).first()
    if not user or not user.is_active:
        raise HTTPException(403, "找不到有效的使用者")
    return user


def _run(name: str, tc: ToolContext, args: dict, fn):
    """共用外殼:開關資料庫連線、記 log、把 HTTP 錯誤轉成給模型看的 error。"""
    log.info("tool %s args=%s", name, args)
    with SessionLocal() as db:
        try:
            result = fn(db, _user(db, tc))
        except HTTPException as e:
            log.warning("tool %s 失敗: %s", name, e.detail)
            return {"error": e.detail}
    log.info("tool %s ok", name)
    return result


def _card(o: dict) -> dict:
    """給模型看的精簡單據;完整報價卡另外存起來交給前端。"""
    lst = cards.get()
    if lst is not None:
        lst.append(o)
    slim = {k: o[k] for k in ("id", "order_no", "status", "customer_name", "total_amount", "price_date", "price_stale")}
    slim["items"] = []
    for i in o["items"]:
        item = {k: i[k] for k in ("id", "product_name", "qty", "volume_discount", "final_unit_price", "line_total")}
        if "total_cost" in i:  # 只有經理、主管的資料有成本(由 order_out 依角色決定),業務沒有這些欄位
            item["unit_cost"] = i["total_cost"]
            item["margin_pct"] = _pct(i["final_margin"])
        slim["items"].append(item)
    # 原始輸入、拒絕原因、狀態紀錄(含每次變更的備註):使用者問「備註寫什麼」「為什麼被拒絕」時要查得到
    for k in ("sales_name", "raw_input", "reject_reason"):
        if o.get(k):
            slim[k] = o[k]
    if "logs" in o:
        slim["logs"] = [{"from": lg["from_status"], "to": lg["to_status"], "note": lg["note"], "at": lg["changed_at"]} for lg in o["logs"]]
    if "total_cost" in o:
        slim["total_cost"] = o["total_cost"]
        slim["margin_pct"] = _pct(o["total_margin"])
    slim["note"] = "報價卡已顯示給使用者,不要主動重複列出金額;使用者問到的數字(例如毛利率)直接引用這裡的值。"
    return slim


def _pct(x) -> str:
    """0.179974 → "18.0%"(四捨五入到小數一位),讓模型直接引用,不必自己換算。"""
    return f"{(Decimal(str(x)) * 100).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)}%"


ROLE_NAMES = {"admin": "主管", "manager": "經理", "sales": "業務"}
ROLE_SCOPE = {
    "admin": "可查詢全部單據與成本、毛利(用 get_order 查);可建立、修改待報價/待審核的單並送審。",
    "manager": "可查詢全部單據與成本、毛利(用 get_order 查);可建立、修改待報價/待審核的單並送審。",
    "sales": "只能查詢自己的單據,看不到成本與毛利;可建立、修改自己待報價/待審核的單並送審。",
}


def get_current_user(tool_context: ToolContext) -> dict:
    """查詢目前使用者(正在和你對話的人,不是你自己)的姓名與角色(業務/經理/主管)以及可查看的範圍。
    只在使用者直接問「我是誰」「我的身分」「我的權限」時使用;使用者角色已寫在系統提示最後,
    其他情況(例如判斷能不能看成本)直接依提示的角色處理,不要呼叫這個工具。回答時稱呼使用者為「您」。"""
    def fn(db, user):
        return {"name": user.name, "username": user.username, "role": ROLE_NAMES.get(user.role, user.role),
                "scope": ROLE_SCOPE.get(user.role, "")}
    return _run("get_current_user", tool_context, {}, fn)


def search_products(keyword: str, tool_context: ToolContext) -> dict:
    """依關鍵字(商品名或別名,例如「支架」「端子」)搜尋商品。
    matched=true 且只有一筆:可直接使用;有多筆:回傳最多 5 筆候選,請讓使用者選。
    matched=false:沒有這個商品,all_products 是全部商品名稱,請告知找不到並讓使用者從中選擇。"""
    def fn(db, user):
        rows = product_search(keyword, db, user)
        if rows:
            if len(rows) > 1:
                _offer("product", rows[:5])
            return {"matched": True, "products": rows[:5], "count": len(rows)}
        everything = product_search("", db, user)
        _offer("product", everything)
        return {"matched": False, "count": 0, "all_products": [{"id": r["id"], "name": r["name"]} for r in everything]}
    return _run("search_products", tool_context, {"keyword": keyword}, fn)


def search_customers(keyword: str, tool_context: ToolContext) -> dict:
    """依名稱關鍵字搜尋客戶。建立報價單需要客戶 ID。
    matched=false:沒有這個客戶,all_customers 是全部客戶名稱,請告知找不到並讓使用者從中選擇。"""
    def fn(db, user):
        rows = [customer_out(c) for c in db.scalars(select(Customer).where(Customer.is_deleted.is_(False)).order_by(Customer.name))]
        k = keyword.strip().lower()
        hit = [r for r in rows if k and k in r["name"].lower()]
        if hit:
            if len(hit) > 1:
                _offer("customer", hit[:5])
            return {"matched": True, "customers": hit[:5], "count": len(hit)}
        _offer("customer", rows)
        return {"matched": False, "count": 0, "all_customers": [{"id": r["id"], "name": r["name"]} for r in rows]}
    return _run("search_customers", tool_context, {"keyword": keyword}, fn)


def get_today_prices(tool_context: ToolContext) -> dict:
    """查今日五種金屬(金、銀、銅、鐵、鎢)價格與漲跌幅,單位為新台幣/公克。"""
    return _run("get_today_prices", tool_context, {}, lambda db, user: {"prices": prices_today(db, user)})


def create_order(customer_id: int, items: list[OrderLine], tool_context: ToolContext) -> dict:
    """建立報價單(狀態:待報價)。customer_id 與每個 product_id 都必須是已確認的 ID。
    金額由系統依當日價格計算,不要自己算。"""
    def fn(db, user):
        body = OrderIn(customer_id=customer_id, items=[i.model_dump() for i in items], source="ai", raw_input=raw_input.get())
        return _card(orders.create_order(body, db, user))
    return _run("create_order", tool_context, {"customer_id": customer_id, "items": [i.model_dump() for i in items]}, fn)


def _all_orders(db, user, q=None, status=None, date_from=None, date_to=None) -> list[dict]:
    """透過既有的列表 API 取出全部符合的單據(業務只會拿到自己的單)。"""
    d1 = date.fromisoformat(date_from) if date_from else None
    d2 = date.fromisoformat(date_to) if date_to else None
    rows, page = [], 1
    while True:
        res = orders.list_orders(q=q, status=status, date_from=d1, date_to=d2, page=page, page_size=100, db=db, user=user)
        rows += res["items"]
        if len(rows) >= res["total"] or not res["items"]:
            return rows
        page += 1


def search_orders(tool_context: ToolContext, keyword: str | None = None, status: str | None = None,
                  date_from: str | None = None, date_to: str | None = None) -> dict:
    """列出單據(最多 20 筆,新的在前)。keyword 可搜單號、客戶、業務、商品名稱;
    status 可為 待報價/待審核/已下單/生產中/已完成/已拒絕/已取消;日期格式 YYYY-MM-DD(以建立日期計)。
    業務只會看到自己的單。"""
    def fn(db, user):
        rows = _all_orders(db, user, keyword, status, date_from, date_to)
        keep = ("id", "order_no", "status", "customer_name", "sales_name", "total_amount", "created_at")
        return {"count": len(rows), "orders": [{k: r[k] for k in keep} for r in rows[:20]],
                "note": "超過 20 筆只列最新 20 筆" if len(rows) > 20 else ""}
    return _run("search_orders", tool_context, {"keyword": keyword, "status": status, "date_from": date_from, "date_to": date_to}, fn)


def order_stats(tool_context: ToolContext, group_by: str = "customer", status: str | None = None,
                date_from: str | None = None, date_to: str | None = None) -> dict:
    """統計單據數量與金額。group_by 為 customer(依客戶)或 status(依狀態);可用 status、日期區間(YYYY-MM-DD)篩選。
    依客戶分組時另附各狀態張數。金額已由系統加總,直接引用,不要自己計算。業務只會統計到自己的單。"""
    def fn(db, user):
        if group_by not in ("customer", "status"):
            return {"error": "group_by 只能是 customer 或 status"}
        rows = _all_orders(db, user, None, status, date_from, date_to)
        key = "customer_name" if group_by == "customer" else "status"
        groups: dict[str, dict] = {}
        for r in rows:
            g = groups.setdefault(r[key], {"name": r[key], "count": 0, "total": Decimal(0), "by_status": {}})
            g["count"] += 1
            g["total"] += Decimal(str(r["total_amount"]))
            g["by_status"][r["status"]] = g["by_status"].get(r["status"], 0) + 1
        result = sorted(groups.values(), key=lambda g: -g["count"])
        for g in result:
            g["total_amount"] = float(g.pop("total"))
            if group_by == "status":
                g.pop("by_status")
        return {"group_by": group_by, "order_count": len(rows),
                "total_amount": float(sum((Decimal(str(r["total_amount"])) for r in rows), Decimal(0))), "groups": result}
    return _run("order_stats", tool_context, {"group_by": group_by, "status": status, "date_from": date_from, "date_to": date_to}, fn)


CLOSED = ("已取消", "已拒絕")  # 沒成交的單,成本彙總預設不算


def order_cost_summary(tool_context: ToolContext, status: str | None = None, date_from: str | None = None,
                       date_to: str | None = None, include_closed: bool = False) -> dict:
    """成本彙總(只有經理、主管可用):符合條件的單據合計金額、總成本、整體毛利率,
    依商品分組的數量/金額/成本/毛利率,以及原物料用量(各金屬公克數 = 每件用量 × 數量)。
    日期格式 YYYY-MM-DD(以建立日期計);預設不含已取消、已拒絕,include_closed=true 才納入。
    「多張單的總成本、總毛利率、各商品成本、共用多少原物料」都用這個工具,所有數字已算好,直接引用。"""
    def fn(db, user):
        if not can_see_cost(user):
            return {"error": "業務無權查看成本、毛利與原物料用量"}
        rows = _all_orders(db, user, None, status, date_from, date_to)
        skipped = [r for r in rows if r["status"] in CLOSED and not include_closed]
        ids = [r["id"] for r in rows if r not in skipped]
        amount = cost = Decimal(0)
        products: dict[str, dict] = {}
        materials: dict[str, dict] = {}
        for o in db.scalars(select(Order).where(Order.id.in_(ids))) if ids else []:
            for it in o.items:
                line_cost = it.total_cost * it.qty
                amount += it.line_total
                cost += line_cost
                p = products.setdefault(it.product.name, {"name": it.product.name, "qty": 0, "amount": Decimal(0), "cost": Decimal(0)})
                p["qty"] += it.qty
                p["amount"] += it.line_total
                p["cost"] += line_cost
                for m in it.price_snapshot.get("materials", []):
                    u = materials.setdefault(m["code"], {"name": m["name"], "grams": Decimal(0)})
                    u["grams"] += Decimal(m["grams"]) * it.qty
        return {
            "order_count": len(ids),
            "excluded_closed": len(skipped),
            "total_amount": float(amount),
            "total_cost": float(cost.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            "margin_pct": _pct(margin_of(amount, cost)) if amount else "-",
            "by_product": [{"name": p["name"], "qty": p["qty"], "amount": float(p["amount"]),
                            "cost": float(p["cost"].quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                            "margin_pct": _pct(margin_of(p["amount"], p["cost"])) if p["amount"] else "-"}
                           for p in sorted(products.values(), key=lambda p: -p["cost"])],
            "materials": [{"name": u["name"], "grams": float(u["grams"]), "kg": float((u["grams"] / 1000).quantize(Decimal("0.001")))}
                          for u in materials.values()],
        }
    return _run("order_cost_summary", tool_context, {"status": status, "date_from": date_from, "date_to": date_to,
                                                     "include_closed": include_closed}, fn)


def get_order(order_id: int, tool_context: ToolContext) -> dict:
    """查詢既有單據(含明細與狀態)。order_id 是單據 ID(不是單號)。
    經理、主管的結果另含 total_cost、margin_pct 與每項的 unit_cost、margin_pct;業務沒有這些欄位。"""
    return _run("get_order", tool_context, {"order_id": order_id}, lambda db, user: _card(orders.get_order(order_id, db, user)))


def update_order_item(order_id: int, item_id: int, tool_context: ToolContext, qty: int | None = None, unit_price: float | None = None) -> dict:
    """修改單據明細的數量或單價(只限待報價、待審核)。改數量時系統會重算建議單價。item_id 取自 get_order / create_order 的 items。"""
    def fn(db, user):
        body = ItemPatch(qty=qty, unit_price=unit_price)
        return _card(orders.patch_item(order_id, item_id, body, db, user))
    return _run("update_order_item", tool_context, {"order_id": order_id, "item_id": item_id, "qty": qty, "unit_price": unit_price}, fn)


def submit_order(order_id: int, tool_context: ToolContext) -> dict:
    """送審:待報價 → 待審核,並通知經理。只有使用者明確表示「客戶要買」或「送審」時才可呼叫。"""
    def fn(db, user):
        bg = BackgroundTasks()
        result = orders.submit(order_id, bg, db, user)
        for t in bg.tasks:  # 寄通知信(沒設定 SMTP 時只寫 log)
            t.func(*t.args, **t.kwargs)
        return _card(result)
    return _run("submit_order", tool_context, {"order_id": order_id}, fn)


TOOLS = [get_current_user, search_products, search_customers, get_today_prices, create_order, get_order, search_orders, order_stats, order_cost_summary, update_order_item, submit_order]
