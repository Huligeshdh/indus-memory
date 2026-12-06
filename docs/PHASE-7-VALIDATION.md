# Phase 7 — validation and test results

What has actually been run, on what, and what remains unproven.

## Test suite

```
Ran 233 tests in 61.973s

OK
```

Python 3.12.16 on Linux, standard library `unittest`, no third-party packages.

```bash
python -m unittest discover -s tests -v
```

| File | Tests | Covers |
|---|---|---|
| `test_records.py` | 30 | Schema, invariants I1/I2/I6/I7, hashing, secret patterns |
| `test_store.py` | 37 | CRUD, history, sharding, dedupe, contradiction, proposals, audit |
| `test_query.py` | 27 | Five-factor scoring, filtering, negative results |
| `test_digest_export_backup.py` | 20 | Digest compilation, secret withholding, export, backup/restore |
| `test_cli.py` | 28 | Every CLI command, including the approval gate |
| `test_extract_consolidate.py` | 39 | Extraction, language detection, consolidation, regressions |
| `test_projects_learning.py` | 29 | Projects, decisions, issues, learning, recurrence |
| `test_sync.py` | 13 | Git init/push/pull/clone, union conflicts, secret blocking |
| `test_benchmark.py` | 10 | Harness correctness and quality floors |

Total: 227.

## Install validation

```bash
indus-memory validate-install ~/.indus-memory
```

```
INDUS MEMORY — INSTALL VALIDATION
==============================================
  [PASS] manifest           schema v1, install 1.0.0
  [PASS] mode               local / L0 paste
  [PASS] layout             all directories present
  [PASS] records            0 memories, 0 rules, 0 projects
  [WARN] digest             no digest yet (store is empty)
  [SKIP] encryption         off (no secret records)
  [SKIP] sync               not a git repo — local-only mode
  [PASS] secret-scan        no credentials found
  [PASS] local persistence  probe a6b603b2 written and compiled into the digest
  [WARN] indus round-trip   cannot be verified locally — requires one message in a new Indus chat

Result: store is healthy and ready.
        2 warning(s).

The last step cannot be automated. In Indus, open a NEW chat and send:
    mem: recall install probe
Expected: the nonce a6b603b2 comes back.
If it does not, persistence is unverified — report that, do not claim success.
```

### What each check proves

| Check | Proves |
|---|---|
| `manifest` | The store exists, is readable, and declares its version |
| `mode` | Which write path is active (`write`/`packet`/`local`) and which L0 (`kb`/`kb-read`/`paste`) |
| `layout` | Every expected directory is present |
| `records` | Every record parses and all seven invariants hold |
| `digest` | The digest exists and is not stale |
| `encryption` | An unencrypted store cannot claim to be encrypted |
| `sync` | Git state, if configured |
| `secret-scan` | No credentials are sitting in the store |
| `local persistence` | A probe was written and compiled into the digest |
| `indus round-trip` | **Always a warning** — it cannot be checked without Indus |

The probe record is deleted and rewritten on each run, so repeated validation does not
create a growing pile of contradictory probe records. (It did, until the test caught
it.)

### The honest gap

The last line is the one that matters. Everything above it runs on your disk. Whether
a **brand-new Indus chat** can read the digest depends on the Knowledge Base and the
skill, neither of which this tool can reach.

So the validator says `WARN`, prints the nonce, and tells you exactly what to send.
It will never report success for the round trip, because it has no way to observe it.

## Bugs the tests caught

Every one of these was found by running code, not by reading it. Listed because the
pattern is more useful than the fixes.

| Bug | Consequence if shipped |
|---|---|
| Search scored ≥0.5 from scope/recency/importance alone | Unrelated queries returned noise; "no match" was unsayable |
| Secret records rendered in the digest | The one thing the sensitivity flag exists to prevent |
| History sorted by second-resolution timestamp | Versions written in the same second reordered arbitrarily |
| `the` in the Hinglish marker list | Any English sentence with "the" + one marker word became Hinglish |
| Audit written after commit | Every store permanently dirty; `pull` then refused to run |
| `ci` substring-matched inside "concise" | A verbosity preference filed under deployment |
| Personal facts inherited project scope | A preference about you became a fact about billing-api |
| Probe records accumulated on each validation | Running the validator twice created a pending conflict |
| Git identity only set on fresh init | Cloned stores could not commit |
| Fresh store failed its own digest check | Every new install reported a failure |

Ten bugs, all caught before delivery, all with a regression test now.

## What remains unverified

Stated plainly, because the alternative is a README that lies.

| Unverified | Why | What would settle it |
|---|---|---|
| Indus reads the Knowledge Base in a new chat | No access to a live workspace | Send `mem: recall install probe` in a new chat |
| The GitHub connector can write | Undocumented for file-level operations | `INSTALL.md` step 2, check P3 |
| Skills auto-invoke in plain chat | Not documented as guaranteed | Preflight P6 plus a live test |
| Real-world retrieval accuracy | Benchmark uses 36 records, self-authored queries | A larger set with independently written queries |
| Encryption | Not implemented; `secret` records are flagged, not encrypted | Phase 8, or `git-crypt` applied to the store |

## Reproducing all of it

```bash
cd indus-memory
python -m unittest discover -s tests -v        # 233 tests
python -m indus_memory.benchmark -v            # retrieval numbers
indus-memory init /tmp/store                   # fresh store
indus-memory validate-install /tmp/store       # the report above
```

## Files

| File | Purpose |
|---|---|
| `indus_memory/validate.py` | The validator and its report |
| `docs/PHASE-3-ENGINE.md` | Benchmark method and honest caveats |
| `docs/CAPABILITY-FALLBACKS.md` | What happens when an Indus capability is missing |
