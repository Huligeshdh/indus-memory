# Phase 6 — GitHub sync

The store is a git repository. GitHub is where it is backed up, not where it lives.

```bash
indus-memory sync-init ~/.indus-memory --remote git@github.com:you/indus-memory-store.git
indus-memory sync-status ~/.indus-memory
indus-memory sync-push ~/.indus-memory -m "memory: weekly sync"
indus-memory sync-pull ~/.indus-memory
```

```
branch main · clean · ahead 0, behind 0
```

## Why git and not the GitHub API

Three reasons, in order of importance:

1. **It is the only durable store an Indus agent can write to.** The connector surface
   exposes GitHub; there is no filesystem.
2. **Version history, diffs and rollback come free.** A memory store without history
   cannot answer "why do you think that" six months later.
3. **The remote is swappable.** GitHub, a self-hosted server, or a bare repo on a USB
   stick all work, because the transport is plain git.

No API keys, no tokens in config, no HTTP client. If `git push` works in your
terminal, it works here.

## Local-first, literally

```bash
indus-memory add ~/.indus-memory ...     # no network
indus-memory search ~/.indus-memory ...  # no network
indus-memory rebuild ~/.indus-memory     # no network
indus-memory sync-push ~/.indus-memory   # network, only when you ask
```

Every read and write hits local disk. Sync is a separate, explicit command. This is
what "GitHub should not be required for every memory operation" means in practice.

## The pre-push secret scan

```bash
indus-memory sync-push ~/.indus-memory
```

```
error: push blocked: credential-like content found in 1 record(s): mem_9F3A1C7B2D (github_token). Delete or rewrite those records, then push again.
```

The scan runs before the commit is pushed, and it is not advisory. A credential that
reaches a git remote is compromised: history keeps it, forks copy it, and rotating the
credential is the only real fix. Blocking is cheaper than cleaning up.

Patterns checked: OpenAI-style keys, GitHub tokens, Slack tokens, AWS keys, bearer
headers, private key blocks, `password=` / `api_key=` assignments, card-number shapes,
Aadhaar-like and PAN-like identifiers, and high-entropy mixed-case strings.

## Conflicts: keep both sides

Two devices add memories at the same time. Both append to
`memories/personal.jsonl`. Git reports a conflict.

```
<<<<<<< HEAD
{"id":"mem_AAA", "content":"Prefers tables over prose.", ...}
=======
{"id":"mem_BBB", "content":"Uses Neovim rather than VS Code.", ...}
>>>>>>> origin/main
```

`sync-pull` resolves it by **union**:

```bash
indus-memory sync-pull ~/.indus-memory
# Merged with conflicts resolved by keeping both sides: memories/personal.jsonl
```

Result: both records survive. This is safe because the store is append-only JSONL —
two appends to different lines are not a real conflict, only a textual one. Resolving
it by discarding a side would lose a memory to make a merge succeed, which is the
wrong trade every time.

Rules for the resolver:

- Conflict markers are removed.
- Lines are de-duplicated exactly.
- A line that does not parse as JSON is dropped, because writing a corrupt record is
  worse than losing a fragment of one.
- **Any non-JSONL conflict aborts the merge** and leaves the repository exactly as it
  was. `MANIFEST.json` or `project.json` conflicts are resolved by a human, not by
  guesswork.

## Safety rules

| Rule | Why |
|---|---|
| Refuses to pull with uncommitted changes | A half-written store merged into another is how data disappears |
| Refuses to push without a remote | A silent local commit looks like a successful backup |
| Aborts the merge on non-JSONL conflicts | Guessing at structured files corrupts them |
| Never force-pushes | Rewriting shared history destroys other devices' memory |
| Audit entries are written before the commit | Otherwise the tree is permanently dirty and `pull` refuses to run |

That last one was a real bug found by the test suite: auditing after committing left
every store one line dirty, and `pull` then refused because the tree was never clean.
The fix is a one-line reorder, and the comment in `sync.py` records why.

## First-time setup

```bash
# 1. Create an empty PRIVATE repo on GitHub (no README, no .gitignore)
# 2. Point the store at it
indus-memory sync-init ~/.indus-memory --remote git@github.com:you/indus-memory-store.git
indus-memory sync-push ~/.indus-memory -m "init: memory store"

# On another machine
indus-memory sync-clone git@github.com:you/indus-memory-store.git ~/.indus-memory
```

**The store must be private.** `sync-init` writes a `.gitignore` that excludes
`export/` and `*.zip`, but it cannot make a public repository private. Check that
before the first push.

## Failure modes

| Symptom | Meaning | Fix |
|---|---|---|
| `git is not installed` | No `git` on PATH | Install git, or stay in local-only mode |
| `no 'origin' remote configured` | `sync-init` without `--remote` | `sync-init --remote <url>` |
| `working tree has uncommitted changes` | Local edits before a pull | Commit or discard, then pull |
| `merge aborted: conflicting files are not JSONL` | Structured file changed on both sides | Resolve by hand, then commit |
| `push failed: ...` | Network, auth, or non-fast-forward | `sync-pull` first, then push |

## Files

| File | Purpose |
|---|---|
| `indus_memory/sync.py` | init, status, push, pull, clone, union resolver, secret scan |
| `tests/test_sync.py` | 13 tests against a real local bare repository |
