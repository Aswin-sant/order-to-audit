"""
Unit conversion. Everything is converted to the item's BASE unit before it
touches stock, so the ledger never mixes units.

  mass   : g, kg
  volume : ml, l
  count  : piece, packet
  carton : only for finished goods = `carton_size` packets (item specific)
"""
from decimal import Decimal

from .common import dq


class UnitError(ValueError):
    pass


_UNITS = {
    "g": ("mass", Decimal(1)), "kg": ("mass", Decimal(1000)),
    "ml": ("volume", Decimal(1)), "l": ("volume", Decimal(1000)),
    "piece": ("count", Decimal(1)), "packet": ("count", Decimal(1)),
}
_ALIAS = {"litre": "l", "liter": "l", "litres": "l", "ltr": "l", "kgs": "kg", "gm": "g",
          "gram": "g", "grams": "g", "pcs": "piece", "pc": "piece", "nos": "piece",
          "packets": "packet", "cartons": "carton"}


def normalise(unit: str) -> str:
    u = unit.strip().lower()
    return _ALIAS.get(u, u)


def convert(qty, from_unit: str, to_unit: str, carton_size: int | None = None) -> Decimal:
    qty = dq(qty)
    f, t = normalise(from_unit), normalise(to_unit)
    if f == t:
        return qty
    # carton <-> packets
    if "carton" in (f, t):
        if not carton_size:
            raise UnitError("This item has no carton size, cannot convert cartons.")
        if f == "carton":
            qty, f = qty * carton_size, "packet"
        else:
            # target is carton: convert source to packets first, then divide
            packets = convert(qty, f, "packet", carton_size)
            return packets / Decimal(carton_size)
    if f not in _UNITS or t not in _UNITS:
        raise UnitError(f"Unknown unit: {from_unit} / {to_unit}")
    (fd, ff), (td, tf) = _UNITS[f], _UNITS[t]
    if fd != td:
        raise UnitError(f"Cannot convert {from_unit} ({fd}) to {to_unit} ({td})")
    return qty * ff / tf
