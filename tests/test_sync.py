"""Tests for git-based sync, using a local bare repository as the remote."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from indus_memory import sync
from indus_memory.records import MemoryRecord, Source
from indus_memory.store import Store


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=str(cwd) if cwd else None,
                          capture_output=True, text=True)


def make_record(content="Prefers concise answers.", key="global:communication:verbosity",
                scope="global"):
    record = MemoryRecord(
        content=content,
        category="personal",
        scope=scope,
        normalized_key=key,
        source=Source(quote="short please", captured_at="2026-12-06T10:00:00Z"),
        created_at="2026-12-06T10:00:00Z",
        updated_at="2026-12-06T10:00:00Z",
    )
    record.ensure_hash()
    return record


@unittest.skipUnless(sync.git_available(), "git is not installed")
class SyncTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="indus-sync-"))
        self.remote = self.tmp / "remote.git"
        git("init", "--bare", "-b", "main", str(self.remote))
        self.store = Store.init(self.tmp / "store")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # -- basics ----------------------------------------------------------

    def test_init_creates_repo_and_commit(self):
        result = sync.init(self.store, remote=str(self.remote))
        self.assertTrue(result["committed"])
        self.assertTrue(sync.is_repo(self.store.root))
        self.assertEqual(sync.remote_url(self.store), str(self.remote))

    def test_init_is_idempotent(self):
        sync.init(self.store, remote=str(self.remote))
        second = sync.init(self.store)
        self.assertFalse(second["committed"])

    def test_gitignore_excludes_exports(self):
        sync.init(self.store)
        text = (self.store.root / ".gitignore").read_text()
        self.assertIn("export/", text)

    def test_push_and_status(self):
        sync.init(self.store, remote=str(self.remote))
        self.store.add(make_record())
        result = sync.push(self.store)
        self.assertTrue(result["pushed"])

        state = sync.status(self.store)
        self.assertTrue(state["repo"])
        self.assertFalse(state["dirty"])
        self.assertEqual(state["ahead"], 0)

    def test_push_without_remote_raises(self):
        sync.init(self.store)
        self.store.add(make_record())
        with self.assertRaises(sync.SyncError):
            sync.push(self.store)

    # -- round trip ------------------------------------------------------

    def test_clone_and_pull(self):
        sync.init(self.store, remote=str(self.remote))
        self.store.add(make_record())
        sync.push(self.store)

        clone_path = sync.clone(str(self.remote), self.tmp / "clone")
        cloned = Store.open(clone_path)
        self.assertEqual(len(cloned.all_records()), 1)

        # Second store adds a record and pushes; the first pulls it in.
        cloned.add(make_record(content="Prefers tables over prose.",
                              key="global:communication:format"))
        sync.init(cloned, remote=str(self.remote))
        sync.push(cloned)

        result = sync.pull(self.store)
        self.assertTrue(result["pulled"])
        contents = [r.content for r in self.store.all_records()]
        self.assertIn("Prefers tables over prose.", contents)

    # -- conflicts -------------------------------------------------------

    def test_conflict_resolved_by_union(self):
        sync.init(self.store, remote=str(self.remote))
        self.store.add(make_record())
        sync.push(self.store)

        other_path = sync.clone(str(self.remote), self.tmp / "other")
        other = Store.open(other_path)
        sync.init(other, remote=str(self.remote))

        # Both sides append to the same file, so the merge must conflict.
        other.add(make_record(content="Other side note.", key="global:note:other"))
        sync.push(other)

        self.store.add(make_record(content="This side note.", key="global:note:this"))
        sync.commit_all(self.store, "local change")

        result = sync.pull(self.store)
        self.assertTrue(result["pulled"])
        self.assertEqual(result["strategy"], "union")

        contents = [r.content for r in self.store.all_records()]
        self.assertIn("Other side note.", contents)
        self.assertIn("This side note.", contents)

    def test_conflicted_file_has_no_markers_after_union(self):
        sync.init(self.store, remote=str(self.remote))
        self.store.add(make_record())
        sync.push(self.store)

        other_path = sync.clone(str(self.remote), self.tmp / "other2")
        other = Store.open(other_path)
        sync.init(other, remote=str(self.remote))
        other.add(make_record(content="A.", key="global:note:a"))
        sync.push(other)

        self.store.add(make_record(content="B.", key="global:note:b"))
        sync.commit_all(self.store)
        sync.pull(self.store)

        text = (self.store.root / "memories/personal.jsonl").read_text()
        for marker in ("<<<<<<<", "=======", ">>>>>>>"):
            self.assertNotIn(marker, text)
        for line in text.splitlines():
            if line.strip():
                json.loads(line)   # every surviving line must still parse

    def test_pull_with_dirty_tree_refuses(self):
        sync.init(self.store, remote=str(self.remote))
        self.store.add(make_record())
        sync.push(self.store)
        (self.store.root / "memories/personal.jsonl").write_text("{}\n")
        with self.assertRaises(sync.SyncError):
            sync.pull(self.store)

    # -- secret scan -----------------------------------------------------

    def test_push_blocked_by_credential(self):
        sync.init(self.store, remote=str(self.remote))
        # Write a record straight to the shard, bypassing validation, to simulate a
        # credential that reached the store some other way.
        shard = self.store.root / "memories/personal.jsonl"
        bad = make_record(content="staging key sk-abcdefghijklmnop1234567890").to_dict()
        shard.write_text(json.dumps(bad) + "\n", encoding="utf-8")

        with self.assertRaises(sync.SyncError) as ctx:
            sync.push(self.store)
        self.assertIn("blocked", str(ctx.exception))

    def test_scan_store_reports_findings(self):
        shard = self.store.root / "memories/personal.jsonl"
        bad = make_record(content="token ghp_" + "a" * 30).to_dict()
        shard.write_text(json.dumps(bad) + "\n", encoding="utf-8")
        findings = sync.scan_store(self.store)
        self.assertEqual(len(findings), 1)
        self.assertIn("github_token", findings[0]["patterns"])

    def test_summary_string(self):
        sync.init(self.store, remote=str(self.remote))
        self.assertIn("branch", sync.summary(self.store))

    def test_summary_without_repo(self):
        self.assertIn("not a git repository", sync.summary(self.store))


if __name__ == "__main__":
    unittest.main()
