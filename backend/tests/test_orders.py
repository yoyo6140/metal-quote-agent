"""單據權限與流程:業務只看得到自己的單、看不到成本;待報價可取消。"""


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
