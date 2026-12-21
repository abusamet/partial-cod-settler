# Automation workflow: nightly partial-delivery settlement

1. Export the day's delivered/partial/returned orders to CSV with one row per item (see `examples/partial.csv` for columns). Order-level charges repeat on each row.
2. Run: `PYTHONPATH=src python -m partial_cod_settler settle --input today.csv --format json --strict`
3. If exit code is 2, leakage or a refund exists: post the JSON summary to the seller's ops channel and list the flagged order IDs.
4. Send each customer draft only after seller approval; send courier notes for short-collected orders the same day, while the rider's collection is still traceable.
5. Update stock from the `restock` lists only; damaged/missing quantities go to the loss ledger, never back to sellable stock.
6. Weekly: compare `partial_rate` and per-SKU keep rates; a SKU kept under half the time usually has a size, colour, or photo problem, not a courier problem.
