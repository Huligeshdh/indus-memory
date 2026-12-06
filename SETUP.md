# SETUP — start here

Everything in this repository, in the order you do it. No choices to make, no steps
skipped. Follow it top to bottom.

**Time:** about 20 minutes. **You need:** Python 3.9+, an Indus account, and the ability
to click things in the Indus sidebar.

Windows paths are shown throughout. On macOS or Linux, replace
`C:\Users\<you>\indus-memory` with `~/indus-memory` and `python` with `python3`.

---

## Part 1 — Get the code running (5 minutes)

### Step 1. Download and extract

Download `indus-memory.zip` and extract it:

```powershell
Expand-Archive -Path "$env:USERPROFILE\Downloads\indus-memory.zip" `
  -DestinationPath "$env:USERPROFILE" -Force
cd "$env:USERPROFILE\indus-memory"
```

**Check:** `Get-ChildItem` shows `README.md`, `indus_memory`, `docs`, `tests`.

### Step 2. Confirm it works

```powershell
python --version
python -m unittest discover -s tests
```

**Expect:**

```
Python 3.11.x
Ran 263 tests in ~30s
OK
```

If tests fail, stop. Nothing after this will work.

### Step 3. See what the retrieval quality is

```powershell
python -m indus_memory.benchmark
```

**Expect:** `recall@5 1.000`, `MRR 0.913`, `negative accuracy 1.000`.

---

## Part 2 — Build your memory store (5 minutes)

### Step 4. Create the store

```powershell
$store = "$env:USERPROFILE\.indus-memory"
python -m indus_memory init $store
```

**Expect:** `Store created: ...\.indus-memory` and `mode: local`.

Set `$store` once in your session and every later command can use it.

### Step 5. Add your first memory

A memory needs a **verbatim quote** from you — that is what makes it auditable.

```powershell
python -m indus_memory add $store `
  --category personal `
  --key global:communication:verbosity `
  --content "Prefers concise answers with no preamble." `
  --quote "just give me the short version"
```

**Expect:** `Saved mem_XXXXXXXXXX` and the record echoed back.

The key format is strict: `global:topic:aspect` or `project:<slug>:topic:aspect`.
Lowercase, hyphens. The CLI rejects anything else.

### Step 6. Add a project (optional but useful)

```powershell
python -m indus_memory project-new $store my-project --description "What this is"
python -m indus_memory project-decision $store my-project `
  --decision "Use Postgres" --rejected "SQLite"
```

**Expect:** `Created project my-project` then `Recorded decision on my-project`.

The rejected alternative is kept on purpose — six weeks later that is the question
people ask.

### Step 7. Add a standing rule

A rule is not a memory. It goes through approval:

```powershell
python -m indus_memory propose $store `
  --trigger "on every task" `
  --behaviour "Do not ask for passwords, API keys or tokens at any point" `
  --quote "Never ask me for passwords"
```

**Expect:** `Proposal prop_XXXXXXXX saved as PENDING — it is not active.`

Now approve it, using the id printed above:

```powershell
python -m indus_memory approve $store prop_XXXXXXXX --yes
```

**Expect:** `Rule activated: mem_XXXXXXXX`.

Without `--yes` nothing happens. That is deliberate.

### Step 8. Compile the digest

```powershell
python -m indus_memory rebuild $store
python -m indus_memory status $store
```

**Expect:** `Digest rebuilt: ...\digest\MEMORY.md` and `integrity: ok`.

### Step 9. Back it up

```powershell
python -m indus_memory backup $store "$env:USERPROFILE\Desktop\indus-memory-backup.zip"
```

**Expect:** `Backup written: ...\indus-memory-backup.zip`

This folder is the only irreplaceable thing in the project. Back it up before going on.

---

## Part 3 — Connect it to Indus (10 minutes)

### Step 10. Create the Knowledge Base

In Indus, left sidebar → **Knowledge base** → **New knowledge base**.

Name it:

```
indus-memory
```

### Step 11. Upload the digest

Open the knowledge base you just created and upload:

```
C:\Users\<you>\.indus-memory\digest\MEMORY.md
```

**Expect:** the file shows status **Ready**, and the preview shows your Standing rules,
Active projects and Recent context.

> Upload `MEMORY.md`. Never upload `BOOT.md` — that one is for pasting into a chat.

### Step 12. Generate the agent instructions

```powershell
python -m indus_memory agent-prompt $store --save
```

**Expect:** the prompt prints, and `digest\AGENT.md` is written.

These instructions are generated from your **current approved rules**, so they cannot
drift from what you agreed to.

### Step 13. Create the agent

In Indus, sidebar → **Agents** → **New agent**.

| Field | Value |
|---|---|
| Name | `Memory Keeper` |
| Instructions | paste the whole output of Step 12 |
| Knowledge Bases | attach `indus-memory` |
| Skills | attach `indus-memory` if the skill exists |

Save it.

### Step 14. Test it — with the agent, not with Chat

Click **Memory Keeper** under *Recent agents* in the sidebar. Confirm the agent badge
appears above the message box, then ask:

```
What are my standing rules?
```

**Expect:**

```
Searched knowledge base for standing rules preferences

You have two standing rules in memory:  MEMORY p1
1. Do not ask for passwords, API keys or tokens at any point
2. ...
```

Three things must be true:

1. It says **"Searched knowledge base"**
2. The rules are **yours**, with a `MEMORY p1` citation
3. It does **not** invent anything you never saved

If all three hold, you are done.

> **Plain Chat never reads a Knowledge Base.** Only the agent does. If you click
> **New chat**, you get a blank assistant that will honestly tell you it has no memory.
> That is not a bug.

---

## Part 4 — Everyday use

### The loop

**Start a session** → click **Memory Keeper**, not New chat.

**During a session** → just talk. It applies your rules and answers from your digest.

**End of session** → save what mattered, on your PC:

```powershell
python -m indus_memory extract $store --file session.txt --save
python -m indus_memory rebuild $store
python -m indus_memory agent-prompt $store --save
```

**Then re-upload** `digest\MEMORY.md` to the Knowledge Base. If you skip this, the agent
keeps answering from the old digest and will tell you a stale build date.

### Commands you will actually use

| Command | Does |
|---|---|
| `init <path>` | Create a store |
| `add <path> ...` | Save one memory (needs `--quote`) |
| `extract <path> --file f --save` | Pull candidates out of a transcript |
| `search <path> "query"` | Find memories |
| `propose` → `approve --yes` | Add a standing rule, through the gate |
| `project-new` / `project-decision` / `project-issue` | Project state |
| `rebuild` | Recompile `MEMORY.md` |
| `boot --save` | Write the paste block (fallback if no Knowledge Base) |
| `agent-prompt --save` | Write `AGENT.md` for the Agent Builder |
| `status` / `validate` | Health check |
| `backup` / `restore` | Snapshot and recover |
| `bench` | Retrieval quality |

Full list: `python -m indus_memory --help`

---

## Part 5 — Optional upgrades

### A private store repo on GitHub (removes the manual saves)

Sidebar → **Connectors** → **GitHub** → authorise. Then:

```powershell
python -m indus_memory sync-init $store --remote https://github.com/<you>/indus-memory-store.git
python -m indus_memory sync-push $store -m "init: memory store"
```

The store repo **must be private**. Your memories never go in the public code repo.

### Encryption

Not built. `secret` records are flagged and withheld from the digest but stored as plain
text. `MANIFEST.json` says `"encryption": {"enabled": false}` so nothing can claim
otherwise. Apply `git-crypt` or `age` to the store repo yourself if you need it.

---

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| "I don't have any standing rules" | You are in plain Chat | Click **Memory Keeper** instead |
| Agent names an unrelated project | Knowledge Base empty or not attached | Step 11, then check the agent's Knowledge Bases |
| Rules are out of date | KB holds an older `MEMORY.md` | Re-upload after `rebuild` |
| `error: normalized_key must look like...` | Wrong key format | Use `global:topic:aspect` |
| `error: no proposal with id` | Placeholder id copied | Use the id the command printed |
| `not an Indus Memory store` | Wrong folder | Point at the folder containing `MANIFEST.json` |
| `restore` fails on a repaired store | Fixed in 1.0.6 | Update to the current version |
| Tests fail | Wrong Python or incomplete extract | Python 3.9+, re-extract the zip |

---

## What is proven, and what is not

**Proven on a live Indus account:** an agent with a Knowledge Base recalls approved
standing rules with citations, unprompted, in a new session.

**Not proven:** automatic writing. The agent can read your knowledge base but has no
store repo to write to, so new memories are saved by you on your PC. Connecting GitHub
closes that gap.

**Not built:** encryption, embeddings, any platform other than Indus.
