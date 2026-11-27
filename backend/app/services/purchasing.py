"""Purchases: save the bill, then post each line into the stock ledger."""
from datetime import date

from sqlalchemy import select

from ..models import Item, MoveType, Purchase, PurchaseLine, Supplier
from .common import audit, dq, next_number, r2, r3, r4
from .inventory import receive
from .units import convert


def create_purchase(db, *, supplier_id, lines, purchase_date=None, bill_no=None, user_id=None):
    """lines = [{"item_id", "qty", "unit", "rate", "gst_rate"(optional)}]  rate is per entered unit, before GST."""
    if not lines:
        raise ValueError("A purchase needs at least one line")
    if db.get(Supplier, supplier_id) is None:
        raise ValueError("Supplier not found")
    purchase_date = purchase_date or date.today()
    p = Purchase(purchase_no=next_number(db, "PUR", Purchase, Purchase.purchase_no),
                 supplier_id=supplier_id, bill_no=bill_no, purchase_date=purchase_date,
                 created_by=user_id)
    db.add(p)
    db.flush()
    taxable_total = gst_total = 0
    for ln in lines:
        item = db.get(Item, ln["item_id"])
        if item is None or item.item_type == "FINISHED":
            raise ValueError("Purchases are only for raw or packaging items")
        qty, rate = dq(ln["qty"]), dq(ln["rate"])
        if qty <= 0 or rate < 0:
            raise ValueError("Quantity must be positive and rate cannot be negative")
        gst_rate = dq(ln.get("gst_rate", 0))
        base_qty = r3(convert(qty, ln["unit"], item.base_unit, item.carton_size))
        taxable = r2(qty * rate)
        base_rate = r4(taxable / base_qty)  # cost per base unit, excl. GST (input credit not costed)
        db.add(PurchaseLine(purchase_id=p.id, item_id=item.id, qty=qty, unit=ln["unit"], rate=rate,
                            base_qty=base_qty, gst_rate=gst_rate, taxable_value=taxable))
        receive(db, item.id, base_qty, base_rate, movement_type=MoveType.PURCHASE,
                source_type="purchase", source_id=p.id, source_ref=p.purchase_no,
                user_id=user_id, movement_date=purchase_date, note=f"Bill {bill_no or '-'}")
        taxable_total += taxable
        gst_total += r2(taxable * gst_rate / 100)
    p.taxable_value, p.gst_amount = r2(taxable_total), r2(gst_total)
    p.total = r2(taxable_total + gst_total)
    audit(db, user_id, "CREATE", "purchase", p.id, after={"no": p.purchase_no, "total": p.total})
    db.flush()
    return p
