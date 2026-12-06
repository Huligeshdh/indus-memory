"""The local store: append-only JSONL files under a directory.

Design notes
------------
* One record per line, one line per version. Reads take the **last** line per ``id``,
  which is what makes updates append-only and merges conflict-free.
* Deleting rewrites the shard (the content genuinely goes) and appends a tombstone to
  the audit log (the fact of deletion survives).
* Nothing here talks to the network. GitHub sync is a separate, explicit step.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence

from .records import (
    _KEY_RE,
    VALIDITY_STATUSES,
    MemoryRecord,
    RuleProposal,
    Source,
    ValidationError,
    utcnow,
)

MANIFEST_NAME = "MANIFEST.json"
DEFAULT_MODE = "local"
DEFAULT_L0 = "paste"


class StoreError(Exception):
    """Base class for store problems."""


class NotFoundError(StoreError):
    """No record with that id exists."""


class ConflictError(StoreError):
    """An operation would violate a store invariant."""


# --------------------------------------------------------------------------- helpers


def _now_month() -> str:
    return utcnow()[:7]


def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
    """Read a JSONL file, skipping blank lines. Malformed lines raise."""
    if not path.exists():
        return []
    out: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise StoreError(f"{path}:{lineno}: invalid JSON — {exc}") from exc
    return out


def _append_jsonl(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(payload, ensure_ascii=False) + "\n")


def _write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


# ----------------------------------------------------------------------------- store


class Store:
    """A local Indus Memory store rooted at a directory."""

    def __init__(self, root: os.PathLike | str):
        self.root = Path(root).expanduser().resolve()
        self._manifest_cache: Optional[Dict[str, Any]] = None

    # -- lifecycle -------------------------------------------------------

    @classmethod
    def init(
        cls,
        root: os.PathLike | str,
        mode: str = DEFAULT_MODE,
        l0: str = DEFAULT_L0,
        overwrite: bool = False,
    ) -> "Store":
        """Create a new store. Refuses to touch an existing one unless ``overwrite``."""
        store = cls(root)
        if store.root.exists() and any(store.root.iterdir()):
            if not overwrite:
                raise ConflictError(
                    f"{store.root} already exists and is not empty; "
                    "use Store.open() to use it, or pass overwrite=True to replace it"
                )
        store.root.mkdir(parents=True, exist_ok=True)
        for sub in ("memories/episodic", "memories/project",
                    "projects", "rules", "proposals", "audit", "digest"):
            (store.root / sub).mkdir(parents=True, exist_ok=True)
        # Keep the tree in git even when empty.
        for keep in ("memories/project", "projects", "audit", "digest"):
            (store.root / keep / ".gitkeep").touch(exist_ok=True)

        for name in ("memories/personal.jsonl", "rules/rules.jsonl",
                     "proposals/pending.jsonl", "proposals/rejected.jsonl"):
            (store.root / name).touch(exist_ok=True)

        manifest = {
            "schema_version": 1,
            "install_version": "1.0.6",
            "mode": mode,
            "l0": l0,
            "created_at": utcnow(),
            "encryption": {
                "enabled": False,
                "mode": "none",
                "note": "Phase 2 does not encrypt. Apply git-crypt or age to this repo, "
                        "then set enabled=true.",
            },
            "counters": {"memories": 0, "rules": 0, "projects": 0, "pending_proposals": 0},
            "last_digest_build": None,
            "last_sync": None,
        }
        store._write_manifest(manifest)
        (store.root / "README.md").write_text(
            "# Indus Memory store\n\n"
            "Private memory store. One JSON record per line, one line per version.\n"
            "The last line for an id is the current version.\n\n"
            "Do not make this repository public. See docs/SECURITY-AND-PRIVACY.md.\n",
            encoding="utf-8",
        )
        return store

    @classmethod
    def open(cls, root: os.PathLike | str) -> "Store":
        """Open an existing store, verifying that it looks like one."""
        store = cls(root)
        if not (store.root / MANIFEST_NAME).exists():
            raise StoreError(
                f"{store.root} is not an Indus Memory store (no {MANIFEST_NAME})"
            )
        return store

    # -- manifest --------------------------------------------------------

    @property
    def manifest(self) -> Dict[str, Any]:
        if self._manifest_cache is None:
            path = self.root / MANIFEST_NAME
            if not path.exists():
                raise StoreError(f"missing {MANIFEST_NAME} in {self.root}")
            self._manifest_cache = json.loads(path.read_text(encoding="utf-8"))
        return self._manifest_cache

    def _write_manifest(self, manifest: Dict[str, Any]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        path = self.root / MANIFEST_NAME
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, path)
        self._manifest_cache = manifest

    @property
    def mode(self) -> str:
        """``write``, ``packet`` or ``local``. Read this before any write."""
        return self.manifest.get("mode", DEFAULT_MODE)

    def set_mode(self, mode: str, l0: Optional[str] = None) -> None:
        if mode not in {"write", "packet", "local"}:
            raise ValueError("mode must be write, packet or local")
        manifest = dict(self.manifest)
        manifest["mode"] = mode
        if l0:
            manifest["l0"] = l0
        self._write_manifest(manifest)

    # -- shard routing ---------------------------------------------------

    def _shard_for(self, record: MemoryRecord) -> Path:
        """Decide which file a record belongs in."""
        if record.category == "rule":
            return self.root / "rules" / "rules.jsonl"
        if record.category == "personal":
            return self.root / "memories" / "personal.jsonl"
        if record.scope.startswith("project:"):
            slug = record.scope.split(":", 1)[1]
            return self.root / "memories" / "project" / f"{slug}.jsonl"
        return self.root / "memories" / "episodic" / f"{_now_month()}.jsonl"

    def _record_files(self) -> List[Path]:
        files = [self.root / "memories" / "personal.jsonl"]
        files += sorted((self.root / "memories" / "project").glob("*.jsonl"))
        files += sorted((self.root / "memories" / "episodic").glob("*.jsonl"))
        files += [self.root / "rules" / "rules.jsonl"]
        return files

    # -- reading ---------------------------------------------------------

    def _latest_by_id(self) -> Dict[str, MemoryRecord]:
        """Every record's current version, keyed by id. Last line wins."""
        latest: Dict[str, MemoryRecord] = {}
        for path in self._record_files():
            for row in _read_jsonl(path):
                try:
                    record = MemoryRecord.from_dict(row)
                except (TypeError, ValueError):
                    continue
                latest[record.id] = record
        return latest

    def all_records(self, include_inactive: bool = True) -> List[MemoryRecord]:
        records = list(self._latest_by_id().values())
        if not include_inactive:
            records = [r for r in records if r.is_active]
        records.sort(key=lambda r: (r.created_at, r.id))
        return records

    def get(self, record_id: str) -> MemoryRecord:
        record = self._latest_by_id().get(record_id)
        if record is None:
            raise NotFoundError(f"no record with id {record_id!r}")
        return record

    def history(self, record_id: str) -> List[MemoryRecord]:
        """Every version of a record, oldest first.

        Ordering is by append position, not timestamp. An append-only log defines
        version order by write order; sorting by a second-resolution timestamp would
        reorder versions written within the same second.
        """
        collected: List[MemoryRecord] = []
        for path in self._record_files():
            for row in _read_jsonl(path):
                if row.get("id") != record_id:
                    continue
                collected.append(MemoryRecord.from_dict(row))
        if not collected:
            raise NotFoundError(f"no record with id {record_id!r}")
        return collected

    def count(self) -> Dict[str, int]:
        records = self.all_records()
        active = [r for r in records if r.is_active]
        return {
            "memories": len([r for r in active if r.category != "rule"]),
            "rules": len([r for r in active if r.category == "rule"]),
            "total_versions": len(records),
            "projects": len({r.scope for r in active if r.scope.startswith("project:")}),
        }

    # -- writing ---------------------------------------------------------

    def add(self, record: MemoryRecord, merge_duplicates: bool = True) -> MemoryRecord:
        """Add a record, handling dedupe and contradictions.

        * Same ``normalized_key`` and same content hash → merged: the existing record's
          ``mention_count`` is bumped. Returns the existing record.
        * Same key, different content → the new record is stored as
          ``pending_supersession``. Both stay visible until resolved with
          :meth:`resolve_supersession`.
        * No clash → stored as ``active``.
        """
        record.ensure_hash()
        record.validate()

        latest = self._latest_by_id()
        clashing = [
            r
            for r in latest.values()
            if r.is_active
            and r.normalized_key == record.normalized_key
            and r.id != record.id
        ]

        if clashing and merge_duplicates:
            same = [r for r in clashing if r.hash == record.hash]
            if same:
                existing = same[0]
                existing.mention_count += 1
                existing.last_seen_at = utcnow()
                existing.updated_at = utcnow()
                self._append_version(existing)
                self._audit("memory.merged", existing.id,
                            note=f"duplicate mention folded in ({existing.mention_count} total)")
                return existing

            record.validity.status = "pending_supersession"
            self._append_version(record)
            self._audit(
                "memory.conflict",
                record.id,
                note=f"contradicts {', '.join(r.id for r in clashing)} on "
                     f"{record.normalized_key}; awaiting user decision",
            )
            self._bump_counters()
            return record

        self._append_version(record)
        self._audit("memory.created", record.id, note=record.category)
        self._bump_counters()
        return record

    def _append_version(self, record: MemoryRecord) -> None:
        _append_jsonl(self._shard_for(record), record.to_dict())

    def update(self, record_id: str, **changes: Any) -> MemoryRecord:
        """Append a new version of a record with the given fields changed."""
        current = self.get(record_id)
        allowed = {
            "content", "category", "scope", "normalized_key", "confidence",
            "provenance", "sensitivity", "language", "tags", "mention_count",
        }
        unknown = set(changes) - allowed
        if unknown:
            raise ValueError(f"cannot update fields: {sorted(unknown)}")

        for key, value in changes.items():
            setattr(current, key, value)
        current.updated_at = utcnow()
        current.ensure_hash()
        current.validate()

        self._append_version(current)
        self._audit("memory.updated", record_id, note=",".join(sorted(changes)) or "no-op")
        return current

    def delete(self, record_id: str, reason: str = "user requested") -> None:
        """Remove every version of a record and write a tombstone."""
        found = False
        for path in self._record_files():
            rows = _read_jsonl(path)
            kept = [row for row in rows if row.get("id") != record_id]
            if len(kept) != len(rows):
                found = True
                _write_jsonl(path, kept)
        if not found:
            raise NotFoundError(f"no record with id {record_id!r}")
        # The tombstone records that it existed — never what it said.
        self._audit("memory.deleted", record_id, note=reason, extra={"retained": False})
        self._bump_counters()

    # -- supersession ----------------------------------------------------

    def pending_conflicts(self) -> List[MemoryRecord]:
        """Records waiting on a user decision about a contradiction."""
        return [
            r for r in self.all_records()
            if r.validity.status == "pending_supersession"
        ]

    def resolve_supersession(self, new_id: str, keep: str = "new") -> Dict[str, str]:
        """Settle a contradiction.

        ``keep="new"`` promotes the pending record and supersedes the old one.
        ``keep="old"`` discards the pending record by expiring it.
        """
        pending = self.get(new_id)
        if pending.validity.status != "pending_supersession":
            raise ConflictError(f"{new_id} is not awaiting a supersession decision")

        old = [
            r for r in self.all_records()
            if r.is_active and r.normalized_key == pending.normalized_key and r.id != new_id
        ]

        if keep == "new":
            for record in old:
                record.validity.status = "superseded"
                record.validity.superseded_by = new_id
                record.updated_at = utcnow()
                self._append_version(record)
                self._audit("memory.superseded", record.id, note=f"replaced by {new_id}")
            pending.validity.status = "active"
            pending.updated_at = utcnow()
            self._append_version(pending)
            self._audit("memory.updated", new_id, note="supersession accepted")
            return {"kept": new_id, "superseded": ",".join(r.id for r in old)}

        if keep == "old":
            pending.validity.status = "expired"
            pending.updated_at = utcnow()
            self._append_version(pending)
            self._audit("memory.expired", new_id, note="supersession rejected")
            return {"kept": ",".join(r.id for r in old), "expired": new_id}

        raise ValueError("keep must be 'new' or 'old'")

    def set_validity(
        self,
        record_id: str,
        status: str,
        superseded_by: Optional[str] = None,
        note: Optional[str] = None,
    ) -> MemoryRecord:
        """Append a new version with a changed validity status."""
        if status not in VALIDITY_STATUSES:
            raise ValueError(f"status must be one of {sorted(VALIDITY_STATUSES)}")
        record = self.get(record_id)
        record.validity.status = status
        if superseded_by is not None:
            record.validity.superseded_by = superseded_by
        record.updated_at = utcnow()
        record.validate()
        self._append_version(record)
        self._audit("memory.updated", record_id, note=note or f"status -> {status}")
        self._bump_counters()
        return record

    def bump_mention(self, record_id: str, times: int = 1) -> MemoryRecord:
        """Record that the same fact was stated again."""
        record = self.get(record_id)
        record.mention_count += times
        record.last_seen_at = utcnow()
        return self.update(record_id, mention_count=record.mention_count)

    def repair_keys(self, dry_run: bool = False) -> List[Dict[str, Any]]:
        """Rewrite ``scope`` and ``normalized_key`` values that do not conform.

        An agent writing JSONL by hand can conflate the category with the scope and
        produce ``personal:security:x`` instead of ``global:security:x``. The record
        is otherwise sound, so it is repaired rather than rejected — but the fact of
        the repair goes in the audit log.
        """
        changes: List[Dict[str, Any]] = []

        def clean(part: str, fallback: str) -> str:
            value = re.sub(r"[^a-z0-9-]+", "-", (part or "").lower()).strip("-")
            return value or fallback

        for record in self.all_records(include_inactive=True):
            scope = record.scope
            new_scope = scope
            if not (scope == "global" or re.match(r"^project:[a-z0-9][a-z0-9-]*$", scope)):
                # A category used as a scope means global.
                new_scope = "global"

            key = record.normalized_key
            new_key = key
            if not _KEY_RE.match(key) or new_scope != scope:
                parts = [p for p in key.split(":") if p]
                # Drop a leading scope-like prefix so "project:x:install" becomes
                # "install", not a doubled "project:x:project:x:install".
                prefix = new_scope.split(":")
                if parts[:len(prefix)] == prefix:
                    parts = parts[len(prefix):]
                if len(parts) >= 2:
                    topic, aspect = parts[-2], parts[-1]
                elif parts:
                    topic, aspect = parts[0], "note"
                else:
                    topic, aspect = "general", "note"
                new_key = f"{new_scope}:{clean(topic, 'general')}:{clean(aspect, 'note')}"

            if new_scope == scope and new_key == key:
                continue

            changes.append({
                "id": record.id,
                "old_scope": scope,
                "new_scope": new_scope,
                "old_key": key,
                "new_key": new_key,
                "ok": True,
                "error": None,
            })
            if dry_run:
                continue

            try:
                record.scope = new_scope
                record.normalized_key = new_key
                record.updated_at = utcnow()
                record.ensure_hash()
                record.validate()
            except ValidationError as exc:
                # One unfixable record must not abandon the whole repair run.
                changes[-1]["ok"] = False
                changes[-1]["error"] = str(exc)
                continue

            changes[-1]["ok"] = True
            self._append_version(record)
            self._audit("memory.repaired", record.id,
                        note=f"{scope}/{key} -> {new_scope}/{new_key}")

        return changes

    # -- proposals -------------------------------------------------------

    def add_proposal(self, proposal: RuleProposal) -> RuleProposal:
        proposal.validate()
        _append_jsonl(self.root / "proposals" / "pending.jsonl", proposal.to_dict())
        self._audit("rule.proposed", proposal.id, note=proposal.trigger)
        self._bump_counters()
        return proposal

    def pending_proposals(self) -> List[RuleProposal]:
        latest: Dict[str, RuleProposal] = {}
        for row in _read_jsonl(self.root / "proposals" / "pending.jsonl"):
            proposal = RuleProposal.from_dict(row)
            latest[proposal.id] = proposal
        return [p for p in latest.values() if p.status == "pending"]

    def decide_proposal(
        self, proposal_id: str, decision: str, note: str = "", approved_by: str = "user"
    ) -> Dict[str, Any]:
        """Approve or reject a proposal. Approval is the only path to an active rule."""
        if decision not in {"approve", "reject"}:
            raise ValueError("decision must be 'approve' or 'reject'")

        proposals = {
            p.id: p for p in (RuleProposal.from_dict(r)
                              for r in _read_jsonl(self.root / "proposals" / "pending.jsonl"))
        }
        proposal = proposals.get(proposal_id)
        if proposal is None:
            raise NotFoundError(f"no proposal with id {proposal_id!r}")

        proposal.decided_at = utcnow()
        proposal.decided_by = approved_by
        proposal.decision_note = note or None

        if decision == "approve":
            proposal.status = "approved"
            rule = proposal.to_rule(approved_by=approved_by)
            rule.validate()
            self._append_version(rule)
            proposal.resulting_rule_id = rule.id
            self._audit("rule.approved", rule.id, actor=approved_by,
                        note=f"from proposal {proposal_id}")

            # A proposal promoted from a memory record retires that record, so the
            # digest does not show the same instruction twice.
            if proposal.source_record_id:
                try:
                    self.set_validity(
                        proposal.source_record_id, "expired",
                        note=f"promoted to rule {rule.id}",
                    )
                except NotFoundError:
                    pass
            _append_jsonl(self.root / "proposals" / "pending.jsonl", proposal.to_dict())
            self._bump_counters()
            return {"rule_id": rule.id, "proposal_id": proposal_id}

        proposal.status = "rejected"
        _append_jsonl(self.root / "proposals" / "pending.jsonl", proposal.to_dict())
        _append_jsonl(self.root / "proposals" / "rejected.jsonl", proposal.to_dict())
        self._audit("rule.rejected", proposal_id, actor=approved_by, note=note or None)
        return {"rule_id": None, "proposal_id": proposal_id}

    def active_rules(self) -> List[MemoryRecord]:
        return [
            r for r in self.all_records()
            if r.category == "rule" and r.is_active
        ]

    def record_violation(self, rule_id: str, note: str, user_quote: str = "") -> int:
        """Log that an active rule was broken. Returns the new violation count."""
        rule = self.get(rule_id)
        if rule.category != "rule":
            raise ConflictError(f"{rule_id} is not a rule")
        entry = {
            "id": f"viol_{os.urandom(5).hex().upper()}",
            "rule_id": rule_id,
            "detected_at": utcnow(),
            "user_quote": user_quote,
            "note": note,
        }
        _append_jsonl(self.root / "rules" / "recurrence.jsonl", entry)
        count = len([
            row for row in _read_jsonl(self.root / "rules" / "recurrence.jsonl")
            if row.get("rule_id") == rule_id
        ])
        self._audit("rule.violated", rule_id, note=f"violation #{count}")
        return count

    # -- audit -----------------------------------------------------------

    def _audit(
        self,
        action: str,
        target: str,
        actor: str = "agent",
        note: Optional[str] = None,
        extra: Optional[Dict[str, Any]] = None,
    ) -> None:
        entry = {
            "at": utcnow(),
            "action": action,
            "target": target,
            "actor": actor,
            "note": note,
        }
        if extra:
            entry.update(extra)
        _append_jsonl(self.root / "audit" / f"{_now_month()}.jsonl", entry)

    def audit_log(self) -> List[Dict[str, Any]]:
        entries: List[Dict[str, Any]] = []
        for path in sorted((self.root / "audit").glob("*.jsonl")):
            entries.extend(_read_jsonl(path))
        return entries

    def _bump_counters(self) -> None:
        manifest = dict(self.manifest)
        counts = self.count()
        manifest["counters"] = {
            "memories": counts["memories"],
            "rules": counts["rules"],
            "projects": counts["projects"],
            "pending_proposals": len(self.pending_proposals()),
        }
        self._write_manifest(manifest)

    # -- integrity -------------------------------------------------------

    def validate_store(self) -> List[str]:
        """Check store-wide invariants. Returns a list of problems; empty is healthy."""
        problems: List[str] = []

        by_key: Dict[str, List[MemoryRecord]] = {}
        for record in self.all_records():
            try:
                record.validate()
            except ValidationError as exc:
                problems.append(f"{record.id}: {exc}")
            if record.is_active:
                by_key.setdefault(record.normalized_key, []).append(record)

        # Invariant I4 — at most one active record per normalised key.
        for key, records in by_key.items():
            if len(records) > 1:
                ids = ", ".join(r.id for r in records)
                problems.append(
                    f"invariant I4 violated: {len(records)} active records for {key} ({ids})"
                )

        # Invariant I6 — every active rule has an approver.
        for rule in self.active_rules():
            if not rule.approval.approved_by:
                problems.append(f"invariant I6 violated: rule {rule.id} has no approver")

        return problems

    # -- backup and restore ----------------------------------------------

    def backup(self, destination: os.PathLike | str) -> Path:
        """Write a zip snapshot of the store. Returns the archive path."""
        dest = Path(destination).expanduser().resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        base = dest.with_suffix("") if dest.suffix == ".zip" else dest
        archive = shutil.make_archive(str(base), "zip", root_dir=str(self.root))
        return Path(archive)

    @staticmethod
    def restore(
        archive: os.PathLike | str,
        destination: os.PathLike | str,
        force: bool = False,
    ) -> Path:
        """Restore a backup into ``destination``.

        Safety: extracts to a temporary directory first, verifies it looks like a
        store and that every record parses, and only then moves it into place. An
        existing non-empty destination is refused unless ``force=True``.
        """
        src = Path(archive).expanduser().resolve()
        dest = Path(destination).expanduser().resolve()
        if not src.exists():
            raise NotFoundError(f"archive not found: {src}")
        if dest.exists() and any(dest.iterdir()) and not force:
            raise ConflictError(
                f"{dest} is not empty; pass force=True to replace it"
            )

        with tempfile.TemporaryDirectory() as tmp:
            staging = Path(tmp) / "staging"
            shutil.unpack_archive(str(src), str(staging))
            # Some archives wrap everything in a single top-level directory.
            entries = list(staging.iterdir())
            if len(entries) == 1 and entries[0].is_dir():
                staging = entries[0]

            if not (staging / MANIFEST_NAME).exists():
                raise StoreError("archive is not an Indus Memory store (no MANIFEST.json)")

            # Verify the *current* version of every record before anything is moved
            # into place.
            #
            # Not every line: the store is append-only, so a record that was repaired
            # still has its old, now-invalid lines underneath. Validating history
            # rejects a perfectly good store — which is exactly what happened to a
            # real backup after `repair` rewrote four keys.
            store = Store(staging)
            for path in store._record_files():
                rows = _read_jsonl(path)      # raises on malformed JSON, which is corruption
                latest: Dict[str, Dict[str, Any]] = {}
                for row in rows:
                    record_id = row.get("id")
                    if isinstance(record_id, str) and record_id:
                        latest[record_id] = row
                for record_id, row in latest.items():
                    try:
                        MemoryRecord.from_dict(row).validate()
                    except ValidationError as exc:
                        raise StoreError(
                            f"archive contains an invalid current record ({record_id}): {exc}"
                        ) from exc

            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(staging, dest)

        return dest
