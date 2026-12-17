"""建立資料表與展示資料(可重複執行,已存在就略過)。"""
from decimal import Decimal as D

from sqlalchemy import select

from .db import Base, SessionLocal, engine
from .models import Customer, Material, Product, ProductAlias, ProductMaterial, User
from .security import hash_password
from .services.prices import SEED_MATERIALS

PRODUCTS = [
    ("銀銅電接點", "2", {"AG": "0.70", "CU": "0.30"}, "0.05", "3", "0.25", ["接點", "觸點", "銀接點"]),
    ("鎢銅電極", "50", {"W": "0.75", "CU": "0.25"}, "0.08", "80", "0.30", ["電極", "鎢銅"]),
    ("鍍金連接器端子", "1", {"CU": "0.995", "AU": "0.005"}, "0.03", "1.5", "0.35", ["端子", "金端子", "連接器"]),
    ("鐵製固定支架", "200", {"FE": "1"}, "0.10", "15", "0.20", ["支架", "鐵架"]),
    ("高速鋼鑽頭", "30", {"FE": "0.82", "W": "0.18"}, "0.12", "40", "0.30", ["鑽頭", "鋼鑽頭"]),
]
USERS = [
    ("系統主管", "admin@demo.com", "admin"),
    ("王經理", "manager@demo.com", "manager"),
    ("林業務", "sales@demo.com", "sales"),
]
DEMO_PASSWORD = "demo1234"


def seed() -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if not db.scalars(select(Material)).first():
            db.add_all(Material(code=c, name=n, source_type=s) for c, n, s in SEED_MATERIALS)
            db.flush()
        mats = {m.code: m for m in db.scalars(select(Material))}
        if not db.scalars(select(Product)).first():
            for name, w, ratios, loss, fee, margin, aliases in PRODUCTS:
                p = Product(name=name, unit_weight_g=D(w), loss_rate=D(loss), processing_fee=D(fee), base_margin=D(margin))
                p.materials = [ProductMaterial(material_id=mats[c].id, ratio=D(r)) for c, r in ratios.items()]
                p.aliases = [ProductAlias(alias=a) for a in aliases]
                db.add(p)
        if not db.scalars(select(User)).first():
            db.add_all(User(name=n, email=e, role=r, password_hash=hash_password(DEMO_PASSWORD)) for n, e, r in USERS)
        if not db.scalars(select(Customer)).first():
            db.add_all([Customer(name="宏達電子股份有限公司", email="buyer@hongda.example", phone="02-1234-5678"),
                        Customer(name="精工機械有限公司", phone="04-2345-6789")])
        db.commit()


if __name__ == "__main__":
    seed()
    print("seed done")
