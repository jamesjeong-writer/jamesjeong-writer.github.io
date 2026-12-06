"""예산 가드 검사: 실제 API 호출 없이 실행된다.  python -m unittest discover -s tests"""
import tempfile
import unittest
from pathlib import Path

from api_connectors.common import BudgetError, Ledger, mask

CFG = {"budget": {"daily_limit": 5.0, "monthly_limit": 8.0, "approval_over": 2.0, "max_retries_per_job": 1}}


class BudgetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(path=Path(self.tmp.name) / "ledger.jsonl", config=CFG)

    def tearDown(self):
        self.tmp.cleanup()

    def g(self, est, label="shotA", approve=False):
        return self.ledger.guard(service="fal", model="m", project="p", label=label, estimate=est, approve=approve)

    def test_zero_price_blocked(self):
        with self.assertRaises(BudgetError):
            self.g(0)

    def test_approval_needed_over_threshold(self):
        with self.assertRaises(BudgetError):
            self.g(2.5)
        self.g(2.5, approve=True)

    def test_daily_limit(self):
        self.g(1.5, "a"); self.g(1.5, "b"); self.g(1.5, "c")
        with self.assertRaises(BudgetError):
            self.g(1.5, "d")

    def test_actual_cost_replaces_estimate(self):
        job = self.g(1.5, "a")
        self.ledger.update(job, status="completed", actual=0.1)
        self.g(1.5, "b"); self.g(1.5, "c"); self.g(1.5, "d")  # 0.1 + 4.5 = 4.6 <= 5

    def test_retry_limit(self):
        self.g(0.5); self.g(0.5)
        with self.assertRaises(BudgetError):
            self.g(0.5)

    def test_blocked_rows_do_not_count(self):
        with self.assertRaises(BudgetError):
            self.g(3.0, "x")
        self.g(1.0, "y")
        self.assertAlmostEqual(self.ledger.spent(__import__("datetime").date.today()), 1.0)

    def test_mask(self):
        s = mask("Authorization: Key abc123:def https://x.io/f.mp4?X-Amz-Signature=zz")
        self.assertNotIn("abc123", s)
        self.assertNotIn("zz", s)


if __name__ == "__main__":
    unittest.main()
