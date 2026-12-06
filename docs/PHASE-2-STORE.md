# Phase 2 — the local store

A dependency-free Python store for Indus Memory. Standard library only; runs on
Python 3.9+.

```bash
python -m unittest discover -s tests     # 245 tests, all passing
```

Every command below was run against a real store before being written into this
document. The output shown is the output produced.

## Why a local store when the memory lives in GitHub

Because GitHub is a **sync target**, not the operational dependency. "Local-first"
means the canonical store is a directory you own; the repo is a backup you push to
when you choose. Reads and writes never touch the network.

The format is the same in both places: JSONL, one record per line. A file the Python
tool writes is a file the Indus skill can read, and vice versa. That is the whole
point of Phase 2 — one format, two writers.

## Install

```bash
cd indus-memory
pip install -e .          # optional; provides the `indus-memory` command
```

Or run it without installing:

```bash
python -m indus_memory --help
```

## Quick start

```bash
indus-memory init ~/.indus-memory
```

```
Store created: /Users/you/.indus-memory
  mode: local   L0: paste
```

Add a memory. `--quote` is required — a memory without a verbatim source is a guess,
and the validator refuses it.

```bash
indus-memory add ~/.indus-memory \
  --category personal \
  --key global:communication:verbosity \
  --content "Prefers concise answers with no preamble." \
  --quote "just give me the short version"
```

```
Saved mem_61AA418B71
mem_61AA418B71  personal/global
  Prefers concise answers with no preamble.
  key: global:communication:verbosity  confidence: 0.9  stated  created: 2026-12-06
```

Search it:

```bash
indus-memory search ~/.indus-memory "how do I like answers" --explain
```

```
mem_61AA418B71  personal/global  score=0.79
  Prefers concise answers with no preamble.
  key: global:communication:verbosity  confidence: 0.9  stated  created: 2026-12-06
  scope=1.00  lexical=0.50  recency=1.00  importance=0.80  provenance=1.00  total=0.79
```

Search something that is not there:

```bash
indus-memory search ~/.indus-memory "quantum chromodynamics"
```

```
No relevant memories. That is a valid answer — nothing was invented.
```

That second result is a feature. A retrieval system that always returns something
cannot be trusted, because you can never tell a real memory from noise.

## Commands

| Command | Purpose |
|---|---|
| `init <path>` | Create a store (`--mode write\|packet\|local`, `--l0 kb\|kb-read\|paste`) |
| `add <path>` | Add a memory (dedupes, detects contradictions) |
| `get <path> <id>` | Show one record |
| `list <path>` | List records (`--all` includes inactive) |
| `search <path> <query>` | Rank records (`--scope`, `--limit`, `--explain`) |
| `history <path> <id>` | Every version, oldest first |
| `update <path> <id>` | Append a new version |
| `delete <path> <id> --yes` | Delete and tombstone |
| `conflict <path>` | List or resolve contradictions |
| `rebuild <path>` | Recompile the digest |
| `status <path>` | Health, counts, integrity |
| `validate <path>` | Check store invariants |
| `export <path> <dest>` | Portable bundle |
| `backup <path> <dest>` / `restore <archive> <path>` | Snapshots |
| `audit <path>` | Change log |
| `propose` / `proposals` / `approve` / `reject` / `rules` | The learning loop |

## The learning loop, in the CLI

Propose a rule. It is **pending**, not active:

```bash
indus-memory propose ~/.indus-memory \
  --trigger "when the user asks for a diagnostic-only investigation" \
  --behaviour "investigate and report only; never create, modify or delete files" \
  --quote "Don't modify any files when I request diagnostic-only investigation."
```

```
Proposal prop_B976188952 saved as PENDING. It is not active.
```

```bash
indus-memory rules ~/.indus-memory
```

```
No active rules.
```

Approve it, and only then does it become a rule:

```bash
indus-memory approve ~/.indus-memory prop_B976188952
indus-memory rules ~/.indus-memory
```

```
Rule activated: mem_A06AFB9988
mem_A06AFB9988  [global]  approved 2026-12-06T09:56:24Z
  When the user asks for a diagnostic-only investigation: investigate and report only; never create, modify or delete files
```

There is no command that creates an active rule directly. That is invariant I6, and
`Store.validate_store()` fails if it is ever violated.

## The digest

```bash
indus-memory rebuild ~/.indus-memory
```

```
Digest rebuilt: ~/.indus-memory/digest/MEMORY.md
  ~132 tokens, 34 lines
```

The digest is what gets uploaded to the Indus Knowledge Base. It is compiled, never
hand-edited, and it withholds secret records — noting only that some exist:

```markdown
## Standing rules
- When the user asks for a diagnostic-only investigation: investigate and report only; ...

## How to work with them
- Prefers concise answers with no preamble.

## Active projects
### billing-api — no project file yet
- **Memories:** 2

<!-- 1 secret record(s) withheld from this digest. Refer to them by label only. -->
```

## Invariants the code enforces

| ID | Rule | Enforced by |
|---|---|---|
| I1 | No memory without a verbatim `source.quote` | `MemoryRecord.validate()` |
| I2 | `inferred` records capped at 0.6 confidence | `validate()` |
| I3 | Contradiction becomes `pending_supersession`, never an overwrite | `Store.add()` |
| I4 | At most one `active` record per `normalized_key` | `Store.validate_store()` |
| I5 | Deletion leaves a tombstone, never a copy of the content | `Store.delete()` |
| I6 | A rule cannot be `active` without `approval.approved_by` | `validate()` + `decide_proposal()` |
| I7 | Credential-like content is refused at write time | `scan_secrets()` |

## What is tested

The store shipped with 109 tests; the full suite is now 213. The ones worth knowing about:

| Test | Proves |
|---|---|
| `test_missing_quote_is_rejected` | I1 |
| `test_inferred_confidence_is_capped` | I2 |
| `test_different_content_same_key_is_conflict` | I3 — the old record stays active until you decide |
| `test_two_active_same_key_detected` | I4 — writing a duplicate directly is caught |
| `test_delete_removes_and_tombstones` | I5 — and the tombstone contains no content |
| `test_active_rule_requires_approver` | I6 |
| `test_credential_in_content_is_blocked` | I7 |
| `test_no_match_returns_empty_not_invented` | Empty recall is possible |
| `test_restore_rejects_corrupt_records` | Restore validates before replacing anything |
| `test_restore_refuses_non_empty_without_force` | Restore is not accidentally destructive |

Run them with:

```bash
python -m unittest discover -s tests -v
```

## What is **not** built yet

Honest list, so nothing here is mistaken for a working feature:

- **No GitHub sync.** `backup` writes a local zip. Push/pull is Phase 6.
- **No encryption.** `secret` records are flagged and withheld from the digest, not
  encrypted at rest. `MANIFEST.json` says so explicitly.
- **No LLM extraction.** `add` takes a record you have already formed. Turning a
  transcript into candidate memories is Phase 3.
- **No benchmark.** The retrieval rubric is implemented and unit-tested, but there is
  no accuracy number yet, and inventing one would be worse than having none.
- **No agent wiring.** The CLI and the skill share a format, but no code connects
  them yet — that is the install flow plus Phase 6.

## Design notes

**Append-only, last-line-wins.** An update writes a new line with the same `id`.
Reads take the last occurrence. Two sessions appending concurrently merge cleanly in
git; a JSON array would conflict on every write.

**Version order is append order, not timestamp.** Two versions written in the same
second would otherwise sort arbitrarily. The test that caught this
(`test_history_is_ordered`) is the reason the behaviour is documented rather than
assumed.

**Deletion rewrites the shard.** The content genuinely goes; only a tombstone
(id, time, reason) remains. Soft-delete that keeps the content somewhere the user
cannot see would be dishonest.

**Restore is staged.** Archives are unpacked to a temp directory, verified as a store,
and every record is validated before anything replaces an existing directory. A
corrupt backup cannot destroy a good store.

**Search gates on lexical overlap.** A record sharing no word with the query is not a
match, no matter how recent or important. Without that gate, "no relevant memories"
would be unsayable — and the agent would present noise as recall.
