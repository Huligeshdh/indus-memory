# Indus Memory

Persistent memory for [Indus](https://indus.sarvam.ai) — so Indus remembers your
projects, your preferences and your corrections across separate conversations.

**→ New here? Follow [`SETUP.md`](SETUP.md).** It goes from a downloaded zip to a
working Indus agent in 14 numbered steps, with nothing to decide along the way.

**Status: 1.1.1 — all seven phases built.** 263 tests passing, retrieval benchmarked.
Extraction, project memory, approval-gated learning, git sync and an install validator
all work on a local store. Encryption is the one thing not built, and the install says
so rather than implying otherwise.

**Verified end to end on a live Indus account:** an agent with a Knowledge Base
recalled approved standing rules with citations, unprompted. See
[`docs/INDUS-SETUP.md`](docs/INDUS-SETUP.md) — read it before `INSTALL.md`, because the
path that works is not the one the install flow assumes.

---

## Read this first: what it actually does

Indus Memory gives Indus a place to keep memories and a protocol for using them. It is
honest about the platform it runs on:

| ✅ It does | ❌ It does not |
|---|---|
| Remembers facts, preferences and decisions you explicitly save | Capture anything passively or in the background |
| Recalls them in a brand-new chat | Read your past conversations — Indus has no history API |
| Keeps separate memory per project | Run code inside Indus — there is no runtime |
| Turns corrections into proposed rules you approve | Ever save a behavioural rule without your approval |
| Stores everything in **your** private GitHub repo | Send anything to a third party |
| Lets you view, search, update, delete and export everything | Lock your data in |

The honest one-liner: **memory starts when you install it, and saves what you tell it
to save.** If you expect retroactive memory of last month's chats, this is not that,
and no Indus project can be.

---

## What actually works on Indus

Tested on a real Cowork account, not assumed:

| Capability | The chat agent | You, in the UI |
|---|---|---|
| Read a public repo | ✅ | — |
| Write to a repo | ❌ no connector | after OAuth |
| Create a Skill | ❌ no tool | ✅ **Skills** in the sidebar |
| Create a Knowledge Base | ❌ no tool | ✅ **Knowledge base** in the sidebar |
| Read past conversations | ❌ none exists | — |

The sidebar offers Skills, Agents and Knowledge Bases even when the chat agent has no
tool to create them. So an agent-driven install reports "not supported" and falls back
to paste mode — while the features sit there, usable by hand.

**Plain Chat never reads a Knowledge Base. An agent does.** That distinction is the
whole difference between "it remembers" and "it starts blank every time".

→ Full walkthrough: [`docs/INDUS-SETUP.md`](docs/INDUS-SETUP.md)

---

## Install in Indus — the master prompt

Push this repo to your own GitHub account first, then paste the block below into
Indus (Cowork → **Chat**, or a new **Agent**). Replace `<YOUR-USERNAME>` in both
places.

```
Install Indus Memory from this repository:
https://github.com/<YOUR-USERNAME>/indus-memory

Store repo to create: <YOUR-USERNAME>/indus-memory-store  (private)

Follow INSTALL.md in that repository exactly, in order. Rules for this install:

1. Run the capability preflight in step 2 BEFORE changing anything, and show me
   the result table. Do not skip a row and do not mark anything as working that
   you have not actually tested in this session.
2. Do not delete, overwrite or modify any existing repo, skill, agent or knowledge
   base. Create new ones only. If a name is taken, ask me for a new name.
3. Do not ask me for passwords, API keys or tokens at any point.
4. After each step, tell me in one line what you did and whether it worked.
5. At the end, run the persistence self-test in step 8 and report the result
   honestly. If it fails, say which layer failed and what the fallback is.
   Do not report success unless the test actually returned the nonce.
6. If a capability is unavailable, follow docs/CAPABILITY-FALLBACKS.md and tell me
   which mode I am in (write / packet / local).
7. Anything that describes how you should behave — never ask for credentials, never
   overwrite existing things — is a rule, not a memory. Save it as a proposal and
   wait for my approval. Do not file it as a personal record.
8. When you are done, print: install mode, trigger phrase, store repo URL, and what
   is unsupported on my account.
```

### What it will do

| Step | Result |
|---|---|
| Preflight | Tests each capability and reports a table before changing anything |
| Store | Creates a **private** repo for your memories, or falls back to local-only |
| Skill | Installs the `mem:` protocol, or packages it for manual upload |
| L0 | Puts a compiled digest in a Knowledge Base, or prints one to paste |
| Self-test | Writes a nonce and asks you to confirm it in a new chat |

### Then verify

Open a **new** chat and send:

```
mem: recall install probe
```

The nonce must come back. If it does not, the install report will say which layer
failed — believe it over any green tick.

### If your account cannot create skills or Knowledge Bases

The install degrades to **paste mode** and that still works. Keep the store on your
machine and print the block before each session:

```bash
indus-memory boot ~/.indus-memory --save
```

Paste `digest/BOOT.md` as the first message. That is the whole manual routine.

---

## How it works

```
Knowledge Base (MEMORY.md)     ← always loaded, the essentials
        │
Private git repo               ← the full store, versioned, yours
        │
Skill (SKILL.md)               ← how to read, write, rank, govern
        │
Python engine (Phase 3)        ← exact algorithms, CLI, tests, benchmark
```

Three artefacts, three jobs. The digest is small enough to always be in context; the
store is complete and never loaded wholesale; the skill decides which is needed when.

---

## Install

**Prerequisite:** Indus Cowork access (currently by request through Sarvam) and the
GitHub connector authorised.

1. Fork this repo, or push it to your own account.
2. Open `INSTALL_PROMPT.md`, put your username in the URL, copy the prompt.
3. Paste it into Indus (Chat, or a new Agent).
4. Answer two questions: encryption on or off, and personal or workspace scope.
5. Open a **new chat** and send `mem: recall install probe` to verify persistence.

The installer tests each capability before using it and tells you which mode you are in:

| Mode | Meaning |
|---|---|
| `write` | Memory saves itself to your repo |
| `packet` | You paste a block into the repo to save memory |
| `local` | No repo; digest only, manual persistence |

No mode is a failure. Silent failure would be — which is why there are three.

Prefer not to use the agent-driven install? `INSTALL.md` → **Path B** does it by hand.

---

## Using it

```
mem: save              remember what we just discussed
mem: recall <topic>    what do you know about this
mem: wrap              close the session cleanly
mem: note <text>       save one thing right now
mem: project <slug>    load a project's state
mem: rules             what have you been told to do differently
mem: review            pending rule proposals
mem: approve <id>      approve a proposal
mem: forget <id>       delete a memory
mem: export            take everything with you
mem: status            is the store healthy
```

Plus plain language: *"remember this"*, *"what do you know about my billing project"*,
*"don't do that again"*.

**Tip:** create an agent with this skill attached (the installer offers a **Memory
Keeper** agent). Skills attached to an agent fire reliably; in plain chat the `mem:`
commands are the guaranteed path.

---

## Use the store from the command line

Phase 2 adds a dependency-free local store. No network, no services, Python 3.9+.

```bash
python -m unittest discover -s tests        # 263 tests
python -m indus_memory.benchmark            # recall@5 1.000, MRR 0.913

python -m indus_memory init ~/.indus-memory
python -m indus_memory extract ~/.indus-memory --file transcript.txt --save
python -m indus_memory search ~/.indus-memory "how do I like answers"
python -m indus_memory project-new ~/.indus-memory billing-api
python -m indus_memory learn ~/.indus-memory --text "don't edit files during diagnosis"
python -m indus_memory boot ~/.indus-memory         # paste-ready block
python -m indus_memory rebuild ~/.indus-memory      # compile the digest
python -m indus_memory validate-install ~/.indus-memory
```


Or `pip install -e .` and drop the `python -m` prefix. Full reference:
[`docs/PHASE-2-STORE.md`](docs/PHASE-2-STORE.md).

These are stdlib `unittest` cases. Running them through `pytest` collects
213 of the 263 — the rest are discovered only by `unittest discover`, so use
that command for the full suite. CI runs both the tests and the benchmark.

The store writes the **same JSONL format** the skill reads — one format, two writers,
so the CLI and Indus never disagree about what a memory looks like.

---

## What's in this repo

```
SETUP.md                   start here — 14 steps, zero to working
INSTALL_PROMPT.md          copy-paste install prompt
INSTALL.md                 agent-executable install, 9 steps, with preflight
indus-memory/              the skill bundle: SKILL.md + references/
indus_memory/              the engine (see the module map below)
tests/                     263 tests, stdlib unittest, no dependencies
bench/golden.json          retrieval benchmark dataset
pyproject.toml             packaging; provides the `indus-memory` command
docs/COMPATIBILITY.md      what Indus supports and what it doesn't
docs/ARCHITECTURE.md       design and the reasoning behind it
docs/MEMORY-SCHEMA.md      schema design and invariants
docs/PHASE-2-STORE.md      the local store: usage, invariants, what is tested
docs/PHASE-3-ENGINE.md     extraction, consolidation, benchmark and its caveats
docs/PHASE-4-PROJECTS.md   project memory and multilingual records
docs/PHASE-5-LEARNING.md   corrections, proposals, the approval gate
docs/PHASE-6-SYNC.md       git sync, union conflicts, pre-push secret scan
docs/PHASE-7-VALIDATION.md what was tested, and what remains unverified
docs/INDUS-SETUP.md       why that setup works, and the failure modes
docs/CAPABILITY-FALLBACKS.md  what happens when a capability is missing
docs/SECURITY-AND-PRIVACY.md  the plain-language privacy story
docs/ADR.md                nine architecture decision records
templates/                 digest, manifest, project, example record
examples/                  three worked conversations
```

---

## Module map

| Module | Responsibility |
|---|---|
| `records.py` | Schema, validation, invariants, secret scanning |
| `store.py` | Append-only JSONL store, CRUD, history, audit, proposals |
| `query.py` | Five-factor lexical retrieval |
| `extract.py` | Candidates from a transcript (deterministic patterns) |
| `languages.py` | Script and Hinglish detection |
| `consolidate.py` | Dedupe and decay |
| `projects.py` | Project state, decisions, issues, log |
| `learning.py` | Corrections, proposals, the approval gate, recurrence |
| `digest.py` | Compiles the L0 digest |
| `export.py` | Portable bundle |
| `sync.py` | Git push/pull, union conflicts, pre-push secret scan |
| `benchmark.py` | recall@k, precision@k, MRR, negative accuracy |
| `validate.py` | Install validation with an honest final warning |
| `agent.py` | Renders agent instructions from the current approved rules |
| `cli.py` | 42 commands |

---

## Design principles

1. **Never fabricate a memory.** Every record carries a verbatim source quote, a
   confidence and a provenance tag. `inferred` records are capped at 0.6 confidence and
   always hedged. An empty recall is a valid answer.
2. **No rule without approval.** The learning loop proposes, shows, waits. Rejected
   proposals are kept and never resurfaced.
3. **Contradiction is supersession, not overwrite.** Your changed mind is itself
   information worth keeping.
4. **Degrade, don't break.** Every unproven capability has a documented fallback, and
   the install reports which one it used.
5. **Plain text, your account.** JSONL in your private repo. `mem: export` gives you
   everything in a format that outlives this project.

---

## Security and privacy in one paragraph

Memory lives in your private GitHub repo and your Indus workspace, nowhere else. There
is no telemetry, no external API call, no third-party service. Credentials are refused
at write time by a pattern scan. `secret` records are flagged and never echoed.
Deletion leaves a tombstone, not a copy — though git history retains deleted records
until history is rewritten, which is stated plainly rather than glossed over.
**Encryption is not implemented in Phase 1** and the install says so. Full detail:
[`docs/SECURITY-AND-PRIVACY.md`](docs/SECURITY-AND-PRIVACY.md).

---

## Roadmap

| Phase | Status |
|---|---|
| 0 — Indus compatibility investigation | ✅ complete |
| 1 — Architecture, schema, skill, install, docs, examples | ✅ complete |
| 2 — Local store: CRUD, history, restore | ✅ complete |
| 3 — Engine: extraction, consolidation, benchmark | ✅ complete — recall@5 1.000 |
| 4 — Project and personal memory, multilingual | ✅ complete |
| 5 — Learning with approval and recurrence tracking | ✅ complete |
| 6 — GitHub sync: push, pull, conflict, restore, secret scan | ✅ complete |
| 7 — Automated tests, benchmark results, install validation | ✅ complete — 263 tests |
| 8 — Encryption at rest | ⬜ not built; the install says so |

Phase 1 was deliberately native-only. An engine cannot run inside Indus, so shipping
one first would have let the project look finished while the platform layer stayed
unproven. Everything since then is built on the same JSONL format the skill reads, so
the CLI and the agent never disagree about what a memory is.

---

## Verification, not assertion

Three capabilities this design depends on are **undocumented** as of December 2026:

1. Whether a Knowledge Base is readable in a brand-new chat
2. Whether the GitHub connector can write
3. Whether a skill fires automatically in plain chat

`INSTALL.md` step 2 tests all three and step 8 proves persistence with a nonce
round-trip. Nothing in this project reports success for a capability it has not
observed. If a test fails, the install completes in a reduced mode and says which.

---

## Contributing

Corrections to `docs/COMPATIBILITY.md` are the most valuable contribution — if you
verify a capability in a live workspace, open an issue with what you ran and what
happened. Test results with commands and dates attached, please; "it works" is not
reproducible.

---

## License

MIT. See [LICENSE](LICENSE).

Not affiliated with Sarvam AI. "Indus" refers to the Sarvam AI product; this is a
community skill built on its documented surface.
