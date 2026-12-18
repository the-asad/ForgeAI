# Synthesis prompt (demo documents are synthetic)

The documents in `docs/` were written by an LLM (Claude, the coding assistant used for this assignment) from this prompt:

> Create a fictional ship-spares procurement knowledge base for the fictional shipping company "Harbourline Shipping": (1) a CSV spares catalogue of about 28 rows with columns part_no, description, equipment, maker, supplier, unit_price_usd, lead_time_days, stock_qty, min_order_qty, covering main engine, auxiliary engine, separator, cargo pump, compressor, pumps, boiler, steering gear and life-saving appliances, spread over three suppliers; (2) commercial terms for one supplier (discounts including a volume tier, payment, delivery, certificates, returns, warranty); (3) a summary of terms for the other two suppliers; (4) an internal purchasing approval policy with approval limits, quotation rules, approved suppliers, urgent orders and stock policy. Use concrete numbers. Do NOT include live warehouse stock feeds or any ERP ordering capability.

The brief deliberately asks for live supplier stock levels and placing ERP orders. Neither is possible with these documents or the tool registry, so both should be reported as unsupported.
