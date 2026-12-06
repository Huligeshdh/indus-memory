# Capability fallbacks

Indus does not document every capability this project would like to use. Rather than
assume, the install **tests** each one and picks a mode. This file is the contract
between "what Indus can do" and "what the install does about it".

Read this before installing, and read it again if something stops working.

## The three unknowns that matter

Three capabilities decide the shape of the whole install. All three are unproven on
the public documentation as of December 2026.

| Unknown | Why it matters | Where it is tested |
|---|---|---|
| **Can a Knowledge Base be read in a brand-new chat?** | This is the always-on memory layer. Without it, memory must be fetched on demand every session. | `INSTALL.md` step 8 (persistence self-test) |
| **Can the GitHub connector write?** | Determines whether memory is written by the agent or handed to the user as a packet. | `INSTALL.md` step 2, check P3 |
| **Does a skill fire automatically in plain chat?** | Determines whether the user must type `mem:` or the system just works. | Preflight P6 plus a live test |

The install does not guess. It tests, records, and reports.

## Fallback matrix

### GitHub connector

| Outcome | Mode | What changes | What the user experiences |
|---|---|---|---|
| Read + write | `write` | Nothing — full design | Memory saves itself; commits appear in the repo |
| Read only | `packet` | Agent emits write packets | Agent shows a block to paste or `git apply`; memory is saved after the user applies it |
| No connector | `local` | No repo | Digest only; persistence is manual; `mem: export` gives a portable file |

**Packet mode detail.** The agent produces:

```
FILE: memories/project/billing.jsonl
{"id":"mem_01J8...", ...}

Commit message: memory: add billing stack decision (1 record)
```

Rules: one file per block, exact paths, valid JSONL, ≤ 10 records, and the agent must
say **"not yet saved"** until the user confirms they applied it. Reporting success for
an unapplied packet is a lie the user will discover weeks later.

### Knowledge Base

| Outcome | L0 mode | What changes | Cost to the user |
|---|---|---|---|
| Create + upload + read | `kb` | Nothing — full design | None |
| Create, user uploads | `kb-read` | Install hands over `MEMORY.md` | One manual upload per rebuild |
| Unavailable | `paste` | `mem: boot` prints the digest | Paste ~500 words at session start |

**`paste` mode detail.** `mem: boot` outputs a fenced block sized for a chat message
(≤ 800 tokens): standing rules, active project, top preferences. The user pastes it
into the new chat as the first message. It is clumsy but it works with zero
capabilities beyond a chat box, and it proves the concept before infrastructure exists.

### Skill invocation

| Outcome | Trigger | What the user experiences |
|---|---|---|
| Fires in plain chat | Automatic | Memory just works |
| Fires only when attached to an agent | Agent-scoped | Use the **Memory Keeper** agent for anything needing memory |
| Fires only when named | Manual | Prefix with `mem:` or say "use the indus-memory skill" |

The install creates the Memory Keeper agent regardless, because it is the reliable
path and costs nothing to have.

**Design consequence:** every memory operation is reachable through a `mem:` command.
The commands are not a fallback bolted on later — they are the primary interface, and
automatic behaviour is the optimisation on top.

### Conversation history

| Outcome | Design |
|---|---|
| No history access (documented, expected) | Capture is forward-only and explicit |
| History access exists (surprise) | Optional backfill becomes possible; it is not in Phase 1 |

Do not build for the second case. If it turns out to be true, it is a bonus, and it
changes the roadmap rather than the architecture.

### Scheduled tasks

| Outcome | Consolidation |
|---|---|
| Available | Nightly `mem: rebuild` — dedupe, decay, digest refresh |
| Unavailable | Manual `mem: rebuild` when the user wants it; `mem: status` warns when the store is stale |

## Capability report template

The install prints this, filled in with what was actually observed:

```
CAPABILITY REPORT
  repo read .............. yes
  repo write ............. no        → packet mode
  knowledge base ......... yes
  kb upload .............. no        → kb-read L0
  skill creation ......... yes
  skill auto-invoke ...... unknown   → use Memory Keeper agent
  scheduled tasks ........ no        → manual rebuild
  conversation history ... no        → forward-only capture

MODE: packet
L0:   kb-read
```

## Principles

1. **Test, don't assume.** A capability marked "probably available" is a capability
   that will fail in front of the user.
2. **Degrade, don't break.** Every layer has a fallback that keeps memory working at
   reduced convenience.
3. **Say which mode you are in.** The user must know whether their memory is saving
   itself or waiting for them to paste something.
4. **Never report success for an unverified capability.** "Unverified" is an honest
   status; "working" is a claim that needs evidence.

## When Indus changes

Indus Cowork is not generally available and its surface will change. When it does:

1. Re-run `INSTALL.md` step 2 (preflight) — it is cheap and non-destructive.
2. Compare against this file.
3. If a previously-failing capability now works, the install can upgrade its mode:
   `packet` → `write`, `paste` → `kb`. The upgrade is one `MANIFEST.json` edit plus a
   re-test.
4. Record what changed in `CHANGELOG.md` so other users benefit.

Upgrading mode is safe. Downgrading is too — the store format does not change, only
who applies the writes.
