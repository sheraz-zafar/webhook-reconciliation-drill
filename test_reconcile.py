"""Run with python3 -m unittest -v."""
from itertools import permutations
import json
from pathlib import Path
import subprocess
import sys
import unittest

from reconcile import reconcile

ROOT = Path(__file__).resolve().parent


def fixture(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


class DrillTest(unittest.TestCase):
    def setUp(self):
        self.delivered = fixture("webhook-delivered.json")
        self.replayed = fixture("webhook-replayed.json")
        self.provider = fixture("provider-snapshot.json")

    def test_missing_refund(self):
        report = reconcile(self.delivered, self.provider)
        self.assertFalse(report["ok"])
        self.assertEqual(report["duplicates_ignored"], 1)
        self.assertEqual((report["webhook_cents"], report["provider_cents"]), (950, 700))
        self.assertEqual(report["missing_operations"], [("refund", "demo_refund_2")])
        self.assertEqual(report["payment_differences"][0]["delta_cents"], 250)

    def test_replay_all_delivery_orders(self):
        original = reconcile(self.replayed, self.provider)
        self.assertTrue(original["ok"])
        self.assertEqual((original["webhook_cents"], original["provider_cents"]), (700, 700))
        for order in permutations(self.replayed):
            self.assertEqual(reconcile(order, self.provider), original)

    def test_distinct_delivery_ids_same_operation(self):
        alias = dict(self.replayed[1], event_id="demo_alias")
        report = reconcile([*self.replayed, alias], self.provider)
        self.assertTrue(report["ok"])
        self.assertEqual(report["duplicates_ignored"], 2)

    def test_reused_delivery_or_operation_id_with_conflict(self):
        capture = self.replayed[1]
        for bad in (dict(capture, amount_cents=777),
                    dict(capture, amount_cents=777, event_id="demo_alias")):
            with self.assertRaisesRegex(ValueError, "ID reused"):
                reconcile([*self.replayed, bad], self.provider)

    def test_equal_totals_can_hide_missing_operations(self):
        report = reconcile([], [
            {"payment_id": "demo", "captures": {"capture": 250}, "refunds": {"refund": 250}}
        ])
        self.assertEqual(report["webhook_cents"], report["provider_cents"])
        self.assertFalse(report["ok"])
        self.assertEqual(report["missing_operations"], [("capture", "capture"), ("refund", "refund")])

    def test_conflicting_snapshot_operation(self):
        self.provider[0]["refunds"]["demo_refund_2"] = 251
        report = reconcile(self.replayed, self.provider)
        self.assertFalse(report["ok"])
        self.assertEqual(report["conflicting_operations"], [("refund", "demo_refund_2")])

    def test_reject_non_integer_cents(self):
        for invalid in (True, 1.25, 0, -5, "300"):
            bad = dict(self.delivered[0], amount_cents=invalid)
            with self.assertRaises(ValueError):
                reconcile([bad], self.provider)

    def test_documented_cli(self):
        for args, status, ok in (([], 1, False),
                (["webhook-replayed.json"], 0, True)):
            run = subprocess.run([sys.executable, "reconcile.py", *args],
                                 cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(run.returncode, status, run.stderr)
            self.assertIs(json.loads(run.stdout)["ok"], ok)


if __name__ == "__main__":
    unittest.main()
