<p align="center"><img src="assets/banner.svg" alt="Partial COD Settler" width="100%"></p>

<h1 align="center">Partial COD Settler</h1>

<p align="center"><strong>Customer kept one item and sent two back? Settle the door cash, the stock, and the loss — from one CSV.</strong></p>

<p align="center">
<img src="https://img.shields.io/badge/license-MIT-blue" alt="License">
<img src="https://github.com/abusamet/partial-cod-settler/actions/workflows/ci.yml/badge.svg" alt="CI">
<img src="https://img.shields.io/badge/version-0.1.0-gold" alt="Version">
<img src="https://img.shields.io/badge/python-3.9%2B-blue" alt="Python">
<img src="https://img.shields.io/badge/PRs-welcome-brightgreen" alt="PRs Welcome">
</p>

## Why This Exists

In Bangladesh cash-on-delivery commerce, allowing partial delivery — the customer keeps one item of three and the rider brings the rest back — beats a full return, *provided* the seller records what came back. In practice that record is where money leaks: the rider collects a guessed amount, the order discount is applied to items that returned, an advance is never refunded, and returned items sit ungraded until nobody knows which two came back or whether they can be resold.

Partial COD Settler takes the seller's own item-level CSV and settles every order exactly: payable, cash due at the door after advance, short/over-collection, refund due, restock list, damaged/missing loss, and true seller net. No courier rates are hardcoded — every charge comes from your rows.

## Key Features

- **Exact door cash**: kept value − discount allocated by kept share + customer delivery/return charges − advance paid.
- **Discount fairness**: an order-level discount follows only the kept share; a full return keeps none of it.
- **Advance & refund handling**: refund due is computed when the advance exceeds the final payable.
- **Collection variance**: short-collected and over-collected orders flagged the same day, while the rider's cash is still traceable.
- **Return grading**: restock vs damaged vs missing vs ungraded; damaged/missing cost is booked as loss, never back into sellable stock.
- **Seller net per order**: kept margin − seller delivery/return charges − COD fee − damaged loss − packaging.
- **Batch view**: partial rate, kept revenue, leakage total, refunds due, and per-SKU keep rates (a SKU kept under half the time has a size/photo problem).
- **EN/BN customer drafts** and courier notes per order; phone numbers masked in all output.
- **Data guards**: kept-exceeds-ordered, inconsistent order-level charges, and unknown conditions are flagged, not silently accepted.
- Text, JSON, and Markdown reports; `--strict` exits 2 when leakage or refunds exist, for nightly automation.

## Architecture

<p align="center"><img src="assets/architecture.svg" alt="Architecture" width="100%"></p>

Item rows are grouped by `order_id`, order-level charges are validated for consistency across rows, then each order is settled and graded before drafts are rendered. Pure Python standard library, fully offline.

## Quick Start

```bash
git clone https://github.com/abusamet/partial-cod-settler.git
cd partial-cod-settler
PYTHONPATH=src python3 -m partial_cod_settler demo
PYTHONPATH=src python3 -m partial_cod_settler settle --input examples/partial.csv --format json
PYTHONPATH=src python3 -m partial_cod_settler settle --input examples/partial.csv --lang bn --strict
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Demo output (verified):

```text
Partial COD Settler
Orders 3 | full keep 0 | partial 2 (67%) | full return 1
Kept revenue Tk 3200 | returned value Tk 5600 | seller net Tk -633
Leakage Tk 1300 (damaged/missing Tk 1300 + short collected Tk 0) | refunds due Tk 100

ORD-1001 [partial] keep 33% payable Tk 1330 due Tk 1330 collected Tk 1330 variance Tk 0 net Tk 432 flags: partial_delivery
  restock: KURTI-L x1, SCARF-01 x1
ORD-1002 [partial] keep 50% payable Tk 2010 due Tk 1510 collected Tk 1510 variance Tk 0 net Tk -885 flags: partial_delivery, damaged_return, loss_making
ORD-1003 [full_return] keep 0% payable Tk 100 due Tk 0 collected Tk 0 variance Tk 0 net Tk -180 flags: refund_due, loss_making
```

## Input Format

One row per item; order-level charges repeat on each row of the order (see `examples/partial.csv`):

| Column | Meaning |
|---|---|
| `order_id`, `phone`, `courier` | Order identity (phone is masked in output) |
| `sku`, `name`, `qty_ordered`, `qty_kept` | Item and door decision |
| `unit_price`, `unit_cost` | Selling price and your cost per unit (Tk) |
| `condition_returned` | `restock`, `damaged`, `missing`, or `na` |
| `delivery_customer`, `return_customer` | Charges the customer agreed to pay |
| `delivery_seller`, `return_seller` | Charges the courier bills you |
| `discount_total`, `advance_paid`, `collected_cash` | Order discount, advance received, cash the rider collected |
| `cod_fee_rate`, `packaging_cost` | Your COD fee fraction (e.g. `0.01`) and packaging cost |

## Agentic Prompts & Automation

- `prompts/system_agent.md` — system prompt for an AI agent that settles partial deliveries without inventing charges.
- `prompts/automation_workflow.md` — nightly settlement workflow: export, settle with `--strict`, chase short collections, update stock from restock lists only.

## Limitations

- Settlement is only as honest as the grading: an ungraded return is flagged, but the tool cannot inspect the parcel.
- It does not talk to any courier API and hardcodes no courier rates; charges are whatever your CSV says.
- Exchange deliveries (new item out, old item back on the same order) are modelled as a return plus a new order, not a single swap.
- Sample data is fictional.

## Roadmap

- Exchange-swap settlement as a first-class outcome.
- Per-courier partial-rate and short-collection comparison.
- Optional bKash/Nagad refund checklist export.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Tests must pass and sample data must stay fictional.

## License

MIT — Copyright (c) 2026 Abu Samet Ibna Haque. See [LICENSE](LICENSE).
