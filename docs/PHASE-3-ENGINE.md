# Phase 3 — the engine

Extraction, consolidation and a benchmark that produces a number you can check.

```bash
python -m unittest discover -s tests     # 213 tests
python -m indus_memory.benchmark         # the numbers below
```

## What "engine" means here

Phase 1 was a written protocol. Phase 3 adds deterministic code that does the same
work the protocol describes, so the CLI, the tests and the benchmark all agree with
the skill about what a memory is.

It still cannot run **inside** Indus — there is no runtime there. The engine runs on
your machine, in CI, and inside the scheduled consolidation pass. That is the design,
not a limitation to work around.

## Extraction

```bash
indus-memory extract ~/.indus-memory --file transcript.txt --project billing-api
```

```
3 candidate(s):

1. [decision] We settled on Postgres for billing, SQLite kept failing on concurrent writes
   key: project:billing-api:database:settled-postgres-billing  lang: en  conf: 0.8  sens: private
   quote: We settled on Postgres for billing, SQLite kept failing on concurrent writes.

2. [personal] I prefer concise answers with no preamble
   key: global:communication:concise-answers-preamble  lang: en  conf: 0.75  sens: private
   quote: I prefer concise answers with no preamble.

3. [RULE PROPOSAL] Don't modify any files when I request diagnostic-only investigation
   lang: en  conf: 0.85  scope: project:billing-api
   quote: Don't modify any files when I request diagnostic-only investigation.

Saved 2 record(s); 1 proposal(s) awaiting approval.
Proposals are NOT active. Review with `proposals`, then `approve <id> --yes`.
```

Four behaviours worth understanding:

**It is pattern matching, not a language model.** Deterministic, offline, testable.
It will miss paraphrases ("short please" carries no marker word) and it will
occasionally over-extract. That is why every candidate is shown before it is saved.

**A correction never becomes a record.** It becomes a *proposal*, because behaviour
changes require approval. Note candidate 3: no `key`, because a proposal is keyed by
its trigger, not by a memory key.

**Personal facts are always global.** A preference is about the person, not the
project they happen to be discussing. Only `project` and `decision` records inherit
the active project scope.

**Every candidate carries its verbatim quote.** Without one it is not a memory.

### Scope of the extractor

| Extracted | Not extracted |
|---|---|
| Preferences ("I prefer", "always use", "mujhe … chahiye") | Paraphrases without markers |
| Decisions ("we settled on", "let's go with", "instead of") | Opinions and small talk |
| Corrections ("don't", "stop", "I said", "mat karo") | Content changes ("no, use the other file") |
| Identity ("I'm a", "based in", "my name is") | Anything transient |
| Project facts ("our stack", "we use", "migrated to") | Speculation by the assistant |

Assistant turns are ignored entirely — only the user's words become memory.

## Consolidation

```bash
indus-memory consolidate ~/.indus-memory --dry-run
```

```
DRY RUN — nothing written. scanned 3, merged 0 (0 mentions folded), expired 0, unchanged 3
```

Two passes, both reversible from history:

1. **Merge duplicates** — same `normalized_key` *and* identical content are folded
   into the oldest record, whose `mention_count` absorbs the rest.
2. **Expire stale episodes** — episodic records past the retention window (365 days
   by default) are marked `expired`. Personal facts, decisions, projects and rules
   never auto-expire.

Nothing is deleted. `--dry-run` shows exactly what would change.

## The benchmark

```
Indus Memory — retrieval benchmark
==============================================
k = 5   queries = 19 (15 positive, 4 negative)

  recall@5          1.000
  precision@5       0.461
  MRR                   0.913
  exact match (top-1)   0.867
  negative accuracy     1.000
```

Measured on **36 records and 19 queries** — 15 with expected answers, 4 that must
return nothing at all.

| Metric | Value | What it means |
|---|---|---|
| recall@5 | 1.000 | Every query found all of its expected records in the top 5 |
| precision@5 | 0.461 | About 2.3 of the 5 returned records are expected — the rest are plausible neighbours |
| MRR | 0.913 | The first relevant record averages around rank 1.1 |
| exact match | 0.867 | 13 of 15 queries put an expected record first |
| negative accuracy | 1.000 | All 4 unrelated queries correctly returned nothing |

The two top-1 misses are visible with `--verbose`:

- *"where does billing-api deploy"* → the deploy record came back at rank 5, behind
  nearer-term records that mention the project name.
- *"what happened at the design review"* → came back at rank 2.

### What these numbers do **not** prove

Read this before quoting them anywhere.

- **36 records is small.** A real store reaches hundreds. Recall will not stay at 1.0.
- **The queries are written by the same person who wrote the records.** Phrasing
  overlap is higher than in real use.
- **Lexical retrieval fails on paraphrase.** "Where do we host the site" will not
  match a record that says "hosted on Vercel" unless the words overlap. The golden
  set contains no such queries, so the score is optimistic on that axis.
- **No adversarial queries.** Nothing tests near-duplicate projects competing for the
  same words.

The honest claim is narrow: **on this dataset, the ranking returns the right memory in
the top 5 for every query, and never invents a result for an unrelated one.** That is
a floor worth protecting with a test, not a claim about production accuracy.

`tests/test_benchmark.py` asserts floors (recall ≥ 0.80, MRR ≥ 0.70, negative accuracy
= 1.0) so a regression fails the build rather than quietly degrading quality.

## Reproducing

```bash
python -m indus_memory.benchmark --k 5 --verbose   # human readable, per query
python -m indus_memory.benchmark --json            # machine readable
```

The dataset is `bench/golden.json`. Records are matched by `normalized_key`, not by
generated id, so the set survives refactors. Add a query, run it, see the number move.

## Files

| File | Purpose |
|---|---|
| `indus_memory/extract.py` | Candidate extraction from turns and transcripts |
| `indus_memory/languages.py` | Script-based language detection |
| `indus_memory/consolidate.py` | Dedupe and decay |
| `indus_memory/benchmark.py` | Metrics harness |
| `bench/golden.json` | The golden set |
| `tests/test_extract_consolidate.py` | 39 tests |
| `tests/test_benchmark.py` | 10 tests |
