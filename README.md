# Order-to-Audit System for a Small Food Manufacturer
NIT Tiruchirappalli (CDI) internship task. **Status: Stage 1 of 5 complete.**

## Stack and why
React + Tailwind (installable mobile-friendly PWA for salesmen), FastAPI (fast, typed, auto API docs),
PostgreSQL (real transactions, exact `NUMERIC` money, row locking), JWT (stateless role-based login).

## Build stages
| Stage | Contents | Status |
|---|---|---|
| 1 | Schema, ledger engine, units, purchasing, BOM production, costing, auth, seed, tests | DONE |
| 2 | Customers/products/BOM APIs, orders, approval, GST invoice + PDF, dispatch, credit note, payments, ageing | next |
| 3 | Reports (sales, GST, purchase, stock, production, outstanding) + Excel/CSV/PDF export, dashboard API | |
| 4 | React frontend (mobile order screen, admin, production, accountant, owner dashboards) | |
| 5 | Full Docker Compose, GitHub deployment, demo script, final README | |

## Run Stage 1
```
docker compose up -d
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows   (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env          # Mac/Linux: cp .env.example .env
python -m app.seed --reset
uvicorn app.main:app --reload
pytest
```
API docs: http://localhost:8000/docs . Demo logins (password `Demo@123`): salesman_a, salesman_b, admin, production, accountant, owner.

## Design decisions
* **Stock = ledger.** `stock_movements` is append-only; every row has a source document; balances are running totals and `verify_ledger()` proves SUM(in)-SUM(out) = balance.
* **Money = Decimal / NUMERIC**, never float. Quantities 3 dp, rates 4 dp.
* **Valuation = perpetual weighted average.** Raw materials are fungible and prices change between purchases; FIFO needs batch tracking for every kg of flour and last-price swings with one purchase. Weighted average is simple to audit.
* **Overhead rule.** Labour + power/gas + other entered for a run are charged entirely to that run's *good* packets (one product per run). Damaged pouches and lost packets are absorbed by good packets. Monthly shared overheads (Stage 3) will be allocated by share of good packets produced.
* **Variance flag** when |variance| is strictly greater than the tolerance (setting, default 3%).

## Benchmark numbers vs the PDF
| Check | PDF | This system |
|---|---|---|
| Flour closing | 120 kg | 120 |
| Oil closing | 19.5 L | 19.5 |
| Pouches closing | 306 | 306 |
| FG after run | 238 | 238 |
| Yield variance | -6%, flagged | -6.00%, flagged |
| Oil variance | +5%, flagged | +5.00%, flagged |
| Cost per packet | own figure | **Rs 31.14** (weighted avg; material 4,055 + overhead 1,800 = 5,855 / 188) |
| Retailer A invoice, outstanding, FG after dispatch, Distributor B shortage | 7,875 / 3,875 / 88 / 32 | Stage 2 |

## Assumptions and PDF inconsistencies
1. **Cartons:** 9 cartons x 20 = 180 packets, but 188 packets were produced. Recorded as given (9 used); a real floor would need 10. Not hidden; variance shows -10%, flagged.
2. **Pouches:** 194 used vs 200 planned = exactly -3.00%, which is *not beyond* a 3% tolerance, so not flagged.
3. Opening finished goods (50 packets) have no value in the PDF; assumed Rs 30/packet. Does not affect cost per packet.
4. Flour/oil/etc. purchase GST is shown in the purchase register but not added to stock cost (input tax credit).
5. HSN 2106 and GST rates other than the 5% given for Murukku are placeholders; confirm with a CA.
6. Overhead entered after packets are dispatched revalues only finished goods still in stock; already-sold units keep their dispatch cost.
7. All GSTINs, names and phone numbers are dummy data.
