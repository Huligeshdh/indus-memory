"""Tests for the retrieval benchmark harness.

These assert that the harness works and that quality has not regressed below a floor.
The numbers themselves are reported, not asserted as fixed values.
"""

import unittest

from indus_memory import benchmark


class TestBenchmarkHarness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = benchmark.load_dataset()
        cls.report = benchmark.evaluate(cls.dataset, k=5)

    def test_dataset_loads(self):
        self.assertIn("records", self.dataset)
        self.assertIn("queries", self.dataset)
        self.assertGreater(len(self.dataset["records"]), 20)

    def test_records_are_valid(self):
        records = benchmark.build_records(self.dataset)
        for record in records:
            record.validate()

    def test_all_queries_evaluated(self):
        self.assertEqual(len(self.report.outcomes), len(self.dataset["queries"]))

    def test_recall_floor(self):
        """A regression below this means retrieval broke, not that the set changed."""
        self.assertGreaterEqual(self.report.recall_at_k, 0.80)

    def test_negative_accuracy(self):
        self.assertEqual(self.report.negative_accuracy, 1.0)

    def test_mrr_floor(self):
        self.assertGreaterEqual(self.report.mrr, 0.70)

    def test_metrics_in_range(self):
        for value in (self.report.recall_at_k, self.report.precision_at_k,
                      self.report.mrr, self.report.negative_accuracy):
            self.assertGreaterEqual(value, 0.0)
            self.assertLessEqual(value, 1.0)

    def test_report_renders(self):
        text = benchmark.format_report(self.report, verbose=True)
        self.assertIn("recall@5", text)
        self.assertIn("negative accuracy", text)

    def test_json_output(self):
        import contextlib
        import io
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            benchmark.main(["--json"])
        import json
        payload = json.loads(buffer.getvalue())
        self.assertEqual(payload["k"], 5)
        self.assertIn("recall_at_k", payload)

    def test_k_is_respected(self):
        report = benchmark.evaluate(self.dataset, k=1)
        for outcome in report.outcomes:
            self.assertLessEqual(len(outcome.retrieved), 1)


if __name__ == "__main__":
    unittest.main()
