"""
Costing report for one production run.

Valuation method : perpetual WEIGHTED AVERAGE (see inventory.receive/issue)
Overhead rule    : labour + power/gas + other entered for the run are charged
                   100% to that run's good packets (one product per run).
                   Damaged pouches / lost packets are absorbed by the good
                   packets, i.e. cost per packet = total cost / GOOD packets.
"""
from ..models import ProductionRun
from .common import dq, r2, r4


def run_costing(db, run_id: int) -> dict:
    run = db.get(ProductionRun, run_id)
    if run is None or run.status != "COMPLETED":
        raise ValueError("Costing is available for completed runs")
    price = dq(run.product.selling_price or 0)
    cpp = dq(run.cost_per_packet)
    overhead = dq(run.labour_cost) + dq(run.power_gas_cost) + dq(run.other_cost)
    return {
        "run_no": run.run_no, "product": run.product.name, "good_packets": dq(run.actual_output),
        "materials": [{"item": c.item.name, "unit": c.item.base_unit, "planned": dq(c.planned_qty),
                       "actual": dq(c.actual_qty), "unit_cost": dq(c.unit_cost), "cost": dq(c.cost),
                       "variance_pct": dq(c.variance_pct), "flagged": c.flagged}
                      for c in run.consumptions],
        "material_cost": dq(run.material_cost), "labour": dq(run.labour_cost),
        "power_gas": dq(run.power_gas_cost), "other": dq(run.other_cost),
        "overhead_total": r2(overhead), "total_cost": dq(run.total_cost),
        "material_cost_per_packet": r4(dq(run.material_cost) / dq(run.actual_output)),
        "cost_per_packet": cpp, "cost_per_packet_display": r2(cpp),
        "selling_price": price, "margin_per_packet": r2(price - cpp),
        "margin_pct": r2((price - cpp) / price * 100) if price else dq(0),
        "yield": {"expected": dq(run.expected_output), "actual": dq(run.actual_output),
                  "variance_pct": dq(run.yield_variance_pct), "flagged": run.yield_flagged},
    }
