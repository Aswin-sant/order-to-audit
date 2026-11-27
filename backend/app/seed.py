"""
Loads the PDF section-5 MASTER DATA so the benchmark can be re-run.

  python -m app.seed            # create tables + load data (if empty)
  python -m app.seed --reset    # drop everything first
"""
import sys
from datetime import date

from sqlalchemy import select

from .database import Base, SessionLocal, engine
from .models import (Bom, BomLine, Customer, Item, ItemType, MoveType, Setting, Supplier, User)
from .security import hash_password
from .services.inventory import receive

DEMO_PASSWORD = "Demo@123"
USERS = [("salesman_a", "Salesman A", "salesman"), ("salesman_b", "Salesman B", "salesman"),
         ("admin", "Factory Admin", "admin"), ("production", "Production Supervisor", "production"),
         ("accountant", "Accountant / Auditor", "accountant"), ("owner", "Owner", "owner")]

# code, name, type, base unit, carton_size, hsn, gst, selling price, reorder level, opening qty, opening rate
ITEMS = [
    ("RM-FLOUR", "Flour", "RAW", "kg", None, "1101", 0, None, 30, 100, 42),
    ("RM-OIL", "Cooking oil", "RAW", "l", None, "1512", 5, None, 10, 30, 140),
    ("RM-SPICE", "Salt and spice mix", "RAW", "kg", None, "0910", 5, None, 2, 5, 200),
    ("PK-POUCH200", "200 g pouch", "PACKAGING", "piece", None, "3923", 18, None, 100, 500, "2.50"),
    ("PK-CARTON20", "Carton (holds 20 packets)", "PACKAGING", "piece", None, "4819", 12, None, 10, 30, 15),
    # ASSUMPTION: PDF gives no value for the 50 opening packets -> valued at Rs 30/packet
    ("FG-MURUKKU200", "Murukku 200 g", "FINISHED", "packet", 20, "2106", 5, 50, 20, 50, 30),
]


def seed(db, month_start: date | None = None):
    month_start = month_start or date.today().replace(day=1)
    if db.scalar(select(User).limit(1)):
        return False
    db.add_all([Setting(key="variance_tolerance_pct", value="3"),
                Setting(key="company_name", value="Sri Murugan Snacks (Demo)"),
                Setting(key="company_gstin", value="33AAAAA0000A1Z5"),
                Setting(key="company_state", value="Tamil Nadu"),
                Setting(key="company_state_code", value="33"),
                Setting(key="company_address", value="Industrial Estate, Tiruchirappalli, Tamil Nadu"),
                Setting(key="financial_year_start_month", value="4")])
    for u, name, role in USERS:
        db.add(User(username=u, full_name=name, role=role, password_hash=hash_password(DEMO_PASSWORD)))
    db.add_all([
        Customer(name="Retailer A", customer_type="retailer", gstin="33BBBBB1111B1Z5",
                 state="Tamil Nadu", state_code="33", address="Main Bazaar, Tiruchirappalli", phone="9000000001"),
        Customer(name="Distributor B", customer_type="distributor", gstin="29CCCCC2222C1Z5",
                 state="Karnataka", state_code="29", address="Gandhi Nagar, Bengaluru", phone="9000000002"),
        Supplier(name="Sri Lakshmi Flour Mills", state="Tamil Nadu", gstin="33DDDDD3333D1Z5"),
        Supplier(name="Kaveri Oil & Spice Traders", state="Tamil Nadu", gstin="33EEEEE4444E1Z5"),
    ])
    items = {}
    for code, name, typ, unit, carton, hsn, gst, price, reorder, o_qty, o_rate in ITEMS:
        it = Item(code=code, name=name, item_type=typ, base_unit=unit, carton_size=carton,
                  hsn_code=hsn, gst_rate=gst, selling_price=price, reorder_level=reorder)
        db.add(it)
        db.flush()
        items[code] = it
        receive(db, it.id, o_qty, o_rate, movement_type=MoveType.OPENING, source_type="opening",
                source_ref="OPENING", movement_date=month_start, note="Opening balance")
    bom = Bom(product_id=items["FG-MURUKKU200"].id, name="Murukku 200 g (1 batch = 200 packets)", batch_yield=200)
    for code, qty, unit, per_packet in [("RM-FLOUR", 40, "kg", False), ("RM-OIL", 10, "l", False),
                                        ("RM-SPICE", "1.2", "kg", False),
                                        ("PK-POUCH200", 200, "piece", True),
                                        ("PK-CARTON20", 10, "piece", False)]:
        bom.lines.append(BomLine(item_id=items[code].id, qty_per_batch=qty, unit=unit, per_packet=per_packet))
    db.add(bom)
    db.commit()
    return True


if __name__ == "__main__":
    if "--reset" in sys.argv:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as session:
        print("Seed data loaded." if seed(session) else "Database already has data (use --reset to start over).")
    print(f"Demo password for every user: {DEMO_PASSWORD}")
