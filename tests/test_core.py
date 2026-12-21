# SPDX-License-Identifier: MIT
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from partial_cod_settler.core import (  # noqa: E402
    DEMO_CSV, customer_draft, mask_phone, parse_csv, settle, summarize)

ROOT = Path(__file__).resolve().parents[1]


def one(csv_text):
    return parse_csv(csv_text)[0]


HEADER = ("order_id,phone,courier,sku,name,qty_ordered,qty_kept,unit_price,unit_cost,"
          "condition_returned,delivery_customer,return_customer,delivery_seller,"
          "return_seller,discount_total,advance_paid,collected_cash,cod_fee_rate,"
          "packaging_cost\n")


class TestSettle(unittest.TestCase):
    def setUp(self):
        self.orders = parse_csv(DEMO_CSV)
        self.by_id = {o.order_id: o for o in self.orders}

    def test_demo_order_count(self):
        self.assertEqual(len(self.orders), 3)

    def test_partial_outcome(self):
        self.assertEqual(self.by_id["ORD-1001"].outcome, "partial")
        self.assertEqual(self.by_id["ORD-1003"].outcome, "full_return")

    def test_payable_partial(self):
        # kept 1250 + delivery 80
        self.assertEqual(self.by_id["ORD-1001"].payable, 1330)

    def test_discount_allocated_by_kept_share(self):
        self.assertEqual(self.by_id["ORD-1002"].discount_allocated, 150)
        self.assertEqual(self.by_id["ORD-1002"].payable, 2010)
        self.assertEqual(self.by_id["ORD-1002"].due_at_door, 1510)

    def test_exact_collection_zero_variance(self):
        self.assertEqual(self.by_id["ORD-1001"].collection_variance, 0)
        self.assertEqual(self.by_id["ORD-1002"].collection_variance, 0)

    def test_refund_due_full_return_with_advance(self):
        o = self.by_id["ORD-1003"]
        self.assertEqual(o.payable, 100)
        self.assertEqual(o.refund_due, 100)
        self.assertIn("refund_due", o.flags())

    def test_damaged_loss_and_flag(self):
        o = self.by_id["ORD-1002"]
        self.assertEqual(o.damaged_loss, 1300)
        self.assertIn("damaged_return", o.flags())

    def test_restock_list_excludes_damaged(self):
        self.assertEqual(self.by_id["ORD-1002"].restock(), [])
        self.assertEqual(len(self.by_id["ORD-1001"].restock()), 2)

    def test_keep_rate(self):
        self.assertAlmostEqual(self.by_id["ORD-1001"].keep_rate, 1 / 3, places=3)

    def test_seller_net_partial(self):
        o = self.by_id["ORD-1001"]
        # margin 550 - delivery 80 - cod fee 13.3 - packaging 25
        self.assertAlmostEqual(o.seller_net, 431.7, places=1)

    def test_summary(self):
        s = summarize(self.orders)
        self.assertEqual(s["partial"], 2)
        self.assertEqual(s["full_return"], 1)
        self.assertEqual(s["damaged_loss_total"], 1300)
        self.assertEqual(s["refund_due_total"], 100)
        self.assertIn("KURTI-L", s["by_sku"])

    def test_short_and_over_collected(self):
        short = one(HEADER + "A,0171,C,S,Item,1,1,1000,500,na,0,0,0,0,0,0,800,0,0\n")
        self.assertIn("short_collected", short.flags())
        over = one(HEADER + "A,0171,C,S,Item,1,1,1000,500,na,0,0,0,0,0,0,1200,0,0\n")
        self.assertIn("over_collected", over.flags())

    def test_ungraded_return_flag(self):
        o = one(HEADER + "A,0171,C,S,Item,2,1,1000,500,na,0,0,0,0,0,0,1000,0,0\n")
        self.assertIn("ungraded_return", o.flags())

    def test_missing_counts_as_loss(self):
        o = one(HEADER + "A,0171,C,S,Item,2,1,1000,500,missing,0,0,0,0,0,0,1000,0,0\n")
        self.assertEqual(o.damaged_loss, 500)
        self.assertIn("missing_return", o.flags())

    def test_kept_exceeds_ordered_clamped(self):
        o = one(HEADER + "A,0171,C,S,Item,1,3,1000,500,na,0,0,0,0,0,0,1000,0,0\n")
        self.assertEqual(o.items[0].qty_kept, 1)
        self.assertIn("kept_exceeds_ordered", o.warnings)

    def test_inconsistent_order_field_warns(self):
        o = one(HEADER + "A,0171,C,S,Item,1,1,1000,500,na,80,0,80,0,0,0,1080,0,0\n"
                "A,0171,C,T,Item2,1,0,500,200,restock,120,0,80,0,0,0,1080,0,0\n")
        self.assertIn("inconsistent_delivery_customer", o.warnings)

    def test_unknown_condition(self):
        o = one(HEADER + "A,0171,C,S,Item,2,1,1000,500,broken,0,0,0,0,0,0,1000,0,0\n")
        self.assertIn("unknown_condition", o.warnings)

    def test_mask_phone(self):
        self.assertEqual(mask_phone("01710000001"), "017****001")
        self.assertNotIn("01710000001", json.dumps(settle(self.orders)))

    def test_customer_drafts_en_bn(self):
        o = self.by_id["ORD-1003"]
        self.assertIn("Refund due", customer_draft(o, "en"))
        self.assertIn("ফেরত", customer_draft(o, "bn"))

    def test_full_keep_no_partial_flag(self):
        o = one(HEADER + "A,0171,C,S,Item,1,1,1000,500,na,0,0,0,0,0,0,1000,0,0\n")
        self.assertEqual(o.outcome, "full_keep")
        self.assertNotIn("partial_delivery", o.flags())

    def test_empty_input(self):
        self.assertEqual(parse_csv(HEADER), [])
        self.assertEqual(summarize([])["orders"], 0)

    def test_cli_demo_json_and_strict(self):
        env = {"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"}
        ok = subprocess.run([sys.executable, "-m", "partial_cod_settler", "demo",
                             "--format", "json"], capture_output=True, text=True, env=env)
        self.assertEqual(ok.returncode, 0)
        self.assertEqual(json.loads(ok.stdout)["summary"]["orders"], 3)
        strict = subprocess.run([sys.executable, "-m", "partial_cod_settler", "demo",
                                 "--strict"], capture_output=True, text=True, env=env)
        self.assertEqual(strict.returncode, 2)  # demo has damaged loss + refund

    def test_cli_settle_example_file(self):
        env = {"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"}
        run = subprocess.run([sys.executable, "-m", "partial_cod_settler", "settle",
                              "--input", str(ROOT / "examples" / "partial.csv"),
                              "--format", "md"], capture_output=True, text=True, env=env)
        self.assertEqual(run.returncode, 0)
        self.assertIn("ORD-1001", run.stdout)


if __name__ == "__main__":
    unittest.main()
