# ER Diagram

View in VS Code with the "Markdown Preview Mermaid Support" extension, or paste into https://mermaid.live

```mermaid
erDiagram
    USERS ||--o{ ORDERS : "takes (salesman)"
    USERS ||--o{ AUDIT_LOGS : "performs"
    CUSTOMERS ||--o{ ORDERS : places
    CUSTOMERS ||--o{ INVOICES : billed
    CUSTOMERS ||--o{ PAYMENTS : pays
    CUSTOMERS ||--o{ CUSTOMER_PRICES : "special price"
    ITEMS ||--o{ CUSTOMER_PRICES : priced
    ORDERS ||--|{ ORDER_LINES : contains
    ITEMS ||--o{ ORDER_LINES : ordered
    ORDERS ||--o| INVOICES : "becomes"
    INVOICES ||--|{ INVOICE_LINES : contains
    INVOICES ||--o{ CREDIT_NOTES : "cancelled by"
    INVOICES ||--o{ DISPATCHES : "shipped as"
    INVOICES ||--o{ PAYMENT_ALLOCATIONS : "settled by"
    PAYMENTS ||--|{ PAYMENT_ALLOCATIONS : "split into"
    SUPPLIERS ||--o{ PURCHASES : supplies
    PURCHASES ||--|{ PURCHASE_LINES : contains
    ITEMS ||--o{ PURCHASE_LINES : bought
    ITEMS ||--o{ BOMS : "finished product"
    BOMS ||--|{ BOM_LINES : "recipe"
    ITEMS ||--o{ BOM_LINES : ingredient
    BOMS ||--o{ PRODUCTION_RUNS : "used by"
    PRODUCTION_RUNS ||--|{ PRODUCTION_CONSUMPTIONS : "planned vs actual"
    ITEMS ||--o{ PRODUCTION_CONSUMPTIONS : consumed
    ITEMS ||--o{ STOCK_MOVEMENTS : "ledger"

    STOCK_MOVEMENTS {
        int id PK
        int item_id FK
        date movement_date
        string movement_type "OPENING PURCHASE PRODUCTION_ISSUE PRODUCTION_OUTPUT SALE_DISPATCH SALE_RETURN ADJUSTMENT"
        numeric qty_in
        numeric qty_out
        numeric unit_cost
        numeric balance_qty "running balance"
        numeric avg_cost_after "weighted average"
        string source_type "purchase production_run invoice adjustment"
        int source_id "links to the source document"
        string source_ref "PUR-0001 RUN-0001 ..."
    }
    ITEMS {
        int id PK
        string code
        string item_type "RAW PACKAGING FINISHED"
        string base_unit
        int carton_size
        string hsn_code
        numeric gst_rate
        numeric selling_price
    }
    PRODUCTION_RUNS {
        int id PK
        string run_no
        numeric expected_output
        numeric actual_output
        numeric yield_variance_pct
        numeric material_cost
        numeric total_cost
        numeric cost_per_packet
    }
    INVOICES {
        int id PK
        string invoice_no "2026-27/0001"
        bool is_igst
        numeric taxable_value
        numeric cgst
        numeric sgst
        numeric igst
        string status "POSTED CANCELLED"
    }
```

**Where the two loops meet:** `ITEMS` (finished goods) -> `STOCK_MOVEMENTS`. Production adds
`PRODUCTION_OUTPUT` rows, dispatch adds `SALE_DISPATCH` rows. Nothing else changes stock.
