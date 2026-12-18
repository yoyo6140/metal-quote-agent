import json
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..common.db import get_db
from ..common.deps import admin_only
from .model import PricingSetting
from .schema import SettingsIn
from .service import get_settings

router = APIRouter(prefix="/api/admin", tags=["admin-settings"], dependencies=[Depends(admin_only)])


@router.get("/settings")
def read_settings(db: Session = Depends(get_db)):
    s = get_settings(db)
    return {"alert_threshold": float(Decimal(s["alert_threshold"])),
            "discount_tiers": [[m, float(d)] for m, d in json.loads(s["discount_tiers"])]}


@router.put("/settings")
def put_settings(body: SettingsIn, db: Session = Depends(get_db)):
    if not body.discount_tiers or body.discount_tiers[0][0] != 1:
        raise HTTPException(422, "折扣級距第一列必須從 1 件開始")
    vals = {"alert_threshold": str(body.alert_threshold),
            "discount_tiers": json.dumps([[m, str(d)] for m, d in body.discount_tiers])}
    for k, v in vals.items():
        row = db.get(PricingSetting, k)
        if row:
            row.value = v
        else:
            db.add(PricingSetting(key=k, value=v))
    db.commit()
    return read_settings(db)
