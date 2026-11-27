"""Small helpers shared by all services: rounding, settings, numbering, audit log."""
import json
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select

from ..models import AuditLog, Setting


def dq(v) -> Decimal:
    """Anything -> Decimal (via str, so floats never leak binary noise in)."""
    return v if isinstance(v, Decimal) else Decimal(str(v))


def r2(v) -> Decimal:
    return dq(v).quantize(Decimal("0.01"), ROUND_HALF_UP)


def r3(v) -> Decimal:
    return dq(v).quantize(Decimal("0.001"), ROUND_HALF_UP)


def r4(v) -> Decimal:
    return dq(v).quantize(Decimal("0.0001"), ROUND_HALF_UP)


def get_setting(db, key: str, default: str) -> str:
    row = db.get(Setting, key)
    return row.value if row else default


def next_number(db, prefix: str, model, column) -> str:
    n = (db.scalar(select(func.count()).select_from(model)) or 0) + 1
    return f"{prefix}-{n:04d}"


def audit(db, user_id, action, entity, entity_id=None, before=None, after=None):
    """Append a row to the audit trail (who, what, when, before/after)."""
    def clean(x):
        return None if x is None else json.loads(json.dumps(x, default=str))
    db.add(AuditLog(user_id=user_id, action=action, entity=entity, entity_id=entity_id,
                    before=clean(before), after=clean(after)))
