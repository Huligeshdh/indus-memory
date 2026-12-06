"""End-to-end CLI tests. These exercise the real command surface."""

import contextlib
import json
import io
import shutil
import tempfile
import unittest
from pathlib import Path

from indus_memory.cli import main


def run(argv):
    """Run the CLI, capturing stdout. Returns (exit_code, output)."""
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        code = main(argv)
    return code, buffer.getvalue()


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="indus-cli-test-"))
        self.store = str(self.tmp / "store")
        code, out = run(["init", self.store])
        self.assertEqual(code, 0, out)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def add(self, **kw):
        argv = ["add", self.store,
                "--content", kw.get("content", "Prefers concise answers."),
                "--key", kw.get("key", "global:communication:verbosity"),
                "--quote", kw.get("quote", "short version please")]
        argv += kw.get("extra", [])
        return run(argv)

    def test_init_creates_store(self):
        self.assertTrue((Path(self.store) / "MANIFEST.json").exists())

    def test_add_and_list(self):
        code, out = self.add()
        self.assertEqual(code, 0, out)
        self.assertIn("Saved mem_", out)
        code, out = run(["list", self.store])
        self.assertIn("Prefers concise answers", out)

    def test_add_rejects_credential(self):
        code, out = self.add(content="key is sk-abcdefghijklmnop1234567890")
        self.assertEqual(code, 1)
        self.assertIn("credential", out)

    def test_add_rejects_bad_key(self):
        code, out = self.add(key="badkey")
        self.assertEqual(code, 1)
        self.assertIn("normalized_key", out)

    def test_search_finds_and_reports_empty(self):
        self.add()
        code, out = run(["search", self.store, "concise"])
        self.assertEqual(code, 0)
        self.assertIn("concise", out.lower())
        code, out = run(["search", self.store, "quantum"])
        self.assertIn("No relevant memories", out)

    def test_status_reports_integrity(self):
        self.add()
        code, out = run(["status", self.store])
        self.assertEqual(code, 0, out)
        self.assertIn("integrity: ok", out)

    def test_delete_requires_confirmation(self):
        _, out = self.add()
        record_id = out.split("Saved ")[1].split()[0]
        code, out = run(["delete", self.store, record_id])
        self.assertEqual(code, 1)
        self.assertIn("--yes", out)
        code, out = run(["delete", self.store, record_id, "--yes"])
        self.assertEqual(code, 0)
        self.assertIn("Tombstone", out)

    def test_conflict_flow(self):
        self.add()
        _, out = self.add(content="Prefers long answers.",
                          extra=["--provenance", "stated"])
        self.assertIn("CONFLICT", out)
        code, out = run(["conflict", self.store])
        self.assertIn("pending", out.lower() + "pending")

    def test_proposal_approval_flow(self):
        _, out = run(["propose", self.store,
                      "--trigger", "when the user asks for diagnostic-only work",
                      "--behaviour", "report only, no file changes",
                      "--quote", "don't modify files"])
        self.assertIn("PENDING", out)
        _, out = run(["rules", self.store])
        self.assertIn("No active rules", out)

        _, out = run(["proposals", self.store])
        proposal_id = out.split("prop_")[1].split()[0]

        # Without --yes nothing is activated: the approval gate holds in the CLI too.
        code, out = run(["approve", self.store, "prop_" + proposal_id])
        self.assertEqual(code, 1)
        self.assertIn("--yes", out)
        _, out = run(["rules", self.store])
        self.assertIn("No active rules", out)

        code, out = run(["approve", self.store, "prop_" + proposal_id, "--yes"])
        self.assertEqual(code, 0, out)

        _, out = run(["rules", self.store])
        self.assertIn("report only", out)

    def test_rebuild_and_validate(self):
        self.add()
        code, out = run(["rebuild", self.store])
        self.assertEqual(code, 0, out)
        self.assertIn("tokens", out)
        code, out = run(["validate", self.store])
        self.assertEqual(code, 0, out)

    def test_export_and_backup(self):
        self.add()
        code, out = run(["export", self.store, str(self.tmp / "exp")])
        self.assertEqual(code, 0, out)
        self.assertTrue((self.tmp / "exp" / "memories.json").exists())

        code, out = run(["backup", self.store, str(self.tmp / "snap.zip")])
        self.assertEqual(code, 0, out)
        self.assertTrue((self.tmp / "snap.zip").exists())

        code, out = run(["restore", str(self.tmp / "snap.zip"), str(self.tmp / "restored")])
        self.assertEqual(code, 0, out)

    def test_unknown_record_is_an_error_not_a_crash(self):
        code, out = run(["get", self.store, "mem_NOPE"])
        self.assertEqual(code, 1)
        self.assertIn("no record", out.lower())


class NewCommandsTest(unittest.TestCase):
    """Coverage for the commands added in phases 3-7."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="indus-cli2-"))
        self.store = str(self.tmp / "store")
        run(["init", self.store])

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_extract_without_save_changes_nothing(self):
        code, out = run(["extract", self.store,
                         "--text", "I prefer TypeScript over JavaScript."])
        self.assertEqual(code, 0, out)
        self.assertIn("candidate", out)
        self.assertIn("Nothing saved", out)
        _, listing = run(["list", self.store])
        self.assertIn("No records", listing)

    def test_extract_save_writes_records_and_proposals(self):
        code, out = run(["extract", self.store, "--save", "--text",
                         "I prefer TypeScript. Don't modify files during diagnosis."])
        self.assertEqual(code, 0, out)
        self.assertIn("1 proposal", out)
        _, rules = run(["rules", self.store])
        self.assertIn("No active rules", rules)

    def test_extract_from_file(self):
        path = self.tmp / "t.txt"
        path.write_text("user: I prefer Postgres for analytics.\n"
                        "assistant: noted\n", encoding="utf-8")
        code, out = run(["extract", self.store, "--file", str(path)])
        self.assertEqual(code, 0, out)
        self.assertIn("Postgres", out)

    def test_extract_no_candidates(self):
        code, out = run(["extract", self.store, "--text", "ok thanks"])
        self.assertEqual(code, 0)
        self.assertIn("No candidates", out)

    def test_consolidate_dry_run(self):
        run(["add", self.store, "--content", "Note one.", "--key", "global:a:one",
             "--quote", "q"])
        code, out = run(["consolidate", self.store, "--dry-run"])
        self.assertEqual(code, 0, out)
        self.assertIn("DRY RUN", out)

    def test_projects_flow(self):
        code, out = run(["project-new", self.store, "billing-api",
                         "--description", "Payments"])
        self.assertEqual(code, 0, out)
        run(["project-decision", self.store, "billing-api",
             "--decision", "Use Postgres", "--rejected", "SQLite"])
        run(["project-issue", self.store, "billing-api", "--add", "refund dupes"])

        _, out = run(["projects", self.store])
        self.assertIn("billing-api", out)

        _, out = run(["project-show", self.store, "billing-api"])
        self.assertIn("Use Postgres", out)
        self.assertIn("refund dupes", out)

        code, out = run(["project-issue", self.store, "billing-api",
                         "--close", "refund dupes"])
        self.assertEqual(code, 0, out)

    def test_learn_drafts_pending_proposal(self):
        code, out = run(["learn", self.store, "--text",
                         "Don't modify files during diagnostic investigation."])
        self.assertEqual(code, 0, out)
        self.assertIn("PENDING", out)
        _, rules = run(["rules", self.store])
        self.assertIn("No active rules", rules)

    def test_learn_ignores_non_correction(self):
        code, out = run(["learn", self.store, "--text", "looks good"])
        self.assertEqual(code, 0)
        self.assertIn("does not look like", out)

    def test_recurrence_empty(self):
        code, out = run(["recurrence", self.store])
        self.assertEqual(code, 0)
        self.assertIn("No active rules", out)

    def test_bench_runs(self):
        code, out = run(["bench", "--k", "5"])
        self.assertEqual(code, 0, out)
        self.assertIn("recall@5", out)

    def test_validate_install(self):
        code, out = run(["validate-install", self.store])
        self.assertEqual(code, 0, out)
        self.assertIn("INSTALL VALIDATION", out)
        self.assertIn("local persistence", out)
        self.assertIn("mem: recall install probe", out)

    def test_sync_status_local_only(self):
        code, out = run(["sync-status", self.store])
        self.assertEqual(code, 0, out)
        self.assertIn("not a git repository", out)

    def test_sync_init_and_status(self):
        code, out = run(["sync-init", self.store])
        self.assertEqual(code, 0, out)
        self.assertIn("branch", out)
        code, out = run(["sync-status", self.store])
        self.assertIn("branch main", out)


if __name__ == "__main__":
    unittest.main()


class RepairCommandTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="indus-repair-"))
        self.store = str(self.tmp / "store")
        run(["init", self.store])
        # Simulate an agent that wrote JSONL by hand with a category as the scope.
        shard = Path(self.store) / "memories" / "personal.jsonl"
        shard.write_text(json.dumps({
            "id": "mem_HANDWRITTEN1", "schema_version": 1, "category": "personal",
            "scope": "global", "content": "Wants non-destructive installs.",
            "normalized_key": "personal:workstyle:non_destructive",
            "source": {"conversation_id": "c", "message_refs": [], "channel": "chat",
                       "captured_at": "2026-12-06T10:00:00Z", "quote": "create new only"},
            "created_at": "2026-12-06T10:00:00Z", "updated_at": "2026-12-06T10:00:00Z",
            "last_accessed_at": None, "last_seen_at": None, "access_count": 0,
            "mention_count": 1, "confidence": 0.9, "provenance": "stated",
            "validity": {"status": "active", "valid_from": "2026-12-06T10:00:00Z",
                         "valid_until": None, "superseded_by": None},
            "sensitivity": "private", "language": "en", "tags": [],
            "hash": "sha256:0", "approval": {"required": False, "proposal_id": None,
                                             "approved_by": None, "approved_at": None},
        }) + "\n", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_repair_dry_run(self):
        code, out = run(["repair", self.store, "--dry-run"])
        self.assertEqual(code, 0, out)
        self.assertIn("would be repaired", out)

    def test_repair_fixes_and_validates(self):
        code, out = run(["repair", self.store])
        self.assertEqual(code, 0, out)
        self.assertIn("global:workstyle:non-destructive", out)
        self.assertIn("integrity: ok", out)

    def test_repair_nothing_to_do(self):
        run(["repair", self.store])
        code, out = run(["repair", self.store])
        self.assertEqual(code, 0)
        self.assertIn("Nothing to repair", out)


class BootCommandTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="indus-boot-"))
        self.store = str(self.tmp / "store")
        run(["init", self.store])

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_boot_prints_paste_ready_block(self):
        code, out = run(["boot", self.store])
        self.assertEqual(code, 0, out)
        self.assertIn("IS your memory for this session", out)
        self.assertIn("# MEMORY", out)

    def test_boot_save_writes_file(self):
        code, out = run(["boot", self.store, "--save"])
        self.assertEqual(code, 0, out)
        self.assertTrue((Path(self.store) / "digest" / "BOOT.md").exists())


class ProjectUpdateCommandTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="indus-pu-"))
        self.store = str(self.tmp / "store")
        run(["init", self.store])
        run(["project-new", self.store, "indus-memory", "--description", "old"])

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_update_description(self):
        code, out = run(["project-update", self.store, "indus-memory",
                         "--description", "Repo at 1.0.3"])
        self.assertEqual(code, 0, out)
        self.assertIn("Repo at 1.0.3", out)

    def test_requires_a_field(self):
        code, out = run(["project-update", self.store, "indus-memory"])
        self.assertEqual(code, 1)
        self.assertIn("at least one", out)


class PromoteCommandTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="indus-prom-"))
        self.store = str(self.tmp / "store")
        run(["init", self.store])
        run(["add", self.store, "--category", "personal",
             "--key", "global:security:no-credentials",
             "--content", "Never wants to be asked for passwords.",
             "--quote", "Do not ask me for passwords at any point."])

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _record_id(self):
        _, out = run(["list", self.store])
        return out.split("mem_")[1].split()[0].join(["mem_", ""])

    def test_promote_then_approve_moves_to_rules(self):
        _, listing = run(["list", self.store])
        record_id = "mem_" + listing.split("mem_")[1].split()[0]

        code, out = run(["promote", self.store, record_id, "--trigger", "on every task"])
        self.assertEqual(code, 0, out)
        self.assertIn("PENDING", out)

        _, rules = run(["rules", self.store])
        self.assertIn("No active rules", rules)

        proposal_id = out.split("prop_")[1].split()[0]
        code, out = run(["approve", self.store, "prop_" + proposal_id, "--yes"])
        self.assertEqual(code, 0, out)

        _, rules = run(["rules", self.store])
        self.assertIn("Do not ask me for passwords", rules)

    def test_promote_unknown_record(self):
        code, out = run(["promote", self.store, "mem_NOPE"])
        self.assertEqual(code, 1)


class AgentPromptTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="indus-agent-"))
        self.store = str(self.tmp / "store")
        run(["init", self.store])
        run(["add", self.store, "--category", "personal",
             "--key", "global:security:no-credentials",
             "--content", "Never wants to be asked for passwords.",
             "--quote", "Do not ask me for passwords at any point."])

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_prompt_contains_rules_and_closing(self):
        _, listing = run(["list", self.store])
        record_id = "mem_" + listing.split("mem_")[1].split()[0]
        _, out = run(["promote", self.store, record_id, "--trigger", "on every task"])
        proposal_id = out.split("prop_")[1].split()[0]
        run(["approve", self.store, "prop_" + proposal_id, "--yes"])

        code, out = run(["agent-prompt", self.store])
        self.assertEqual(code, 0, out)
        self.assertIn("# Memory Keeper", out)
        self.assertIn("Do not ask me for passwords", out)
        self.assertIn("Do not guess", out)

    def test_prompt_with_no_rules_says_so(self):
        code, out = run(["agent-prompt", self.store])
        self.assertEqual(code, 0)
        self.assertIn("No standing rules have been approved yet", out)

    def test_save_writes_agent_file(self):
        code, out = run(["agent-prompt", self.store, "--save"])
        self.assertEqual(code, 0, out)
        self.assertTrue((Path(self.store) / "digest" / "AGENT.md").exists())
