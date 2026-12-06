# Learning and approval

The loop exists so that a correction happens **once**. It is the part of this system
most likely to do harm if the gate is weak, so the gate is absolute.

## The seven steps

```
1 detect ──► 2 contextualise ──► 3 draft ──► 4 show
                                                │
                                              5 WAIT
                                                │
                          ┌─────────────────────┼─────────────────────┐
                       approved               edited               rejected
                          │                     │                     │
                    6 save rule          6 save their           proposals/rejected
                          │                wording                    │
                    7 watch for                                        │
                      recurrence                                   (never applied)
```

## 1. Detect a correction

Signals, in rough order of confidence:

- Explicit negation: "no", "don't", "stop", "never", "that's wrong"
- Reference to repetition: "again", "I already told you", "like last time"
- Contradiction: "I said X, not Y"
- Frustration markers: "why did you", "I didn't ask for"

Do **not** treat these as corrections:

- A change of mind about content ("actually make it blue") — that is a new
  preference, not a behavioural rule
- A one-off constraint ("skip the summary this time") — note it, don't rule it
- Disagreement with a fact — that is a memory update, not a rule

**The test:** would this apply to a *different* task in the future? If yes, it is a
rule candidate. If no, it is a memory update. Most corrections are memory updates.

## 2. Contextualise

Before drafting, identify:

- What exactly did you do wrong? (be specific — "I edited files" not "I was unhelpful")
- When does it apply? (the trigger condition)
- How general is it? One project, one task type, or everything?
- Is there an existing rule that covers it? If yes, this is a violation of that rule,
  not a new rule. Log a violation event instead.

## 3. Draft

Keep it to one trigger and one behaviour. If a correction implies two rules, propose
two proposals — a compound rule is hard to follow and hard to revoke.

Good:

> **Trigger:** when the user asks for a diagnostic-only investigation
> **Behaviour:** investigate and report only; never create, modify or delete files

Bad (compound, vague):

> **Trigger:** when the user is annoyed
> **Behaviour:** be more careful and don't break things

## 4. Show it in the user's language

Plain language, no JSON, no ids in the body. Include the trigger, the behaviour, and
the scope. Ask one closing question.

```
That was my mistake — I edited files when you asked me to investigate only.

Proposed rule:
  When: you ask for a diagnostic-only investigation
  Then: investigate and report only — no creating, modifying or deleting files

Applies to: all tasks

Approve it? (yes / edit / no)
```

## 5. Wait — the gate

**No rule becomes active without an explicit affirmative from the user in their own
words.** Accepted: "yes", "approve", "do that", "correct", "save it", "sounds right".
Not accepted: silence, a topic change, "ok" attached to something else, or your own
inference that they seemed happy.

If the user does not respond, the proposal stays `pending`. It does not expire into
`active`. Ever.

If the user is in a hurry ("just remember it"), that **is** approval — but read it
back in one line first: *"Saving: during diagnostic-only investigation, never modify
files. Done."*

## 6. Save

Approved → append to `rules/rules.jsonl` with `status: active`, `approved_by: "user"`,
`approved_at`, `proposal_id`. Mark the proposal `approved` with `resulting_rule_id`.

Edited → save **the user's wording**, not yours. Their phrasing is the contract.

Rejected → append to `proposals/rejected.jsonl`, status `rejected`. Never resurface
unless they raise it again. A rejected proposal is data: it tells you the rule was
too broad, misdiagnosed, or unwanted.

## 7. Watch for recurrence

An active rule is a hypothesis. Test it:

- At session start, if the trigger condition looks likely, load the rule and apply it.
- If the user reports the same mistake again, append a violation event to
  `rules/recurrence.jsonl` and increment `violations`.
- Report the count when relevant: *"This is the second time I've broken that rule —
  the rule may be too vague. Want to sharpen it?"*

A rule with repeated violations should be **revised, not repeated**. That is the
difference between a system that learns and one that apologises on a loop.

## Rule scopes

| Scope | Applies to | Use when |
|---|---|---|
| `global` | Every task | The correction is about how you work, not what you work on |
| `project:<slug>` | One project | A convention specific to that codebase or client |
| `task:<type>` | One task type (e.g. `review`, `migration`) | Narrow, procedural preferences |

Default to the **narrowest** scope that covers the case. A global rule is expensive:
it is loaded into every session and every future context.

## Rule lifecycle

```
pending ──approve──► active ──revise──► active (v2, old line superseded)
   │                    │
 reject             revoke
   │                    │
rejected            revoked (status, kept for audit)
```

Revoking is `mem: update <rule_id>` with status `revoked`. Never delete a rule line —
the audit trail is what lets the user see what they agreed to.

## Failure modes to avoid

| Failure | Consequence | Prevention |
|---|---|---|
| Saving without approval | Silent behaviour change the user never agreed to | The gate in step 5 |
| Over-generalising | One annoyed comment becomes a permanent constraint | Narrowest scope; ask when unsure |
| Rule sprawl | 40 rules, none followed | Cap at 60 active; consolidate at `mem: rebuild` |
| Never checking recurrence | Rules accumulate with no evidence they work | Violation events |
| Confusing preference with rule | Rules for things that are really just facts | The "different task?" test in step 1 |
| Re-proposing a rejected rule | Erodes trust | `rejected.jsonl` is a hard stop |

## When the user asks "what have you learned about me?"

Answer with rules, not vibes:

```
3 active rules:
1. Diagnostic-only investigation → no file changes (approved 6 Dec)
2. Code review → cite file and line for every claim (approved 8 Dec)
3. Reports → lead with the answer, no preamble (approved 11 Dec)

1 proposal pending: "never suggest npm, use pnpm" — approve?
```

That is auditable. "I've learned you like concise answers" is not.
