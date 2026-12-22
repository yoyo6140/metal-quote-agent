"""AI 可呼叫的工具。

每個工具都直接呼叫既有的 router 函式,並傳入「目前登入者」,
所以權限(業務只看自己的單、看不到成本毛利)與金額計算都和網頁操作完全相同,AI 沒有任何捷徑。
登入者由後端放進 session state(user_id),模型不能自己指定。
"""
import logging
import os
import re
from contextvars import ContextVar
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException
from google.adk.tools import ToolContext
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select

from ..common.db import SessionLocal
from ..customer.model import Customer
from ..customer.router import customer_out
from ..common.deps import can_see_cost
from ..order import router as orders
from ..order.model import Order
from ..order.pricing import concession_price, margin_of, q
from ..order.schema import EditPreviewIn, EditPreviewItem, PreviewIn
from ..order.service import edit_item, evaluate_order
from ..overview.router import ORDERED
from ..common.clock import today_tw
from ..price.service import latest_prices
from ..setting.service import get_settings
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
# 等待使用者按按鈕確認的動作(建單、改明細、送審)。AI 沒有寫入工具,只能產生這些「待確認卡片」,
# 實際寫入由前端按鈕直接呼叫既有 API 完成,完全不經過模型(human-in-the-loop)。
actions: ContextVar[list | None] = ContextVar("chat_actions", default=None)


def _propose(action: dict) -> None:
    lst = actions.get()
    if lst is not None:
        lst.append(action)


MONEY_BEFORE = re.compile(r"(價值|金額|總額|總價|預算|NT\$|\$|台幣|新台幣)\s*$")
MONEY_AFTER = re.compile(r"^\s*(元|塊|圓|NTD|的單|的訂單|的報價|的案子|的生意)")


def _is_money(text: str, start: int, end: int) -> bool:
    """數字前後是金額用語(價值、元、「的訂單」…)就是金額,不是數量。"""
    return bool(MONEY_BEFORE.search(text[max(0, start - 6):start]) or MONEY_AFTER.search(text[end:end + 6]))


def _user_numbers(tc) -> set:
    """這段對話中「使用者自己說過」的數字(支援 1,000、2萬、1.5萬、3千)。
    用來擋住 AI 自己編數量(例如從「1000 萬的單」反推出 20 萬件)。"""
    texts = []
    for ev in getattr(getattr(tc, "session", None), "events", None) or []:
        if ev.author == "user" and ev.content:
            texts += [p.text or "" for p in ev.content.parts or []]
    current = getattr(tc, "user_content", None)
    if current:
        texts += [p.text or "" for p in current.parts or []]
    nums = set()
    text = " ".join(texts)
    for m in re.finditer(r"(\d[\d,]*(?:\.\d+)?)\s*(萬|万|千|[kK])?", text):
        if _is_money(text, m.start(), m.end()):
            continue  # 「20 萬的訂單」「價值 200 萬」說的是金額,不能當數量
        value = Decimal(m.group(1).replace(",", "")) * {"萬": 10000, "万": 10000, "千": 1000, "k": 1000, "K": 1000}.get(m.group(2) or "", 1)
        nums.add(value.normalize())  # Decimal(5) == 5,整數數量可以直接比對;小數(2.5%)也保留
    return nums


def _unconfirmed_concession(tc, discount_pct, target_margin_pct) -> dict | None:
    """讓利數字也必須是使用者說過的。「打95折」「9折」說的是 95、9,換算成讓 5%、10% 也算數。"""
    said = _user_numbers(tc)
    if target_margin_pct is not None and Decimal(str(target_margin_pct)).normalize() not in said:
        return {"error": f"目標毛利率 {target_margin_pct}% 不是使用者說過的數字。請向使用者確認,不要自行決定讓利幅度。"}
    if discount_pct is not None:
        d = Decimal(str(discount_pct))
        if not ({d, 100 - d, (100 - d) / 10} & said):
            return {"error": f"折扣 {discount_pct}% 不是使用者說過的數字。請向使用者確認,不要自行決定讓利幅度。"}
    return None


def _unconfirmed_qty(tc, qtys) -> dict | None:
    said = _user_numbers(tc)
    missing = [q for q in qtys if q not in said]
    if missing:
        return {"error": f"數量 {', '.join(map(str, missing))} 不是使用者說過的數字。請向使用者確認每項商品的數量,不要自行推算。"}
    return None


PENDING_NOTE = "已顯示確認卡片,尚未寫入。請使用者檢查後按卡片上的按鈕確認;你不能代為確認,也不要說已完成。"


def _offer(kind: str, rows: list[dict]) -> None:
    lst = choices.get()
    if lst is not None:
        lst.append({"kind": kind, "items": [{"id": r["id"], "name": r["name"]} for r in rows]})


class OrderLine(BaseModel):
    product_id: int = Field(description="商品 ID,必須來自 search_products 的結果")
    qty: int = Field(gt=0, description="數量(件)")
    discount_pct: float | None = Field(default=None, description="讓利:正常售價再讓幾 %(例如「再讓 5%」填 5,「打 95 折」填 5)。沒提讓利就不填")
    target_margin_pct: float | None = Field(default=None, description="讓利:毛利率降到幾 %(限經理、主管)。沒提就不填")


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
        except ValidationError as e:  # 例如數量超過上限
            log.warning("tool %s 參數不合法: %s", name, e)
            return {"error": "輸入不合法:" + ";".join(err["msg"] for err in e.errors())}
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
        item["normal_unit_price"] = i["system_unit_price"]  # 正常售價:沒給的話模型會自己編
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
    return f"{(Decimal(str(x)) * 100).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP) + 0}%"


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
    def fn(db, user):
        prices = prices_today(db, user)
        if not prices:  # 抓價失敗或今天還沒抓到:明確告訴模型,避免含糊或猜數字
            return {"error": "目前沒有今天的金屬價格資料,請稍後再查,或請主管到系統管理更新價格。"}
        return {"prices": prices}
    return _run("get_today_prices", tool_context, {}, fn)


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
    依客戶分組時另附各狀態張數。金額已由系統加總,直接引用,不要自己計算。業務只會統計到自己的單。
    ordered_count / ordered_amount 只算已成立的訂單(已下單、生產中、已完成),與總覽頁一致,問「訂單金額」「業績」「成交」用這個;
    order_count / all_amount 是所有單據,含還在報價、待審核、已拒絕、已取消的單。"""
    def fn(db, user):
        if group_by not in ("customer", "status"):
            return {"error": "group_by 只能是 customer 或 status"}
        rows = _all_orders(db, user, None, status, date_from, date_to)
        key = "customer_name" if group_by == "customer" else "status"
        groups: dict[str, dict] = {}
        for r in rows:
            g = groups.setdefault(r[key], {"name": r[key], "count": 0, "ordered_count": 0, "ordered": Decimal(0), "total": Decimal(0), "by_status": {}})
            g["count"] += 1
            g["total"] += Decimal(str(r["total_amount"]))
            if r["status"] in ORDERED:
                g["ordered_count"] += 1
                g["ordered"] += Decimal(str(r["total_amount"]))
            g["by_status"][r["status"]] = g["by_status"].get(r["status"], 0) + 1
        result = sorted(groups.values(), key=lambda g: -g["count"])
        ordered_amount, all_amount = (float(sum((g[k] for g in result), Decimal(0))) for k in ("ordered", "total"))
        ordered_count = sum(g["ordered_count"] for g in result)
        for g in result:
            ordered, g["all_amount"] = float(g.pop("ordered")), float(g.pop("total"))
            if group_by == "status":
                g.pop("by_status"), g.pop("ordered_count")
            else:
                g["ordered_amount"] = ordered
        return {"group_by": group_by, "ordered_count": ordered_count, "ordered_amount": ordered_amount,
                "order_count": len(rows), "all_amount": all_amount, "groups": result}
    return _run("order_stats", tool_context, {"group_by": group_by, "status": status, "date_from": date_from, "date_to": date_to}, fn)


def order_cost_summary(tool_context: ToolContext, status: str | None = None, date_from: str | None = None,
                       date_to: str | None = None, include_pending: bool = False) -> dict:
    """成本彙總(只有經理、主管可用):符合條件的單據合計金額、總成本、整體毛利率,
    依商品分組的數量/金額/成本/毛利率,以及原物料用量(各金屬公克數 = 每件用量 × 數量)。
    日期格式 YYYY-MM-DD(以建立日期計);預設只算已成立的訂單(已下單、生產中、已完成),與總覽頁一致;
    使用者明確要求連還沒成交的一起算時 include_pending=true(加入待報價、待審核);指定 status 時只算該狀態。
    「多張單的總成本、總毛利率、各商品成本、共用多少原物料」都用這個工具,所有數字已算好,直接引用。"""
    def fn(db, user):
        if not can_see_cost(user):
            return {"error": "業務無權查看成本、毛利與原物料用量"}
        rows = _all_orders(db, user, None, status, date_from, date_to)
        counted = (status,) if status else (*ORDERED, *orders.EDITABLE) if include_pending else ORDERED
        ids = [r["id"] for r in rows if r["status"] in counted]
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
            "counted_statuses": list(counted),
            "excluded_count": len(rows) - len(ids),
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
                                                     "include_pending": include_pending}, fn)


def get_order(order_id: int, tool_context: ToolContext) -> dict:
    """查詢既有單據(含明細與狀態)。order_id 是單據 ID(不是單號)。
    經理、主管的結果另含 total_cost、margin_pct 與每項的 unit_cost、margin_pct;業務沒有這些欄位。"""
    return _run("get_order", tool_context, {"order_id": order_id}, lambda db, user: _card(orders.get_order(order_id, db, user)))



def evaluate_price(order_id: int, tool_context: ToolContext) -> dict:
    """評估一張單的價格合不合理(只有經理、主管可用)。問「價格合不合理」「比正常價便宜多少」「毛利比標準低多少」
    「用今天的金屬價成本變多少」時使用。order_id 是單據 ID(不是單號)。
    每項有:unit_price 目前單價、normal_unit_price 正常售價、diff_from_normal(_pct) 與正常售價的差(負數=較便宜)、
    margin_pct 毛利率、standard_margin_pct 標準毛利率(已扣量大折扣)、margin_gap_points 差幾個百分點、
    locked_unit_cost 建單時成本、today_unit_cost 用最新金屬價重算的成本、today_margin_pct 重算後毛利率、verdict 系統判斷。
    所有差距都已算好,直接引用;值為 null 代表無法計算。"""
    def fn(db, user):
        if not can_see_cost(user):
            return {"error": "業務無權查看成本與毛利,無法評估價格;可以查看單價與正常售價,或請經理評估。"}
        o = orders.load_order(db, order_id, user)
        lst = cards.get()
        if lst is not None:
            lst.append(orders.out(db, o, user))
        r = evaluate_order(o, latest_prices(db, today_tw()))
        num = lambda x: None if x is None else float(x)  # noqa: E731
        pct = lambda x: None if x is None else _pct(x)  # noqa: E731
        items = [{"product_name": i["product_name"], "qty": i["qty"], "unit_price": num(i["unit_price"]),
                  "normal_unit_price": num(i["normal_unit_price"]), "diff_from_normal": num(i["diff_from_normal"]),
                  "diff_from_normal_pct": pct(i["diff_from_normal_rate"]), "margin_pct": pct(i["margin"]),
                  "standard_margin_pct": pct(i["standard_margin"]), "margin_gap_points": _pct(i["margin_gap"]).rstrip("%"),
                  "locked_unit_cost": num(i["locked_unit_cost"]), "today_unit_cost": num(i["today_unit_cost"]),
                  "today_margin_pct": pct(i["today_margin"]), "verdict": i["verdict"]} for i in r["items"]]
        return {"order_no": o.order_no, "status": o.status, "customer_name": o.customer.name, "items": items,
                "total_amount": num(r["total_amount"]), "normal_total_amount": num(r["normal_total_amount"]), "diff_total": num(r["diff_total"]),
                "locked_total_cost": num(r["locked_total_cost"]), "today_total_cost": num(r["today_total_cost"]),
                "today_total_margin_pct": pct(r["today_margin"]), "order_price_date": o.price_date.isoformat(),
                "metal_price_date": r["metal_price_date"].isoformat() if r["metal_price_date"] else None,
                "metal_price_stale": r["metal_price_stale"]}
    return _run("evaluate_price", tool_context, {"order_id": order_id}, fn)


def preview_quote(customer_id: int, items: list[OrderLine], tool_context: ToolContext) -> dict:
    """試算報價單(不寫入資料庫),並在畫面顯示「確認建立」卡片,由使用者按按鈕才會真的建單。
    customer_id、每個 product_id、qty 都必須是使用者明確提供或從候選中選定的,不可自行挑選或推測。
    單價與合計由系統依當日價格計算。使用者要求讓利時才填 discount_pct 或 target_margin_pct(數字必須是使用者說的),
    結果的 normal_unit_price 是正常售價、unit_price 是讓利後單價。"""
    def fn(db, user):
        cust = db.get(Customer, customer_id)
        if not cust or cust.is_deleted:
            return {"error": "找不到客戶"}
        if err := _unconfirmed_qty(tool_context, [i.qty for i in items]):
            return err
        for i in items:
            if i.target_margin_pct is not None and not can_see_cost(user):
                return {"error": "業務看不到成本,不能用毛利率讓利;可以改用折扣 %(例如再讓 5%),或請經理試算。"}
            if err := _unconfirmed_concession(tool_context, i.discount_pct, i.target_margin_pct):
                return err
        lines = [{k: v for k, v in i.model_dump().items() if v is not None} for i in items]
        pv = orders.preview_new(PreviewIn(items=lines), db, user)
        rows = []
        for ln, r in zip(lines, pv["items"]):
            row = {**ln, "product_name": r["product_name"], "qty": r["qty"], "volume_discount": r["volume_discount"],
                   "normal_unit_price": r["system_unit_price"], "unit_price": r["final_unit_price"], "line_total": r["line_total"]}
            if "final_margin" in r:  # 經理、主管才有
                row["margin_pct"] = _pct(r["final_margin"])
            rows.append(row)
        _propose({"kind": "create", "customer_id": cust.id, "customer_name": cust.name, "items": rows,
                  "total_amount": pv["total_amount"], "raw_input": raw_input.get()})
        return {"customer_name": cust.name, "items": rows, "total_amount": pv["total_amount"], "status": "待確認", "note": PENDING_NOTE}
    return _run("preview_quote", tool_context, {"customer_id": customer_id, "items": [i.model_dump() for i in items]}, fn)


def preview_item_change(order_id: int, item_id: int, tool_context: ToolContext, qty: int | None = None,
                        unit_price: float | None = None, discount_pct: float | None = None,
                        target_margin_pct: float | None = None, extra_discount_pct: float | None = None) -> dict:
    """試算修改單據明細的數量、單價或讓利(只限待報價、待審核,不寫入),並顯示「確認修改」卡片,由使用者按按鈕才會修改。
    item_id 取自 get_order 的 items。改數量時系統會依新數量重算建議單價。
    讓利三選一:extra_discount_pct = 從這張單「目前單價」再讓幾 %(「再讓 3%」「再便宜 3%」填 3);
    discount_pct = 以「正常售價」打折(「打 95 折」填 5);target_margin_pct = 毛利率降到幾 %(限經理、主管)。
    讓利價格由系統計算,你不要自己算單價;數字必須是使用者說的。"""
    def fn(db, user):
        if all(v is None for v in (qty, unit_price, discount_pct, target_margin_pct, extra_discount_pct)):
            return {"error": "請提供要改的數量、單價或讓利幅度"}
        if qty is not None and (err := _unconfirmed_qty(tool_context, [qty])):
            return err
        if target_margin_pct is not None and not can_see_cost(user):
            return {"error": "業務看不到成本,不能用毛利率讓利;可以改用折扣 %(例如再讓 5%),或請經理試算。"}
        if err := (_unconfirmed_concession(tool_context, discount_pct, target_margin_pct)
                   or _unconfirmed_concession(tool_context, extra_discount_pct, None)):
            return err
        o = orders.load_order(db, order_id, user)
        if o.status not in orders.EDITABLE:
            return {"error": "只有待報價、待審核的單據可修改"}
        it = next((i for i in o.items if i.id == item_id), None)
        if not it:
            return {"error": "找不到明細"}
        price = Decimal(str(unit_price)) if unit_price else None
        if any(v is not None for v in (discount_pct, target_margin_pct, extra_discount_pct)):
            # 以(新數量的)正常售價為基準算讓利價,成本沿用單據鎖定的成本
            normal = edit_item(it, qty, None, get_settings(db))["system_unit_price"]
            try:
                if extra_discount_pct is not None:
                    # 從目前單價再讓;同時改數量時,先把既有的讓利比例套到新數量的正常價
                    current = it.final_unit_price if normal == it.system_unit_price else q(normal * it.final_unit_price / it.system_unit_price, "0.01")
                    price = concession_price(current, it.total_cost, extra_discount_pct)
                else:
                    price = concession_price(normal, it.total_cost, discount_pct, target_margin_pct)
            except ValueError as e:
                return {"error": str(e)}
        change = EditPreviewItem(item_id=item_id, qty=qty, unit_price=price)
        pv = orders.preview_edit(order_id, EditPreviewIn(items=[change]), db, user)
        new = next(r for r in pv["items"] if r["key"] == item_id)
        detail = {"order_id": o.id, "order_no": o.order_no, "item_id": item_id, "product_name": it.product.name,
                  "old_qty": it.qty, "new_qty": new["qty"], "old_unit_price": float(it.final_unit_price),
                  "normal_unit_price": new["system_unit_price"],
                  "new_unit_price": new["final_unit_price"], "new_line_total": new["line_total"],
                  "new_total_amount": pv["total_amount"],
                  "patch": {k: v for k, v in (("qty", qty), ("unit_price", float(price) if price else None)) if v is not None}}
        if "final_margin" in new:  # 經理、主管才有
            detail["new_margin_pct"] = _pct(new["final_margin"])
        _propose({"kind": "update", **detail})
        note = PENDING_NOTE
        if new["final_unit_price"] > float(it.final_unit_price):
            note += "注意:新單價比目前單價高,請明確提醒使用者。"
        return {**{k: v for k, v in detail.items() if k != "patch"}, "status": "待確認", "note": note}
    return _run("preview_item_change", tool_context, {"order_id": order_id, "item_id": item_id, "qty": qty, "unit_price": unit_price,
                                                       "discount_pct": discount_pct, "target_margin_pct": target_margin_pct,
                                                       "extra_discount_pct": extra_discount_pct}, fn)


def request_submit(order_id: int, tool_context: ToolContext) -> dict:
    """使用者表示客戶要買、要送審時使用:顯示「確認送審」卡片(待報價 → 待審核,會通知經理),由使用者按按鈕才會送審。"""
    def fn(db, user):
        o = orders.load_order(db, order_id, user)
        if o.status != "待報價":
            return {"error": "只有待報價的單據可送審"}
        detail = {"order_id": o.id, "order_no": o.order_no, "customer_name": o.customer.name, "total_amount": float(o.total_amount)}
        _propose({"kind": "submit", **detail})
        return {**detail, "status": "待確認", "note": PENDING_NOTE}
    return _run("request_submit", tool_context, {"order_id": order_id}, fn)


# AI 只有讀取與「產生待確認卡片」的工具,沒有任何會直接寫入資料庫的工具
TOOLS = [get_current_user, search_products, search_customers, get_today_prices, get_order, search_orders, order_stats,
         order_cost_summary, evaluate_price, preview_quote, preview_item_change, request_submit]
