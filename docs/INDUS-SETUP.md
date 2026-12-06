# Setup on Indus — the path that actually works

This is not a plan. It is the sequence that was run on a real Indus account and produced
automatic recall with citations. Every step below was performed; the results are quoted.

Read this before `INSTALL.md`. The install flow describes the general case. This
describes the one that works when Skills and Knowledge Bases cannot be created by the
agent but *can* be created by you in the UI.

---

## What the account could and could not do

Measured by the installer's own preflight on a real Cowork account:

| Capability | Agent could | You could |
|---|---|---|
| Read a public repo | ✅ cloned and read all files | — |
| Write to a repo | ❌ no GitHub connector | after OAuth, yes |
| Create a skill | ❌ no tool in session | ✅ **Skills** in the sidebar |
| Create a knowledge base | ❌ no tool in session | ✅ **Knowledge base** in the sidebar |
| Scheduled tasks | ✅ `cron` responded | ✅ |
| Conversation history | ❌ none exists | — |

**The important asymmetry:** the sidebar exposes Skills, Agents and Knowledge Bases even
when the chat agent has no tool to create them. So the agent reported "not supported"
and fell back to paste mode — while the features were sitting there, usable by hand.

That is why this document exists.

---

## The three pieces

```
Knowledge base  ← the digest: standing rules, projects, recent context
     │
Agent           ← the thing that reads it. Plain Chat never does.
     │
Skill           ← the mem: protocol. Optional, but it makes behaviour consistent.
```

Plain **Chat** has no knowledge base and no skill. It starts blank every time, which is
correct product behaviour and the source of most of the confusion in this project.

**Talk to the agent, not to Chat.**

---

## Step 1 — create the knowledge base

Sidebar → **Knowledge base** → **New knowledge base** → name it `indus-memory`.

Open it and upload:

```
<store>/digest/MEMORY.md
```

Wait for status **Ready**. The preview should show your digest: Standing rules, Active
projects, Recent context.

> Upload `MEMORY.md`, not `BOOT.md`. `BOOT.md` is the paste-mode block and carries
> instructions meant for a chat message, not for retrieval.

---

## Step 2 — generate the agent instructions

Do not hand-write these. They carry your standing rules, which change:

```bash
indus-memory agent-prompt ~/.indus-memory --save
```

That prints the instructions and writes `digest/AGENT.md`. It renders your **current**
approved rules, so it never drifts from the store.

Example output from a live store:

```
# Memory Keeper

You maintain persistent memory for this user.

Your knowledge base holds their standing rules, active projects and recent context.
Read it before answering anything about their projects, preferences or prior decisions.

Apply these standing rules on every task, without being asked:

1. Do not ask me for passwords, API keys or tokens at any point  [when: On every task]
2. Do not delete, overwrite or modify any existing repo, skill, agent or knowledge
   base. Create new ones only  [when: When creating or changing a repo, ...]

Active projects: indus-memory.
...
```

---

## Step 3 — create the agent

Sidebar → **Agents** → **New agent**.

| Field | Value |
|---|---|
| Name | `Memory Keeper` |
| Instructions | paste the output of `agent-prompt` |
| Knowledge Bases | attach `indus-memory` |
| Skills | attach `indus-memory`, if the skill could be created |

Save, then chat **with the agent**.

---

## Step 4 — verify

Ask, in a chat with the agent:

```
What are my standing rules?
```

The answer that proves it works looks like this — note the source line and the
citations:

> *Searched knowledge base · Used skill*
>
> Your memory holds two standing rules:
>
> - **No credentials, ever.** I never ask you for passwords, API keys or tokens at any
>   point. `MEMORY p1`
> - **Create new only.** I never delete, overwrite or modify an existing repo, skill,
>   agent or knowledge base — I create new ones only. If a task looks like it needs a
>   change to something that already exists, I stop and ask first. `MEMORY p1`
>
> Nothing new came up in this exchange, so I haven't written anything to memory.

Three things to check, in order of importance:

1. **"Searched knowledge base"** — retrieval happened, not a guess.
2. **The rules are yours**, quoted from the digest, not invented.
3. **"Nothing new… so I haven't written anything"** — it did not claim a write it
   could not perform.

If any of those is missing, see *Failure modes* below.

---

## The split that remains

| | Status |
|---|---|
| **Read** — memory available at session start | ✅ automatic |
| **Write** — new memories saved during a session | ❌ manual |

The agent can read the knowledge base. It has nowhere to write: there is no store repo,
because the GitHub connector is not authorised. So anything learned in a session stays
in that session.

To close it: **Connectors → GitHub**, then the agent can commit to a private store repo.
Until then, after a session:

```bash
indus-memory extract <store> --file session.txt --save
indus-memory rebuild <store>
indus-memory agent-prompt <store> --save     # rules may have changed
```

Then re-upload `MEMORY.md`.

---

## Failure modes seen in practice

| Symptom | Cause | Fix |
|---|---|---|
| "I don't have any standing rules" in plain Chat | Chat never reads knowledge bases | Use the agent |
| "Searched the web" and names an unrelated project | No digest in context | Knowledge base empty or not attached |
| Rules appear but are out of date | Knowledge base holds an older `MEMORY.md` | Re-upload after `rebuild` |
| Agent answers from general knowledge, no citation | Knowledge base attached but not queried | Strengthen the instruction: "read it before answering" |
| Agent says it saved something | It has no store to write to | Ask where; it should produce a write packet instead |

---

## Re-uploading is not optional

The knowledge base stores its own copy of `MEMORY.md`. Rebuilding on your machine does
not update it.

After every `rebuild`, upload `MEMORY.md` again. A stale knowledge base is the single
most common way this system gives a confidently wrong answer — it happened four times
during development, each time producing a different wrong answer from the same cause.

---

## Checklist

- [ ] Knowledge base `indus-memory` created
- [ ] `MEMORY.md` uploaded, status **Ready**
- [ ] `agent-prompt --save` run
- [ ] Agent `Memory Keeper` created with those instructions
- [ ] Knowledge base attached to the agent
- [ ] Skill attached, if available
- [ ] Tested: rules returned with a citation
- [ ] Known: re-upload after every `rebuild`
