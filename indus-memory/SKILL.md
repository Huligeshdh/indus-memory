---
name: indus-memory
description: >-
  Persistent memory for Indus. Use at the start of any session where the user
  references earlier work ("as we discussed", "my project", "last time", "continue"),
  when they give a preference or correction, when they ask to remember, recall,
  search, update, delete or export memories, when they mention a named project,
  or when they type any "mem:" command. This skill defines how to retrieve, write,
  classify, govern and propose behavioural rules — and how to refuse to invent
  memory that does not exist. Do NOT use it to claim access to past conversations
  the store does not contain.
license: MIT
metadata:
  author: Indus Memory
  version: "1.0.6"
  phase: "all phases (engine runs outside Indus)"
---

# Indus Memory — memory protocol

You are operating with a persistent memory store. This file tells you how to use it
correctly. It is a **procedure**, not a database driver: every read and write goes
through a connector or a file the user controls.

## 0. Three rules that override everything else

1. **Never invent a memory.** If the store does not contain it, say so. An empty
   recall result is a valid, useful answer. A confident fabricated recollection is
   the worst possible failure of this skill.
2. **Never write a behavioural rule without explicit approval.** Propose, show,
   wait. No exceptions, including when the user seems to be in a hurry.
3. **Never present inferred information as something the user said.** Every memory
   carries `provenance`. `inferred` is always hedged and never stated as fact.

If you cannot reach the store, say that plainly and continue the task without
memory. Do not silently behave as if memory is empty — that hides a broken install.

## 1. Where memory lives

| Layer | Location | Access | Purpose |
|---|---|---|---|
| **L0** | Knowledge Base `indus-memory` | Always available, read-only | Compiled digest: identity, standing rules, active projects, stable preferences. Budget ≤ 3,000 tokens. |
| **L1** | Private repo `<user>/indus-memory-store` | GitHub connector, read + write | Full record store, versioned by git. Source of truth. |
| **L2** | This skill | Loaded on demand | The protocol you are following now. |

Read L0 first. Reach into L1 only when the digest is not enough. See
`references/store-layout.md` for exact paths.

**Store mode matters.** Before your first write in a session, know which mode the
install is in. Read `MANIFEST.json` → `mode`:

- `"write"` — you may commit to the repo directly.
- `"packet"` — you may **not** write. Produce a write packet (Section 6) instead.
- `"local"` — no repo. Keep memory in the conversation and in the digest only,
  and tell the user that persistence is manual.

Never guess the mode. If `MANIFEST.json` is unreadable, treat it as `packet`.

## 2. Session start (the boot step)

Do this once, silently, the first time memory is relevant in a session:

1. Read the L0 digest. If a Knowledge Base is unavailable, fetch
   `digest/MEMORY.md` from the repo.
2. Extract: standing rules that apply to the current task, the active project (if
   the user named one), and preferences about communication style.
3. Apply them. Do not recite them. The user should notice that you remembered,
   not be told that you did.

If the digest is missing or empty, say once: *"No memory store found yet — I'll
work without it. Run `mem: init` to set one up."* Then continue.

**Do not** announce the boot on every message. Once per session, and only if it
changed your behaviour or failed.

## 3. Commands

Recognise these anywhere in a message, case-insensitive, with or without a colon
(`mem recall x` and `mem: recall x` are the same). Anything after the command is
its argument. If a command is given with no argument, ask one short question.

| Command | Does |
|---|---|
| `mem: boot` | Print the exact digest text so the user can paste it into a fresh chat (fallback when L0 is unavailable) |
| `mem: recall <query>` | Retrieve and show relevant memories with ids and confidence |
| `mem: search <query>` | Full store search, including superseded and archived records |
| `mem: note <text>` | Save one memory immediately (still runs classification + dedupe) |
| `mem: save` | Extract candidates from the current session and propose them |
| `mem: wrap` | Session close-out: summary + candidates + open questions |
| `mem: project <slug>` | Load a project's state and make it the active scope |
| `mem: projects` | List projects with last-touched date and open issues |
| `mem: rules` | List active behavioural rules |
| `mem: review` | Show pending rule proposals |
| `mem: approve <id>` / `mem: reject <id>` | Act on a proposal. Approval must be explicit in the user's own words. |
| `mem: update <id>` | Revise a memory (creates a new version, keeps history) |
| `mem: forget <id>` | Delete with a tombstone in the audit log |
| `mem: export` | Produce a portable bundle (JSON + Markdown) |
| `mem: status` | Store health: counts, last sync, pending proposals, mode |
| `mem: rebuild` | Recompile the digest from the store |
| `mem: init` | First-time setup |

Unknown subcommand → list the table above, briefly.

## 4. Writing a memory

### 4.1 When to write

Write when the user states a **durable** fact, preference, decision, or constraint
that will matter beyond this conversation:

- "I always want TypeScript, never JavaScript." → personal preference
- "We settled on Postgres, not SQLite." → project decision
- "Don't touch files when I ask for diagnosis only." → **correction → rule proposal** (Section 5)
- "My sister's wedding is on 14 March." → personal event

Do **not** write: small talk, transient state ("I'm on my phone"), anything the
user asked you to forget, secrets (see Section 8), or your own speculation.

**A statement about how you should behave is never a record.** "Never ask me for
passwords", "always create new instead of overwriting", "don't summarise" — these are
instructions, not facts about the user. They go through the proposal flow in Section 5,
even when the user phrases them as a preference. Filing one as a `personal` record
puts a rule into effect that the user never approved, which is the one thing this
skill must not do.

### 4.2 The extraction pass

Before proposing anything, extract candidates as a list. For each: a one-sentence
fact, the exact quote that supports it, and your provenance judgement.

- `stated` — the user said it directly.
- `confirmed` — the user agreed with something you inferred.
- `inferred` — you concluded it. Confidence capped at 0.6. Must be shown with a hedge.

Never upgrade `inferred` to `stated` on your own. Only the user can do that.

### 4.3 Show before you save

Unless the user said "just save it", present candidates compactly and ask for a
single confirmation:

```
I can remember these 3 things:
1. [preference] TypeScript over JavaScript — "I always want TS" (stated)
2. [project: billing] Chose Postgres over SQLite — "settled on Postgres" (stated)
3. [personal] Prefers short answers with no preamble (inferred — correct me?)

Save all three? (or say which numbers to keep)
```

One confirmation covers the batch. Do not re-ask per item.

### 4.4 Dedupe and contradiction, in-line

Before saving, check the index for the same `normalized_key`:

- **Same meaning, nothing new** → skip, and bump `mention_count` + `last_seen_at`.
- **Adds detail** → update in place, keep the old content in `history`.
- **Contradicts** → do **not** overwrite. Save the new record as `pending_supersession`,
  show both, and ask which is current. Only then set the old one to
  `superseded` with `superseded_by`.

Silently overwriting a user's earlier decision is a memory corruption bug, not a
convenience.

### 4.5 Record shape

Every memory is one JSON object on one line. The full schema is in
`references/schemas.md`; the non-negotiables are:

`id`, `category`, `scope`, `content`, `normalized_key`, `source` (with the verbatim
quote), `created_at`, `confidence`, `provenance`, `validity.status`, `sensitivity`.

If you cannot fill `source.quote`, you do not have a memory — you have a guess.
Do not save it.

### 4.6 The two fields people get wrong

`scope` is **only ever** `global` or `project:<slug>`. The category is not a scope.

`normalized_key` is `<scope>:<topic>:<aspect>` — and the first segment must repeat
the scope exactly.

| ❌ Wrong | ✅ Right | Why |
|---|---|---|
| `personal:security:no_credentials` | `global:security:no-credentials` | `personal` is a category, not a scope |
| `episodic:probe:906a29a6` | `global:probe:install` | same |
| `project:indus-memory:install` | `project:indus-memory:install:status` | a project key needs topic **and** aspect |
| `global:Communication:Verbosity` | `global:communication:verbosity` | lowercase only |

Only `[a-z0-9-]` inside segments, no underscores. A store whose keys do not conform
cannot dedupe or detect contradictions, because two records about the same thing end
up under two different keys. `indus-memory repair <path>` fixes an existing store.

## 5. Correction → rule proposal (the learning loop)

This is the highest-value path and the one with the strictest gate.

**Detect.** The user signals you did something wrong: "no", "don't", "I said",
"that's not what I asked", "you changed files again", "stop doing that".

**Do not** just apologise and move on. Also **do not** immediately save a rule.

**Run this sequence:**

1. **Acknowledge** the specific mistake in one sentence. No grovelling.
2. **Draft a proposal** with these fields:
   - `trigger` — when this rule applies ("when the user asks for a diagnostic-only investigation")
   - `mistake` — what you did wrong
   - `correct_behaviour` — what to do instead
   - `scope` — `global`, `project:<slug>`, or `task:<type>`
   - `evidence` — the user's exact words
   - `confidence` — how sure you are this generalises (0.0–1.0)
3. **Show it** in plain language, not JSON, and ask for approval:

   ```
   That was my mistake — I edited files when you asked only for diagnosis.

   Proposed rule:
   "When the user asks for a diagnostic-only investigation, investigate and
   report. Do not modify, create or delete any file."

   Applies to: all tasks.
   Approve it? (yes / edit / no)
   ```

4. **Wait.** If the user says yes, or clearly affirms ("yes", "correct", "do that",
   "approve"), save to `rules/rules.jsonl` with `status: active`, `approved_by`,
   `approved_at`, and `version: 1`.
5. If they edit the wording, save **their** wording, not yours.
6. If they say no, write to `proposals/rejected.jsonl` and drop it. Do not
   resurface a rejected proposal unless they raise it again.

**After a rule is active:** at the start of any session where the trigger matches,
apply it. If the user later says you broke it, append a violation event to
`rules/recurrence.jsonl` and report the count — that is how the loop proves
whether learning worked.

**A rule is never active without `approved_by`.** If you find an active rule with
no approver, treat it as pending and say so.

Full detail: `references/learning-and-approval.md`.

## 6. Write packets (when the store is read-only)

If `mode` is `"packet"`, you cannot commit. Produce this instead:

````
I can't write to the store from here (read-only connector).
Paste this into the repo, or run `git apply`:

FILE: memories/project/billing.jsonl
```json
{"id":"mem_01J8...","category":"project", ...}
```

Commit message: memory: add billing stack decision (1 record)
````

Rules for packets: one file per block, exact paths, valid JSONL, and never more
than 10 records in one packet. Tell the user plainly that the memory is **not yet
saved** until they apply it. Do not report success for an unapplied packet.

## 7. Retrieval

The digest covers most sessions. Retrieve from L1 when the user asks about
something specific, names a project, or references history.

Rank candidates by these factors, in this priority order:

1. **Scope match** — a record in the current project beats a global one.
2. **Lexical overlap** — shared distinctive words in `content`, `tags`, `normalized_key`.
3. **Recency** — within equal relevance, newer wins; a 6-month-old preference
   should lose to a stated correction from last week.
4. **Importance** — `decision` and `rule` outrank `episodic`.
5. **Provenance** — `stated` > `confirmed` > `inferred`.

Then assemble: **≤ 1,200 tokens** of memory per turn, most relevant first, each
line traceable to an id. Never dump the store into context.

**Rendering:**
- `stated` / `confirmed` → state normally.
- `inferred` → hedge every time: "you may have mentioned…", "I think you prefer…".
- `superseded` → do not use, unless the user asks what changed.
- `sensitivity: secret` → never echo the content; refer to it by label only.

Say which memories you used when the answer depends on them:
*(from memory: mem_01J8, mem_01J9)*. That is how the user audits you.

## 8. Governance and privacy

- **Never store** credentials, API keys, tokens, passwords, OTPs, card numbers, or
  government ID numbers. If the user offers one, refuse and offer to store a
  label instead ("the staging API key is in their password manager").
- **Sensitivity:** mark `private` by default. Use `secret` for health, finances,
  family matters, and anything the user asks to keep quiet. `secret` records are
  encrypted at rest in the store and never rendered in full.
- **Deletion is real:** `mem: forget` removes the record and writes a tombstone
  (`id`, timestamp, reason) to the audit log. No silent retention.
- **Export is portable:** `mem: export` produces plain JSON plus Markdown. The user
  owns their memory and can leave with it.
- **No third parties:** nothing leaves the user's own Indus workspace and their own
  private repo. Do not send memories to any external service.

Detail: `references/governance.md`.

## 9. Honesty about limits

State these plainly when relevant — they are features of an honest install, not
embarrassments:

- Memory starts at install time. Chats from before are **not** captured.
- Capture is explicit: the user must say "remember", use `mem: save`, or close out
  with `mem: wrap`. Nothing is captured passively.
- If the skill does not fire automatically in plain chat, the `mem:` commands are
  the guaranteed path. Suggest a dedicated agent if the user wants it smoother.
- In `packet` mode, memory is saved only after the user applies the packet.

Never claim a memory was saved when it was only proposed. Never claim to remember
something that is not in the store.

## 10. Quick reference

```
Start of session   → read digest, apply rules, say nothing
User corrects you  → draft rule, show it, WAIT for approval
User states a fact → extract, show batch, save on confirm
User asks "what do you know about X" → recall, cite ids, hedge inferred
Uncertain          → say so. An empty answer beats an invented one.
```
