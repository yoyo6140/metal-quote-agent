import json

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
    return {"discount_tiers": [[m, float(d)] for m, d in json.loads(s["discount_tiers"])]}


@router.put("/settings")
def put_settings(body: SettingsIn, db: Session = Depends(get_db)):
    if not body.discount_tiers or body.discount_tiers[0][0] != 1:
        raise HTTPException(422, "折扣級距第一列必須從 1 件開始")
    value = json.dumps([[m, str(d)] for m, d in body.discount_tiers])
    row = db.get(PricingSetting, "discount_tiers")
    if row:
        row.value = value
    else:
        db.add(PricingSetting(key="discount_tiers", value=value))
    db.commit()
    return read_settings(db)
