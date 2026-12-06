# INSTALL.md — agent-executable installation

**Audience:** the Indus agent performing the install, and any human reading over its
shoulder.
**Rule for the agent:** execute the steps in order. After each step, report one line:
what you did and whether it worked. Stop and report if a step fails; do not improvise
past a failure.

This install creates memory infrastructure. It is additive and non-destructive:
new repo, new skill, new knowledge base entry. Nothing existing is modified.

---

## Step 1 — Read and confirm understanding

Read, in this order:

1. `INSTALL.md` (this file)
2. `indus-memory/SKILL.md` — the protocol you will be installing
3. `docs/CAPABILITY-FALLBACKS.md` — what to do when something is unavailable
4. `docs/MEMORY-SCHEMA.md` — the record format

Report: *"Read 4 files. Installing Indus Memory v1.1.0."*

If you cannot read these files, stop. The connector is not working and nothing
below will work either.

---

## Step 2 — Capability preflight (do this before changing anything)

Test each row for real, in this session. Do not infer from what you expect to be true.

| # | Check | How to test | Record |
|---|---|---|---|
| P1 | Can read a repo file | You already did, in step 1 | yes / no |
| P2 | GitHub connector authorised | List repos, or read the store repo if it exists | yes / no |
| P3 | Can write to a repo | **Only if P2 is yes:** create `PROBE.md` in a scratch private repo, then read it back and confirm the commit | yes / no |
| P4 | Can create a Knowledge Base | Check whether Knowledge Bases are in the sidebar / available on this plan | yes / no |
| P5 | Can write to a Knowledge Base | Upload a one-line test file and read it back | yes / no |
| P6 | Can create a Skill | Check Skills access | yes / no |
| P7 | Scheduled tasks available | Check the sidebar / plan | yes / no |

Then print this table with your actual answers and derive the mode:

- **P3 yes → `write` mode.** Memory is written by committing to the store repo.
- **P3 no, P2 yes → `packet` mode.** You produce write packets; the user applies them.
- **P2 no → `local` mode.** No repo. Digest only; tell the user persistence is manual.

Knowledge Base outcome sets the L0 layer:

- **P4 + P5 yes → `kb` L0.** Digest is uploaded and read automatically.
- **P4 yes, P5 no → `kb-read` L0.** Digest must be uploaded by the user.
- **P4 no → `paste` L0.** `mem: boot` prints the digest for the user to paste.

Report: *"Preflight: P1–P7 = … Mode: write/packet/local. L0: kb/kb-read/paste."*

**Do not proceed past a P1 failure.** Everything depends on reading repo files.

---

## Step 3 — Create the store

**In `write` or `packet` mode:**

Create a **private** repo named `indus-memory-store` (or the name the user gave).
If it already exists, do not overwrite it — read `MANIFEST.json` and treat this as
an upgrade, not a fresh install. Ask before touching an existing store.

Seed it with this tree (contents in `templates/`):

```
MANIFEST.json
memories/personal.jsonl          (empty)
memories/episodic/.gitkeep
memories/project/.gitkeep
projects/.gitkeep
rules/rules.jsonl                (empty)
rules/recurrence.jsonl           (empty)
proposals/pending.jsonl          (empty)
proposals/rejected.jsonl         (empty)
audit/.gitkeep
digest/MEMORY.md
README.md
```

`MANIFEST.json`:

```json
{
  "schema_version": 1,
  "install_version": "0.1.0",
  "mode": "write",
  "l0": "kb",
  "created_at": "<UTC ISO-8601>",
  "encryption": { "enabled": false, "mode": "none" },
  "counters": { "memories": 0, "rules": 0, "pending_proposals": 0 },
  "last_digest_build": null,
  "last_sync": null
}
```

Set `mode` and `l0` to what you derived in step 2. Set `encryption.enabled` to
`true` only if the user asked for it in step 4.

Commit message: `init: indus-memory store (schema v1, mode <mode>)`

Report: *"Store created: <url>, mode <mode>."*

**In `local` mode:** skip this step. Tell the user their memory will live only in
the digest and the current conversation, and that persistence is manual.

---

## Step 4 — Ask the two questions you cannot answer alone

Ask both at once, in plain language:

1. **Sensitive records:** "Should health, financial and family memories be stored
   encrypted? This needs you to hold a passphrase. Without it, they are stored as
   plain text in a private repo." → sets `encryption.enabled`.
2. **Scope:** "Should memory be personal to you, or shared with your workspace?"
   → affects where the Skill and Knowledge Base are published.

Do not proceed to step 5 until both are answered. Do not suggest a passphrase and
do not ask for one to be typed into the chat — see `docs/SECURITY-AND-PRIVACY.md`.

---

## Step 5 — Install the Skill

Create a skill named `indus-memory` with:

- **Description:** the `description:` block from `indus-memory/SKILL.md` frontmatter, verbatim.
  This is what routes the skill, so do not paraphrase it.
- **Body:** the full body of `indus-memory/SKILL.md` after the frontmatter.
- **References:** attach the files from `indus-memory/references/` if the interface supports
  attachments; otherwise append a note to the skill body listing the reference file
  paths in the repo so future sessions can fetch them on demand.

If a skill named `indus-memory` already exists: **stop and ask.** Do not overwrite
a skill the user may have edited.

Report: *"Skill `indus-memory` created (personal/workspace)."*

---

## Step 6 — Set up the L0 layer

**`kb` / `kb-read`:** create a Knowledge Base named `indus-memory`, upload
`digest/MEMORY.md` (from the store, or `templates/MEMORY.md` if the store is new).
If P5 is no, tell the user to upload it themselves and give them the file.

**`paste`:** do nothing here. `mem: boot` will print the digest when needed.

Optionally create an agent named **Memory Keeper**: instructions *"You maintain
persistent memory for this user. Always follow the indus-memory skill."*, with the
skill attached, the GitHub connector enabled, and the knowledge base attached.
This is the reliable way to get automatic behaviour before auto-invocation is
confirmed.

Report: *"L0 ready: <kb|kb-read|paste>. Agent: created/optional."*

---

## Step 7 — Seed the first memory

Write one real record so the store is not empty and the format is demonstrated.
Use the user's own words from this install session — their name, their goal for
this project, their preferred language. If nothing suitable was said, ask one
question: *"What should I remember about how you like to work?"*

Do not invent a preference to fill the space.

**If the seed memory describes how *you* should behave, it is not a record.** Lines
like "never ask for passwords" or "create new only, never overwrite" are instructions,
and instructions must go through the approval gate. Save them with `propose`, not
`add`:

```
indus-memory propose <store> \
  --trigger "on every task" \
  --behaviour "Do not ask for passwords, API keys or tokens at any point" \
  --quote "Do not ask me for passwords, API keys or tokens at any point."
```

Then tell the user it is pending and ask them to approve it. A behavioural line saved
as a `personal` record has skipped the gate that exists to protect them.

**Every record must satisfy these two rules, or the store cannot dedupe:**

- `scope` is `global` or `project:<slug>` — never a category
- `normalized_key` is `<scope>:<topic>:<aspect>`, lowercase, hyphens, no underscores

```
{"scope": "global",              "normalized_key": "global:security:no-credentials"}
{"scope": "project:billing-api", "normalized_key": "project:billing-api:database:choice"}
```

A record with `"scope": "global"` and `"normalized_key": "personal:security:x"` is
invalid. If you already wrote records that way, run `indus-memory repair <path>`.

---

## Step 8 — Persistence self-test (the only proof that counts)

This test is the install's acceptance criterion. Run all four parts.

1. Generate a random nonce, e.g. `9f4c1ab7`. Do not reuse a nonce.
2. Write a probe record:

   The id must match `^[a-z]+_[A-Za-z0-9][A-Za-z0-9_]{5,40}$`. Put the nonce in the
   content, not in the id.

   ```json
   {"id":"mem_PROBE0001","category":"episodic","scope":"global",
    "content":"Install probe <nonce> at <UTC timestamp>",
    "source":{"conversation_id":"install-<date>","message_refs":[],"channel":"install",
              "captured_at":"<UTC>","quote":"install self-test"},
    "created_at":"<UTC>","confidence":1.0,"provenance":"stated",
    "validity":{"status":"active","valid_from":"<UTC>","valid_until":null,"superseded_by":null},
    "sensitivity":"private","language":"en","tags":["probe"]}
   ```

3. Rebuild the digest to include it, and upload it (or hand it to the user to upload).
   Record the commit SHA.
4. Ask the user to **open a brand-new chat** and send:

   ```
   mem: recall install probe
   ```

**Pass criteria:** the new chat returns the exact nonce, the timestamp and the
commit SHA.

**Report exactly one of:**

- **PASS** — "Persistence verified. Nonce <x> returned in a new session at <time>."
- **FAIL — L0** — digest not visible. Fall back to `paste` L0; re-test.
- **FAIL — L1** — connector cannot read the store. Memory works only within a session.
- **FAIL — skill** — the skill did not load in the new chat. Use `mem:` trigger via
  a dedicated agent; re-test.

**Never report PASS without the nonce coming back.** If the user does not run the
new-chat test, report *"install complete, persistence unverified — run `mem: recall
install probe` in a new chat to confirm."*

---

## Step 9 — Write the install report

Print, in this shape:

```
INDUS MEMORY — INSTALL REPORT
Version: 1.1.0
Mode: write | packet | local
L0 layer: kb | kb-read | paste
Store: https://github.com/<user>/indus-memory-store  (private)
Skill: indus-memory (personal|workspace)
Knowledge Base: indus-memory
Persistence: PASS | UNVERIFIED | FAIL (<layer>)

Available on this account:
  - repo read / repo write / knowledge base / scheduled tasks / skill creation

Not supported (and what that means for you):
  - past conversations are not captured — memory starts now
  - capture is explicit: "mem: save", "mem: wrap", or "remember this"
  - <any row that failed, with its fallback>

How to use it:
  mem: save     remember this conversation
  mem: recall X  ask what is known
  mem: wrap     close the session cleanly
  mem: status   check health

Next: run a real session, then "mem: wrap" to create your first memories.
```

---

## Rollback

If the user wants this removed:

1. Delete the `indus-memory` skill.
2. Delete the `indus-memory` Knowledge Base entry.
3. Delete or archive the store repo — **ask first**, and confirm they have run
   `mem: export` if they want a copy.
4. Delete the Memory Keeper agent if created.

Nothing outside these four items was touched, so nothing else needs undoing.
