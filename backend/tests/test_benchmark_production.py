"""
PDF section 5, steps 1-3 and 8 (the production loop) with the expected results.
The sales steps (4-7) are added in Stage 2.
"""
from decimal import Decimal as D

import pytest

from app.models import MoveType, StockMovement
from app.services import costing, inventory, production, purchasing


def bal(db, items, code):
    return inventory.get_balance(db, items[code].id)[0]


def test_opening_stock_matches_pdf(db, items):
    assert bal(db, items, "RM-FLOUR") == D(100)
    assert bal(db, items, "RM-OIL") == D(30)
    assert bal(db, items, "RM-SPICE") == D(5)
    assert bal(db, items, "PK-POUCH200") == D(500)
    assert bal(db, items, "PK-CARTON20") == D(30)
    assert bal(db, items, "FG-MURUKKU200") == D(50)


def run_benchmark_production(db, items, users):
    admin, prod = users["admin"].id, users["production"].id
    supplier_id = 1
    # Step 1: purchase 60 kg flour @ Rs 45
    purchasing.create_purchase(db, supplier_id=supplier_id, user_id=prod, bill_no="B-1",
                               lines=[{"item_id": items["RM-FLOUR"].id, "qty": 60, "unit": "kg", "rate": 45}])
    # Step 2: issue 40 kg flour, 10.5 L oil, 1.2 kg spice
    run = production.start_run(db, product_id=items["FG-MURUKKU200"].id, batches=1, user_id=prod,
                               issued={items["RM-FLOUR"].id: 40, items["RM-OIL"].id: D("10.5"),
                                       items["RM-SPICE"].id: D("1.2")})
    # Step 3: 188 good packets, 6 pouches damaged, 9 cartons used
    production.complete_run(db, run_id=run.id, actual_output=188, damaged_units=6,
                            packaging_used={items["PK-CARTON20"].id: 9}, user_id=prod)
    return run


def test_production_loop_matches_pdf(db, items, users):
    run = run_benchmark_production(db, items, users)
    assert bal(db, items, "RM-FLOUR") == D(120)           # 100 + 60 - 40
    assert bal(db, items, "RM-OIL") == D("19.5")
    assert bal(db, items, "RM-SPICE") == D("3.8")
    assert bal(db, items, "PK-POUCH200") == D(306)        # 500 - 188 - 6
    assert bal(db, items, "PK-CARTON20") == D(21)
    assert bal(db, items, "FG-MURUKKU200") == D(238)      # 50 + 188
    assert run.expected_output == D(200) and run.actual_output == D(188)
    assert run.yield_variance_pct == D("-6.00") and run.yield_flagged
    by_item = {c.item.code: c for c in run.consumptions}
    assert by_item["RM-OIL"].variance_pct == D("5.00") and by_item["RM-OIL"].flagged
    assert not by_item["RM-FLOUR"].flagged
    # pouches: 194 used vs 200 planned = exactly -3.00% -> NOT beyond the 3% tolerance
    assert by_item["PK-POUCH200"].variance_pct == D("-3.00") and not by_item["PK-POUCH200"].flagged


def test_every_item_ledger_reconciles(db, items, users):
    run_benchmark_production(db, items, users)
    assert all(inventory.verify_ledger(db, i.id) for i in items.values())


def test_every_movement_has_a_source_document(db, items, users):
    run_benchmark_production(db, items, users)
    rows = db.query(StockMovement).all()
    assert rows and all(r.source_type and r.source_ref for r in rows)


def test_cost_per_packet_weighted_average(db, items, users):
    run = run_benchmark_production(db, items, users)
    # overheads are added afterwards (step 8)
    production.set_overheads(db, run_id=run.id, labour=1200, power_gas=600, user_id=users["admin"].id)
    c = costing.run_costing(db, run.id)
    flour = next(m for m in c["materials"] if m["item"] == "Flour")
    assert flour["unit_cost"] == D("43.1250")             # (100*42 + 60*45) / 160
    assert c["material_cost"] == D("4055.00")             # 1725 + 1470 + 240 + 485 + 135
    assert c["overhead_total"] == D("1800.00")
    assert c["total_cost"] == D("5855.00")
    assert c["cost_per_packet_display"] == D("31.14")     # 5855 / 188
    assert c["margin_per_packet"] == D("18.86") and c["margin_pct"] == D("37.71")


def test_insufficient_stock_is_refused(db, items):
    with pytest.raises(inventory.InsufficientStock) as e:
        inventory.issue(db, items["RM-FLOUR"].id, 101, movement_type=MoveType.PRODUCTION_ISSUE,
                        source_type="test", source_ref="T")
    assert e.value.shortage == D(1)


def test_period_summary_equation(db, items, users):
    from datetime import date
    run_benchmark_production(db, items, users)
    today = date.today()
    s = inventory.item_summary(db, items["RM-FLOUR"].id, today.replace(day=1), today)
    assert s == {"opening": D("100.000"), "receipts": D("60.000"), "issues": D("40.000"),
                 "adjustments": D("0.000"), "closing": D("120.000")}
