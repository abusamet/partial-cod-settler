# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Abu Samet Ibna Haque
"""Command line interface: settle a CSV of partial COD deliveries."""
from __future__ import annotations

import argparse
import json
import sys

from .core import DEMO_CSV, parse_csv, settle


def _render_text(result: dict, lang: str) -> str:
    s = result["summary"]
    lines = [
        "Partial COD Settler",
        f"Orders {s['orders']} | full keep {s['full_keep']} | partial {s['partial']} "
        f"({s['partial_rate']:.0%}) | full return {s['full_return']}",
        f"Kept revenue Tk {s['kept_revenue']:.0f} | returned value Tk {s['returned_value']:.0f} "
        f"| seller net Tk {s['seller_net_total']:.0f}",
        f"Leakage Tk {s['leakage_total']:.0f} (damaged/missing Tk {s['damaged_loss_total']:.0f} "
        f"+ short collected Tk {s['short_collected_total']:.0f}) "
        f"| refunds due Tk {s['refund_due_total']:.0f}",
        "",
    ]
    for o in result["orders"]:
        lines.append(
            f"{o['order_id']} [{o['outcome']}] keep {o['keep_rate']:.0%} "
            f"payable Tk {o['payable']:.0f} due Tk {o['due_at_door']:.0f} "
            f"collected Tk {o['collected_cash']:.0f} variance Tk {o['collection_variance']:.0f} "
            f"net Tk {o['seller_net']:.0f} flags: {', '.join(o['flags']) or 'none'}")
        if o["restock"]:
            lines.append("  restock: " + ", ".join(
                f"{r['sku']} x{r['qty']}" for r in o["restock"]))
        lines.append(f"  customer: {o['customer_draft']}")
        lines.append(f"  courier: {o['courier_note']}")
    return "\n".join(lines)


def _render_md(result: dict) -> str:
    s = result["summary"]
    lines = ["# Partial COD settlement", "",
             f"- Orders: {s['orders']} (partial {s['partial']}, "
             f"full return {s['full_return']})",
             f"- Kept revenue: Tk {s['kept_revenue']:.0f}",
             f"- Leakage: Tk {s['leakage_total']:.0f}",
             f"- Refunds due: Tk {s['refund_due_total']:.0f}",
             f"- Seller net: Tk {s['seller_net_total']:.0f}", "",
             "| Order | Outcome | Payable | Due | Collected | Variance | Net | Flags |",
             "|---|---|---:|---:|---:|---:|---:|---|"]
    for o in result["orders"]:
        lines.append(f"| {o['order_id']} | {o['outcome']} | {o['payable']:.0f} | "
                     f"{o['due_at_door']:.0f} | {o['collected_cash']:.0f} | "
                     f"{o['collection_variance']:.0f} | {o['seller_net']:.0f} | "
                     f"{', '.join(o['flags']) or '-'} |")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="partial-cod-settler")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("settle", "demo"):
        p = sub.add_parser(name)
        if name == "settle":
            p.add_argument("--input", required=True, help="CSV path, or - for stdin")
        p.add_argument("--format", choices=("text", "json", "md"), default="text")
        p.add_argument("--lang", choices=("en", "bn"), default="en")
        p.add_argument("--strict", action="store_true",
                       help="exit 2 if leakage, refund, or short collection exists")
    args = parser.parse_args(argv)
    if args.cmd == "demo":
        text = DEMO_CSV
    elif args.input == "-":
        text = sys.stdin.read()
    else:
        with open(args.input, encoding="utf-8") as fh:
            text = fh.read()
    result = settle(parse_csv(text), lang=args.lang)
    if args.format == "json":
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.format == "md":
        print(_render_md(result))
    else:
        print(_render_text(result, args.lang))
    s = result["summary"]
    if args.strict and (s["leakage_total"] > 0 or s["refund_due_total"] > 0):
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
