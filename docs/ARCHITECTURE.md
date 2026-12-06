# Architecture

## The one-sentence version

Indus Memory is a **written protocol** (a Skill) plus a **versioned store** (a private
git repo) plus a **compiled digest** (a Knowledge Base entry) — designed so that an
Indus agent with no code execution and no access to past conversations can still
maintain durable, auditable, user-approved memory.

## Why it looks like this

The Phase 0 investigation established three constraints. Every design choice below
traces back to one of them.

| Constraint | Evidence | Consequence |
|---|---|---|
| No conversation-history access | Chat is session-scoped; no transcript API or connector | Capture is forward-only and explicit |
| No code execution in Indus | No shell, no runtime, no agent filesystem documented | The protocol must be instructions, not a program |
| The only agent-writable durable store is a connector | Connectors "read from and act in" external systems; GitHub is one | Store = private git repo |

A design that ignored any of these would look better on a slide and fail on contact
with the platform.

## Layers

```
┌──────────────────────────────────────────────────────────────┐
│  L0  Knowledge Base  ·  digest/MEMORY.md                     │
│      always loaded · read-only · ≤ 3,000 tokens              │
│      identity · standing rules · active projects · style     │
└──────────────────────────────────────────────────────────────┘
                            │ need more than the digest
                            ▼
┌──────────────────────────────────────────────────────────────┐
│  L1  Private git repo  ·  indus-memory-store                 │
│      memories/ · projects/ · rules/ · proposals/ · audit/    │
│      durable · versioned · diffable · user-owned             │
└──────────────────────────────────────────────────────────────┘
                            │ how to read, write, govern
                            ▼
┌──────────────────────────────────────────────────────────────┐
│  L2  Skill  ·  SKILL.md + references/                        │
│      the protocol the model follows                          │
└──────────────────────────────────────────────────────────────┘
                            │ (Phase 3+, not in Phase 1)
                            ▼
┌──────────────────────────────────────────────────────────────┐
│  L3  Python engine  ·  indus_memory/                         │
│      deterministic algorithms, CLI, tests, benchmark         │
│      runs outside Indus — never at inference time            │
└──────────────────────────────────────────────────────────────┘
```

**L3 is deliberately absent from Phase 1.** The native layer must prove the concept
using only capabilities Indus actually has. Adding an engine first would hide whether
the platform can carry the idea.

## Why the digest is separate from the store

The digest is not a cache. It is a **different artefact with a different job**:

| | Digest (L0) | Store (L1) |
|---|---|---|
| Size | ≤ 3,000 tokens | Unbounded (paged) |
| Access | Automatic, no auth | Connector read |
| Contents | Only what applies to *every* session | Everything, including the obscure |
| Written by | Compiled from the store | The agent, or the user |
| Failure impact | Degraded recall | Memory unavailable |

If the Knowledge Base is unavailable, memory still works by reading `digest/MEMORY.md`
from the repo. If the repo is unavailable, the digest still carries the essentials.
Neither is a single point of failure.

## The eleven components

Phase 1 implements all eleven as **procedure** in `SKILL.md` and `references/`.
Phase 3 will implement the deterministic ones as code. The mapping:

| # | Component | Phase 1 (native) | Phase 3 (engine) |
|---|---|---|---|
| 1 | Conversation ingestion | Turns are read from the live session | Normalised transcript objects |
| 2 | Memory extraction | Candidate list with verbatim quotes | Rule-based extractors + LLM adapter |
| 3 | Memory classification | Category/scope/sensitivity judgement | Deterministic classifier + heuristics |
| 4 | Memory consolidation | Merge on `normalized_key`, bump `mention_count` | Same, with decay functions |
| 5 | Duplicate detection | Content hash + key match | Blocking + token similarity |
| 6 | Contradiction detection | Compare by key, open supersession | Same, with conflict scoring |
| 7 | Memory retrieval | Five-factor rubric, ≤ 8 records | BM25 + weights, benchmarked |
| 8 | Context assembly | ≤ 1,200 tokens, hedged rendering | Same, enforced by code |
| 9 | Behavioural learning | Detect → draft → show → wait | Same, with recurrence tracking |
| 10 | Approval management | Explicit user affirmation | Approval state machine |
| 11 | Memory governance | Secret scan, retention, export, tombstone | Automated, tested |

The important property: **the interface between them does not change** when the
engine arrives. Components 1–11 speak the same record schema in both phases, so the
Python layer is an accelerator, not a rewrite.

## Data flow: a session

```
1. Session opens
   └─ agent reads L0 digest → applies standing rules silently

2. User works
   └─ agent detects durable facts / corrections
       ├─ fact      → extract → show batch → user confirms → write record
       └─ correction → draft rule → show → WAIT → approve → write rule

3. User asks about history
   └─ filter by scope → score five factors → assemble ≤1,200 tokens → render with hedges

4. User says "mem: wrap"
   └─ session summary (episodic) + candidates + open questions
       └─ write → rebuild digest → upload to KB
```

## Data flow: a correction

```
user: "don't modify files when I ask for diagnosis"
   │
   ├─ detect: negation + behavioural signal
   ├─ classify: is it a rule or a preference? → rule (applies to future tasks)
   ├─ draft:  trigger + behaviour + scope + evidence quote
   ├─ show:   plain language, ask approve / edit / no
   │
   ├─ WAIT ────────────────────────────────────┐
   │                                           │
   ├─ yes ─► rules/rules.jsonl (active) ───────┤
   ├─ edit ─► save user's wording ─────────────┤
   └─ no ─► proposals/rejected.jsonl           │
                                               ▼
                              next session: rule loaded at boot
                              if broken again: violation event logged
```

## Storage decision record

**Chosen:** private git repo, JSONL records, append-only.

| Alternative | Rejected because |
|---|---|
| SQLite in the repo | Binary blob, no readable diffs, merge conflicts unresolvable |
| A JSON array per file | Every append rewrites the file, conflicts on concurrent writes |
| Vector database | Needs embeddings (cost, network), unauditable, overkill for hundreds of records |
| Knowledge Base as the store | Read-only from the agent's side; no updates, no history |
| A hosted service | Violates local-first, adds a dependency, contradicts "no unnecessary cloud" |

JSONL gives: one line per record, cheap appends, clean merges, greppable, diffable,
and a git history that doubles as an audit trail.

## Threat model (summary)

| Threat | Mitigation |
|---|---|
| Personal data published by accident | Private repo by default; `.gitignore` guard; secret scan before every write; install refuses to make the store public |
| Credentials stored | Hard refusal list; pattern scan; store the location, never the value |
| Unapproved behaviour change | Rules require explicit approval; no code path writes `active` without `approved_by` |
| Silent data loss | Mode is explicit; failed writes are reported; `packet` mode never claims success |
| Fabricated memory | `provenance` field; `inferred` capped at 0.6 and always hedged; empty recall is a valid answer |
| Vendor lock-in | Plain text + `mem: export`; the user can leave with everything |

Detail: `SECURITY-AND-PRIVACY.md`.

## What this architecture deliberately does not do

- **It does not hook the chat.** No background capture, because the platform offers
  no such hook.
- **It does not read past conversations.** It cannot, and it says so.
- **It does not run code inside Indus.** The engine is a development and verification
  tool.
- **It does not use embeddings in Phase 1.** Lexical retrieval is deterministic,
  offline, free, and testable — which is what a benchmark needs.
- **It does not support other platforms yet.** Indus-first, by design.

## Open architectural questions

1. **Digest staleness.** Without scheduled tasks, the digest drifts from the store.
   Current answer: `mem: status` reports staleness and `mem: rebuild` fixes it.
2. **Multi-device.** Two sessions writing concurrently merge cleanly, but two *users*
   sharing a store would need conflict policy beyond "keep both lines". Out of scope
   for Phase 1.
3. **Encryption without a runtime.** Phase 1 can flag `secret` records and refuse to
   store them unencrypted; real encryption needs the engine (Phase 3) or a
   user-applied tool. Phase 1 must not pretend otherwise.
