"""Tests for retrieval scoring."""

import unittest
from datetime import datetime, timezone

from indus_memory.query import (
    explain,
    filter_records,
    lexical_factor,
    recency_factor,
    score_record,
    search,
    scope_factor,
    tokenize,
)
from indus_memory.records import MemoryRecord, Source

NOW = datetime(2026, 12, 6, 12, 0, 0, tzinfo=timezone.utc)


def record(content, key="global:topic:aspect", category="personal", scope="global",
           created="2026-12-06T10:00:00Z", provenance="stated", tags=None):
    return MemoryRecord(
        content=content,
        category=category,
        scope=scope,
        normalized_key=key,
        source=Source(quote="q", captured_at=created),
        created_at=created,
        updated_at=created,
        provenance=provenance,
        confidence=0.6 if provenance == "inferred" else 0.9,
        tags=tags or [],
    )


class TestTokenize(unittest.TestCase):
    def test_stopwords_removed(self):
        self.assertEqual(tokenize("what do I prefer for the answers"), ["prefer", "answers"])

    def test_empty(self):
        self.assertEqual(tokenize(""), [])


class TestRecency(unittest.TestCase):
    def test_fresh_is_one(self):
        self.assertEqual(recency_factor("2026-12-05T12:00:00Z", NOW), 1.0)

    def test_old_decays(self):
        self.assertLess(recency_factor("2025-01-01T00:00:00Z", NOW), 0.3)

    def test_monotonic(self):
        values = [recency_factor(d, NOW) for d in
                  ("2026-12-05T00:00:00Z", "2026-11-10T00:00:00Z",
                   "2026-09-01T00:00:00Z", "2025-06-01T00:00:00Z")]
        self.assertEqual(values, sorted(values, reverse=True))

    def test_bad_timestamp_is_floor(self):
        self.assertEqual(recency_factor("nonsense", NOW), 0.2)


class TestScope(unittest.TestCase):
    def test_exact_match(self):
        r = record("x", key="project:a:t:s", scope="project:a")
        self.assertEqual(scope_factor(r, "project:a"), 1.0)

    def test_global_is_partial(self):
        r = record("x")
        self.assertEqual(scope_factor(r, "project:a"), 0.6)

    def test_other_project_is_penalised(self):
        r = record("x", key="project:b:t:s", scope="project:b")
        self.assertEqual(scope_factor(r, "project:a"), 0.1)


class TestLexical(unittest.TestCase):
    def test_full_overlap(self):
        r = record("prefers concise answers")
        self.assertEqual(lexical_factor(["concise", "answers"], r), 1.0)

    def test_partial_overlap(self):
        r = record("prefers concise answers")
        self.assertAlmostEqual(lexical_factor(["concise", "database"], r), 0.5)

    def test_tags_count(self):
        r = record("unrelated text", tags=["database"])
        self.assertEqual(lexical_factor(["database"], r), 1.0)

    def test_key_counts(self):
        r = record("unrelated text", key="project:billing-api:database:choice")
        self.assertGreater(lexical_factor(["billing"], r), 0.0)


class TestScore(unittest.TestCase):
    def test_score_in_range(self):
        for r in (record("concise answers"), record("x", provenance="inferred")):
            value = score_record(r, ["concise"], now=NOW)
            self.assertGreaterEqual(value, 0.0)
            self.assertLessEqual(value, 1.0)

    def test_stated_beats_inferred(self):
        stated = record("prefers concise answers")
        inferred = record("prefers concise answers", provenance="inferred")
        self.assertGreater(
            score_record(stated, ["concise"], now=NOW),
            score_record(inferred, ["concise"], now=NOW),
        )

    def test_decision_outranks_episodic(self):
        decision = record("chose postgres", category="decision")
        episodic = record("chose postgres", category="episodic")
        self.assertGreater(
            score_record(decision, ["postgres"], now=NOW),
            score_record(episodic, ["postgres"], now=NOW),
        )

    def test_recent_beats_old(self):
        new = record("prefers concise answers", created="2026-12-05T00:00:00Z")
        old = record("prefers concise answers", created="2025-01-01T00:00:00Z")
        self.assertGreater(
            score_record(new, ["concise"], now=NOW),
            score_record(old, ["concise"], now=NOW),
        )

    def test_explain_breaks_down_factors(self):
        factors = explain(record("prefers concise answers"), "concise")
        self.assertEqual(
            set(factors), {"scope", "lexical", "recency", "importance", "provenance", "total"}
        )


class TestSearch(unittest.TestCase):
    def setUp(self):
        self.records = [
            record("Prefers TypeScript over JavaScript for new projects",
                   key="global:communication:language"),
            record("Chose Postgres over SQLite for billing-api",
                   key="project:billing-api:database:choice",
                   category="decision", scope="project:billing-api"),
            record("Auth uses JWT with refresh tokens",
                   key="project:billing-api:auth:mechanism",
                   category="project", scope="project:billing-api"),
        ]

    def test_relevant_result_first(self):
        results = search(self.records, "what database for billing")
        self.assertTrue(results)
        self.assertIn("Postgres", results[0][0].content)

    def test_scope_boosts_active_project(self):
        results = search(self.records, "database", active_scope="project:billing-api")
        self.assertEqual(results[0][0].scope, "project:billing-api")

    def test_limit_respected(self):
        self.assertLessEqual(len(search(self.records, "billing", limit=1)), 1)

    def test_no_match_returns_empty_not_invented(self):
        self.assertEqual(search(self.records, "quantum chromodynamics"), [])

    def test_results_sorted_descending(self):
        scores = [s for _r, s in search(self.records, "billing postgres jwt")]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_inactive_excluded_by_default(self):
        inactive = record("Old database choice", key="global:old:x")
        inactive.validity.status = "expired"
        results = search([inactive], "database")
        self.assertEqual(results, [])

    def test_inactive_included_on_request(self):
        inactive = record("Old database choice", key="global:old:x")
        inactive.validity.status = "expired"
        results = search([inactive], "database", include_inactive=True)
        self.assertEqual(len(results), 1)


class TestFilter(unittest.TestCase):
    def test_category_filter(self):
        records = [record("a", category="personal"), record("b", category="episodic")]
        kept = filter_records(records, categories=["personal"])
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0].category, "personal")

    def test_scope_filter_keeps_global(self):
        records = [record("a"), record("b", key="project:x:t:s", scope="project:x")]
        kept = filter_records(records, active_scope="project:y")
        self.assertEqual([r.content for r in kept], ["a"])


if __name__ == "__main__":
    unittest.main()
