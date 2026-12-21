"""測試共用設定。

測試使用獨立的資料庫(原本的資料庫名稱加上 _test,例如 mqa_test),每次測試開始時
清空並重新寫入展示資料,不會動到開發用的資料庫。需要 PostgreSQL 已啟動(docker compose up -d)。
"""
import os

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

# 必須在 import app 之前改好 DATABASE_URL,app 讀設定時才會連到測試資料庫
_base = make_url(os.environ.get("DATABASE_URL", "postgresql+psycopg://mqa:mqa@localhost:5455/mqa"))
_test = _base.set(database=f"{_base.database}_test")
os.environ["DATABASE_URL"] = _test.render_as_string(hide_password=False)
# 測試用固定的長密鑰,不受本機 .env 影響(太短會有 InsecureKeyLengthWarning)
os.environ["JWT_SECRET"] = "pytest-only-secret-pytest-only-secret-0000"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


def _ensure_database() -> None:
    admin = create_engine(_base.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": _test.database})
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{_test.database}"'))
    admin.dispose()


@pytest.fixture(scope="session", autouse=True)
def fresh_db():
    """整個測試只建一次:清空測試資料庫並寫入固定的展示資料。"""
    _ensure_database()
    from app.common.db import Base, engine
    from app.seed import seed  # 會 import 所有資料表

    Base.metadata.drop_all(engine)
    seed()
    yield
    engine.dispose()


@pytest.fixture(scope="session")
def client():
    # 不用 with:不觸發 lifespan,避免啟動排程與連網抓價
    from app.main import app
    return TestClient(app)


@pytest.fixture(scope="session")
def login(client):
    """login("sales") → 帶好 Authorization 的 headers。"""
    cache: dict[str, dict] = {}

    def _login(username: str) -> dict:
        if username not in cache:
            r = client.post("/api/auth/login", json={"username": username, "password": "demo1234"})
            assert r.status_code == 200, r.text
            cache[username] = {"Authorization": f"Bearer {r.json()['token']}"}
        return cache[username]

    return _login
