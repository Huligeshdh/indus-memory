# Indus compatibility

What Indus supports, what it does not, and what this project does about each gap.
Based on public Sarvam documentation read on **2026-12-06**. Nothing here was tested
inside a live Indus workspace, so every claim is marked with its evidence strength.

**Strength key:** **Verified** — documented in public docs · **Unverified** — plausible
but undocumented, must be tested · **Absent** — no documented path exists.

## The platform in one table

| Primitive | What it is | Memory relevance |
|---|---|---|
| Chat | Ad-hoc tasks; file/image attachments; session-scoped context | No cross-session history |
| Agents | Reusable workers with instructions, connectors, skills, knowledge | The reliable host for memory |
| Skills | Written know-how, personal or workspace-shared | Our delivery vehicle |
| Connectors | 100+ OAuth integrations, read and act | GitHub = our store |
| Knowledge Bases | Uploaded documents, searched and cited by agents | Our always-on digest |
| Scheduled Tasks | Cron-style recurring runs | Consolidation |

## The eight questions

| # | Capability | Status | What we do |
|---|---|---|---|
| 1 | Install a skill from a GitHub repo | **Unverified** — no documented URL/import flow | Agent reads the repo, then creates the skill from `SKILL.md` |
| 2 | Read repository files | **Verified** with the GitHub connector | Source of truth for skill and store |
| 3 | Execute installation instructions | **Unverified** — no shell, no runtime | `INSTALL.md` is written as agent-executable steps, not shell commands |
| 4 | Persistent local file storage | **Absent** — no agent filesystem documented | Durable state lives in a private git repo |
| 5 | Access previous conversation history | **Absent** — "every session keeps context" | Forward-only capture; stated everywhere |
| 6 | Automatic skill invocation | **Unverified** — no documented guarantee in ad-hoc chat | `mem:` commands are the primary interface; a dedicated agent is the reliable path |
| 7 | Read and update memory files across sessions | **Verified** read · **Unverified** write | Store in a private repo; `packet` mode if write fails |
| 8 | Call external APIs when authorised | **Verified** via connectors only | No third-party services needed |

## What this means for the promise

The honest promise of Indus Memory is:

> From the moment you install it, Indus can remember what you tell it to remember,
> across separate chats, in a store you own and can audit.

Not:

> ~~Indus will remember everything you have ever discussed.~~

The second would require capabilities the platform does not document. A project that
promised it would fail on the first session and lose the user's trust permanently.

## Why the architecture follows from these gaps

| Gap | Architectural response |
|---|---|
| No history access | Explicit capture (`mem: save`, `mem: wrap`, "remember this") |
| No code execution | The skill is procedure; the engine (Phase 3) runs outside Indus |
| No agent filesystem | Private git repo via connector; `packet` mode when write is unavailable |
| Read-only Knowledge Base | Two-artefact split: digest (L0) derived from store (L1) |
| Unverified auto-invocation | Every operation reachable by `mem:` command; Memory Keeper agent as the reliable path |

## One caveat about a possible API

An **undocumented** `sarvam-agents-client` package exists on PyPI (author listed as
Sarvam AI, MIT, released through December 2026) claiming the ability to configure
skills, knowledge bases and connectors from code with a service token.

It is not in public documentation. Its token issuance is not described. It may be
enterprise-only and may change without notice.

**Position:** experimental, opt-in, never a dependency, never the default install
path. If it turns out to work reliably, it becomes a convenience layer for the install
— not the foundation.

## If you are verifying this yourself

Run `PHASE-0-VERIFICATION-KIT.md` from the project history (or reproduce its eight
tests). The three decisive ones:

1. **Persistence** — put a nonce in a Knowledge Base, read it in a brand-new chat.
2. **GitHub write** — create a file in a private repo via the connector, read it back.
3. **Skill invocation** — does a skill fire in plain chat, or only when attached to an
   agent?

Report the results back and the install mode gets set accordingly. Every result is
acceptable; only a wrong assumption is not.

## Product availability

Indus Cowork is not generally available — access is by request through Sarvam. This is
a prerequisite, not something the project can engineer around. The manual install path
(`INSTALL.md` → Path B) works with fewer capabilities but still needs Skills access.

## Documentation sources

- Indus Cowork overview — https://docs.sarvam.ai/cowork/overview
- Quickstart — https://docs.sarvam.ai/cowork/quickstart
- Chat — https://docs.sarvam.ai/cowork/build/chat
- Agents — https://docs.sarvam.ai/cowork/build/creating-an-agent
- Connectors — https://docs.sarvam.ai/cowork/build/connectors
- Skills — https://docs.sarvam.ai/cowork/build/skills
- Knowledge Bases — https://docs.sarvam.ai/cowork/build/knowledge-bases
- Scheduled Tasks — https://docs.sarvam.ai/cowork/build/scheduled-tasks
- Product page — https://www.sarvam.ai/indus-cowork
- Plans — https://www.sarvam.ai/indus-cowork/plans
