import logging
from contextlib import asynccontextmanager
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from .config import settings
from .db import SessionLocal
from .models import MaterialPrice
from .routers import admin, auth, customers, orders, overview, prices, products, users
from .seed import seed
from .services.clock import today_tw
from .services.prices import refresh_prices

log = logging.getLogger("app")


def daily_refresh() -> None:
    with SessionLocal() as db:
        for m in refresh_prices(db, today_tw()):
            log.info("price refresh: %s", m)


@asynccontextmanager
async def lifespan(_: FastAPI):
    seed()
    with SessionLocal() as db:
        empty = db.scalars(select(MaterialPrice).limit(1)).first() is None
    if empty:  # 首次啟動先抓一次,報價才有價格可用
        daily_refresh()
    sched = BackgroundScheduler(timezone=ZoneInfo(settings.timezone))
    sched.add_job(daily_refresh, "cron", hour=9, minute=0, id="daily_refresh")
    sched.start()
    yield
    sched.shutdown(wait=False)


app = FastAPI(title="Metal Quote Agent", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
                   allow_methods=["*"], allow_headers=["*"])
for r in (auth, products, customers, orders, overview, prices, admin, users):
    app.include_router(r.router)


@app.get("/api/health")
def health():
    return {"ok": True}
