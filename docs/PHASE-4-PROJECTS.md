# Phase 4 — project and personal memory

Two kinds of continuity, stored differently because they answer different questions.

| | Memory records | Project file |
|---|---|---|
| Answers | "What did we decide, and why?" | "Where are we now?" |
| Format | JSONL, one claim per line | `project.json` + `log.md` |
| Written by | Extraction, or `add` | `project-decision`, `project-issue`, `mem: wrap` |
| Grows | Constantly | Slowly, and gets pruned |

Both live in the same store, so one `git push` carries everything.

## Project memory

```bash
indus-memory project-new ~/.indus-memory billing-api --description "Payments service"
indus-memory project-decision ~/.indus-memory billing-api \
  --decision "Idempotency via Postgres keys table" --rejected "Redis"
indus-memory project-issue ~/.indus-memory billing-api --add "webhook retries can duplicate refunds"
indus-memory projects ~/.indus-memory
```

```
billing-api            active  2026-12-06  1 open
  Payments service
```

`project-decision` keeps the **rejected alternative**. That is the whole reason the
category exists: six weeks later the question is almost never "what did we choose",
it is "why didn't we use Redis". A memory system that stores only the winner forces
you to rediscover the reasoning.

Show the full state:

```bash
indus-memory project-show ~/.indus-memory billing-api
```

Each project writes three things:

```
projects/billing-api/project.json     machine-readable state
projects/billing-api/log.md           human-readable log
memories/project/billing-api.jsonl    the project's memory records
```

The `log.md` is generated, not hand-edited — it mirrors `project.json` so you can read
a project's history in a pull request without parsing JSON.

### What a project holds

| Field | Purpose | Cap |
|---|---|---|
| `stack` | Languages, frameworks, runtime | — |
| `decisions` | Decision + reason + rejected alternative + date | 50 |
| `open_issues` | Unresolved things, closed explicitly | 30 |
| `progress_log` | Dated notes, newest last | 100 |
| `status` | `active` · `paused` · `closed` | — |

Caps are enforced on write, oldest first. A project that accumulates 200 decisions
stops being readable, and readability is the point.

Closed projects drop out of `projects` (use `--all` to see them) and out of the
digest, so an old project stops costing context.

## Personal memory

Personal records are global by scope, always. A preference stated while discussing
billing-api is still about *you*, not about billing.

```bash
indus-memory add ~/.indus-memory --category personal \
  --key global:communication:verbosity \
  --content "Prefers concise answers with no preamble." \
  --quote "just give me the short version"
```

The digest splits personal records into two sections by topic:

- **About the user** — identity, role, location, background
- **How to work with them** — communication, style, preference, tone, format

The split matters because the second section changes every reply, and the first
changes almost none.

## Multilingual memory

Records store the language they were spoken in, and retrieval works on the original
words.

```bash
python -c "from indus_memory import languages; print(languages.detect('मुझे छोटे जवाब चाहिए'))"
# hi
```

| Detected | When |
|---|---|
| `hi`, `ta`, `te`, `bn`, `kn`, `ml`, `gu`, `pa`, `or`, `ur` | A Unicode script dominates (≥20% of letters) |
| `hinglish` | Two or more romanised Hindi/Urdu markers, no Indic script |
| `en` | Everything else |

Three design choices:

**Store the original, not a translation.** "Thoda better" is not "slightly better",
and a user reviewing their own memory should recognise their words.

**One stray glyph does not relabel a record.** A single Devanagari word inside an
English sentence stays English — 20% is the threshold.

**Keys stay ASCII.** `normalized_key` and `tags` are always lowercase ASCII, so a
Hindi memory is still retrievable from an English query through its key and tags,
even when `content` shares no words with the question.

Example: a record with `content: "मुझे छोटे और सीधे जवाब पसंद हैं।"` and
`tags: ["communication"]` is found by searching "how do I like answers", because the
tag matches even though the script does not.

## Limitations, stated

- Detection is a script heuristic, not a language identifier. Marathi written in
  Devanagari is reported as `hi`; it is not wrong about the script, only imprecise
  about the language.
- Romanised Tamil ("vanakkam, epdi irukeenga") has no marker list yet and will be
  detected as `en`.
- No translation is performed anywhere. A memory is never silently rewritten into
  another language.

## Files

| File | Purpose |
|---|---|
| `indus_memory/projects.py` | Project model, load/save, decisions, issues, log |
| `indus_memory/languages.py` | Script and Hinglish detection |
| `tests/test_projects_learning.py` | Project and learning tests |
| `tests/test_extract_consolidate.py` | Language detection tests |
