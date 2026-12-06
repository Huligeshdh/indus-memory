"""Tests for extraction, language detection and consolidation."""

import shutil
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from indus_memory import languages
from indus_memory.consolidate import consolidate, find_duplicate_groups, stale_episodic
from indus_memory.extract import (
    Candidate,
    Extractor,
    Turn,
    extract_from_text,
    parse_transcript,
    significant_words,
    split_sentences,
)
from indus_memory.records import MemoryRecord, Source
from indus_memory.store import Store


class TestLanguageDetection(unittest.TestCase):
    def test_english(self):
        self.assertEqual(languages.detect("Prefers concise answers."), "en")

    def test_devanagari(self):
        self.assertEqual(languages.detect("मुझे छोटे जवाब चाहिए"), "hi")

    def test_tamil(self):
        self.assertEqual(languages.detect("எனக்கு சுருக்கமான பதில் வேண்டும்"), "ta")

    def test_hinglish(self):
        self.assertEqual(languages.detect("mujhe short answer chahiye"), "hinglish")

    def test_single_marker_is_not_hinglish(self):
        self.assertEqual(languages.detect("The file is in the repo hai"), "en")

    def test_empty(self):
        self.assertEqual(languages.detect(""), "en")

    def test_is_indic(self):
        self.assertTrue(languages.is_indic("hi"))
        self.assertTrue(languages.is_indic("hinglish"))
        self.assertFalse(languages.is_indic("en"))

    def test_stray_glyph_does_not_flip_language(self):
        text = "Use Postgres for the billing service, per our मीटिंग"
        self.assertEqual(languages.detect(text), "en")


class TestExtraction(unittest.TestCase):
    def test_preference(self):
        found = extract_from_text("I prefer TypeScript over JavaScript.")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].category, "personal")
        self.assertEqual(found[0].kind, "record")

    def test_decision(self):
        found = extract_from_text("We settled on Postgres for the billing service.")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].category, "decision")

    def test_correction_becomes_proposal_not_record(self):
        found = extract_from_text(
            "Don't modify any files when I request diagnostic-only investigation."
        )
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].kind, "proposal")
        proposal = found[0].to_proposal()
        self.assertEqual(proposal.status, "pending")

    def test_identity(self):
        found = extract_from_text("I am a backend engineer based in Bengaluru.")
        self.assertTrue(found)
        self.assertEqual(found[0].category, "personal")

    def test_plain_chatter_extracts_nothing(self):
        self.assertEqual(extract_from_text("ok thanks, that looks good"), [])

    def test_assistant_turns_ignored(self):
        turns = [Turn("assistant", "I prefer to be helpful.")]
        self.assertEqual(Extractor().extract(turns), [])

    def test_candidate_record_is_valid(self):
        """Every extracted candidate must survive the store's validation."""
        for text in (
            "I prefer TypeScript for new projects.",
            "We decided to use Postgres for billing.",
            "I am a backend engineer based in Bengaluru.",
        ):
            for candidate in extract_from_text(text):
                candidate.to_record(conversation_id="c1").validate()

    def test_project_scope_applied(self):
        found = extract_from_text(
            "We settled on Postgres for the billing service.", project="billing-api"
        )
        self.assertTrue(found[0].normalized_key.startswith("project:billing-api:"))

    def test_sensitive_detection(self):
        found = extract_from_text("I prefer to keep my medical appointments private.")
        self.assertEqual(found[0].sensitivity, "secret")

    def test_language_recorded(self):
        found = extract_from_text("मुझे छोटे जवाब चाहिए, always use short answers")
        self.assertEqual(found[0].language, "hi")

    def test_confidence_within_bounds(self):
        for candidate in extract_from_text("I always want TypeScript."):
            self.assertTrue(0.0 <= candidate.confidence <= 1.0)

    def test_duplicate_sentences_deduped(self):
        turns = [
            Turn("user", "I prefer TypeScript."),
            Turn("user", "I prefer TypeScript."),
        ]
        self.assertEqual(len(Extractor().extract(turns)), 1)

    def test_min_confidence_filter(self):
        turns = [Turn("user", "Our stack uses FastAPI.")]
        self.assertEqual(Extractor().extract(turns, min_confidence=0.9), [])


class TestTranscriptParsing(unittest.TestCase):
    def test_basic(self):
        turns = parse_transcript(
            "user: hello there\nassistant: hi\nuser: I prefer TypeScript."
        )
        self.assertEqual(len(turns), 3)
        self.assertEqual(turns[0].speaker, "user")
        self.assertEqual(turns[1].speaker, "assistant")

    def test_multiline_continuation(self):
        turns = parse_transcript("user: first line\nsecond line\nassistant: ok")
        self.assertIn("second line", turns[0].text)
        self.assertEqual(len(turns), 2)

    def test_empty(self):
        self.assertEqual(parse_transcript(""), [])


class TestHelpers(unittest.TestCase):
    def test_split_sentences(self):
        self.assertEqual(len(split_sentences("One. Two! Three?")), 3)

    def test_split_devanagari_danda(self):
        self.assertEqual(len(split_sentences("पहला। दूसरा।")), 2)

    def test_significant_words(self):
        # "prefer" is a stopword: it signals intent, it is not a topic.
        self.assertEqual(significant_words("I prefer TypeScript for projects"),
                         ["typescript", "projects"])


def make_record(**overrides):
    fields = dict(
        content="Prefers concise answers.",
        category="personal",
        scope="global",
        normalized_key="global:communication:verbosity",
        source=Source(quote="short please", captured_at="2026-12-06T10:00:00Z"),
        created_at="2026-12-06T10:00:00Z",
        updated_at="2026-12-06T10:00:00Z",
    )
    fields.update(overrides)
    return MemoryRecord(**fields)


class ConsolidationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="indus-cons-"))
        self.store = Store.init(self.tmp / "store")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_find_duplicate_groups(self):
        a = make_record()
        b = make_record(id="mem_SECOND01")
        a.ensure_hash()
        b.ensure_hash()
        groups = find_duplicate_groups([a, b])
        self.assertEqual(len(groups), 1)

    def test_merge_duplicates_keeps_mentions(self):
        # Bypass add()'s dedupe so the duplicates really exist on disk.
        a = make_record()
        b = make_record(id="mem_SECOND01")
        for record in (a, b):
            record.ensure_hash()
            self.store._append_version(record)

        report = consolidate(self.store)
        self.assertEqual(report.merged, 1)
        survivors = [r for r in self.store.all_records() if r.is_active]
        self.assertEqual(len(survivors), 1)
        self.assertGreaterEqual(survivors[0].mention_count, 2)
        self.assertEqual(self.store.validate_store(), [])

    def test_expire_stale_episodic(self):
        old = make_record(
            category="episodic",
            normalized_key="global:event:old-thing",
            created_at="2020-01-01T00:00:00Z",
            updated_at="2020-01-01T00:00:00Z",
        )
        self.store.add(old)
        report = consolidate(self.store)
        self.assertEqual(report.expired, 1)
        self.assertEqual(self.store.get(old.id).validity.status, "expired")

    def test_personal_never_expires(self):
        old = make_record(created_at="2019-01-01T00:00:00Z", updated_at="2019-01-01T00:00:00Z")
        self.store.add(old)
        consolidate(self.store)
        self.assertEqual(self.store.get(old.id).validity.status, "active")

    def test_recent_episodic_survives(self):
        fresh = make_record(
            category="episodic",
            normalized_key="global:event:recent",
            created_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
        self.store.add(fresh)
        consolidate(self.store)
        self.assertEqual(self.store.get(fresh.id).validity.status, "active")

    def test_dry_run_writes_nothing(self):
        old = make_record(
            category="episodic",
            normalized_key="global:event:old",
            created_at="2020-01-01T00:00:00Z",
        )
        self.store.add(old)
        report = consolidate(self.store, dry_run=True)
        self.assertEqual(report.expired, 1)
        self.assertEqual(self.store.get(old.id).validity.status, "active")

    def test_stale_episodic_helper(self):
        old = make_record(
            category="episodic",
            normalized_key="global:event:old",
            created_at="2020-01-01T00:00:00Z",
        )
        self.store.add(old)
        self.assertEqual(len(stale_episodic(self.store)), 1)

    def test_report_summary_is_readable(self):
        report = consolidate(self.store)
        self.assertIn("scanned", report.summary())


if __name__ == "__main__":
    unittest.main()


class TestExtractionRegressions(unittest.TestCase):
    """Bugs found while running the CLI end to end."""

    def test_personal_preference_is_global_even_with_project(self):
        """A preference is about the person, not the project being discussed."""
        found = extract_from_text(
            "I prefer concise answers with no preamble.", project="billing-api"
        )
        self.assertEqual(found[0].scope, "global")
        self.assertTrue(found[0].normalized_key.startswith("global:"))

    def test_short_needle_does_not_match_inside_word(self):
        """'ci' must not match 'concise' — that filed a verbosity note under deploy."""
        from indus_memory.extract import infer_topic
        self.assertEqual(infer_topic("I prefer concise answers"), "communication")
        self.assertEqual(infer_topic("the latest build is fine"), "general")

    def test_topic_from_word_start_matches_suffixes(self):
        from indus_memory.extract import infer_topic
        self.assertEqual(infer_topic("we should test this more"), "testing")
        self.assertEqual(infer_topic("deployment is blocked"), "deployment")

    def test_proposal_behaviour_is_rewritten(self):
        found = extract_from_text(
            "Don't modify any files when I request diagnostic-only investigation."
        )
        proposal = found[0].to_proposal()
        self.assertTrue(proposal.correct_behaviour.startswith("Do not modify"))
        self.assertNotIn("Don't", proposal.correct_behaviour)
