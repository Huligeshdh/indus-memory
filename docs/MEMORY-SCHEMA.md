# Memory schema — design and invariants

The field-by-field reference lives in `indus-memory/references/schemas.md`. This file
explains **why** the schema looks like it does, and states the invariants that must
hold no matter which layer is writing.

## The core idea

A memory is not a string. It is a **claim with provenance, a source, a confidence,
and a validity window**. Every field exists to answer a question the user will
eventually ask:

| The user asks | The field that answers |
|---|---|
| "Why do you think that?" | `source.quote` + `source.conversation_id` |
| "Did I actually say that?" | `provenance` (`stated` vs `inferred`) |
| "How sure are you?" | `confidence` |
| "That's out of date" | `validity.status` + `superseded_by` |
| "Who changed this?" | `audit/` + `updated_at` |
| "Is this private?" | `sensitivity` |
| "Which project is this about?" | `scope` |
| "Why is this in my context?" | `normalized_key` + retrieval score |

A schema that cannot answer these is a notes app, not memory.

## Invariants

These are not guidelines. If any is violated, the store is corrupt.

### I1 — No memory without a source

`source.quote` must be a **verbatim** substring of something the user said, and
`source.captured_at` must be a real timestamp.

Rationale: without a quote, there is no way to distinguish a memory from a guess.
The rule is simple enough to enforce by hand in Phase 1 and by assertion in Phase 3.

### I2 — Inferred is never stated

`provenance: inferred` implies `confidence ≤ 0.6` and **always** a hedge when
rendered.

Rationale: this is the difference between a useful assistant and one that confidently
misremembers you. A wrong inference presented as fact is worse than no memory at all.

Promotion path: `inferred` → `confirmed` requires the user to affirm it, which writes
a **new** record with their quote and `supersedes` pointing at the inferred one.

### I3 — Contradiction is supersession, not overwrite

When a new record contradicts an existing one on the same `normalized_key`:

1. New record gets `validity.status: pending_supersession`.
2. Both are shown to the user.
3. On confirmation: old → `superseded` with `superseded_by: <new id>`; new → `active`.

Never delete the old line. The history of a changed mind is itself useful — "you
switched from SQLite to Postgres in November" answers a real question later.

### I4 — One current value per key

At any moment, at most one `active` record per `normalized_key`.

This is what makes retrieval safe: when the agent sees two active records for
`project:billing-api:database`, something is broken and it should say so rather than
pick one.

### I5 — Deletion leaves a tombstone, never a copy

`audit/` records that a record was deleted. It must not record *what* was deleted.

### I6 — Rules require an approver

A record in `rules/rules.jsonl` with `status: active` must have `approved_by` and
`approved_at`. Anything else is a bug — treat it as `pending` and tell the user.

### I7 — Sensitivity is never understated

When in doubt between `private` and `secret`, choose `secret`. The cost of
over-protecting is a slightly worse experience; the cost of under-protecting is a
privacy incident.

## Category decisions

Category choice is the most common source of inconsistency, so here are worked cases.

| User says | Category | Why |
|---|---|---|
| "I'm a backend engineer in Bengaluru" | `personal` | Durable fact about the person |
| "Use TypeScript for this repo" | `project` | Scoped to a project, not a global preference |
| "Always give me the answer first, explanation after" | `personal` | Cross-project style preference |
| "We picked Postgres over SQLite" | `decision` | A choice with a rejected alternative |
| "The migration finished on 4 Dec" | `episodic` | Dated event |
| "Don't touch files during diagnosis" | `rule` (via proposal) | Behavioural, applies to future tasks |
| "I'm testing the new endpoint today" | *nothing* | Transient state; will be false tomorrow |
| "My laptop is a MacBook" | `personal`, low confidence | Might matter for tooling; might not |

**The transient test:** would this still be true in two weeks? If not, do not save it.
The most common memory failure is a store full of things that were true once.

## Dedupe worked example

```
Existing: {"normalized_key":"personal:communication:verbosity",
           "content":"Prefers concise answers with no preamble","mention_count":1}

New:      "Just give me the short version, skip the intro"

→ same key, same meaning, no new information
→ do NOT create a record
→ update existing: mention_count: 2, last_seen_at: now
```

```
Existing: {"normalized_key":"project:billing-api:database",
           "content":"Using SQLite for local development"}

New:      "We moved to Postgres for local dev too, SQLite was too limited"

→ same key, DIFFERENT value
→ contradiction, not a duplicate
→ create pending_supersession, show both, ask
```

The distinction: same key + same value = dedupe. Same key + different value =
supersession. Getting this wrong is how a memory store becomes untrustworthy.

## Confidence guidance

| Situation | Confidence |
|---|---|
| User stated it plainly, once | 0.9–1.0 |
| User stated it, but hedged ("I think I prefer…") | 0.7 |
| User confirmed your inference | 0.8–0.9 |
| You inferred it from behaviour | ≤ 0.6 (cap) |
| Inferred from a single weak signal | 0.3–0.4 |
| Derived by combining two records | 0.5, and mark `inferred` |

Confidence is not decoration. It decides whether the record is asserted or hedged, and
whether it survives consolidation when the store is under pressure.

## Scope

`global` or `project:<slug>`. Nothing else in Phase 1.

`global` is expensive — it is loaded into every session. Reserve it for things that
are genuinely about how the user works. A preference for TypeScript is global; a
preference for TypeScript *in this repo* is project-scoped.

## Multilingual records

The user may speak Hindi, Tamil, Hinglish, or switch mid-sentence. The schema handles
this with `language` and one rule:

**Store the memory in the language the user used, unless they ask otherwise.**

- `language: "hi"`, `content` in Devanagari
- `language: "en-IN"` with Tamil terms preserved verbatim
- `language: "hinglish"` for romanised mixed speech

Why: translation loses nuance ("thoda better" is not "slightly better"), and the user
should recognise their own words when they review memory. Retrieval is lexical, so
matching in the original language also works better.

Cross-language recall: if the user later asks in English about a Hindi memory, the
agent should search by `tags` and `normalized_key` (which stay ASCII) rather than
expecting lexical overlap in `content`.

## Schema versioning

`schema_version: 1`. A future version must:

1. Be additive — new optional fields, never removed ones.
2. Ship a migration note in `CHANGELOG.md`.
3. Leave old records readable; the reader upgrades on write, not on read.

Breaking the store to add a field would be a poor trade for a system whose whole value
is continuity.

## Size discipline

A record's `content` should be **one self-contained sentence, ≤ 300 characters**.

Too long:
> "The user mentioned during our discussion about the billing system that they had
> previously tried using SQLite but found that it did not handle concurrent writes
> well enough for their needs, so they decided to switch to PostgreSQL which they had
> used before at a previous company and were comfortable with."

Right:
> "Chose Postgres over SQLite for billing-api; SQLite failed on concurrent writes."

The long version wastes context, hides the decision, and duplicates what `source.quote`
already preserves.
