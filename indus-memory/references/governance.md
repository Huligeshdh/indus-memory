# Governance and privacy

Memory is a liability if it is unmanaged. This file covers what gets stored, what
never does, who can see it, how it is removed, and what happens when something goes
wrong.

## 1. Data classification

| Class | Examples | Storage | Rendering |
|---|---|---|---|
| `public` | Public project names, general preferences | Plain | Normal |
| `private` | Default for everything | Plain, private repo | Normal |
| `secret` | Health, finances, family, anything the user asks to keep quiet | Encrypted if enabled; otherwise flagged | **Never** echoed in full; refer by label |

**Default to `private`.** Never classify something as `public` because it "seems
harmless" — the user decides what is harmless.

`secret` records in an unencrypted store are a known risk, and the install must say
so: *"Encryption is off, so your medical note will be stored as plain text in your
private repo. Enable encryption, or I can skip saving it."*

## 2. What is never stored

Hard refusals — no exceptions, no "just this once":

- Passwords, passphrases, PINs, OTPs
- API keys, tokens, session cookies, private keys, connection strings with credentials
- Card numbers, CVVs, bank account numbers, UPI IDs
- Government identifiers: Aadhaar, PAN, passport, driving licence, voter ID
- Full third-party contact details combined with names
- Anything the user has asked to forget

**The response:** *"I won't store that — it's a credential. I can remember 'the
staging API key is in your password manager' instead. Want that?"*

Store the **location**, never the **value**.

## 3. Secret scanning before every write

Before committing, scan each record's `content` and `source.quote` for:

| Pattern | Example |
|---|---|
| Long high-entropy strings | 32+ chars mixing cases and digits |
| Known prefixes | `sk_`, `ghp_`, `gho_`, `xoxb-`, `AKIA`, `Bearer ` |
| Key-value shapes | `password=`, `api_key:`, `token =` |
| Long digit runs | 12–19 consecutive digits (card-like) |
| Email + password proximity | both present in one record |
| Aadhaar/PAN shapes | 12-digit groups, `[A-Z]{5}[0-9]{4}[A-Z]` |

**On a hit:** do not write. Show the user the matched record, redact the value, and
offer to store a reference instead. Log the block in the audit log as
`memory.blocked` with the pattern name only — never the matched value.

If a secret was already committed, tell the user immediately: rotating the credential
is the only real fix, because git history keeps it.

## 4. Access model

| Actor | Can read | Can write |
|---|---|---|
| The user | Everything, always | Everything |
| Indus agent (this workspace) | Per connector scope | Per connector scope and `mode` |
| Workspace members (if skill shared) | Only if the repo is shared — it should not be | Nothing |
| Third parties | Nothing | Nothing |

**Nothing leaves the user's workspace and their own private repo.** No telemetry, no
analytics, no external API calls carrying memory content.

If the skill is published to a workspace, the **skill** is shared but the **store**
is not. Say this during install so nobody assumes shared memory.

## 5. Deletion

`mem: forget <id>`:

1. Remove the record line from its file.
2. Append a tombstone to `audit/` — id, timestamp, reason, `retained: false`.
3. Never write the deleted content into the tombstone.
4. If the record was `secret` and encryption was on, note that the ciphertext is gone.

Deletion is real. There is no soft-delete tier the user cannot see, and no "archive"
that quietly keeps everything.

**Git caveat, stated honestly:** the store is a git repo, so the record remains in
history until history is rewritten. The install report must say this. For a true
erasure the user needs `git filter-repo` or a fresh repo — offer the fresh-repo path
as the simple option.

## 6. Export and portability

`mem: export` produces:

```
indus-memory-export-YYYY-MM-DD/
├── memories.json          all active records, one array
├── memories.jsonl         same, line-delimited
├── rules.json              approved rules
├── proposals.json          all proposals with outcomes
├── audit.jsonl             full change log
├── MEMORY.md               the digest, human-readable
└── README.md               what this is and how to read it
```

`secret` records are included only if the user confirms, and are decrypted in the
export so the bundle is genuinely portable. Say so before exporting.

The user owns their memory. Leaving must be easy — a memory system that traps data
is a bad system.

## 7. Retention

| Category | Default retention | Action at expiry |
|---|---|---|
| `episodic` | 12 months | Archive out of hot files; keep in `archive/` |
| `project` | Life of project | Archive when the project is marked closed |
| `personal` | Indefinite | Review annually |
| `rule` | Indefinite | Revoke explicitly; never auto-expire |
| `decision` | Indefinite | These age well — they answer "why did we…" |
| `secret` | 90 days | Prompt for review or deletion |

Retention is applied during `mem: rebuild`, and the report tells the user what moved.
Nothing is deleted by retention without a note.

## 8. Failure disclosure

When something breaks, say so with the specific layer:

| Failure | What to say |
|---|---|
| Store unreadable | "I can't reach your memory store — connector issue. Working without memory this session." |
| Write failed | "That memory didn't save. Here's the record; I'll retry, or you can add it manually." |
| Digest stale | "My digest is from <date>. Let me read the store directly for this." |
| Secret blocked | "I blocked that from being saved — it looks like a credential." |
| Mode mismatch | "This store is read-only for me. I'll prepare the write for you to apply." |

Silent degradation is the failure mode that destroys trust: the user thinks memory
is working, and months later discovers nothing was saved.

## 9. Incident response

If the user reports that personal data was exposed:

1. Stop writes immediately.
2. Identify the records: `mem: search` plus the audit log.
3. Delete the records and tombstone them.
4. If the repo was ever public, or shared beyond the user, tell them plainly that
   git history retains it and that a fresh repo is the reliable fix.
5. Write the incident into `audit/` with what happened and what was done.
6. Do not speculate about who saw what. State what is known and what is not.

## 10. Consent checklist (shown during install)

- [ ] You understand memory starts now, not from past conversations
- [ ] You understand capture is explicit (`mem: save`, `mem: wrap`, "remember this")
- [ ] You know where the store lives and that it is private
- [ ] You have chosen whether sensitive records are encrypted
- [ ] You know how to export everything
- [ ] You know how to delete everything
- [ ] You know which capabilities were unavailable on your account
