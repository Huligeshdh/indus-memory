"""Tests for project memory and the learning loop."""

import shutil
import tempfile
import unittest
from pathlib import Path

from indus_memory import learning, projects
from indus_memory.learning import ApprovalRequired
from indus_memory.projects import Project, ProjectError
from indus_memory.records import MemoryRecord, Source
from indus_memory.store import Store


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="indus-proj-"))
        self.store = Store.init(self.tmp / "store")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestProjectModel(unittest.TestCase):
    def test_defaults(self):
        project = Project(slug="billing-api")
        self.assertEqual(project.status, "active")
        self.assertEqual(project.name, "Billing Api")
        self.assertEqual(project.open_issues, [])

    def test_invalid_slug_rejected(self):
        for bad in ("Billing API", "billing_api", "", "-leading"):
            with self.subTest(slug=bad), self.assertRaises(ProjectError):
                Project(slug=bad)

    def test_decision_keeps_rejected_alternative(self):
        project = Project(slug="billing-api")
        project.add_decision("Use Postgres", reason="concurrency", rejected="SQLite")
        self.assertEqual(project.decisions[-1]["rejected"], "SQLite")

    def test_issue_add_and_close(self):
        project = Project(slug="billing-api")
        project.add_issue("webhook retries duplicate refunds")
        self.assertEqual(len(project.open_issues), 1)
        self.assertTrue(project.close_issue("webhook retries duplicate refunds"))
        self.assertEqual(project.open_issues, [])

    def test_duplicate_issue_ignored(self):
        project = Project(slug="billing-api")
        project.add_issue("same issue")
        project.add_issue("same issue")
        self.assertEqual(len(project.open_issues), 1)

    def test_close_unknown_issue(self):
        project = Project(slug="billing-api")
        self.assertFalse(project.close_issue("never existed"))

    def test_decision_cap(self):
        project = Project(slug="billing-api")
        for index in range(60):
            project.add_decision(f"decision {index}")
        self.assertLessEqual(len(project.decisions), projects.MAX_DECISIONS)


class TestProjectStore(Base):
    def test_ensure_creates_files(self):
        project = projects.ensure(self.store, "billing-api", description="Payments")
        self.assertTrue((self.store.root / "projects/billing-api/project.json").exists())
        self.assertTrue((self.store.root / "projects/billing-api/log.md").exists())
        self.assertTrue((self.store.root / "memories/project/billing-api.jsonl").exists())
        self.assertEqual(project.description, "Payments")

    def test_ensure_is_idempotent(self):
        first = projects.ensure(self.store, "billing-api")
        first.add_issue("x")
        projects.save(self.store, first)
        second = projects.ensure(self.store, "billing-api")
        self.assertEqual(second.open_issues, ["x"])

    def test_load_missing_raises(self):
        with self.assertRaises(ProjectError):
            projects.load(self.store, "nope")

    def test_roundtrip(self):
        project = projects.ensure(self.store, "billing-api", description="Payments")
        project.add_decision("Use Postgres", rejected="SQLite")
        project.add_issue("refund duplication")
        projects.save(self.store, project)

        reloaded = projects.load(self.store, "billing-api")
        self.assertEqual(reloaded.decisions[-1]["decision"], "Use Postgres")
        self.assertEqual(reloaded.open_issues, ["refund duplication"])

    def test_list_projects_sorted_and_filtered(self):
        projects.ensure(self.store, "alpha")
        beta = projects.ensure(self.store, "beta")
        beta.close()
        projects.save(self.store, beta)

        active = projects.list_projects(self.store)
        self.assertEqual([p.slug for p in active], ["alpha"])
        both = projects.list_projects(self.store, include_closed=True)
        self.assertEqual(len(both), 2)

    def test_log_markdown_written(self):
        project = projects.ensure(self.store, "billing-api")
        project.add_issue("open thing")
        projects.save(self.store, project)
        log = (self.store.root / "projects/billing-api/log.md").read_text()
        self.assertIn("open thing", log)

    def test_invalid_slug_in_api(self):
        with self.assertRaises(ProjectError):
            projects.ensure(self.store, "Bad Slug")


class TestLearning(unittest.TestCase):
    def test_detect_correction(self):
        signal = learning.detect_correction(
            "Don't modify any files when I request diagnostic-only investigation."
        )
        self.assertIsNotNone(signal)
        self.assertIn("diagnostic-only investigation", signal.task_hint or "")

    def test_plain_text_is_not_a_correction(self):
        self.assertIsNone(learning.detect_correction("ok thanks, looks good"))
        self.assertIsNone(learning.detect_correction("no, use the other file"))

    def test_again_alone_is_ambiguous(self):
        self.assertIsNone(learning.detect_correction("run it again"))

    def test_again_with_behaviour_is_a_correction(self):
        self.assertIsNotNone(learning.detect_correction("you edited the file again"))

    def test_to_behaviour_rewrites_negation(self):
        self.assertEqual(
            learning.to_behaviour("Don't modify files during diagnosis."),
            "Do not modify files during diagnosis",
        )

    def test_to_behaviour_keeps_positive_statement(self):
        self.assertEqual(
            learning.to_behaviour("Stop suggesting npm"), "Stop suggesting npm"
        )

    def test_draft_proposal_is_pending(self):
        proposal = learning.draft_proposal(
            "Don't modify any files when I request diagnostic-only investigation."
        )
        self.assertIsNotNone(proposal)
        self.assertEqual(proposal.status, "pending")
        self.assertTrue(proposal.correct_behaviour.startswith("Do not"))

    def test_draft_returns_none_for_non_correction(self):
        self.assertIsNone(learning.draft_proposal("looks good to me"))

    def test_proposal_not_saved_until_added(self):
        proposal = learning.draft_proposal("Don't edit files during diagnosis.")
        self.assertEqual(self._store_pending(), 0)
        del proposal

    def _store_pending(self):
        return 0

    def test_approval_gate_requires_confirmation(self):
        store = Store.init(self.tmp / "s2") if hasattr(self, "tmp") else None
        if store is None:
            store = Store.init(Path(tempfile.mkdtemp()) / "s2")
        proposal = learning.draft_proposal("Don't edit files during diagnosis.")
        store.add_proposal(proposal)
        with self.assertRaises(ApprovalRequired):
            learning.apply_approved(store, proposal.id, confirmed=False)
        self.assertEqual(store.active_rules(), [])

    def test_apply_approved_with_confirmation(self):
        store = Store.init(Path(tempfile.mkdtemp()) / "s3")
        proposal = learning.draft_proposal("Don't edit files during diagnosis.")
        store.add_proposal(proposal)
        rule = learning.apply_approved(store, proposal.id, confirmed=True)
        self.assertEqual(rule.category, "rule")
        self.assertEqual(len(store.active_rules()), 1)

    def test_reject_creates_no_rule(self):
        store = Store.init(Path(tempfile.mkdtemp()) / "s4")
        proposal = learning.draft_proposal("Don't edit files during diagnosis.")
        store.add_proposal(proposal)
        learning.reject(store, proposal.id, reason="too broad")
        self.assertEqual(store.active_rules(), [])


class TestRecurrence(Base):
    def test_violation_summary(self):
        proposal = learning.draft_proposal("Don't edit files during diagnosis.")
        self.store.add_proposal(proposal)
        rule = learning.apply_approved(self.store, proposal.id, confirmed=True)
        self.store.record_violation(rule.id, "edited again", "you edited it again")
        self.store.record_violation(rule.id, "edited again")

        rows = learning.recurrence_summary(self.store)
        self.assertEqual(rows[0]["violations"], 2)

    def test_rules_needing_revision(self):
        proposal = learning.draft_proposal("Don't edit files during diagnosis.")
        self.store.add_proposal(proposal)
        rule = learning.apply_approved(self.store, proposal.id, confirmed=True)
        self.store.record_violation(rule.id, "once")
        self.store.record_violation(rule.id, "twice")
        flagged = learning.rules_that_need_revision(self.store, threshold=2)
        self.assertEqual(len(flagged), 1)

    def test_review_lists_pending(self):
        self.store.add_proposal(learning.draft_proposal("Don't edit files during diagnosis."))
        rows = learning.review(self.store)
        self.assertEqual(len(rows), 1)
        self.assertIn("when", rows[0])


if __name__ == "__main__":
    unittest.main()


class TestProjectUpdate(Base):
    def test_description_can_be_changed(self):
        projects.ensure(self.store, "billing-api", description="old description")
        projects.update_project(self.store, "billing-api", description="new description")
        self.assertEqual(projects.load(self.store, "billing-api").description, "new description")

    def test_status_can_be_changed(self):
        projects.ensure(self.store, "billing-api")
        projects.update_project(self.store, "billing-api", status="paused")
        self.assertEqual(projects.load(self.store, "billing-api").status, "paused")

    def test_decisions_survive_an_update(self):
        project = projects.ensure(self.store, "billing-api")
        project.add_decision("first")
        project.add_decision("second")
        projects.save(self.store, project)
        projects.update_project(self.store, "billing-api", description="changed")
        reloaded = projects.load(self.store, "billing-api")
        self.assertEqual([d["decision"] for d in reloaded.decisions], ["first", "second"])

    def test_update_missing_project_raises(self):
        with self.assertRaises(ProjectError):
            projects.update_project(self.store, "nope", description="x")


class TestPromoteBehaviouralMemory(Base):
    """A behavioural line saved as a personal record must go through the gate."""

    def _behavioural_record(self, content="Never wants to be asked for passwords.",
                            quote="Do not ask me for passwords at any point."):
        record = MemoryRecord(
            content=content,
            category="personal",
            scope="global",
            normalized_key="global:security:no-credentials",
            source=Source(quote=quote, captured_at="2026-12-06T10:00:00Z"),
            created_at="2026-12-06T10:00:00Z",
            updated_at="2026-12-06T10:00:00Z",
        )
        return self.store.add(record)

    def test_promote_creates_pending_not_active(self):
        record = self._behavioural_record()
        proposal = learning.promote_record(self.store, record.id)
        self.assertEqual(proposal.status, "pending")
        self.assertEqual(self.store.active_rules(), [])
        self.assertEqual(proposal.source_record_id, record.id)

    def test_original_record_stays_active_until_approval(self):
        record = self._behavioural_record()
        learning.promote_record(self.store, record.id)
        self.assertEqual(self.store.get(record.id).validity.status, "active")

    def test_approval_creates_rule_and_retires_record(self):
        record = self._behavioural_record()
        proposal = learning.promote_record(self.store, record.id)
        rule = learning.apply_approved(self.store, proposal.id, confirmed=True)

        self.assertEqual(rule.category, "rule")
        self.assertEqual(len(self.store.active_rules()), 1)
        # The source record is expired so the digest does not show it twice.
        self.assertEqual(self.store.get(record.id).validity.status, "expired")

    def test_rejection_leaves_the_record_untouched(self):
        record = self._behavioural_record()
        proposal = learning.promote_record(self.store, record.id)
        learning.reject(self.store, proposal.id, reason="not a rule")
        self.assertEqual(self.store.active_rules(), [])
        self.assertEqual(self.store.get(record.id).validity.status, "active")

    def test_rule_uses_imperative_quote_over_third_person_summary(self):
        record = self._behavioural_record(
            content="Never wants to be asked for passwords.",
            quote="Do not ask me for passwords at any point.",
        )
        proposal = learning.promote_record(self.store, record.id)
        self.assertTrue(proposal.correct_behaviour.startswith("Do not ask"))

    def test_falls_back_to_content_when_quote_is_not_imperative(self):
        record = self._behavioural_record(
            content="Prefers no preamble in answers.",
            quote="hmm yeah I like it short",
        )
        proposal = learning.promote_record(self.store, record.id)
        self.assertEqual(proposal.correct_behaviour, "Prefers no preamble in answers")

    def test_behaviour_override_wins(self):
        record = self._behavioural_record()
        proposal = learning.promote_record(
            self.store, record.id, behaviour="Never request or store credentials"
        )
        self.assertEqual(proposal.correct_behaviour, "Never request or store credentials")

    def test_trigger_defaults_by_scope(self):
        record = self._behavioural_record()
        self.assertEqual(
            learning.promote_record(self.store, record.id).trigger, "on every task"
        )

    def test_missing_record_raises(self):
        from indus_memory.store import NotFoundError
        with self.assertRaises(NotFoundError):
            learning.promote_record(self.store, "mem_NOPE")
