"""Retrieval benchmark: recall@k, precision@k, MRR, and negative-query accuracy.

The point of this module is to produce a number that can be checked. Run it:

    python -m indus_memory.benchmark
    python -m indus_memory.benchmark --k 3 --verbose

The golden set lives in ``bench/golden.json``. Records are matched by
``normalized_key`` rather than by generated id, so the set stays stable.

Reported honestly: if recall is mediocre, the number says so. A benchmark that
cannot fail is not a benchmark.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from .query import search
from .records import MemoryRecord, Source

DEFAULT_DATASET = Path(__file__).resolve().parent.parent / "bench" / "golden.json"


# --------------------------------------------------------------------------- model


@dataclass
class QueryOutcome:
    query: str
    expected: List[str]
    retrieved: List[str]
    recall: float
    precision: float
    reciprocal_rank: float
    is_negative: bool
    passed: bool


@dataclass
class BenchmarkReport:
    k: int
    outcomes: List[QueryOutcome] = field(default_factory=list)

    # -- aggregates ------------------------------------------------------

    @property
    def positives(self) -> List[QueryOutcome]:
        return [o for o in self.outcomes if not o.is_negative]

    @property
    def negatives(self) -> List[QueryOutcome]:
        return [o for o in self.outcomes if o.is_negative]

    def _mean(self, values: List[float]) -> float:
        return sum(values) / len(values) if values else 0.0

    @property
    def recall_at_k(self) -> float:
        return self._mean([o.recall for o in self.positives])

    @property
    def precision_at_k(self) -> float:
        return self._mean([o.precision for o in self.positives])

    @property
    def mrr(self) -> float:
        return self._mean([o.reciprocal_rank for o in self.positives])

    @property
    def negative_accuracy(self) -> float:
        negatives = self.negatives
        if not negatives:
            return 0.0
        return sum(1 for o in negatives if o.passed) / len(negatives)

    @property
    def exact_match_rate(self) -> float:
        """Share of positive queries where the top result is an expected one."""
        positives = self.positives
        if not positives:
            return 0.0
        hits = sum(1 for o in positives if o.reciprocal_rank == 1.0)
        return hits / len(positives)


# --------------------------------------------------------------------------- loading


def load_dataset(path: Optional[Path] = None) -> Dict[str, Any]:
    """Load the golden set from disk."""
    dataset_path = Path(path) if path else DEFAULT_DATASET
    if not dataset_path.exists():
        raise FileNotFoundError(f"benchmark dataset not found: {dataset_path}")
    with dataset_path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def build_records(dataset: Dict[str, Any]) -> List[MemoryRecord]:
    """Materialise golden-set entries as records, without touching a store."""
    records: List[MemoryRecord] = []
    for index, row in enumerate(dataset.get("records", [])):
        created = row.get("created", "2026-12-01T00:00:00Z")
        record = MemoryRecord(
            id=f"mem_BENCH{index:04d}",
            content=row["content"],
            category=row.get("category", "episodic"),
            scope=row.get("scope", "global"),
            normalized_key=row["key"],
            source=Source(
                conversation_id="benchmark",
                channel="bench",
                captured_at=created,
                quote=row.get("quote", row["content"]),
            ),
            created_at=created,
            updated_at=created,
            confidence=row.get("confidence", 0.9),
            provenance=row.get("provenance", "stated"),
            sensitivity=row.get("sensitivity", "private"),
            language=row.get("language", "en"),
            tags=row.get("tags", []),
        )
        if record.category == "rule":
            record.approval.required = True
            record.approval.approved_by = "benchmark"
            record.approval.approved_at = created
        record.ensure_hash()
        records.append(record)
    return records


# -------------------------------------------------------------------------- running


def evaluate(dataset: Dict[str, Any], k: int = 5) -> BenchmarkReport:
    """Run every query in the dataset and aggregate the metrics."""
    records = build_records(dataset)
    report = BenchmarkReport(k=k)

    for row in dataset.get("queries", []):
        query = row["q"]
        expected = list(row.get("expected", []))
        scope = row.get("scope")
        is_negative = not expected

        results = search(records, query, active_scope=scope, limit=k)
        retrieved = [record.normalized_key for record, _score in results]

        if is_negative:
            report.outcomes.append(
                QueryOutcome(
                    query=query,
                    expected=[],
                    retrieved=retrieved,
                    recall=1.0 if not retrieved else 0.0,
                    precision=1.0 if not retrieved else 0.0,
                    reciprocal_rank=1.0 if not retrieved else 0.0,
                    is_negative=True,
                    passed=not retrieved,
                )
            )
            continue

        hits = [key for key in retrieved if key in expected]
        recall = len(set(hits)) / len(set(expected)) if expected else 0.0
        precision = len(hits) / len(retrieved) if retrieved else 0.0

        rr = 0.0
        for rank, key in enumerate(retrieved, start=1):
            if key in expected:
                rr = 1.0 / rank
                break

        report.outcomes.append(
            QueryOutcome(
                query=query,
                expected=expected,
                retrieved=retrieved,
                recall=recall,
                precision=precision,
                reciprocal_rank=rr,
                is_negative=False,
                passed=recall > 0.0,
            )
        )

    return report


# ------------------------------------------------------------------------ reporting


def format_report(report: BenchmarkReport, verbose: bool = False) -> str:
    lines: List[str] = []
    lines.append("Indus Memory — retrieval benchmark")
    lines.append("=" * 46)
    lines.append(f"k = {report.k}   queries = {len(report.outcomes)} "
                 f"({len(report.positives)} positive, {len(report.negatives)} negative)")
    lines.append("")
    lines.append(f"  recall@{report.k}          {report.recall_at_k:.3f}")
    lines.append(f"  precision@{report.k}       {report.precision_at_k:.3f}")
    lines.append(f"  MRR                   {report.mrr:.3f}")
    lines.append(f"  exact match (top-1)   {report.exact_match_rate:.3f}")
    lines.append(f"  negative accuracy     {report.negative_accuracy:.3f}")
    lines.append("")

    if verbose:
        lines.append("Per query:")
        for outcome in report.outcomes:
            mark = "ok " if outcome.passed else "MISS"
            if outcome.is_negative:
                detail = "empty" if not outcome.retrieved else f"{len(outcome.retrieved)} returned"
            else:
                detail = f"recall={outcome.recall:.2f} rr={outcome.reciprocal_rank:.2f}"
            lines.append(f"  [{mark}] {outcome.query}")
            lines.append(f"         {detail}")
            if not outcome.passed and not outcome.is_negative:
                lines.append(f"         expected: {', '.join(outcome.expected)}")
                lines.append(f"         got:      {', '.join(outcome.retrieved) or '(none)'}")
        lines.append("")

    lines.append("Method: five-factor lexical scoring (scope, lexical overlap, recency,")
    lines.append("importance, provenance). No embeddings. Records matched by normalized_key.")
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="indus-memory-benchmark",
        description="Measure retrieval accuracy against the golden set.",
    )
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--dataset", default=None)
    parser.add_argument("--verbose", "-v", action="store_true")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)

    dataset = load_dataset(Path(args.dataset) if args.dataset else None)
    report = evaluate(dataset, k=args.k)

    if args.json:
        print(json.dumps(
            {
                "k": report.k,
                "queries": len(report.outcomes),
                "positives": len(report.positives),
                "negatives": len(report.negatives),
                "recall_at_k": round(report.recall_at_k, 4),
                "precision_at_k": round(report.precision_at_k, 4),
                "mrr": round(report.mrr, 4),
                "exact_match_top1": round(report.exact_match_rate, 4),
                "negative_accuracy": round(report.negative_accuracy, 4),
            },
            indent=2,
        ))
    else:
        print(format_report(report, verbose=args.verbose))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
