import logging
from contextlib import asynccontextmanager
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from .auth import router as auth
from .chat import router as chat
from .common.clock import today_tw
from .common.config import settings
from .common.db import SessionLocal
from .customer import router as customer
from .order import router as order
from .overview import router as overview
from .price import router as price
from .price.model import MaterialPrice
from .price.service import refresh_prices
from .product import router as product
from .seed import seed
from .setting import router as setting
from .user import router as user

log = logging.getLogger("app")


def daily_refresh() -> None:
    """補齊今天缺少的價格(含鐵、鎢模擬價)。"""
    with SessionLocal() as db:
        for m in refresh_prices(db, today_tw()):
            log.info("price refresh: %s", m)


def scheduled_refresh() -> None:
    """排程:重抓金、銀、銅的當日價格,再補齊其他缺少的價格。"""
    with SessionLocal() as db:
        for m in refresh_prices(db, today_tw(), force=True, only_api=True):
            log.info("price refresh: %s", m)
    daily_refresh()


@asynccontextmanager
async def lifespan(_: FastAPI):
    seed()
    with SessionLocal() as db:
        no_today = db.scalars(select(MaterialPrice).where(MaterialPrice.price_date == today_tw()).limit(1)).first() is None
    if no_today:  # 今天還沒有價格就先抓一次,報價才有最新價格可用
        daily_refresh()
    sched = BackgroundScheduler(timezone=ZoneInfo(settings.timezone))
    sched.add_job(scheduled_refresh, "cron", hour="9,12,17", minute=0, id="price_refresh")  # 每日 9 點、12 點、17 點
    sched.start()
    yield
    sched.shutdown(wait=False)


app = FastAPI(title="Metal Quote Agent", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
                   allow_methods=["*"], allow_headers=["*"])
for r in (auth.router, user.router, customer.router, product.router, product.admin_router, price.router, price.admin_router,
          setting.router, order.router, overview.router, chat.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    return {"ok": True}
