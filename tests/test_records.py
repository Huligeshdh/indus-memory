"""Tests for record validation — the invariants that protect the store."""

import unittest

from indus_memory.records import (
    Approval,
    MemoryRecord,
    RuleProposal,
    Source,
    Validity,
    ValidationError,
    compute_hash,
    scan_secrets,
)


def make(**overrides):
    """A valid record, with fields overridable per test."""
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


class TestValidation(unittest.TestCase):
    def test_valid_record_passes(self):
        make().validate()

    def test_content_required(self):
        with self.assertRaises(ValidationError):
            make(content="   ").validate()

    def test_content_length_capped(self):
        with self.assertRaises(ValidationError):
            make(content="x" * 1001).validate()

    def test_category_must_be_known(self):
        with self.assertRaises(ValidationError):
            make(category="gossip").validate()

    def test_normalized_key_format(self):
        for bad in ("", "communication", "global:verbosity", "global:UPPER:case"):
            with self.subTest(key=bad), self.assertRaises(ValidationError):
                make(normalized_key=bad).validate()

    def test_project_key_accepted(self):
        make(normalized_key="project:billing-api:database:choice").validate()

    def test_missing_quote_is_rejected(self):
        """Invariant I1 — no memory without a verbatim source."""
        record = make()
        record.source.quote = "  "
        with self.assertRaises(ValidationError) as ctx:
            record.validate()
        self.assertIn("quote", str(ctx.exception))

    def test_inferred_confidence_is_capped(self):
        """Invariant I2 — inferred can never look like a stated fact."""
        record = make(provenance="inferred", confidence=0.9)
        with self.assertRaises(ValidationError) as ctx:
            record.validate()
        self.assertIn("capped", str(ctx.exception))

    def test_inferred_at_cap_is_allowed(self):
        make(provenance="inferred", confidence=0.6).validate()

    def test_confidence_range(self):
        for bad in (-0.1, 1.1):
            with self.subTest(confidence=bad), self.assertRaises(ValidationError):
                make(confidence=bad).validate()

    def test_superseded_requires_reference(self):
        record = make(validity=Validity(status="superseded"))
        with self.assertRaises(ValidationError):
            record.validate()

    def test_active_rule_requires_approver(self):
        """Invariant I6 — no rule goes live without approval."""
        record = make(
            category="rule",
            normalized_key="global:rule:diagnostic-only",
            approval=Approval(required=True),
        )
        with self.assertRaises(ValidationError) as ctx:
            record.validate()
        self.assertIn("approved_by", str(ctx.exception))

    def test_active_rule_with_approver_passes(self):
        make(
            category="rule",
            normalized_key="global:rule:diagnostic-only",
            approval=Approval(
                required=True, proposal_id="prop_1", approved_by="user",
                approved_at="2026-12-06T10:05:00Z",
            ),
        ).validate()

    def test_credential_in_content_is_blocked(self):
        with self.assertRaises(ValidationError) as ctx:
            make(content="The key is sk-abcdefghijklmnop1234567890").validate()
        self.assertIn("credential", str(ctx.exception))

    def test_bad_timestamp_rejected(self):
        with self.assertRaises(ValidationError):
            make(created_at="6 December 2026").validate()


class TestIdentifiers(unittest.TestCase):
    def test_agent_style_id_with_underscore_is_valid(self):
        """INSTALL.md told agents to build ids like mem_probe_906a29a6."""
        make(id="mem_probe_906a29a6").validate()

    def test_prefixed_id_is_valid(self):
        make(id="mem_2174A80229").validate()

    def test_id_needs_a_type_prefix(self):
        with self.assertRaises(ValidationError):
            make(id="906a29a6").validate()

    def test_id_with_spaces_rejected(self):
        with self.assertRaises(ValidationError):
            make(id="mem probe 1").validate()


class TestHashing(unittest.TestCase):
    def test_hash_is_deterministic(self):
        a = compute_hash("global:communication:verbosity", "text")
        b = compute_hash("global:communication:verbosity", "text")
        self.assertEqual(a, b)

    def test_hash_changes_with_content(self):
        self.assertNotEqual(
            compute_hash("global:a:b", "one"),
            compute_hash("global:a:b", "two"),
        )

    def test_ensure_hash_fills_field(self):
        record = make()
        self.assertEqual(record.hash, "")
        record.ensure_hash()
        self.assertTrue(record.hash.startswith("sha256:"))


class TestSecretScan(unittest.TestCase):
    def test_clean_text(self):
        self.assertEqual(scan_secrets("Prefers TypeScript for new projects."), [])

    def test_github_token(self):
        self.assertIn("github_token", scan_secrets("token ghp_" + "a" * 30))

    def test_password_assignment(self):
        self.assertIn("password_assign", scan_secrets("password=hunter2"))

    def test_git_sha_is_not_flagged(self):
        """Lowercase hex is common and harmless — it must not trip the scanner."""
        self.assertEqual(scan_secrets("commit 4b1f8e2c9a7d3f6b5e0c8d2a1f4b7e9c3d6a8f2b"), [])

    def test_normal_sentence_with_numbers(self):
        self.assertEqual(scan_secrets("Sprint 14 ends on 2026-12-18."), [])


class TestRuleProposal(unittest.TestCase):
    def test_proposal_starts_pending(self):
        proposal = RuleProposal(
            trigger="when the user asks for a diagnostic-only investigation",
            mistake="edited files",
            correct_behaviour="report only, no file changes",
            evidence_quote="don't modify files",
        )
        self.assertEqual(proposal.status, "pending")
        proposal.validate()

    def test_cannot_convert_unapproved_proposal(self):
        proposal = RuleProposal(
            trigger="t", mistake="m", correct_behaviour="c"
        )
        with self.assertRaises(ValidationError):
            proposal.to_rule()

    def test_approved_proposal_becomes_valid_rule(self):
        proposal = RuleProposal(
            trigger="when the user asks for a diagnostic-only investigation",
            mistake="edited files",
            correct_behaviour="report only, no file changes",
            evidence_quote="don't modify files",
            status="approved",
        )
        rule = proposal.to_rule(approved_by="user")
        rule.validate()
        self.assertEqual(rule.category, "rule")
        self.assertEqual(rule.approval.approved_by, "user")


if __name__ == "__main__":
    unittest.main()
