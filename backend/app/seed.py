"""建立資料表與展示資料(可重複執行,已存在就略過)。"""
from decimal import Decimal as D

from sqlalchemy import select

from .common.db import Base, SessionLocal, engine
from .common.security import hash_password
from .customer.model import Customer
from .order import model as _order_model  # noqa: F401  確保所有資料表都已註冊,create_all 才會建立
from .overview import model as _overview_model  # noqa: F401
from .price.model import Material
from .price.service import SEED_MATERIALS
from .product.model import Product, ProductAlias, ProductMaterial
from .setting import model as _setting_model  # noqa: F401
from .user.model import User

# (名稱, 1 件各金屬用幾公克, 損耗率, 加工費/件, 基準毛利率, 別名)
PRODUCTS = [
    ("銀銅電接點", {"AG": "1.4", "CU": "0.6"}, "0.05", "3", "0.25", ["接點", "觸點", "銀接點"]),
    ("鎢銅電極", {"W": "37.5", "CU": "12.5"}, "0.08", "80", "0.30", ["電極", "鎢銅"]),
    ("鍍金連接器端子", {"CU": "0.995", "AU": "0.005"}, "0.03", "1.5", "0.35", ["端子", "金端子", "連接器"]),
    ("鐵製固定支架", {"FE": "200"}, "0.10", "15", "0.20", ["支架", "鐵架"]),
    ("高速鋼鑽頭", {"FE": "24.6", "W": "5.4"}, "0.12", "40", "0.30", ["鑽頭", "鋼鑽頭"]),
]
USERS = [
    ("系統主管", "admin", "admin@demo.com", "admin"),
    ("王經理", "manager", "manager@demo.com", "manager"),
    ("林業務", "sales", "sales@demo.com", "sales"),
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
            for name, grams, loss, fee, margin, aliases in PRODUCTS:
                p = Product(name=name, loss_rate=D(loss), processing_fee=D(fee), base_margin=D(margin))
                p.materials = [ProductMaterial(material_id=mats[c].id, grams=D(g)) for c, g in grams.items()]
                p.aliases = [ProductAlias(alias=a) for a in aliases]
                db.add(p)
        if not db.scalars(select(User)).first():
            db.add_all(User(name=n, username=u, email=e, role=r, password_hash=hash_password(DEMO_PASSWORD)) for n, u, e, r in USERS)
        if not db.scalars(select(Customer)).first():
            db.add_all([Customer(name="宏達電子股份有限公司", email="buyer@hongda.example", phone="02-1234-5678"),
                        Customer(name="精工機械有限公司", phone="04-2345-6789")])
        db.commit()


if __name__ == "__main__":
    seed()
    print("seed done")
