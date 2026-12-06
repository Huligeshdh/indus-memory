"""Consolidation: merge duplicates, decay stale memories, keep the store honest.

A memory store left alone grows into a pile of near-identical records and stale
facts. Consolidation is the maintenance pass that prevents that. It never deletes —
it merges and expires, and every action lands in the audit log.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from .records import MemoryRecord

#: Episodic memories older than this are expired during consolidation.
DEFAULT_EPISODIC_RETENTION_DAYS = 365

#: Personal facts are reviewed, never auto-expired.
NEVER_EXPIRE = {"personal", "rule", "decision", "project"}


@dataclass
class ConsolidationReport:
    """What a consolidation pass actually did."""

    scanned: int = 0
    merged: int = 0
    merged_mentions: int = 0
    expired: int = 0
    unchanged: int = 0
    details: List[str] = field(default_factory=list)

    def summary(self) -> str:
        return (
            f"scanned {self.scanned}, merged {self.merged} "
            f"({self.merged_mentions} mentions folded), "
            f"expired {self.expired}, unchanged {self.unchanged}"
        )


def _parse(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.strptime(value.replace("Z", "")[:19], "%Y-%m-%dT%H:%M:%S").replace(
            tzinfo=timezone.utc
        )
    except ValueError:
        return None


def find_duplicate_groups(
    records: List[MemoryRecord],
) -> Dict[Tuple[str, str], List[MemoryRecord]]:
    """Group active records that share a key *and* identical content."""
    groups: Dict[Tuple[str, str], List[MemoryRecord]] = {}
    for record in records:
        if not record.is_active:
            continue
        groups.setdefault((record.normalized_key, record.hash), []).append(record)
    return {key: group for key, group in groups.items() if len(group) > 1}


def consolidate(
    store,
    episodic_retention_days: int = DEFAULT_EPISODIC_RETENTION_DAYS,
    now: Optional[datetime] = None,
    dry_run: bool = False,
) -> ConsolidationReport:
    """Run a consolidation pass over the store.

    Two operations, both reversible from history:

    1. **Merge duplicates** — records with the same key and identical content are
       folded into the oldest one, whose ``mention_count`` absorbs the rest.
    2. **Expire stale episodes** — episodic records past their retention window are
       marked ``expired``. Personal facts, decisions, projects and rules never expire
       automatically.

    ``dry_run=True`` reports what would happen without writing anything.
    """
    now = now or datetime.now(timezone.utc)
    report = ConsolidationReport()

    records = store.all_records(include_inactive=False)
    report.scanned = len(records)

    # 1. Duplicates ------------------------------------------------------
    groups = find_duplicate_groups(records)
    handled: set = set()
    for (key, _hash), group in groups.items():
        group.sort(key=lambda r: (r.created_at, r.id))
        keeper, extras = group[0], group[1:]
        absorbed = sum(r.mention_count for r in extras)
        report.details.append(
            f"merge {keeper.id} <- {', '.join(r.id for r in extras)} ({key})"
        )
        if not dry_run:
            store.bump_mention(keeper.id, times=absorbed)
            for extra in extras:
                store.set_validity(
                    extra.id, "expired",
                    note=f"duplicate of {keeper.id}, folded during consolidation",
                )
        handled.update(r.id for r in extras)
        report.merged += 1
        report.merged_mentions += absorbed

    # 2. Decay -----------------------------------------------------------
    cutoff = now - timedelta(days=episodic_retention_days)
    for record in records:
        if record.id in handled:
            continue
        if record.category in NEVER_EXPIRE:
            continue
        if record.category != "episodic":
            continue
        created = _parse(record.created_at)
        if created is None or created >= cutoff:
            continue
        report.details.append(
            f"expire {record.id} (episodic, created {record.created_at[:10]})"
        )
        if not dry_run:
            store.set_validity(
                record.id, "expired",
                note=f"episodic retention exceeded ({episodic_retention_days} days)",
            )
        report.expired += 1

    report.unchanged = max(
        report.scanned - report.merged - report.merged_mentions - report.expired, 0
    )
    return report


def stale_episodic(
    store, retention_days: int = DEFAULT_EPISODIC_RETENTION_DAYS,
    now: Optional[datetime] = None,
) -> List[MemoryRecord]:
    """Episodic records that a consolidation pass would expire."""
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=retention_days)
    out = []
    for record in store.all_records(include_inactive=False):
        if record.category != "episodic":
            continue
        created = _parse(record.created_at)
        if created is not None and created < cutoff:
            out.append(record)
    return out
