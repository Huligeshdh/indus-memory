# Changelog

All notable changes to this project. Format loosely follows Keep a Changelog.
This project is pre-1.0; the schema is stable at version 1 but interfaces may move.

## [1.0.0] — 2026-12-06

All seven phases complete. 213 tests passing.

### Added

**Phase 3 — engine**
- `extract.py` — deterministic candidate extraction from turns and transcripts.
  Preferences, decisions, corrections, identity, project facts. Hinglish markers.
- `languages.py` — script-based detection for 10 Indic scripts plus romanised Hinglish.
- `consolidate.py` — duplicate merging and episodic decay, with `--dry-run`.
- `benchmark.py` + `bench/golden.json` — recall@k, precision@k, MRR, top-1, and
  negative-query accuracy over 36 records and 19 queries.

**Phase 4 — project and personal memory**
- `projects.py` — project state, decisions with rejected alternatives, open issues,
  progress log, generated `log.md`.

**Phase 5 — learning**
- `learning.py` — correction detection, minimal-rewrite drafting, the approval gate
  (`ApprovalRequired`), recurrence summaries, rules flagged for revision.

**Phase 6 — sync**
- `sync.py` — git init/status/push/pull/clone, union conflict resolution for JSONL,
  pre-push secret scan, merge abort for non-JSONL conflicts.

**Phase 7 — validation**
- `validate.py` — ten install checks, a probe round trip, and an explicit warning that
  the Indus-side round trip cannot be verified locally.
- 104 new tests (109 → 213).

**CLI** — 17 new commands: `extract`, `consolidate`, `projects`, `project-new`,
`project-show`, `project-decision`, `project-issue`, `learn`, `recurrence`,
`sync-init`, `sync-status`, `sync-push`, `sync-pull`, `sync-clone`, `bench`,
`validate-install`, and `approve --yes`.

### Measured

```
recall@5          1.000      precision@5   0.461
MRR               0.913      top-1         0.867
negative accuracy 1.000
```

36 records, 19 queries (15 positive, 4 negative), lexical scoring, no embeddings.
`docs/PHASE-3-ENGINE.md` states plainly what these numbers do not prove.

### Fixed

Ten bugs, all found by running the code:

1. Search scored ≥0.5 from scope/recency/importance alone — unrelated queries returned
   noise and "no match" was unsayable. Fixed with a lexical gate.
2. Secret records were rendered in the digest. Now excluded, count only.
3. History sorted by second-resolution timestamp — same-second versions reordered.
   Version order is now append order.
4. `the` was in the Hinglish marker list, mislabelling English sentences.
5. Audit entries were written after commits, leaving every store permanently dirty so
   `pull` refused to run. Audits now precede the commit.
6. `ci` substring-matched inside "concise", filing a verbosity preference under
   deployment. Topic matching is now word-boundary anchored.
7. Personal facts inherited the active project scope. Personal memory is always global.
8. Probe records accumulated on each validation run, creating a pending conflict.
   The probe is now replaced, not appended.
9. Git identity was only configured on a fresh `init`, so cloned stores could not
   commit.
10. A fresh store failed its own digest check. Missing digest is now a warning.

Each has a regression test.

### Known limitations

- **No encryption.** `secret` records are flagged, withheld from the digest, and
  never rendered — but stored as plain text in the private repo. `MANIFEST.json` says
  `"encryption": {"enabled": false}` so nothing can claim otherwise.
- **Indus round trip unverified.** Requires a live workspace and one message in a new
  chat.
- **Extraction is pattern-based.** Misses paraphrases; occasionally over-extracts.
  Every candidate is shown before it is saved.
- **Benchmark set is small** (36 records, self-authored queries).
- **No embeddings.** Paraphrase queries underperform by design.

---

## [0.2.0] — 2026-12-06

Phase 2: the local store. Standard library only, no dependencies, Python 3.9+.

### Added

**Store (`indus_memory/`)**
- `records.py` — `MemoryRecord`, `Source`, `Validity`, `Approval`, `RuleProposal`;
  strict validation; content hashing; credential scanning.
- `store.py` — append-only JSONL store: `init`, `open`, `add`, `get`, `update`,
  `delete`, `history`, `search`, `validate_store`, `backup`, `restore`; audit log;
  tombstones; dedupe and contradiction handling; proposal approval.
- `query.py` — the five-factor ranking from `references/retrieval.md`, in code:
  scope, lexical overlap, recency, importance, provenance.
- `digest.py` — compiles `digest/MEMORY.md` from the store, with a token budget and
  secret withholding.
- `export.py` — portable bundle: memories, rules, proposals, audit, digest.
- `cli.py` — 20 commands, including the full propose → approve → rules loop.
- `pyproject.toml` — packaging; `indus-memory` console script.

**Tests (`tests/`)**
- 109 tests across records, store, query, digest/export/backup, and CLI.
- Result of an actual run: `Ran 109 tests in 6.8s — OK` (Python 3.12.16).

**Documentation**
- `docs/PHASE-2-STORE.md` — usage, invariants, what is tested, what is not built.

### Fixed during development

Four bugs the test suite caught before release, each a real design fault:

1. **Search could never say "no match".** Every record scored ≥ 0.5 from scope,
   recency, importance and provenance alone, so unrelated queries returned noise.
   Fixed with a lexical gate: no shared word, no result.
2. **Secret records appeared in the digest.** They were flagged but still rendered in
   a content section. Now excluded entirely; only a count is noted.
3. **History ordering was unstable.** Versions written in the same second sorted
   arbitrarily because the sort key was a second-resolution timestamp. Version order
   is now append order, which is what an append-only log actually means.
4. **`1 rules`, `1 projects` in the digest header.** Cosmetic, but a tell that nobody
   had read the output.

### Invariants now enforced by code

I1 (source quote), I2 (inferred confidence cap), I3 (supersession), I4 (one active
record per key, checked by `validate_store`), I5 (tombstone without content), I6 (no
active rule without an approver), I7 (credential refusal).

### Known limitations

- No GitHub sync — `backup` writes a local zip; push/pull is Phase 6.
- No encryption — `secret` records are withheld from the digest, not encrypted.
- No LLM extraction — `add` takes a record you have already formed.
- No retrieval benchmark — the rubric is implemented and unit-tested, but there is no
  accuracy number yet.
- No agent wiring between the CLI and the skill; they share a format, nothing more.

---

## [0.1.0] — 2026-12-06

Phase 1: native Indus implementation. No runtime engine, by design.

### Added

**Skill**
- `indus-memory/SKILL.md` — the memory protocol: boot, commands, extraction, dedupe,
  contradiction, retrieval, write packets, governance, honesty rules.
- `indus-memory/references/store-layout.md` — repo structure, JSONL rules, concurrency.
- `indus-memory/references/schemas.md` — memory record, rule proposal, violation event,
  audit entry, tombstone.
- `indus-memory/references/retrieval.md` — five-factor scoring, context assembly, rendering
  rules, anti-patterns.
- `indus-memory/references/learning-and-approval.md` — the seven-step correction loop and
  its approval gate.
- `indus-memory/references/governance.md` — classification, secret scanning, deletion,
  export, retention, incident response.

**Install**
- `INSTALL_PROMPT.md` — copy-paste prompt with guardrails.
- `INSTALL.md` — nine agent-executable steps including a capability preflight, store
  creation, skill installation, and a persistence self-test with pass criteria.

**Documentation**
- `docs/COMPATIBILITY.md` — Indus capability matrix with evidence strength.
- `docs/ARCHITECTURE.md` — four layers, eleven components, data flows, threat model.
- `docs/MEMORY-SCHEMA.md` — invariants I1–I7, category decisions, dedupe examples.
- `docs/CAPABILITY-FALLBACKS.md` — write/packet/local and kb/kb-read/paste modes.
- `docs/SECURITY-AND-PRIVACY.md` — plain-language privacy and limits.
- `docs/ADR.md` — eight decision records.

**Templates and examples**
- `templates/MEMORY.md`, `MANIFEST.json`, `project.json`, `memory-record.example.json`.
- `examples/01-cross-session-recall.md`, `02-project-continuity.md`,
  `03-correction-to-rule.md`.

### Design decisions

- Skill is procedure, not a program (ADR-001).
- Private git repo is the durable store (ADR-002).
- Knowledge Base holds a compiled digest, not the store (ADR-003).
- Lexical retrieval, no embeddings (ADR-004).
- Behavioural rules require explicit approval (ADR-005).
- Forward-only capture, stated honestly (ADR-006).
- Three explicit modes instead of one silent behaviour (ADR-007).
- No Python engine in Phase 1 (ADR-008).

### Known limitations

- Persistence not yet verified in a live Indus workspace.
- GitHub connector write scope unverified.
- Skill auto-invocation in plain chat unverified.
- Encryption not implemented; `secret` records are flagged, not encrypted.
- No automated tests yet (Phase 7).
- No benchmark yet (Phase 3).
- Retrieval ranking is model-applied, not code-enforced.

### Not included, deliberately

- Integrations for any platform other than Indus.
- A universal SDK.
- Any cloud infrastructure.
- Claims of access to Indus internal databases.

---

## Unreleased

### Planned — Phase 2
- Local store implementation: CRUD, history, restore.
- CLI: `init`, `add`, `search`, `export`, `rebuild`.

### Planned — Phase 3
- LLM-assisted extraction: transcript → candidate records.
- Consolidation and decay passes.
- Retrieval-accuracy benchmark with a documented, reproducible method.

### Planned — Phase 6
- GitHub sync: push, pull, conflict resolution, restore, secret scan before push.
