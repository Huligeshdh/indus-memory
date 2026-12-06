# Record schemas

Two object types carry the whole system: **memory records** and **rule proposals**.
Everything else is derived.

## 1. Memory record

```json
{
  "id": "mem_01J8Z3K9QX",
  "schema_version": 1,
  "category": "project",
  "scope": "project:indus-memory",
  "content": "Store is a private GitHub repo; the Knowledge Base holds the compiled digest.",
  "normalized_key": "project:indus-memory:storage-architecture",
  "source": {
    "conversation_id": "conv_2026-12-06_a1b2",
    "message_refs": [4, 5],
    "channel": "chat",
    "captured_at": "2026-12-06T09:41:59Z",
    "quote": "Knowledge Base + private GitHub repo + Skill."
  },
  "created_at": "2026-12-06T09:42:10Z",
  "updated_at": "2026-12-06T09:42:10Z",
  "last_accessed_at": null,
  "last_seen_at": "2026-12-06T09:42:10Z",
  "access_count": 0,
  "mention_count": 1,
  "confidence": 0.95,
  "provenance": "stated",
  "validity": {
    "status": "active",
    "valid_from": "2026-12-06T09:42:10Z",
    "valid_until": null,
    "superseded_by": null
  },
  "sensitivity": "private",
  "language": "en",
  "tags": ["architecture", "storage"],
  "hash": "sha256:9f2c...",
  "approval": { "required": false, "proposal_id": null, "approved_by": null, "approved_at": null }
}
```

### Field rules

| Field | Required | Rule |
|---|---|---|
| `id` | yes | `mem_` + 10 chars, unique. Never reuse. |
| `schema_version` | yes | `1` |
| `category` | yes | `personal` · `episodic` · `project` · `rule` · `decision` |
| `scope` | yes | **Only** `global` or `project:<slug>`. A category is not a scope. |
| `content` | yes | One self-contained sentence. Must make sense with no conversation around it. |
| `normalized_key` | yes | `<scope>:<topic>:<aspect>` — the first segment repeats `scope` exactly. Lowercase, hyphens, no underscores. This is what dedupe and contradiction key on, so a wrong key means the same fact stored twice. |
| `source.quote` | yes | **Verbatim** user words. If there is no quote, do not save the record. |
| `confidence` | yes | 0.0–1.0. `inferred` is capped at 0.6. |
| `provenance` | yes | `stated` · `confirmed` · `inferred` |
| `validity.status` | yes | `active` · `superseded` · `expired` · `pending_supersession` |
| `sensitivity` | yes | `public` · `private` · `secret` |
| `hash` | yes | `sha256` of `normalized_key + "\u0000" + content`, lowercased |

### Category meanings

| Category | Use for | Example |
|---|---|---|
| `personal` | Durable facts about the person | "Prefers replies in English with Tamil terms kept as-is." |
| `episodic` | Dated events and session summaries | "On 6 Dec 2026 we settled the storage design." |
| `project` | Project state, architecture, decisions, progress | "Auth uses JWT, not sessions." |
| `decision` | A choice with alternatives that were rejected | "Chose Postgres over SQLite for concurrency." |
| `rule` | Approved behavioural rule | "Never modify files during diagnostic-only investigation." |

`decision` is worth its own category because the *rejected* option is usually what
the user asks about six weeks later.

### Provenance

| Value | Meaning | Rendering | Confidence cap |
|---|---|---|---|
| `stated` | User said it directly | State as fact | 1.0 |
| `confirmed` | User agreed with your inference | State as fact | 0.9 |
| `inferred` | You concluded it | **Always hedge** | 0.6 |

**Hard invariant:** nothing promotes `inferred` → `stated` except an explicit user
confirmation in a later turn, which produces a *new* record with the user's quote
and a `supersedes` link to the inferred one.

## 2. Rule proposal

```json
{
  "id": "prop_01J8Z4M2AA",
  "schema_version": 1,
  "status": "pending",
  "trigger": "when the user asks for a diagnostic-only investigation",
  "mistake": "Modified files while investigating",
  "correct_behaviour": "Investigate and report only. Do not create, modify or delete any file.",
  "scope": "global",
  "evidence": {
    "quote": "Don't modify any files when I request diagnostic-only investigation.",
    "conversation_id": "conv_2026-12-06_a1b2",
    "captured_at": "2026-12-06T10:02:00Z"
  },
  "confidence": 0.9,
  "created_at": "2026-12-06T10:02:05Z",
  "decided_at": null,
  "decided_by": null,
  "decision_note": null,
  "resulting_rule_id": null
}
```

`status`: `pending` → `approved` | `rejected` | `edited`.

On approval, a **rule record** is written to `rules/rules.jsonl`:

```json
{
  "id": "rule_01J8Z4N7BB",
  "schema_version": 1,
  "category": "rule",
  "scope": "global",
  "trigger": "when the user asks for a diagnostic-only investigation",
  "behaviour": "Investigate and report only. Do not create, modify or delete any file.",
  "content": "During diagnostic-only investigation, never modify, create or delete files.",
  "version": 1,
  "status": "active",
  "approved_by": "user",
  "approved_at": "2026-12-06T10:03:12Z",
  "proposal_id": "prop_01J8Z4M2AA",
  "evidence_quote": "Don't modify any files when I request diagnostic-only investigation.",
  "violations": 0,
  "last_violation_at": null,
  "created_at": "2026-12-06T10:03:12Z",
  "updated_at": "2026-12-06T10:03:12Z"
}
```

Editing an active rule increments `version`, sets the previous line's
`status: superseded`, and keeps both lines. Rules are never deleted by an edit.

## 3. Violation event

```json
{
  "id": "viol_01J8Z5P1CC",
  "rule_id": "rule_01J8Z4N7BB",
  "detected_at": "2026-12-08T14:20:00Z",
  "conversation_id": "conv_2026-12-08_c3d4",
  "user_quote": "You edited files again",
  "note": "Wrote to src/app.py during a read-only investigation"
}
```

Appended to `rules/recurrence.jsonl`. The count is what proves whether the learning
loop is working — a rule with 5 violations in a week is a badly scoped rule and
should be revised, not repeated.

## 4. Audit entry

```json
{
  "at": "2026-12-06T10:03:12Z",
  "action": "rule.approved",
  "target": "rule_01J8Z4N7BB",
  "actor": "user",
  "note": "approved via mem: approve prop_01J8Z4M2AA",
  "before_hash": null,
  "after_hash": "sha256:..."
}
```

Actions: `memory.created`, `memory.updated`, `memory.superseded`, `memory.deleted`,
`rule.proposed`, `rule.approved`, `rule.rejected`, `rule.violated`,
`digest.rebuilt`, `store.exported`, `store.restored`.

## 5. Tombstone (deletion)

```json
{
  "at": "2026-12-09T08:00:00Z",
  "action": "memory.deleted",
  "target": "mem_01J8Z3K9QX",
  "actor": "user",
  "reason": "user requested via mem: forget",
  "retained": false
}
```

A tombstone records that a record existed and was removed. It must never contain
the deleted content. `retained: false` is the only honest value when the record is
actually gone from the store.

## Validation checklist

Before writing any record, confirm:

- [ ] `content` is a standalone sentence
- [ ] `source.quote` is verbatim and non-empty
- [ ] `normalized_key` follows the pattern
- [ ] `confidence` respects the provenance cap
- [ ] `sensitivity` is not understated
- [ ] `hash` is computed
- [ ] no credential-like strings (see governance)
- [ ] `validity.status` is `active` unless this is a supersession
