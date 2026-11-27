"""
Complete database schema.

Money   -> Numeric(14,2)   (never float)
Rates   -> Numeric(14,4)
Quantity-> Numeric(14,3)

KEY DESIGN IDEA: `stock_movements` is an append-only ledger. Stock balance is
never typed in by anyone; it is the running result of ledger rows, each of which
points to its source document (purchase, production run, invoice/dispatch, ...).
"""
from datetime import date, datetime, timezone

from sqlalchemy import (JSON, Boolean, Date, DateTime, ForeignKey, Index, Integer,
                        Numeric, String, Text, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

QTY = Numeric(14, 3)
MONEY = Numeric(14, 2)
RATE = Numeric(14, 4)


def now():
    return datetime.now(timezone.utc)


class Role:
    SALESMAN = "salesman"
    ADMIN = "admin"
    PRODUCTION = "production"
    ACCOUNTANT = "accountant"
    OWNER = "owner"
    ALL = [SALESMAN, ADMIN, PRODUCTION, ACCOUNTANT, OWNER]


class ItemType:
    RAW = "RAW"
    PACKAGING = "PACKAGING"
    FINISHED = "FINISHED"


class MoveType:
    OPENING = "OPENING"
    PURCHASE = "PURCHASE"
    PRODUCTION_ISSUE = "PRODUCTION_ISSUE"
    PRODUCTION_OUTPUT = "PRODUCTION_OUTPUT"
    SALE_DISPATCH = "SALE_DISPATCH"
    SALE_RETURN = "SALE_RETURN"
    ADJUSTMENT = "ADJUSTMENT"
    COST_ADJUSTMENT = "COST_ADJUSTMENT"  # value only, qty = 0


# ---------------------------------------------------------------- users / audit
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True)
    full_name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(50))
    entity: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    before: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    after: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str] = mapped_column(String(255))


# ---------------------------------------------------------------- masters
class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    customer_type: Mapped[str] = mapped_column(String(20), default="retailer")  # retailer|distributor
    gstin: Mapped[str | None] = mapped_column(String(15), nullable=True)
    state: Mapped[str] = mapped_column(String(50))
    state_code: Mapped[str] = mapped_column(String(2))
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Supplier(Base):
    __tablename__ = "suppliers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    gstin: Mapped[str | None] = mapped_column(String(15), nullable=True)
    state: Mapped[str | None] = mapped_column(String(50), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Item(Base):
    """One master for raw materials, packaging and finished products."""
    __tablename__ = "items"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(150))
    item_type: Mapped[str] = mapped_column(String(15))  # RAW|PACKAGING|FINISHED
    base_unit: Mapped[str] = mapped_column(String(10))  # kg, l, piece, packet ...
    carton_size: Mapped[int | None] = mapped_column(Integer, nullable=True)  # packets per carton (FG only)
    hsn_code: Mapped[str | None] = mapped_column(String(10), nullable=True)
    gst_rate: Mapped[float] = mapped_column(Numeric(5, 2), default=5)
    selling_price: Mapped[float | None] = mapped_column(RATE, nullable=True)  # FG, before tax
    reorder_level: Mapped[float | None] = mapped_column(QTY, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class CustomerPrice(Base):
    """Optional customer-specific price."""
    __tablename__ = "customer_prices"
    __table_args__ = (UniqueConstraint("customer_id", "item_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    price: Mapped[float] = mapped_column(RATE)


# ---------------------------------------------------------------- BOM
class Bom(Base):
    __tablename__ = "boms"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    name: Mapped[str] = mapped_column(String(100))
    batch_yield: Mapped[float] = mapped_column(QTY)  # packets per batch
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    product: Mapped["Item"] = relationship()
    lines: Mapped[list["BomLine"]] = relationship(back_populates="bom", cascade="all, delete-orphan")


class BomLine(Base):
    __tablename__ = "bom_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    bom_id: Mapped[int] = mapped_column(ForeignKey("boms.id"))
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    qty_per_batch: Mapped[float] = mapped_column(QTY)
    unit: Mapped[str] = mapped_column(String(10))
    # True for items consumed 1-per-packet (pouches): actual = good packets + damaged
    per_packet: Mapped[bool] = mapped_column(Boolean, default=False)
    bom: Mapped["Bom"] = relationship(back_populates="lines")
    item: Mapped["Item"] = relationship()


# ---------------------------------------------------------------- stock ledger
class StockMovement(Base):
    __tablename__ = "stock_movements"
    __table_args__ = (Index("ix_move_item_id", "item_id", "id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    movement_date: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    movement_type: Mapped[str] = mapped_column(String(25))
    qty_in: Mapped[float] = mapped_column(QTY, default=0)
    qty_out: Mapped[float] = mapped_column(QTY, default=0)
    unit_cost: Mapped[float] = mapped_column(RATE, default=0)
    balance_qty: Mapped[float] = mapped_column(QTY)      # running balance after this row
    avg_cost_after: Mapped[float] = mapped_column(RATE)  # weighted-average cost after this row
    source_type: Mapped[str] = mapped_column(String(30))  # purchase|production_run|invoice|adjustment|opening
    source_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_ref: Mapped[str | None] = mapped_column(String(40), nullable=True)  # e.g. PUR-0001
    batch_no: Mapped[str | None] = mapped_column(String(40), nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    item: Mapped["Item"] = relationship()


# ---------------------------------------------------------------- purchases
class Purchase(Base):
    __tablename__ = "purchases"
    id: Mapped[int] = mapped_column(primary_key=True)
    purchase_no: Mapped[str] = mapped_column(String(30), unique=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"))
    bill_no: Mapped[str | None] = mapped_column(String(40), nullable=True)
    purchase_date: Mapped[date] = mapped_column(Date)
    taxable_value: Mapped[float] = mapped_column(MONEY, default=0)
    gst_amount: Mapped[float] = mapped_column(MONEY, default=0)
    total: Mapped[float] = mapped_column(MONEY, default=0)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    supplier: Mapped["Supplier"] = relationship()
    lines: Mapped[list["PurchaseLine"]] = relationship(back_populates="purchase", cascade="all, delete-orphan")


class PurchaseLine(Base):
    __tablename__ = "purchase_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    purchase_id: Mapped[int] = mapped_column(ForeignKey("purchases.id"))
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    qty: Mapped[float] = mapped_column(QTY)          # as entered
    unit: Mapped[str] = mapped_column(String(10))    # as entered
    rate: Mapped[float] = mapped_column(RATE)        # per entered unit, before GST
    base_qty: Mapped[float] = mapped_column(QTY)     # converted to item's base unit
    gst_rate: Mapped[float] = mapped_column(Numeric(5, 2), default=0)
    taxable_value: Mapped[float] = mapped_column(MONEY)
    purchase: Mapped["Purchase"] = relationship(back_populates="lines")
    item: Mapped["Item"] = relationship()


# ---------------------------------------------------------------- production
class ProductionRun(Base):
    __tablename__ = "production_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_no: Mapped[str] = mapped_column(String(30), unique=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    bom_id: Mapped[int] = mapped_column(ForeignKey("boms.id"))
    batches: Mapped[float] = mapped_column(QTY, default=1)
    run_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(15), default="STARTED")  # STARTED|COMPLETED
    batch_no: Mapped[str | None] = mapped_column(String(40), nullable=True)
    expected_output: Mapped[float] = mapped_column(QTY)
    actual_output: Mapped[float | None] = mapped_column(QTY, nullable=True)
    damaged_units: Mapped[float] = mapped_column(QTY, default=0)
    yield_variance_pct: Mapped[float | None] = mapped_column(Numeric(8, 2), nullable=True)
    yield_flagged: Mapped[bool] = mapped_column(Boolean, default=False)
    tolerance_pct: Mapped[float] = mapped_column(Numeric(5, 2), default=3)
    material_cost: Mapped[float] = mapped_column(MONEY, default=0)
    labour_cost: Mapped[float] = mapped_column(MONEY, default=0)
    power_gas_cost: Mapped[float] = mapped_column(MONEY, default=0)
    other_cost: Mapped[float] = mapped_column(MONEY, default=0)
    total_cost: Mapped[float] = mapped_column(MONEY, default=0)
    cost_per_packet: Mapped[float | None] = mapped_column(RATE, nullable=True)
    overhead_pp_posted: Mapped[float] = mapped_column(RATE, default=0)  # overhead/packet already in FG value
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    product: Mapped["Item"] = relationship()
    bom: Mapped["Bom"] = relationship()
    consumptions: Mapped[list["ProductionConsumption"]] = relationship(
        back_populates="run", cascade="all, delete-orphan")


class ProductionConsumption(Base):
    __tablename__ = "production_consumptions"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("production_runs.id"))
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    planned_qty: Mapped[float] = mapped_column(QTY)
    actual_qty: Mapped[float | None] = mapped_column(QTY, nullable=True)
    unit_cost: Mapped[float | None] = mapped_column(RATE, nullable=True)
    cost: Mapped[float] = mapped_column(MONEY, default=0)
    variance_pct: Mapped[float | None] = mapped_column(Numeric(8, 2), nullable=True)
    flagged: Mapped[bool] = mapped_column(Boolean, default=False)
    run: Mapped["ProductionRun"] = relationship(back_populates="consumptions")
    item: Mapped["Item"] = relationship()


class MonthlyOverhead(Base):
    """Factory-wide monthly overheads, allocated to products by output share."""
    __tablename__ = "monthly_overheads"
    id: Mapped[int] = mapped_column(primary_key=True)
    month: Mapped[str] = mapped_column(String(7))  # 2026-11
    kind: Mapped[str] = mapped_column(String(30))  # labour|power|gas|rent|other
    amount: Mapped[float] = mapped_column(MONEY)
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)


# ---------------------------------------------------------------- sales
class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_no: Mapped[str] = mapped_column(String(30), unique=True)
    client_uuid: Mapped[str | None] = mapped_column(String(40), unique=True, nullable=True)  # offline-sync idempotency
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    salesman_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(15), default="SUBMITTED")
    # SUBMITTED|APPROVED|REJECTED|INVOICED|DISPATCHED|CANCELLED
    order_date: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    customer: Mapped["Customer"] = relationship()
    salesman: Mapped["User"] = relationship()
    lines: Mapped[list["OrderLine"]] = relationship(back_populates="order", cascade="all, delete-orphan")


class OrderLine(Base):
    __tablename__ = "order_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    qty: Mapped[float] = mapped_column(QTY)
    rate: Mapped[float] = mapped_column(RATE)
    order: Mapped["Order"] = relationship(back_populates="lines")
    item: Mapped["Item"] = relationship()


class Invoice(Base):
    __tablename__ = "invoices"
    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_no: Mapped[str] = mapped_column(String(30), unique=True)  # e.g. 2026-27/0001
    financial_year: Mapped[str] = mapped_column(String(7))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), nullable=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    invoice_date: Mapped[date] = mapped_column(Date)
    place_of_supply: Mapped[str] = mapped_column(String(50))
    place_of_supply_code: Mapped[str] = mapped_column(String(2))
    is_igst: Mapped[bool] = mapped_column(Boolean, default=False)
    taxable_value: Mapped[float] = mapped_column(MONEY)
    cgst: Mapped[float] = mapped_column(MONEY, default=0)
    sgst: Mapped[float] = mapped_column(MONEY, default=0)
    igst: Mapped[float] = mapped_column(MONEY, default=0)
    total: Mapped[float] = mapped_column(MONEY)
    status: Mapped[str] = mapped_column(String(12), default="POSTED")  # POSTED|CANCELLED
    dispatched: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    customer: Mapped["Customer"] = relationship()
    lines: Mapped[list["InvoiceLine"]] = relationship(back_populates="invoice", cascade="all, delete-orphan")


class InvoiceLine(Base):
    __tablename__ = "invoice_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"))
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    description: Mapped[str] = mapped_column(String(200))
    hsn_code: Mapped[str | None] = mapped_column(String(10), nullable=True)
    qty: Mapped[float] = mapped_column(QTY)
    rate: Mapped[float] = mapped_column(RATE)
    taxable_value: Mapped[float] = mapped_column(MONEY)
    gst_rate: Mapped[float] = mapped_column(Numeric(5, 2))
    cgst: Mapped[float] = mapped_column(MONEY, default=0)
    sgst: Mapped[float] = mapped_column(MONEY, default=0)
    igst: Mapped[float] = mapped_column(MONEY, default=0)
    invoice: Mapped["Invoice"] = relationship(back_populates="lines")
    item: Mapped["Item"] = relationship()


class CreditNote(Base):
    """Posted invoices are never deleted; they are cancelled via a credit note."""
    __tablename__ = "credit_notes"
    id: Mapped[int] = mapped_column(primary_key=True)
    note_no: Mapped[str] = mapped_column(String(30), unique=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"))
    note_date: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(String(255))
    taxable_value: Mapped[float] = mapped_column(MONEY)
    cgst: Mapped[float] = mapped_column(MONEY, default=0)
    sgst: Mapped[float] = mapped_column(MONEY, default=0)
    igst: Mapped[float] = mapped_column(MONEY, default=0)
    total: Mapped[float] = mapped_column(MONEY)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class Dispatch(Base):
    __tablename__ = "dispatches"
    id: Mapped[int] = mapped_column(primary_key=True)
    dispatch_no: Mapped[str] = mapped_column(String(30), unique=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"))
    dispatch_date: Mapped[date] = mapped_column(Date)
    vehicle_no: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    receipt_no: Mapped[str] = mapped_column(String(30), unique=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    payment_date: Mapped[date] = mapped_column(Date)
    amount: Mapped[float] = mapped_column(MONEY)
    mode: Mapped[str] = mapped_column(String(15), default="cash")  # cash|upi|bank|cheque
    reference: Mapped[str | None] = mapped_column(String(60), nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    customer: Mapped["Customer"] = relationship()
    allocations: Mapped[list["PaymentAllocation"]] = relationship(back_populates="payment", cascade="all, delete-orphan")


class PaymentAllocation(Base):
    __tablename__ = "payment_allocations"
    id: Mapped[int] = mapped_column(primary_key=True)
    payment_id: Mapped[int] = mapped_column(ForeignKey("payments.id"))
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"))
    amount: Mapped[float] = mapped_column(MONEY)
    payment: Mapped["Payment"] = relationship(back_populates="allocations")
