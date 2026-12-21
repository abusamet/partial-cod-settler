# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Abu Samet Ibna Haque
"""Partial COD delivery settlement for Bangladesh F-commerce sellers.

When a customer keeps one item of three at the door and sends the rest back,
three numbers must agree: cash due at the door, what goes back into stock,
and what the seller actually earned. This module settles that from the
seller's own CSV rows. Offline, stdlib only, no courier rates hardcoded:
every charge comes from the seller's rows.
"""
from __future__ import annotations

import csv
import io
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional

CONDITIONS = {"restock", "damaged", "missing", "na", ""}


def _f(row: dict, key: str, default: float = 0.0) -> float:
    raw = str(row.get(key, "") or "").strip().replace(",", "").replace("Tk", "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _i(row: dict, key: str) -> int:
    return int(round(_f(row, key)))


def mask_phone(phone: str) -> str:
    digits = "".join(c for c in str(phone or "") if c.isdigit())
    if len(digits) < 7:
        return "***" if digits else ""
    return digits[:3] + "****" + digits[-3:]


@dataclass
class Item:
    sku: str
    name: str
    qty_ordered: int
    qty_kept: int
    unit_price: float
    unit_cost: float
    condition: str = "na"

    @property
    def qty_returned(self) -> int:
        return max(self.qty_ordered - self.qty_kept, 0)

    @property
    def kept_value(self) -> float:
        return self.qty_kept * self.unit_price

    @property
    def returned_value(self) -> float:
        return self.qty_returned * self.unit_price


@dataclass
class Order:
    order_id: str
    phone: str = ""
    courier: str = ""
    items: List[Item] = field(default_factory=list)
    delivery_customer: float = 0.0
    return_customer: float = 0.0
    delivery_seller: float = 0.0
    return_seller: float = 0.0
    discount_total: float = 0.0
    advance_paid: float = 0.0
    collected_cash: float = 0.0
    cod_fee_rate: float = 0.0
    packaging_cost: float = 0.0
    warnings: List[str] = field(default_factory=list)

    @property
    def ordered_value(self) -> float:
        return sum(i.qty_ordered * i.unit_price for i in self.items)

    @property
    def kept_value(self) -> float:
        return sum(i.kept_value for i in self.items)

    @property
    def returned_value(self) -> float:
        return sum(i.returned_value for i in self.items)

    @property
    def discount_allocated(self) -> float:
        """Order discount follows the kept share; a full return keeps none."""
        if self.ordered_value <= 0:
            return 0.0
        return round(self.discount_total * self.kept_value / self.ordered_value, 2)

    @property
    def payable(self) -> float:
        return round(self.kept_value - self.discount_allocated
                     + self.delivery_customer + self.return_customer, 2)

    @property
    def due_at_door(self) -> float:
        return round(max(self.payable - self.advance_paid, 0.0), 2)

    @property
    def refund_due(self) -> float:
        return round(max(self.advance_paid - self.payable, 0.0), 2)

    @property
    def collection_variance(self) -> float:
        return round(self.collected_cash - self.due_at_door, 2)

    @property
    def cod_fee(self) -> float:
        return round(self.collected_cash * self.cod_fee_rate, 2)

    @property
    def damaged_loss(self) -> float:
        return round(sum(i.qty_returned * i.unit_cost for i in self.items
                         if i.condition in ("damaged", "missing")), 2)

    @property
    def kept_margin(self) -> float:
        cost = sum(i.qty_kept * i.unit_cost for i in self.items)
        return round(self.kept_value - self.discount_allocated - cost, 2)

    @property
    def seller_net(self) -> float:
        return round(self.kept_margin - self.delivery_seller - self.return_seller
                     - self.cod_fee - self.damaged_loss - self.packaging_cost, 2)

    @property
    def keep_rate(self) -> float:
        ordered = sum(i.qty_ordered for i in self.items)
        kept = sum(i.qty_kept for i in self.items)
        return round(kept / ordered, 4) if ordered else 0.0

    @property
    def outcome(self) -> str:
        if all(i.qty_kept == 0 for i in self.items):
            return "full_return"
        if all(i.qty_kept == i.qty_ordered for i in self.items):
            return "full_keep"
        return "partial"

    def flags(self) -> List[str]:
        out = list(self.warnings)
        if self.outcome == "partial":
            out.append("partial_delivery")
        if self.collection_variance < -0.009:
            out.append("short_collected")
        if self.collection_variance > 0.009:
            out.append("over_collected")
        if self.refund_due > 0:
            out.append("refund_due")
        if any(i.condition == "damaged" and i.qty_returned for i in self.items):
            out.append("damaged_return")
        if any(i.condition == "missing" and i.qty_returned for i in self.items):
            out.append("missing_return")
        if any(i.qty_returned and i.condition in ("na", "") for i in self.items):
            out.append("ungraded_return")
        if self.seller_net < 0:
            out.append("loss_making")
        return out

    def restock(self) -> List[dict]:
        return [{"sku": i.sku, "qty": i.qty_returned} for i in self.items
                if i.qty_returned and i.condition == "restock"]

    def to_dict(self) -> dict:
        return {
            "order_id": self.order_id, "phone_masked": mask_phone(self.phone),
            "courier": self.courier, "outcome": self.outcome,
            "keep_rate": self.keep_rate,
            "ordered_value": round(self.ordered_value, 2),
            "kept_value": round(self.kept_value, 2),
            "returned_value": round(self.returned_value, 2),
            "discount_allocated": self.discount_allocated,
            "payable": self.payable, "advance_paid": self.advance_paid,
            "due_at_door": self.due_at_door, "collected_cash": self.collected_cash,
            "collection_variance": self.collection_variance,
            "refund_due": self.refund_due, "cod_fee": self.cod_fee,
            "damaged_loss": self.damaged_loss, "kept_margin": self.kept_margin,
            "seller_net": self.seller_net, "flags": self.flags(),
            "restock": self.restock(),
            "items": [{"sku": i.sku, "name": i.name, "qty_ordered": i.qty_ordered,
                       "qty_kept": i.qty_kept, "qty_returned": i.qty_returned,
                       "unit_price": i.unit_price, "condition": i.condition}
                      for i in self.items],
        }


ORDER_FIELDS = ("delivery_customer", "return_customer", "delivery_seller",
                "return_seller", "discount_total", "advance_paid",
                "collected_cash", "cod_fee_rate", "packaging_cost")


def parse_rows(rows: Iterable[dict]) -> List[Order]:
    orders: Dict[str, Order] = {}
    for row in rows:
        oid = str(row.get("order_id", "") or "").strip()
        if not oid:
            continue
        order = orders.get(oid)
        if order is None:
            order = Order(order_id=oid, phone=str(row.get("phone", "") or ""),
                          courier=str(row.get("courier", "") or ""))
            for key in ORDER_FIELDS:
                setattr(order, key, _f(row, key))
            orders[oid] = order
        else:
            for key in ORDER_FIELDS:
                value = _f(row, key)
                if value and abs(value - getattr(order, key)) > 0.009:
                    order.warnings.append(f"inconsistent_{key}")
        qty_ordered, qty_kept = _i(row, "qty_ordered"), _i(row, "qty_kept")
        condition = str(row.get("condition_returned", "na") or "na").strip().lower()
        if condition not in CONDITIONS:
            order.warnings.append("unknown_condition")
            condition = "na"
        if qty_kept > qty_ordered:
            order.warnings.append("kept_exceeds_ordered")
            qty_kept = qty_ordered
        if qty_ordered < 0 or qty_kept < 0:
            order.warnings.append("negative_qty")
            qty_ordered, qty_kept = max(qty_ordered, 0), max(qty_kept, 0)
        order.items.append(Item(
            sku=str(row.get("sku", "") or ""), name=str(row.get("name", "") or ""),
            qty_ordered=qty_ordered, qty_kept=qty_kept,
            unit_price=_f(row, "unit_price"), unit_cost=_f(row, "unit_cost"),
            condition=condition))
    return list(orders.values())


def parse_csv(text: str) -> List[Order]:
    return parse_rows(csv.DictReader(io.StringIO(text)))


def summarize(orders: List[Order]) -> dict:
    by_sku: Dict[str, dict] = defaultdict(
        lambda: {"ordered": 0, "kept": 0, "returned": 0, "damaged": 0})
    for order in orders:
        for i in order.items:
            s = by_sku[i.sku or i.name]
            s["ordered"] += i.qty_ordered
            s["kept"] += i.qty_kept
            s["returned"] += i.qty_returned
            if i.condition in ("damaged", "missing"):
                s["damaged"] += i.qty_returned
    partial = [o for o in orders if o.outcome == "partial"]
    return {
        "orders": len(orders),
        "full_keep": sum(1 for o in orders if o.outcome == "full_keep"),
        "partial": len(partial),
        "full_return": sum(1 for o in orders if o.outcome == "full_return"),
        "partial_rate": round(len(partial) / len(orders), 4) if orders else 0.0,
        "kept_revenue": round(sum(o.kept_value - o.discount_allocated for o in orders), 2),
        "returned_value": round(sum(o.returned_value for o in orders), 2),
        "short_collected_total": round(sum(-o.collection_variance for o in orders
                                           if o.collection_variance < 0), 2),
        "refund_due_total": round(sum(o.refund_due for o in orders), 2),
        "damaged_loss_total": round(sum(o.damaged_loss for o in orders), 2),
        "seller_net_total": round(sum(o.seller_net for o in orders), 2),
        "leakage_total": round(sum(o.damaged_loss for o in orders)
                               + sum(-o.collection_variance for o in orders
                                     if o.collection_variance < 0), 2),
        "by_sku": {k: dict(v, keep_rate=round(v["kept"] / v["ordered"], 4)
                           if v["ordered"] else 0.0)
                   for k, v in sorted(by_sku.items())},
    }


def customer_draft(order: Order, lang: str = "en") -> str:
    kept = ", ".join(f"{i.name or i.sku} x{i.qty_kept}" for i in order.items if i.qty_kept)
    back = ", ".join(f"{i.name or i.sku} x{i.qty_returned}"
                     for i in order.items if i.qty_returned)
    if lang == "bn":
        msg = (f"আসসালামু আলাইকুম, অর্ডার {order.order_id}: আপনি রেখেছেন {kept or 'কিছুই নয়'}"
               f" (Tk {order.kept_value:.0f})")
        if back:
            msg += f", ফেরত গেছে {back}"
        msg += f"। মোট পরিশোধযোগ্য Tk {order.payable:.0f}"
        if order.advance_paid:
            msg += f", অগ্রিম Tk {order.advance_paid:.0f} বাদে দরজায় Tk {order.due_at_door:.0f}"
        if order.refund_due:
            msg += f"। আপনার ফেরত পাওনা Tk {order.refund_due:.0f}, আমরা পাঠিয়ে দেব"
        return msg + "। ধন্যবাদ।"
    msg = (f"Assalamu alaikum, order {order.order_id}: you kept {kept or 'nothing'}"
           f" (Tk {order.kept_value:.0f})")
    if back:
        msg += f", returned {back}"
    msg += f". Total payable Tk {order.payable:.0f}"
    if order.advance_paid:
        msg += f", after advance Tk {order.advance_paid:.0f} due at door Tk {order.due_at_door:.0f}"
    if order.refund_due:
        msg += f". Refund due to you Tk {order.refund_due:.0f}, we will send it"
    return msg + ". Thank you."


def courier_note(order: Order) -> str:
    back = ", ".join(f"{i.sku} x{i.qty_returned} ({i.condition})"
                     for i in order.items if i.qty_returned)
    return (f"Order {order.order_id} via {order.courier or 'courier'}: "
            f"collected Tk {order.collected_cash:.0f} of Tk {order.due_at_door:.0f} due; "
            f"returning to seller: {back or 'nothing'}.")


DEMO_CSV = """order_id,phone,courier,sku,name,qty_ordered,qty_kept,unit_price,unit_cost,condition_returned,delivery_customer,return_customer,delivery_seller,return_seller,discount_total,advance_paid,collected_cash,cod_fee_rate,packaging_cost
ORD-1001,01710000001,ExampleCourier,KURTI-M,Kurti M,1,1,1250,700,na,80,0,80,0,0,0,1330,0.01,25
ORD-1001,01710000001,ExampleCourier,KURTI-L,Kurti L,1,0,1250,700,restock,80,0,80,0,0,0,1330,0.01,25
ORD-1001,01710000001,ExampleCourier,SCARF-01,Scarf,1,0,450,200,restock,80,0,80,0,0,0,1330,0.01,25
ORD-1002,01810000002,ExampleCourier,SHOE-42,Shoes 42,1,1,2100,1300,na,0,60,120,60,300,500,1510,0.01,40
ORD-1002,01810000002,ExampleCourier,SHOE-43,Shoes 43,1,0,2100,1300,damaged,0,60,120,60,300,500,1510,0.01,40
ORD-1003,01910000003,ExampleCourier,BAG-01,Bag,2,0,900,500,restock,100,0,100,50,0,200,0,0.01,30
"""


def settle(orders: List[Order], lang: str = "en") -> dict:
    return {
        "summary": summarize(orders),
        "orders": [dict(o.to_dict(), customer_draft=customer_draft(o, lang),
                        courier_note=courier_note(o)) for o in orders],
    }
