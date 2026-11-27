"""
Stock ledger engine.

Rules
 1. Stock is ONLY changed by posting a row in `stock_movements`.
 2. Every row records its source document (type, id, reference).
 3. Valuation = perpetual WEIGHTED AVERAGE: a receipt re-averages the cost,
    an issue is valued at the current average.
 4. Negative stock is refused (InsufficientStock) unless explicitly allowed.
"""
from datetime import date
from decimal import Decimal

from sqlalchemy import and_, func, or_, select

from ..models import Item, MoveType, StockMovement
from .common import dq, r3, r4

ZERO = Decimal("0")


class InsufficientStock(Exception):
    def __init__(self, item: Item, available, required):
        self.item_id, self.item_name = item.id, item.name
        self.available, self.required = dq(available), dq(required)
        self.shortage = self.required - self.available
        super().__init__(f"Insufficient stock of {item.name}: available {self.available}, "
                         f"required {self.required}, short by {self.shortage}")


def _lock_item(db, item_id: int) -> Item:
    # FOR UPDATE on PostgreSQL stops two users posting to the same item at once.
    item = db.execute(select(Item).where(Item.id == item_id).with_for_update()).scalar_one_or_none()
    if item is None:
        raise ValueError(f"Item {item_id} not found")
    return item


def get_balance(db, item_id: int) -> tuple[Decimal, Decimal]:
    """(quantity, average cost) after the latest ledger row."""
    last = db.execute(select(StockMovement).where(StockMovement.item_id == item_id)
                      .order_by(StockMovement.id.desc()).limit(1)).scalar_one_or_none()
    if last is None:
        return ZERO, ZERO
    return dq(last.balance_qty), dq(last.avg_cost_after)


def _add(db, item, **kw) -> StockMovement:
    mv = StockMovement(item_id=item.id, **kw)
    db.add(mv)
    db.flush()
    return mv


def receive(db, item_id, qty, unit_cost, *, movement_type, source_type, source_id=None,
            source_ref=None, user_id=None, movement_date=None, batch_no=None,
            expiry_date=None, note=None) -> StockMovement:
    item = _lock_item(db, item_id)
    qty, unit_cost = r3(qty), r4(unit_cost)
    if qty <= 0:
        raise ValueError("Receipt quantity must be positive")
    bal, avg = get_balance(db, item_id)
    new_bal = bal + qty
    new_avg = r4((bal * avg + qty * unit_cost) / new_bal) if bal > 0 else unit_cost
    return _add(db, item, movement_date=movement_date or date.today(), movement_type=movement_type,
                qty_in=qty, qty_out=ZERO, unit_cost=unit_cost, balance_qty=new_bal,
                avg_cost_after=new_avg, source_type=source_type, source_id=source_id,
                source_ref=source_ref, batch_no=batch_no, expiry_date=expiry_date,
                note=note, created_by=user_id)


def issue(db, item_id, qty, *, movement_type, source_type, source_id=None, source_ref=None,
          user_id=None, movement_date=None, batch_no=None, note=None,
          allow_negative=False) -> StockMovement:
    item = _lock_item(db, item_id)
    qty = r3(qty)
    if qty <= 0:
        raise ValueError("Issue quantity must be positive")
    bal, avg = get_balance(db, item_id)
    if qty > bal and not allow_negative:
        raise InsufficientStock(item, bal, qty)
    return _add(db, item, movement_date=movement_date or date.today(), movement_type=movement_type,
                qty_in=ZERO, qty_out=qty, unit_cost=avg, balance_qty=bal - qty,
                avg_cost_after=avg, source_type=source_type, source_id=source_id,
                source_ref=source_ref, batch_no=batch_no, note=note, created_by=user_id)


def adjust(db, item_id, delta, *, reason, user_id=None, movement_date=None) -> StockMovement:
    """Manual stock correction (+ or -). Always needs a reason."""
    delta = r3(delta)
    if delta == 0:
        raise ValueError("Adjustment cannot be zero")
    _, avg = get_balance(db, item_id)
    if delta > 0:
        return receive(db, item_id, delta, avg, movement_type=MoveType.ADJUSTMENT,
                       source_type="adjustment", user_id=user_id,
                       movement_date=movement_date, note=reason)
    return issue(db, item_id, -delta, movement_type=MoveType.ADJUSTMENT,
                 source_type="adjustment", user_id=user_id, movement_date=movement_date, note=reason)


def revalue(db, item_id, value_delta, *, source_type, source_id=None, source_ref=None,
            user_id=None, movement_date=None, note=None):
    """Change stock VALUE only (qty unchanged), e.g. when overheads are added later."""
    item = _lock_item(db, item_id)
    bal, avg = get_balance(db, item_id)
    if bal <= 0:
        return None
    new_avg = r4((bal * avg + dq(value_delta)) / bal)
    return _add(db, item, movement_date=movement_date or date.today(),
                movement_type=MoveType.COST_ADJUSTMENT, qty_in=ZERO, qty_out=ZERO,
                unit_cost=new_avg, balance_qty=bal, avg_cost_after=new_avg,
                source_type=source_type, source_id=source_id, source_ref=source_ref,
                note=note, created_by=user_id)


# ------------------------------------------------------------------ reconciliation
def verify_ledger(db, item_id: int) -> bool:
    """Balance stored on the last row must equal SUM(in) - SUM(out)."""
    s_in, s_out = db.execute(select(func.coalesce(func.sum(StockMovement.qty_in), 0),
                                    func.coalesce(func.sum(StockMovement.qty_out), 0))
                             .where(StockMovement.item_id == item_id)).one()
    return r3(dq(s_in) - dq(s_out)) == r3(get_balance(db, item_id)[0])


def item_summary(db, item_id: int, start: date, end: date) -> dict:
    """opening + receipts - issues +/- adjustments = closing (PDF section 4.4)."""
    def total(col, *conds):
        return dq(db.scalar(select(func.coalesce(func.sum(col), 0)).where(
            StockMovement.item_id == item_id, *conds)) or 0)

    # OPENING rows dated on the first day belong to the opening balance, not to receipts
    before = or_(StockMovement.movement_date < start,
                 and_(StockMovement.movement_type == MoveType.OPENING, StockMovement.movement_date <= start))
    inside = (~before, StockMovement.movement_date <= end)
    adj = StockMovement.movement_type == MoveType.ADJUSTMENT
    opening = total(StockMovement.qty_in, before) - total(StockMovement.qty_out, before)
    receipts = total(StockMovement.qty_in, *inside, ~adj)
    issues = total(StockMovement.qty_out, *inside, ~adj)
    adjustments = total(StockMovement.qty_in, *inside, adj) - total(StockMovement.qty_out, *inside, adj)
    return {"opening": r3(opening), "receipts": r3(receipts), "issues": r3(issues),
            "adjustments": r3(adjustments), "closing": r3(opening + receipts - issues + adjustments)}
