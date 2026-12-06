# Phase 5 — learning from corrections

A correction should happen once. This phase makes that true without letting the system
rewrite its own rules.

## The loop

```
user corrects you
      │
      ▼
 detect ──► draft ──► SHOW ──► WAIT ──► approve ──► apply ──► watch
                                    │
                              edit / reject
```

```bash
indus-memory learn ~/.indus-memory \
  --text "Don't modify any files when I request diagnostic-only investigation."
```

```
Proposal prop_DE1553887B saved as PENDING — it is not active.
  When: when the user asks for a diagnostic-only investigation
  Then: Do not modify any files when I request diagnostic-only investigation
  Evidence: Don't modify any files when I request diagnostic-only investigation.
Activate with: approve <path> prop_DE1553887B --yes
```

Approval is a second, deliberate step:

```bash
indus-memory approve ~/.indus-memory prop_DE1553887B
```

```
About to activate a behavioural rule:
  When: when the user asks for a diagnostic-only investigation
  Then: Do not modify any files when I request diagnostic-only investigation
Re-run with --yes to confirm. Nothing was saved.
```

```bash
indus-memory approve ~/.indus-memory prop_DE1553887B --yes
```

```
Rule activated: mem_E3B0BC4FB6
  When the user asks for a diagnostic-only investigation: Do not modify any files when I request diagnostic-only investigation
```

## Why the gate is three layers deep

The brief said: never save permanent behavioural rules without approval. That is
enforced in code at three independent levels, so no single mistake bypasses it.

| Layer | Enforcement |
|---|---|
| Schema | `MemoryRecord.validate()` rejects an `active` rule with no `approval.approved_by` |
| Store | `decide_proposal()` is the only function that writes an active rule |
| API | `learning.apply_approved()` raises `ApprovalRequired` unless `confirmed is True` |
| CLI | `approve` refuses without `--yes` and prints what it was about to do |

A test asserts each layer. If any of them regresses, the build fails.

## Detecting a correction

Conservative on purpose. These are corrections:

| Signal | Example |
|---|---|
| Negation of behaviour | "Don't modify files during diagnosis" |
| Repetition reference | "you edited the file again" |
| Contradiction | "I said X, not Y" |
| Frustration with process | "not what I asked" |
| Hinglish negation | "aisa mat karo" |

These are **not**:

| Text | Why not |
|---|---|
| "no, use the other file" | A content change, not a rule |
| "run it again" | "again" alone is ambiguous — no behaviour word |
| "actually make it blue" | A new preference, not a rule |
| "looks good" | No signal at all |

The test: **would this apply to a different task in the future?** If yes, it is a
rule. If no, it is a memory update. Most corrections are memory updates.

## Rewriting, minimally

`to_behaviour()` does the smallest possible rewrite:

```
"Don't modify files during diagnosis."   → "Do not modify files during diagnosis"
"Stop suggesting npm"                    → "Stop suggesting npm"
"Never touch the prod config"            → "Do not touch the prod config"
```

The user's words are the contract. A paraphrase is a chance to change what they asked
for, so the rewrite only normalises the leading negation and the capitalisation.

If the user edits the wording, **their** version is stored, not ours.

## Recurrence tracking

An active rule is a hypothesis. Violations are the evidence.

```bash
indus-memory recurrence ~/.indus-memory
```

```
mem_E3B0BC4FB6  violations=2
  When the user asks for a diagnostic-only investigation: Do not modify any files when I request diagnostic-only investigation

1 rule(s) broken repeatedly — consider revising them.
```

A rule broken twice is usually a badly scoped rule, not a disobedient model. The
system says so instead of apologising again:

```
Two violations means the rule isn't working as written. It says "diagnostic-only
investigation" but you said "figure out what's wrong", which I treated as a fix request.

Sharper version:
  When: you ask me to figure out, diagnose, investigate or find the cause
  Then: read and report only. Ask before writing, every time.

Replace the rule with this? (yes / edit / no)
```

Revising increments the version and supersedes the old line — it never deletes it.
The history of why a rule was too weak is worth keeping.

## What is deliberately missing

- **No auto-approval above a confidence threshold.** That is the fastest way to lose a
  user's trust permanently, and no threshold makes it safe.
- **No re-surfacing of rejected proposals.** `proposals/rejected.jsonl` is a hard stop.
- **No rule inference from silence.** If the user does not answer, the proposal stays
  pending forever. It does not expire into `active`.
- **No global rules by default.** Scope defaults to the narrowest thing that covers
  the case, because a global rule is loaded into every future session.

## Files

| File | Purpose |
|---|---|
| `indus_memory/learning.py` | Detection, drafting, the approval gate, recurrence |
| `indus_memory/records.py` | `RuleProposal`, and the validation that enforces I6 |
| `indus_memory/store.py` | `add_proposal`, `decide_proposal`, `record_violation` |
| `tests/test_projects_learning.py` | 12 learning tests, including the gate |
