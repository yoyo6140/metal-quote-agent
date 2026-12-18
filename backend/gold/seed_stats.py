"""展示資料統計與 gold test。

統計目前資料庫的使用者、客戶、商品、各狀態訂單、原物料用量等數字(只讀,不改資料),
再與 gold/seed_gold.json(標準答案)比對。數字只取決於 seed_data.py 的固定內容,
與執行日期、即時金屬價格無關。

用法(在 backend 目錄、已啟用虛擬環境):
    python -m gold.seed_stats            # 比對,不一致時列出差異並以代碼 1 結束
    python -m gold.seed_stats --show     # 只印出目前的統計
    python -m gold.seed_stats --write    # 以目前統計覆寫 seed_gold.json(確定內容改動是預期時才用)
測試空資料庫的完整流程:設定 DATABASE_URL 指向全新的資料庫 → python -m app.seed → python -m gold.seed_stats
"""
import json
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

from app.common.db import SessionLocal
from app.customer.model import Customer
from app.order.model import Order, OrderStatusLog
from app.price.model import Material
from app.product.model import Product
from app.user.model import User

GOLD = Path(__file__).with_name("seed_gold.json")
D = Decimal


def fmt(x: Decimal, places: str = "0.01") -> str:
    return str(x.quantize(D(places)))


def collect() -> dict:
    with SessionLocal() as db:
        users = list(db.scalars(select(User)))
        orders = list(db.scalars(select(Order)))
        sales = {u.id: u.username for u in users}
        by_status: dict[str, dict] = defaultdict(lambda: {"orders": 0, "amount": D(0)})
        by_sales: dict[str, int] = defaultdict(int)
        usage: dict[str, Decimal] = defaultdict(D)
        total_cost = total_qty = D(0)
        items = 0
        for o in orders:
            by_status[o.status]["orders"] += 1
            by_status[o.status]["amount"] += o.total_amount
            by_sales[sales[o.sales_id]] += 1
            for it in o.items:
                items += 1
                total_qty += it.qty
                total_cost += it.total_cost * it.qty
                for m in it.price_snapshot["materials"]:  # 原物料用量:公克 × 數量,不含損耗
                    usage[m["code"]] += D(m["grams"]) * it.qty
        logs: dict[str, int] = defaultdict(int)
        for lg in db.scalars(select(OrderStatusLog)):
            logs[lg.to_status] += 1
        amount = sum((s["amount"] for s in by_status.values()), D(0))
        return {
            "users": {"total": len(users), "by_role": dict(sorted(_count(u.role for u in users).items())),
                      "active": sum(u.is_active for u in users)},
            "customers": {"total": db.query(Customer).count(), "with_email": db.query(Customer).filter(Customer.email.is_not(None)).count()},
            "products": {"total": db.query(Product).count(), "active": db.query(Product).filter(Product.is_active.is_(True)).count()},
            "materials": db.query(Material).count(),
            "orders": {
                "total": len(orders), "total_amount": fmt(amount, "1"),
                "by_status": {k: {"orders": v["orders"], "amount": fmt(v["amount"], "1")} for k, v in sorted(by_status.items())},
                "by_sales": dict(sorted(by_sales.items())),
                "items": items, "total_qty": int(total_qty), "total_cost": fmt(total_cost),
                "material_usage_g": {k: fmt(v) for k, v in sorted(usage.items())},
                "ai_created": sum(o.source == "ai" for o in orders),
            },
            "status_logs": {"total": sum(logs.values()), "by_to_status": dict(sorted(logs.items()))},
        }


def _count(values) -> dict:
    out: dict = defaultdict(int)
    for v in values:
        out[v] += 1
    return out


def diff(a, b, path="") -> list[str]:
    if isinstance(a, dict) and isinstance(b, dict):
        out: list[str] = []
        for k in sorted(set(a) | set(b)):
            out += diff(a.get(k, "<缺少>"), b.get(k, "<缺少>"), f"{path}/{k}")
        return out
    return [] if a == b else [f"{path or '/'}: 標準答案 {a!r},目前 {b!r}"]


def main() -> int:
    stats = collect()
    if "--show" in sys.argv:
        print(json.dumps(stats, ensure_ascii=False, indent=2))
        return 0
    if "--write" in sys.argv:
        GOLD.write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"已寫入 {GOLD}")
        return 0
    gold = json.loads(GOLD.read_text(encoding="utf-8"))
    problems = diff(gold, stats)
    if problems:
        print("gold test 失敗,有 %d 處不一致:" % len(problems))
        print("\n".join(problems))
        return 1
    print("gold test 通過:統計資料與標準答案一致")
    return 0


if __name__ == "__main__":
    sys.exit(main())
