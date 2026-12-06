"""Tests for digest compilation, export, and backup/restore."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from indus_memory.digest import build_digest, write_digest
from indus_memory.export import export_store
from indus_memory.records import Approval, MemoryRecord, Source
from indus_memory.store import ConflictError, Store, StoreError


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
            quote="just the short version",
        ),
        created_at="2026-12-06T10:00:00Z",
        updated_at="2026-12-06T10:00:00Z",
    )
    fields.update(overrides)
    return MemoryRecord(**fields)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="indus-memory-test-"))
        self.store = Store.init(self.tmp / "store")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestDigest(Base):
    def test_empty_store_still_renders_sections(self):
        text = build_digest(self.store)
        for heading in ("## Standing rules", "## About the user", "## Active projects"):
            self.assertIn(heading, text)
        self.assertIn("None approved yet.", text)

    def test_includes_active_rule(self):
        self.store.add(record(
            content="Never modify files during diagnostic-only investigation.",
            category="rule",
            normalized_key="global:rule:diagnostic-only",
            approval=Approval(required=True, approved_by="user",
                              approved_at="2026-12-06T10:05:00Z"),
        ))
        self.assertIn("Never modify files", build_digest(self.store))

    def test_excludes_superseded(self):
        old = self.store.add(record())
        new = self.store.add(record(content="Prefers long answers."))
        self.store.resolve_supersession(new.id, keep="new")
        text = build_digest(self.store)
        self.assertIn("Prefers long answers.", text)
        self.assertNotIn("no preamble", text)

    def test_inferred_is_flagged(self):
        self.store.add(record(
            content="May prefer weekly reports.",
            provenance="inferred",
            confidence=0.4,
        ))
        self.assertIn("(unconfirmed)", build_digest(self.store))

    def test_secret_content_withheld(self):
        self.store.add(record(
            content="Medical procedure scheduled for March.",
            sensitivity="secret",
        ))
        text = build_digest(self.store)
        self.assertNotIn("Medical procedure", text)
        self.assertIn("secret record", text)

    def test_budget_enforced(self):
        for i in range(200):
            self.store.add(record(
                content=f"Episodic note number {i} about a long-running topic.",
                category="episodic",
                normalized_key=f"global:topic{i}:aspect",
            ))
        text = build_digest(self.store, max_tokens=400)
        self.assertLessEqual(len(text) // 4, 450)

    def test_write_updates_manifest(self):
        write_digest(self.store)
        self.assertIsNotNone(Store.open(self.store.root).manifest["last_digest_build"])
        self.assertTrue((self.store.root / "digest/MEMORY.md").exists())


class TestExport(Base):
    def test_export_bundle(self):
        self.store.add(record())
        dest = export_store(self.store, self.tmp / "export")
        for name in ("memories.json", "memories.jsonl", "rules.json",
                     "proposals.json", "audit.jsonl", "MEMORY.md", "README.md"):
            self.assertTrue((dest / name).exists(), name)
        data = json.loads((dest / "memories.json").read_text())
        self.assertEqual(len(data), 1)

    def test_no_secret_flag(self):
        self.store.add(record(content="Public fact about tooling.",
                              normalized_key="global:tooling:choice"))
        self.store.add(record(content="Private medical detail.",
                              normalized_key="global:health:note", sensitivity="secret"))
        dest = export_store(self.store, self.tmp / "export", include_secret=False)
        text = (dest / "memories.json").read_text()
        self.assertIn("Public fact", text)
        self.assertNotIn("medical detail", text)


class TestBackupRestore(Base):
    def test_round_trip(self):
        saved = self.store.add(record())
        archive = self.store.backup(self.tmp / "snap.zip")
        self.assertTrue(archive.exists())

        restored = Store.restore(archive, self.tmp / "restored")
        reopened = Store.open(restored)
        self.assertEqual(reopened.get(saved.id).content, saved.content)

    def test_restore_refuses_non_empty_without_force(self):
        self.store.add(record())
        archive = self.store.backup(self.tmp / "snap.zip")
        target = self.tmp / "occupied"
        target.mkdir()
        (target / "keep.txt").write_text("x")
        with self.assertRaises(ConflictError):
            Store.restore(archive, target)

    def test_restore_with_force_replaces(self):
        saved = self.store.add(record())
        archive = self.store.backup(self.tmp / "snap.zip")
        target = self.tmp / "occupied"
        target.mkdir()
        (target / "stale.txt").write_text("x")
        Store.restore(archive, target, force=True)
        self.assertFalse((target / "stale.txt").exists())
        self.assertEqual(Store.open(target).get(saved.id).id, saved.id)

    def test_restore_rejects_non_store_archive(self):
        bogus = self.tmp / "bogus"
        bogus.mkdir()
        (bogus / "hello.txt").write_text("not a store")
        archive = shutil.make_archive(str(self.tmp / "bogus"), "zip", root_dir=str(bogus))
        with self.assertRaises(StoreError):
            Store.restore(archive, self.tmp / "target")

    def test_restore_rejects_corrupt_records(self):
        saved = self.store.add(record())
        archive = self.store.backup(self.tmp / "snap.zip")
        # Corrupt a record inside a fresh copy of the archive.
        staged = self.tmp / "staged"
        shutil.unpack_archive(str(archive), str(staged))
        path = staged / "memories" / "personal.jsonl"
        rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
        rows[0]["content"] = ""  # invalid: empty content
        path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        bad = shutil.make_archive(str(self.tmp / "bad"), "zip", root_dir=str(staged))
        with self.assertRaises(Exception):
            Store.restore(bad, self.tmp / "target2")


if __name__ == "__main__":
    unittest.main()


class TestHandWrittenProjectFiles(BaseTestBase := Base):
    """A live Indus install wrote a project file with different field names."""

    def _write_agent_project(self):
        import json
        path = self.store.root / "projects" / "indus-memory"
        path.mkdir(parents=True, exist_ok=True)
        (path / "project.json").write_text(json.dumps({
            "slug": "indus-memory",
            "description": "Persistent memory install",
            "stack": ["markdown", "jsonl", "git"],          # list, not dict
            "status": "local mode — digest only",           # a sentence, not "active"
            "key_decisions": [                              # not "decisions"
                {"decision": "install from repo", "date": "2026-12-06", "rejected": None}
            ],
            "open_issues": ["store repo not created"],
            "last_touched": "2026-12-06",                   # not "updated_at"
        }), encoding="utf-8")

    def test_project_appears_in_digest(self):
        self._write_agent_project()
        text = build_digest(self.store)
        self.assertIn("### indus-memory", text)
        self.assertIn("Persistent memory install", text)
        self.assertNotIn("no project file yet", text)

    def test_stack_and_decisions_render(self):
        self._write_agent_project()
        text = build_digest(self.store)
        self.assertIn("markdown, jsonl, git", text)
        self.assertIn("install from repo", text)
        self.assertIn("2026-12-06", text)

    def test_open_issues_become_open_questions(self):
        self._write_agent_project()
        self.assertIn("store repo not created", build_digest(self.store))

    def test_free_text_status_is_not_treated_as_closed(self):
        self._write_agent_project()
        self.assertIn("local mode", build_digest(self.store))

    def test_closed_project_is_skipped(self):
        import json
        path = self.store.root / "projects" / "old"
        path.mkdir(parents=True, exist_ok=True)
        (path / "project.json").write_text(
            json.dumps({"slug": "old", "status": "closed"}), encoding="utf-8")
        self.assertNotIn("### old", build_digest(self.store))

    def test_project_show_reads_agent_file(self):
        from indus_memory import projects
        self._write_agent_project()
        project = projects.load(self.store, "indus-memory")
        self.assertEqual(project.stack["languages"], ["markdown", "jsonl", "git"])
        self.assertEqual(project.decisions[0]["decision"], "install from repo")
        self.assertEqual(project.open_issues, ["store repo not created"])


class TestBootBlock(Base):
    """The paste-ready block is the whole interface in `paste` mode."""

    def test_contains_preamble_digest_and_footer(self):
        from indus_memory.digest import build_boot_block
        self.store.add(record())
        block = build_boot_block(self.store)
        self.assertIn("IS your memory for this session", block)
        self.assertIn("# MEMORY", block)
        self.assertIn("End of memory digest", block)
        self.assertIn("Prefers concise answers", block)

    def test_tells_the_agent_not_to_search(self):
        """A live session searched the web and returned an unrelated project."""
        from indus_memory.digest import build_boot_block
        block = build_boot_block(self.store)
        self.assertIn("Do not search files or the web", block)

    def test_rebuild_writes_boot_file(self):
        self.store.add(record())
        write_digest(self.store)
        boot = self.store.root / "digest" / "BOOT.md"
        self.assertTrue(boot.exists())
        self.assertIn("IS your memory for this session", boot.read_text())

    def test_boot_file_contains_the_probe(self):
        from indus_memory.validate import run_probe
        probe = run_probe(self.store)
        boot = (self.store.root / "digest" / "BOOT.md").read_text()
        self.assertIn(probe["nonce"], boot)


class TestRestoreAfterRepair(Base):
    """A repaired store has invalid history underneath a valid current state."""

    def _store_with_bad_history(self):
        """Write a bad line, then a repaired line for the same id."""
        shard = self.store.root / "memories" / "personal.jsonl"
        bad = record(normalized_key="personal:workstyle:non_destructive").to_dict()
        good = record(normalized_key="global:workstyle:non-destructive").to_dict()
        bad["id"] = good["id"] = "mem_REPAIRED01"
        bad["hash"] = "sha256:bad"
        good["hash"] = "sha256:good"
        shard.write_text(
            json.dumps(bad) + "\n" + json.dumps(good) + "\n", encoding="utf-8"
        )

    def test_restore_accepts_invalid_history(self):
        self._store_with_bad_history()
        archive = self.store.backup(self.tmp / "snap.zip")
        restored = Store.restore(archive, self.tmp / "restored")
        store = Store.open(restored)
        self.assertEqual(store.get("mem_REPAIRED01").normalized_key,
                         "global:workstyle:non-destructive")

    def test_restore_still_rejects_invalid_current_record(self):
        shard = self.store.root / "memories" / "personal.jsonl"
        bad = record().to_dict()
        bad["content"] = ""          # invalid, and it is the only line
        shard.write_text(json.dumps(bad) + "\n", encoding="utf-8")
        archive = self.store.backup(self.tmp / "snap.zip")
        with self.assertRaises(StoreError) as ctx:
            Store.restore(archive, self.tmp / "restored2")
        self.assertIn("invalid current record", str(ctx.exception))

    def test_restore_rejects_malformed_json(self):
        shard = self.store.root / "memories" / "personal.jsonl"
        shard.write_text("{not json\n", encoding="utf-8")
        archive = self.store.backup(self.tmp / "snap.zip")
        with self.assertRaises(Exception):
            Store.restore(archive, self.tmp / "restored3")

    def test_roundtrip_preserves_history(self):
        self._store_with_bad_history()
        archive = self.store.backup(self.tmp / "snap.zip")
        restored = Store.restore(archive, self.tmp / "restored4")
        history = Store.open(restored).history("mem_REPAIRED01")
        self.assertEqual(len(history), 2)
