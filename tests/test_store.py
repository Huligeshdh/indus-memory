"""Tests for the store: CRUD, history, dedupe, contradiction, audit, proposals."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from indus_memory.records import (
    Approval,
    MemoryRecord,
    RuleProposal,
    Source,
    ValidationError,
)
from indus_memory.store import ConflictError, NotFoundError, Store


def record(**overrides):
    fields = dict(
        content="Prefers concise answers with no preamble.",
        category="personal",
        scope="global",
        normalized_key="global:communication:verbosity",
        source=Source(
            conversation_id="conv_test",
            channel="chat",
            captured_at="2026-12-06T10:00:00Z",
            quote="just give me the short version",
        ),
        created_at="2026-12-06T10:00:00Z",
        updated_at="2026-12-06T10:00:00Z",
    )
    fields.update(overrides)
    return MemoryRecord(**fields)


class StoreTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="indus-memory-test-"))
        self.root = self.tmp / "store"
        self.store = Store.init(self.root)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestInit(StoreTestCase):
    def test_creates_layout(self):
        for expected in ("MANIFEST.json", "memories/personal.jsonl",
                         "rules/rules.jsonl", "proposals/pending.jsonl",
                         "digest", "audit", "projects"):
            self.assertTrue((self.root / expected).exists(), expected)

    def test_refuses_to_overwrite(self):
        with self.assertRaises(ConflictError):
            Store.init(self.root)

    def test_open_requires_manifest(self):
        empty = self.tmp / "empty"
        empty.mkdir()
        with self.assertRaises(Exception):
            Store.open(empty)

    def test_manifest_defaults(self):
        self.assertEqual(self.store.mode, "local")
        self.assertFalse(self.store.manifest["encryption"]["enabled"])

    def test_set_mode(self):
        self.store.set_mode("packet")
        self.assertEqual(Store.open(self.root).mode, "packet")


class TestCrud(StoreTestCase):
    def test_add_and_get(self):
        saved = self.store.add(record())
        fetched = Store.open(self.root).get(saved.id)
        self.assertEqual(fetched.content, saved.content)
        self.assertEqual(fetched.validity.status, "active")

    def test_get_missing_raises(self):
        with self.assertRaises(NotFoundError):
            self.store.get("mem_NOPE")

    def test_update_appends_version(self):
        saved = self.store.add(record())
        updated = self.store.update(saved.id, content="Prefers short answers.")
        self.assertEqual(updated.content, "Prefers short answers.")
        self.assertEqual(len(self.store.history(saved.id)), 2)

    def test_history_is_ordered(self):
        saved = self.store.add(record())
        self.store.update(saved.id, content="second")
        self.store.update(saved.id, content="third")
        versions = self.store.history(saved.id)
        self.assertEqual([v.content for v in versions],
                         ["Prefers concise answers with no preamble.", "second", "third"])

    def test_delete_removes_and_tombstones(self):
        saved = self.store.add(record())
        self.store.delete(saved.id, reason="test")
        with self.assertRaises(NotFoundError):
            self.store.get(saved.id)
        tombstones = [e for e in self.store.audit_log() if e["action"] == "memory.deleted"]
        self.assertEqual(len(tombstones), 1)
        self.assertEqual(tombstones[0]["target"], saved.id)
        self.assertNotIn("preamble", json.dumps(tombstones))

    def test_delete_missing_raises(self):
        with self.assertRaises(NotFoundError):
            self.store.delete("mem_NOPE")

    def test_invalid_record_not_written(self):
        with self.assertRaises(ValidationError):
            self.store.add(record(content=""))

    def test_persistence_across_instances(self):
        saved = self.store.add(record())
        reopened = Store.open(self.root)
        self.assertEqual(reopened.get(saved.id).id, saved.id)


class TestSharding(StoreTestCase):
    def test_personal_goes_to_personal_file(self):
        self.store.add(record())
        rows = (self.root / "memories/personal.jsonl").read_text().splitlines()
        self.assertEqual(len(rows), 1)

    def test_project_goes_to_project_file(self):
        self.store.add(record(
            category="project",
            scope="project:billing-api",
            normalized_key="project:billing-api:database:choice",
        ))
        self.assertTrue((self.root / "memories/project/billing-api.jsonl").exists())

    def test_rule_goes_to_rules_file(self):
        self.store.add(record(
            category="rule",
            normalized_key="global:rule:diagnostic-only",
            approval=Approval(required=True, approved_by="user",
                              approved_at="2026-12-06T10:05:00Z"),
        ))
        rows = (self.root / "rules/rules.jsonl").read_text().splitlines()
        self.assertEqual(len(rows), 1)


class TestDedupe(StoreTestCase):
    def test_identical_content_is_merged(self):
        first = self.store.add(record())
        second = self.store.add(record())
        self.assertEqual(first.id, second.id)
        self.assertEqual(second.mention_count, 2)
        self.assertEqual(len(self.store.all_records()), 1)

    def test_different_content_same_key_is_conflict(self):
        first = self.store.add(record())
        second = self.store.add(record(content="Prefers long, detailed answers."))
        self.assertNotEqual(first.id, second.id)
        self.assertEqual(second.validity.status, "pending_supersession")
        self.assertEqual(len(self.store.pending_conflicts()), 1)
        # The original stays active until the user decides.
        self.assertEqual(self.store.get(first.id).validity.status, "active")

    def test_resolve_keep_new(self):
        first = self.store.add(record())
        second = self.store.add(record(content="Prefers long answers."))
        self.store.resolve_supersession(second.id, keep="new")
        self.assertEqual(self.store.get(second.id).validity.status, "active")
        old = self.store.get(first.id)
        self.assertEqual(old.validity.status, "superseded")
        self.assertEqual(old.validity.superseded_by, second.id)
        self.assertEqual(self.store.validate_store(), [])

    def test_resolve_keep_old(self):
        first = self.store.add(record())
        second = self.store.add(record(content="Prefers long answers."))
        self.store.resolve_supersession(second.id, keep="old")
        self.assertEqual(self.store.get(second.id).validity.status, "expired")
        self.assertEqual(self.store.get(first.id).validity.status, "active")

    def test_resolve_non_pending_raises(self):
        saved = self.store.add(record())
        with self.assertRaises(ConflictError):
            self.store.resolve_supersession(saved.id)


class TestInvariants(StoreTestCase):
    def test_two_active_same_key_detected(self):
        """I4 must be enforceable, so bypass add() and write directly."""
        a = record()
        b = record(content="Different content, same key.")
        b.ensure_hash()
        self.store._append_version(a)
        self.store._append_version(b)
        problems = self.store.validate_store()
        self.assertTrue(any("I4" in p for p in problems))

    def test_healthy_store_has_no_problems(self):
        self.store.add(record())
        self.assertEqual(self.store.validate_store(), [])


class TestProposals(StoreTestCase):
    def proposal(self):
        return RuleProposal(
            trigger="when the user asks for a diagnostic-only investigation",
            mistake="edited files",
            correct_behaviour="report only, no file changes",
            evidence_quote="don't modify files",
        )

    def test_proposal_is_pending_not_active(self):
        self.store.add_proposal(self.proposal())
        self.assertEqual(len(self.store.pending_proposals()), 1)
        self.assertEqual(self.store.active_rules(), [])

    def test_approve_creates_active_rule(self):
        proposal = self.store.add_proposal(self.proposal())
        result = self.store.decide_proposal(proposal.id, "approve")
        self.assertIsNotNone(result["rule_id"])
        rules = self.store.active_rules()
        self.assertEqual(len(rules), 1)
        self.assertEqual(rules[0].approval.approved_by, "user")
        self.assertEqual(self.store.pending_proposals(), [])

    def test_reject_never_creates_rule(self):
        proposal = self.store.add_proposal(self.proposal())
        self.store.decide_proposal(proposal.id, "reject", note="too broad")
        self.assertEqual(self.store.active_rules(), [])
        rejected = (self.root / "proposals/rejected.jsonl").read_text()
        self.assertIn(proposal.id, rejected)

    def test_unknown_proposal(self):
        with self.assertRaises(NotFoundError):
            self.store.decide_proposal("prop_NOPE", "approve")

    def test_violation_counting(self):
        proposal = self.store.add_proposal(self.proposal())
        rule_id = self.store.decide_proposal(proposal.id, "approve")["rule_id"]
        self.assertEqual(self.store.record_violation(rule_id, "edited again"), 1)
        self.assertEqual(self.store.record_violation(rule_id, "edited again"), 2)


class TestAudit(StoreTestCase):
    def test_actions_logged(self):
        saved = self.store.add(record())
        self.store.update(saved.id, content="changed")
        actions = [e["action"] for e in self.store.audit_log()]
        self.assertIn("memory.created", actions)
        self.assertIn("memory.updated", actions)

    def test_audit_is_append_only_jsonl(self):
        self.store.add(record())
        files = list((self.root / "audit").glob("*.jsonl"))
        self.assertEqual(len(files), 1)
        for line in files[0].read_text().splitlines():
            json.loads(line)


if __name__ == "__main__":
    unittest.main()


class TestScopeAndKeyRepair(StoreTestCase):
    """A real Indus install wrote category-prefixed keys; these guard the fix."""

    def _raw_record(self, scope, key):
        rec = record(content="Wants installs run non-destructively.",
                     normalized_key=key, scope=scope)
        rec.ensure_hash()
        return rec

    def test_scope_must_be_global_or_project(self):
        for bad in ("personal", "episodic", "billing-api", "project:"):
            with self.subTest(scope=bad), self.assertRaises(ValidationError):
                self._raw_record(bad, "global:a:b").validate()

    def test_project_scope_accepted(self):
        self._raw_record("project:billing-api", "project:billing-api:a:b").validate()

    def test_repair_fixes_category_prefix(self):
        rec = self._raw_record("global", "personal:security:no_credentials")
        self.store._append_version(rec)
        changes = self.store.repair_keys()
        self.assertEqual(len(changes), 1)
        fixed = self.store.get(rec.id)
        self.assertEqual(fixed.normalized_key, "global:security:no-credentials")
        self.assertEqual(self.store.validate_store(), [])

    def test_repair_fixes_bad_scope(self):
        rec = self._raw_record("personal", "personal:security:x")
        self.store._append_version(rec)
        self.store.repair_keys()
        fixed = self.store.get(rec.id)
        self.assertEqual(fixed.scope, "global")
        self.assertTrue(fixed.normalized_key.startswith("global:"))

    def test_repair_leaves_valid_keys_alone(self):
        saved = self.store.add(record())
        before = saved.normalized_key
        self.assertEqual(self.store.repair_keys(), [])
        self.assertEqual(self.store.get(saved.id).normalized_key, before)

    def test_repair_dry_run_writes_nothing(self):
        rec = self._raw_record("global", "personal:security:x")
        self.store._append_version(rec)
        changes = self.store.repair_keys(dry_run=True)
        self.assertEqual(len(changes), 1)
        self.assertEqual(self.store.get(rec.id).normalized_key, "personal:security:x")

    def test_repair_is_audited(self):
        rec = self._raw_record("global", "personal:security:x")
        self.store._append_version(rec)
        self.store.repair_keys()
        actions = [e["action"] for e in self.store.audit_log()]
        self.assertIn("memory.repaired", actions)
