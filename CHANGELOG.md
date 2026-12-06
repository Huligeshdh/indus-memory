# Changelog

All notable changes to this project. Format loosely follows Keep a Changelog.
This project is pre-1.0; the schema is stable at version 1 but interfaces may move.

## [1.1.1] — 2026-12-06

### Added

- `SETUP.md` — one linear document from a downloaded zip to a working Indus agent:
  14 numbered steps, every command and click, expected output at each step, plus the
  everyday loop and a troubleshooting table.

  The information existed already, spread across `README.md`, `INSTALL.md` and
  `docs/INDUS-SETUP.md`, and choosing between them was its own problem. Setup is a
  sequence, so it is now written as one.

---

## [1.1.0] — 2026-12-06

Written after the system worked end to end on a live Indus account. The code was fine;
the documentation was describing a path that does not exist.

### The correction

`INSTALL.md` and the README implied that uploading the digest to a Knowledge Base would
make every chat remember. It does not. **Plain Chat never reads a Knowledge Base — an
agent does.** The install agent also reported "Knowledge Base: not supported" and
"Skill: not supported", which was true of *its tools* and false of the *product*: both
exist in the sidebar and can be created by hand.

Someone following the previous README would not have reached the working setup.

### Added

- `docs/INDUS-SETUP.md` — the sequence that was actually run, with the real preflight
  results, the observed failure modes, and the answer that proves it works.
- `indus-memory agent-prompt <path>` — renders the agent instructions from the store's
  **current** approved rules, so a hardcoded copy cannot drift from what was approved.
  Writes `digest/AGENT.md` with `--save`.
- README section "What actually works on Indus" — the agent-versus-UI capability split.
- 3 new tests (260 → 263).

### Changed

- README status now points to `INDUS-SETUP.md` before `INSTALL.md`.

---

## [1.0.6] — 2026-12-06

Found by testing a real backup — which is the only way to find it.

### Fixed

**`restore` rejected a store that `repair` had fixed.** It validated *every* line in
every JSONL file. The store is append-only, so a repaired record still has its old,
now-invalid lines underneath the corrected one:

```
{"id":"mem_X", "normalized_key":"personal:workstyle:non_destructive"}   <- history
{"id":"mem_X", "normalized_key":"global:workstyle:non-destructive"}     <- current
```

Restore read the first line, failed, and refused the archive — meaning a backup taken
after any repair could never be restored. The failure message was accurate but the
rule was wrong: **a backup should be judged on its current state, not its history.**

Now only the last line per id is validated. Malformed JSON still fails, and an invalid
*current* record still fails with "archive contains an invalid current record".

### Unchanged, and worth stating

A failed restore leaves nothing behind — it extracts to a staging directory, validates,
and only then moves into place. In the reported failure the target directory was never
created, so there was nothing to clean up.

- 4 new tests (256 → 260).

---

## [1.0.5] — 2026-12-06

The approval gate had a hole, found by reading the digest a live install produced.

### The hole

The install saved two behavioural instructions as ordinary personal memories:

```
## Standing rules
None approved yet.

## About the user
- Never wants to be asked for passwords, API keys or tokens in chat.
- Wants installs run non-destructively: create new only, never modify or overwrite ...
```

Those are rules — they constrain behaviour — but they sat in a facts section and never
passed the gate. The brief this project is built to is explicit: no permanent
behavioural rule without approval. Filing one as a fact bypasses that entirely.

### Added

- `indus-memory promote <path> <record_id>` — turns a behavioural memory into a
  **pending** rule proposal, preserving its evidence quote.
- `--behaviour` to override the wording, and `--trigger` / `--scope` for placement.
- Approving a promoted proposal **expires the source record**, so the digest shows the
  instruction once, in Standing rules, rather than twice.
- Rejecting it leaves the original memory untouched.

### Changed

- Rule wording prefers the user's imperative quote over a third-person summary.
  "Never wants to be asked for passwords" becomes "Do not ask me for passwords at any
  point" — the sentence the user actually wrote.
- `INSTALL.md` step 7 and `SKILL.md` §4.1 now state that a statement about how the
  assistant should behave is **never** a record, even when phrased as a preference.
- README gains the master install prompt, including the behavioural-memory rule as
  step 7 of the install instructions.

- 11 new tests (245 → 256).

---

## [1.0.4] — 2026-12-06

Found in the digest after recording a new decision: the project heading still read
"Indus Memory v0.1.0, Phase 1" while the decision underneath said 1.0.3. A reader
takes the heading first, so the stale line won.

### Added

- `indus-memory project-update <path> <slug> --description/--name/--status` — the
  descriptive fields were write-once at creation, with no way to correct them.

### Verified

- Updating a project preserves its decisions and open issues. Tested against a
  two-decision project: both survive.

- 6 new tests (239 → 245).

---

## [1.0.3] — 2026-12-06

Found when a second Indus session said "I don't have a memory store across sessions"
and then searched the web, returning Tech Mahindra's "Project Indus" and "IndusAGI
Labs" as if they might be this project. The digest had simply not been pasted.

### Added

- `indus-memory boot <path>` — prints the exact block to paste into a new Indus chat:
  a preamble, the digest, and a closing line. No assembly by hand.
- `digest/BOOT.md` — `rebuild` now writes the same block to a file, so the paste is a
  copy from one place.
- The preamble states three things the failure showed were needed: the digest is *in
  this message*, do not search files or the web for it, and do not substitute an
  unrelated project with a similar name.

- 6 new tests (233 → 239).

---

## [1.0.2] — 2026-12-06

Found by pasting the digest into a live Indus chat and asking what it knew.

### Fixed

**The digest silently dropped projects written by an agent.** `_project_blocks()`
skipped any `project.json` whose `status` was not exactly `"active"`. The live install
wrote `"status": "local mode — digest only, persistence manual"` — a description, not
an enum — so the whole project vanished from the digest and the reader was told
"no project file yet" while the file sat there.

Three field-name mismatches came with it: `key_decisions` for `decisions`,
`last_touched` for `updated_at`, and `stack` as a list instead of a dict.

Now tolerated, in both the digest and `project-show`:

| Written | Accepted as |
|---|---|
| `status: "local mode — ..."` | Free text. Only `closed*` / `archived*` are skipped. |
| `key_decisions` | `decisions`, with `date` normalised to `at` |
| `last_touched` | `updated_at` |
| `stack: ["a","b"]` | `stack.languages` |

Effect on the live store: the digest went from 166 to 292 tokens and gained the
project's status, stack, key decision, and all four open issues — the content that
makes a project block worth having.

- 6 new tests (227 → 233).

---

## [1.0.1] — 2026-12-06

Fixes found by running a real install inside Indus and validating its output with this
tool. The install succeeded, but three defects in the deliverable surfaced.

### Fixed

1. **`scope` was never validated**, so an agent could write `"scope": "personal"` — a
   category, not a scope. Every one of the four records in the live install had this
   confusion, producing keys like `personal:security:x`. `validate()` now rejects any
   scope that is not `global` or `project:<slug>`.
2. **Record ids with underscores were rejected.** `INSTALL.md` step 8 told the agent to
   build `mem_probe_<nonce>`, which the id pattern refused — so the install's own probe
   record was invalid by construction. The id body now allows underscores, and
   `INSTALL.md` no longer embeds the nonce in the id.
3. **One bad record aborted the whole repair run.** `repair_keys` now skips an
   unfixable record, reports why, and continues.

### Added

- `Store.repair_keys()` and `indus-memory repair <path> [--dry-run]` — rewrites
  non-conforming scopes and keys in place, auditing each change. Verified against the
  live install: 4 records repaired, integrity ok.
- `SKILL.md` §4.6 "The two fields people get wrong" — a right/wrong table for `scope`
  and `normalized_key`, because prose alone was not enough.
- `INSTALL.md` step 7 now shows the two required key forms explicitly.
- 10 new tests (213 → 223).

### Changed

- Version drift corrected: `SKILL.md` and `INSTALL.md` still said v0.1.0 Phase 1 while
  the package was 1.0.0, so a live install reported the wrong version. Both now read
  1.0.1, and `templates/MANIFEST.json` matches.

---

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
