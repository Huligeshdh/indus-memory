"""Retrieval: filtering and the five-factor ranking.

Phase 2 implements the same rubric the skill describes, in code, so the CLI and the
agent agree on what "relevant" means. Embeddings are deliberately absent — lexical
scoring is offline, deterministic and reproducible, which is what a benchmark needs.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .records import MemoryRecord

#: Weights from skill/references/retrieval.md. They sum to 1.0.
WEIGHTS = {
    "scope": 0.30,
    "lexical": 0.30,
    "recency": 0.15,
    "importance": 0.15,
    "provenance": 0.10,
}

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "of", "at", "by", "for", "with",
    "about", "into", "to", "from", "in", "on", "is", "are", "was", "were", "be",
    "been", "being", "do", "does", "did", "have", "has", "had", "i", "me", "my",
    "we", "our", "you", "your", "it", "its", "this", "that", "these", "those",
    "what", "which", "who", "when", "where", "why", "how", "can", "could", "would",
    "should", "will", "shall", "may", "might", "not", "no", "yes", "so", "then",
    "than", "there", "their", "them", "he", "she", "his", "her", "they", "us",
}

IMPORTANCE = {
    "rule": 1.0,
    "decision": 1.0,
    "project": 0.8,
    "personal": 0.8,
    "episodic": 0.5,
}

PROVENANCE_SCORE = {"stated": 1.0, "confirmed": 0.7, "inferred": 0.3}

_WORD_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> List[str]:
    """Lowercase word tokens with stopwords removed."""
    return [t for t in _WORD_RE.findall((text or "").lower()) if t not in STOPWORDS]


def _parse_ts(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.strptime(value.replace("Z", "")[:19], "%Y-%m-%dT%H:%M:%S").replace(
            tzinfo=timezone.utc
        )
    except ValueError:
        return None


def recency_factor(created_at: Optional[str], now: Optional[datetime] = None) -> float:
    """1.0 under a week old, decaying to 0.2 past a year."""
    stamp = _parse_ts(created_at)
    if stamp is None:
        return 0.2
    now = now or datetime.now(timezone.utc)
    age_days = max((now - stamp).total_seconds() / 86400.0, 0.0)
    if age_days < 7:
        return 1.0
    if age_days < 30:
        return 0.8
    if age_days < 90:
        return 0.6
    if age_days < 365:
        return 0.4
    return 0.2


def scope_factor(record: MemoryRecord, active_scope: Optional[str]) -> float:
    if active_scope is None:
        return 1.0 if record.scope == "global" else 0.7
    if record.scope == active_scope:
        return 1.0
    if record.scope == "global":
        return 0.6
    return 0.1


def lexical_factor(query_tokens: Sequence[str], record: MemoryRecord) -> float:
    """Share of the query's distinctive words that appear in the record."""
    if not query_tokens:
        return 0.0
    haystack = set(tokenize(record.content))
    haystack |= set(tokenize(record.normalized_key.replace(":", " ").replace("-", " ")))
    haystack |= {t.lower() for tag in record.tags for t in tokenize(tag)}
    hits = sum(1 for token in query_tokens if token in haystack)
    return hits / len(query_tokens)


def score_record(
    record: MemoryRecord,
    query_tokens: Sequence[str],
    active_scope: Optional[str] = None,
    now: Optional[datetime] = None,
) -> float:
    """Weighted relevance score in 0.0–1.0."""
    return (
        WEIGHTS["scope"] * scope_factor(record, active_scope)
        + WEIGHTS["lexical"] * lexical_factor(query_tokens, record)
        + WEIGHTS["recency"] * recency_factor(record.created_at, now)
        + WEIGHTS["importance"] * IMPORTANCE.get(record.category, 0.5)
        + WEIGHTS["provenance"] * PROVENANCE_SCORE.get(record.provenance, 0.3)
    )


def filter_records(
    records: Iterable[MemoryRecord],
    active_scope: Optional[str] = None,
    include_inactive: bool = False,
    categories: Optional[Sequence[str]] = None,
) -> List[MemoryRecord]:
    """Narrow before scoring. Never rank the whole store."""
    out = []
    for record in records:
        if not include_inactive and not record.is_active:
            continue
        if categories and record.category not in categories:
            continue
        if active_scope and record.scope not in {active_scope, "global"}:
            continue
        out.append(record)
    return out


def search(
    records: Iterable[MemoryRecord],
    query: str,
    active_scope: Optional[str] = None,
    limit: int = 8,
    min_score: float = 0.0,
    include_inactive: bool = False,
) -> List[Tuple[MemoryRecord, float]]:
    """Rank records against a query. Returns ``(record, score)`` pairs, best first."""
    query_tokens = tokenize(query)
    if not query_tokens:
        # A query made entirely of stopwords cannot match anything. Returning
        # everything would be noise; returning nothing is the honest answer.
        return []

    candidates = filter_records(
        records, active_scope=active_scope, include_inactive=include_inactive
    )
    now = datetime.now(timezone.utc)

    scored: List[Tuple[MemoryRecord, float]] = []
    for record in candidates:
        # A record that shares no word with the query is not a match, however
        # recent or important it is. Without this gate, "no relevant memories"
        # could never be said, and the agent would surface noise as recall.
        if lexical_factor(query_tokens, record) <= 0.0:
            continue
        value = score_record(record, query_tokens, active_scope, now)
        if value >= min_score:
            scored.append((record, value))

    scored.sort(key=lambda pair: (-pair[1], pair[0].id))
    return scored[:limit]


def explain(
    record: MemoryRecord,
    query: str,
    active_scope: Optional[str] = None,
) -> Dict[str, float]:
    """Factor breakdown for one record. Useful for debugging a ranking."""
    tokens = tokenize(query)
    now = datetime.now(timezone.utc)
    return {
        "scope": scope_factor(record, active_scope),
        "lexical": lexical_factor(tokens, record),
        "recency": recency_factor(record.created_at, now),
        "importance": IMPORTANCE.get(record.category, 0.5),
        "provenance": PROVENANCE_SCORE.get(record.provenance, 0.3),
        "total": score_record(record, tokens, active_scope, now),
    }
