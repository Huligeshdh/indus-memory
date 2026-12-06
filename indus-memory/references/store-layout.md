# Store layout

The store is a private git repository. Every file is plain text so it diffs,
merges, and survives the tool that wrote it.

```
indus-memory-store/
├── MANIFEST.json               install state, mode, counters
├── README.md                   what this repo is (safe if made public by accident)
├── memories/
│   ├── personal.jsonl          identity, preferences, communication style, background
│   ├── episodic/
│   │   └── YYYY-MM.jsonl       dated events and session summaries
│   └── project/
│       └── <slug>.jsonl        project-scoped memories
├── projects/
│   └── <slug>/
│       ├── project.json        architecture, stack, decisions, open issues
│       └── log.md              human-readable progress log
├── rules/
│   ├── rules.jsonl             APPROVED behavioural rules only
│   └── recurrence.jsonl        violation events for active rules
├── proposals/
│   ├── pending.jsonl           awaiting user approval
│   └── rejected.jsonl          rejected, kept for audit, never applied
├── audit/
│   └── YYYY-MM.jsonl           append-only change log
├── digest/
│   └── MEMORY.md               compiled L0 digest
└── export/                     generated bundles (gitignored)
```

## Rules of the layout

1. **JSONL everywhere for records.** One record per line, no trailing commas, no
   wrapper array. This makes appends cheap and conflicts rare — two sessions
   appending to the same file merge cleanly, whereas a JSON array would conflict.
2. **Append, don't rewrite.** To update a record, append a new line with the same
   `id` and a later `updated_at`. Readers take the last line per `id`. Compaction
   (rewriting to one line per id) happens only during `mem: rebuild`.
3. **Never delete a line from `audit/`.** It is append-only by design.
4. **`digest/MEMORY.md` is generated.** Do not hand-edit it; run `mem: rebuild`.
   A hand edit will be overwritten and the two will disagree.
5. **One project per slug.** Slug is lowercase, hyphenated, no spaces:
   `billing-api`, `indus-memory`. The slug appears in `scope` as `project:<slug>`.

## File naming

| File | Contents |
|---|---|
| `memories/personal.jsonl` | `category: personal` — identity, preferences, style, background |
| `memories/episodic/YYYY-MM.jsonl` | `category: episodic` — events, session summaries, dated facts |
| `memories/project/<slug>.jsonl` | `category: project` — architecture, decisions, progress, issues |
| `rules/rules.jsonl` | `category: rule` — approved behavioural rules |
| `proposals/pending.jsonl` | rule proposals with `status: pending` |

A record's `category` decides its file. When in doubt, `episodic` is the safe default.

## MANIFEST.json

```json
{
  "schema_version": 1,
  "install_version": "0.1.0",
  "mode": "write",
  "l0": "kb",
  "created_at": "2026-12-06T09:41:59Z",
  "encryption": { "enabled": false, "mode": "none" },
  "counters": { "memories": 0, "rules": 0, "pending_proposals": 0 },
  "last_digest_build": null,
  "last_sync": null
}
```

`mode` is one of:

- `write` — the agent commits directly.
- `packet` — the agent emits write packets; the user applies them.
- `local` — no repo; memory lives in the digest and the conversation only.

**Read `mode` before every write.** It is the single most important field in the
store, because getting it wrong means either a silent failure or a broken install.

## Size guidance

| Thing | Target | Hard limit |
|---|---|---|
| One memory record | ≤ 300 characters of `content` | 1,000 |
| `personal.jsonl` | ≤ 200 records | 400 |
| One project file | ≤ 300 records | 600 |
| `rules.jsonl` | ≤ 60 active rules | 100 |
| `digest/MEMORY.md` | ≤ 2,000 tokens | 3,000 |
| Write packet | ≤ 10 records | 10 |

When a limit is hit, consolidate rather than truncate: merge near-duplicates, fold
repeated mentions into one record with a higher `mention_count`, and archive
records with `validity.status: expired` out of the hot file.

## Concurrency

Two sessions may write at once. Git handles it because every write is an append to
a different line. If a conflict does occur, the resolution rule is: **keep both
lines.** The dedupe pass at the next `mem: rebuild` merges them by `hash`. Never
resolve a memory conflict by discarding a line silently.

## What must never be in this repo

- Credentials, tokens, keys, passwords, OTPs
- Card numbers, bank details, government IDs
- Full names of third parties combined with contact details
- Anything the user marked `secret` without encryption enabled

`docs/SECURITY-AND-PRIVACY.md` covers the secret scan that runs before any write.
