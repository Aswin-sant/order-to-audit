"""
Recipe-based production with planned-vs-actual consumption.

Lifecycle
  start_run    : raw materials ISSUED from stock per the BOM (or the quantities
                 the supervisor actually issued).  Ledger: PRODUCTION_ISSUE
  complete_run : actual output + damaged pouches + cartons used are recorded.
                 Packaging is ISSUED, finished goods RECEIVED, variances and
                 costs computed.  Ledger: PRODUCTION_ISSUE / PRODUCTION_OUTPUT
  set_overheads: labour / power-gas / other can be added or corrected after the
                 run; cost per packet is recomputed.
"""
from datetime import date

from sqlalchemy import select

from ..models import Bom, Item, ItemType, MoveType, ProductionConsumption, ProductionRun
from .common import audit, dq, get_setting, next_number, r2, r3, r4
from .inventory import get_balance, issue, receive, revalue
from .units import convert


class ProductionError(Exception):
    pass


def tolerance(db):
    return dq(get_setting(db, "variance_tolerance_pct", "3"))


def variance_pct(actual, planned):
    planned = dq(planned)
    if planned == 0:
        return dq(0)
    return r2((dq(actual) - planned) / planned * 100)


def active_bom(db, product_id) -> Bom:
    bom = db.execute(select(Bom).where(Bom.product_id == product_id, Bom.is_active.is_(True))
                     .order_by(Bom.id.desc())).scalars().first()
    if bom is None:
        raise ProductionError("No active BOM for this product")
    return bom


def start_run(db, *, product_id, batches=1, issued=None, run_date=None, user_id=None, batch_no=None):
    """`issued` = {item_id: qty in the item's base unit}; defaults to the BOM standard."""
    product = db.get(Item, product_id)
    if product is None or product.item_type != ItemType.FINISHED:
        raise ProductionError("Choose a finished product")
    batches, issued, run_date = dq(batches), issued or {}, run_date or date.today()
    if batches <= 0:
        raise ProductionError("Batches must be positive")
    bom = active_bom(db, product_id)
    run = ProductionRun(run_no=next_number(db, "RUN", ProductionRun, ProductionRun.run_no),
                        product_id=product_id, bom_id=bom.id, batches=batches, run_date=run_date,
                        expected_output=r3(bom.batch_yield * batches), batch_no=batch_no,
                        tolerance_pct=tolerance(db), created_by=user_id)
    db.add(run)
    db.flush()
    for line in bom.lines:
        item = line.item
        planned = r3(convert(dq(line.qty_per_batch) * batches, line.unit, item.base_unit, item.carton_size))
        cons = ProductionConsumption(run_id=run.id, item_id=item.id, planned_qty=planned)
        db.add(cons)
        if item.item_type == ItemType.RAW:   # raw material is issued when the run starts
            qty = r3(issued.get(item.id, planned))
            mv = issue(db, item.id, qty, movement_type=MoveType.PRODUCTION_ISSUE,
                       source_type="production_run", source_id=run.id, source_ref=run.run_no,
                       user_id=user_id, movement_date=run_date, batch_no=batch_no)
            cons.actual_qty, cons.unit_cost = qty, mv.unit_cost
            cons.cost = r2(qty * dq(mv.unit_cost))
    audit(db, user_id, "START", "production_run", run.id, after={"run_no": run.run_no, "batches": batches})
    db.flush()
    return run


def complete_run(db, *, run_id, actual_output, damaged_units=0, packaging_used=None,
                 labour=0, power_gas=0, other=0, user_id=None, expiry_date=None):
    run = db.execute(select(ProductionRun).where(ProductionRun.id == run_id).with_for_update()).scalar_one_or_none()
    if run is None:
        raise ProductionError("Run not found")
    if run.status != "STARTED":
        raise ProductionError("This run is already completed")
    actual_output, damaged_units = r3(actual_output), r3(damaged_units)
    if actual_output <= 0:
        raise ProductionError("Actual output must be positive")
    packaging_used = packaging_used or {}
    tol = dq(run.tolerance_pct)
    bom_lines = {ln.item_id: ln for ln in run.bom.lines}

    for c in run.consumptions:
        if c.item.item_type != ItemType.RAW:   # packaging is consumed when output is known
            ln = bom_lines[c.item_id]
            qty = actual_output + damaged_units if ln.per_packet else r3(packaging_used.get(c.item_id, c.planned_qty))
            mv = issue(db, c.item_id, qty, movement_type=MoveType.PRODUCTION_ISSUE,
                       source_type="production_run", source_id=run.id, source_ref=run.run_no,
                       user_id=user_id, movement_date=run.run_date, batch_no=run.batch_no)
            c.actual_qty, c.unit_cost = qty, mv.unit_cost
            c.cost = r2(qty * dq(mv.unit_cost))
        c.variance_pct = variance_pct(c.actual_qty, c.planned_qty)
        c.flagged = abs(c.variance_pct) > tol          # "beyond" tolerance = strictly greater

    run.actual_output, run.damaged_units = actual_output, damaged_units
    run.yield_variance_pct = variance_pct(actual_output, run.expected_output)
    run.yield_flagged = abs(run.yield_variance_pct) > tol
    run.material_cost = r2(sum(dq(c.cost) for c in run.consumptions))

    # finished goods come into stock at material cost per good packet;
    # overheads are layered on by set_overheads (below)
    receive(db, run.product_id, actual_output, r4(dq(run.material_cost) / actual_output),
            movement_type=MoveType.PRODUCTION_OUTPUT, source_type="production_run",
            source_id=run.id, source_ref=run.run_no, user_id=user_id,
            movement_date=run.run_date, batch_no=run.batch_no, expiry_date=expiry_date)
    run.status = "COMPLETED"
    _apply_overheads(db, run, labour, power_gas, other, user_id)
    audit(db, user_id, "COMPLETE", "production_run", run.id,
          after={"output": actual_output, "yield_variance_pct": run.yield_variance_pct,
                 "cost_per_packet": run.cost_per_packet})
    db.flush()
    return run


def _apply_overheads(db, run, labour, power_gas, other, user_id):
    run.labour_cost, run.power_gas_cost, run.other_cost = r2(labour), r2(power_gas), r2(other)
    overhead = dq(run.labour_cost) + dq(run.power_gas_cost) + dq(run.other_cost)
    run.total_cost = r2(dq(run.material_cost) + overhead)
    out = dq(run.actual_output)
    run.cost_per_packet = r4(dq(run.total_cost) / out)
    new_pp = r4(overhead / out)
    delta_pp = new_pp - dq(run.overhead_pp_posted)
    if delta_pp != 0:
        # Raise/lower the value of finished goods still in stock. Only units that can
        # still belong to this run (min(balance, output)) get the adjustment; goods
        # already sold keep the cost they were dispatched at (documented limitation).
        bal, _ = get_balance(db, run.product_id)
        revalue(db, run.product_id, r2(delta_pp * min(bal, out)), source_type="production_run",
                source_id=run.id, source_ref=run.run_no, user_id=user_id, movement_date=run.run_date,
                note="Overheads absorbed")
        run.overhead_pp_posted = new_pp


def set_overheads(db, *, run_id, labour=0, power_gas=0, other=0, user_id=None):
    run = db.get(ProductionRun, run_id)
    if run is None or run.status != "COMPLETED":
        raise ProductionError("Overheads can be entered once the run is completed")
    before = {"labour": run.labour_cost, "power_gas": run.power_gas_cost, "other": run.other_cost,
              "cost_per_packet": run.cost_per_packet}
    _apply_overheads(db, run, labour, power_gas, other, user_id)
    audit(db, user_id, "UPDATE_OVERHEADS", "production_run", run.id, before=before,
          after={"labour": run.labour_cost, "power_gas": run.power_gas_cost, "other": run.other_cost,
                 "cost_per_packet": run.cost_per_packet})
    db.flush()
    return run
