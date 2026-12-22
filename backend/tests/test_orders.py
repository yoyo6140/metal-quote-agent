"""單據權限與流程:業務只看得到自己的單、看不到成本;待報價可取消。"""
import pytest


def all_orders(client, headers) -> list[dict]:
    r = client.get("/api/orders", params={"page_size": 100}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["items"]


def new_quote(client, headers) -> dict:
    customer = client.get("/api/customers/options", headers=headers).json()[0]
    product = client.get("/api/products", params={"q": "支架"}, headers=headers).json()[0]
    r = client.post("/api/orders", json={"customer_id": customer["id"], "items": [{"product_id": product["id"], "qty": 100}]},
                    headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_sales_only_sees_own_orders(client, login):
    mine = all_orders(client, login("sales"))
    everyone = all_orders(client, login("manager"))
    assert mine and {o["sales_name"] for o in mine} == {"林業務"}
    assert len(everyone) > len(mine)


def test_sales_cannot_open_others_order(client, login):
    other = next(o for o in all_orders(client, login("manager")) if o["sales_name"] != "林業務")
    assert client.get(f"/api/orders/{other['id']}", headers=login("sales")).status_code == 404


def test_cost_and_margin_hidden_from_sales(client, login):
    oid = all_orders(client, login("sales"))[0]["id"]
    sales_view = client.get(f"/api/orders/{oid}", headers=login("sales")).json()
    manager_view = client.get(f"/api/orders/{oid}", headers=login("manager")).json()
    assert "total_cost" not in sales_view and "total_margin" not in sales_view
    assert all("total_cost" not in i for i in sales_view["items"])
    assert "total_cost" in manager_view and "total_margin" in manager_view


def test_sales_cannot_approve(client, login):
    pending = next(o for o in all_orders(client, login("sales")) if o["status"] == "待審核")
    assert client.post(f"/api/orders/{pending['id']}/approve", headers=login("sales")).status_code == 403


def test_cancel_quote(client, login):
    sales = login("sales")
    o = new_quote(client, sales)
    assert o["status"] == "待報價"
    r = client.post(f"/api/orders/{o['id']}/cancel", headers=sales)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "已取消"
    assert r.json()["logs"][-1]["to_status"] == "已取消"  # 回傳的紀錄要包含這次取消
    assert client.post(f"/api/orders/{o['id']}/cancel", headers=sales).status_code == 409  # 已取消不能再取消


def test_cannot_cancel_others_or_submitted(client, login):
    other = next(o for o in all_orders(client, login("manager")) if o["sales_name"] != "林業務" and o["status"] == "待報價")
    assert client.post(f"/api/orders/{other['id']}/cancel", headers=login("sales")).status_code == 404
    submitted = next(o for o in all_orders(client, login("sales")) if o["status"] == "待審核")
    assert client.post(f"/api/orders/{submitted['id']}/cancel", headers=login("sales")).status_code == 409


def test_delete_pending_order(client, login):
    sales = login("sales")
    o = new_quote(client, sales)
    assert client.delete(f"/api/orders/{o['id']}", headers=sales).status_code == 409  # 待報價不能刪
    assert client.post(f"/api/orders/{o['id']}/submit", headers=sales).status_code == 200
    assert client.delete(f"/api/orders/{o['id']}", headers=login("manager")).status_code == 200
    assert client.get(f"/api/orders/{o['id']}", headers=sales).status_code == 404


def test_cannot_delete_others_or_approved(client, login):
    other = next(o for o in all_orders(client, login("manager")) if o["sales_name"] != "林業務" and o["status"] == "待審核")
    assert client.delete(f"/api/orders/{other['id']}", headers=login("sales")).status_code == 404
    approved = next(o for o in all_orders(client, login("manager")) if o["status"] == "已下單")
    assert client.delete(f"/api/orders/{approved['id']}", headers=login("manager")).status_code == 409


def test_concession_preview(client, login):
    """讓利:折扣 % 所有角色可用;目標毛利率限經理、主管(業務 403)。建議單價維持正常價。"""
    product = client.get("/api/products", params={"q": "支架"}, headers=login("sales")).json()[0]
    pid = product["id"]

    def preview(who, **extra):
        return client.post("/api/orders/preview", json={"items": [{"product_id": pid, "qty": 100, **extra}]}, headers=login(who))

    normal = preview("sales").json()["items"][0]
    off = preview("sales", discount_pct=5).json()["items"][0]
    assert off["system_unit_price"] == normal["final_unit_price"]
    assert off["final_unit_price"] == round(normal["final_unit_price"] * 0.95, 2)
    assert preview("sales", target_margin_pct=10).status_code == 403
    m = preview("manager", target_margin_pct=10).json()["items"][0]
    assert abs(m["final_margin"] - 0.10) < 0.001


def read_xlsx(content: bytes) -> dict[str, list[tuple]]:
    from io import BytesIO

    from openpyxl import load_workbook
    wb = load_workbook(BytesIO(content))
    return {ws.title: list(ws.iter_rows(values_only=True)) for ws in wb.worksheets}


def test_export_excel_follows_role(client, login):
    everyone = all_orders(client, login("manager"))
    mine = {o["order_no"] for o in all_orders(client, login("sales"))}
    ids = [o["id"] for o in everyone[:6]]  # 混合自己和別人的單

    r = client.post("/api/orders/export", json={"ids": ids}, headers=login("sales"))
    assert r.status_code == 200, r.text
    assert "filename*=UTF-8''" in r.headers["content-disposition"]
    sheets = read_xlsx(r.content)
    head, *rows = sheets["單據"]
    assert "總成本" not in head and "毛利率" not in head  # 業務沒有成本毛利
    assert "成本/件" not in sheets["明細"][0]
    assert rows and {row[0] for row in rows} <= mine  # 別人的單被濾掉

    sheets = read_xlsx(client.post("/api/orders/export", json={"ids": ids}, headers=login("manager")).content)
    head, *rows = sheets["單據"]
    assert "總成本" in head and "毛利率" in head and len(rows) == len(ids)


@pytest.mark.parametrize("keyword, expected", [
    ("鍍銀連接器端子", ["鍍銀連接器端子"]), ("純鎢電極棒", ["純鎢電極棒"]), ("銀合金電接點片", ["銀合金電接點片"]),
    ("鍍銀端子", ["鍍銀連接器端子"]), ("端子", ["鍍金連接器端子", "鍍銀連接器端子"]), ("支架500", ["鐵製固定支架"])])
def test_product_search(client, login, keyword, expected):
    r = client.get("/api/products", params={"q": keyword}, headers=login("sales")).json()
    assert [p["name"] for p in r] == expected


def test_customer_mail_has_no_internal_info(client, login, monkeypatch):
    sent = []
    monkeypatch.setattr("app.order.notify.send_email", lambda to, subject, body: sent.append((to, subject + body)) or True)
    sales, manager = login("sales"), login("manager")
    customer = next(c for c in client.get("/api/customers/options", headers=sales).json() if c["email"])
    pid = client.get("/api/products", params={"q": "支架"}, headers=sales).json()[0]["id"]
    oid = client.post("/api/orders", json={"customer_id": customer["id"], "notify_customer": True,
                                           "items": [{"product_id": pid, "qty": 5}]}, headers=sales).json()["id"]
    client.post(f"/api/orders/{oid}/submit", headers=sales)
    client.post(f"/api/orders/{oid}/approve", headers=manager)
    r = client.patch(f"/api/orders/{oid}/status", json={"status": "生產中", "note": "內部備註"}, headers=manager)
    assert r.status_code == 200, r.text
    to_customer = [(to, text) for to, text in sent if customer["email"] in to]
    assert len(to_customer) == 2 and all(to == [customer["email"]] for to, _ in to_customer)  # 核可、生產中各一封,不含同事信箱
    assert all("內部備註" not in text and "王經理" not in text for _, text in to_customer)
    assert any("內部備註" in text for to, text in sent if customer["email"] not in to)


def test_approve_blocked_when_amount_changed(client, login):
    sales, manager = login("sales"), login("manager")
    o = new_quote(client, sales)
    client.post(f"/api/orders/{o['id']}/submit", headers=sales)
    seen = client.get(f"/api/orders/{o['id']}", headers=manager).json()["total_amount"]
    now = client.patch(f"/api/orders/{o['id']}/items/{o['items'][0]['id']}", json={"unit_price": 20}, headers=sales).json()["total_amount"]
    r = client.post(f"/api/orders/{o['id']}/approve", json={"expected_total": seen}, headers=manager)
    assert r.status_code == 409 and "金額已被修改" in r.json()["detail"]
    assert client.get(f"/api/orders/{o['id']}", headers=manager).json()["status"] == "待審核"
    r = client.post(f"/api/orders/{o['id']}/approve", json={"expected_total": now}, headers=manager)
    assert r.status_code == 200 and r.json()["status"] == "已下單"


def test_absurdly_low_price_rejected(client, login):
    sales = login("sales")
    o = client.post("/api/orders", json={"customer_id": 1, "items": [{"product_id": 2, "qty": 10}]}, headers=sales).json()  # 鎢銅電極,成本約 141
    url = f"/api/orders/{o['id']}/items/{o['items'][0]['id']}"
    r = client.patch(url, json={"unit_price": 1}, headers=sales)
    assert r.status_code == 409 and "過低" in r.json()["detail"]
    assert client.patch(url, json={"unit_price": 0.001}, headers=sales).status_code == 409
    assert client.patch(url, json={"unit_price": 100}, headers=sales).status_code == 200  # 虧本但合理範圍,仍可由經理判斷


def test_export_nothing_visible(client, login):
    other = next(o for o in all_orders(client, login("manager")) if o["sales_name"] != "林業務")
    assert client.post("/api/orders/export", json={"ids": [other["id"]]}, headers=login("sales")).status_code == 404
