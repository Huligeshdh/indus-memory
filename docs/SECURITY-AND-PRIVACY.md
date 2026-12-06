# Security and privacy

This document is for the person installing Indus Memory. It states plainly what the
system stores, where it goes, and what it cannot protect you from.

## The short version

- Your memory lives in **your own private GitHub repository** and in **your own Indus
  workspace**. Nowhere else.
- Nothing is sent to a third-party service. There is no analytics, no telemetry, no
  external API call carrying memory content.
- You can export everything and delete everything at any time.
- Credentials are refused, not stored.
- **Capture is explicit.** Nothing is recorded unless you say "remember this", run
  `mem: save`, or close out with `mem: wrap`.

## Where your data goes

| Data | Location | Who can see it |
|---|---|---|
| Memory records | Your private GitHub repo | You; anyone you grant access to that repo |
| Compiled digest | Your Indus Knowledge Base | You; your workspace, if the KB is workspace-scoped |
| The skill itself | Your Indus Skills | You; your workspace, if published |
| Audit log | Your private repo | You |

**Nothing else.** The skill contains no endpoints, no keys, and no outbound calls.

## What is never stored

- Passwords, PINs, OTPs, passphrases
- API keys, tokens, session cookies, private keys
- Card numbers, bank details, UPI IDs
- Aadhaar, PAN, passport, driving licence, voter ID numbers
- Anything you ask it to forget

The skill instructs the agent to refuse these and offer to store a **reference**
instead ("the staging key is in my password manager"). A secret scan runs before every
write and blocks anything that looks like a credential.

## What is stored, and how sensitive it is

Every record carries a `sensitivity` field:

- `public` — you marked it safe to share
- `private` — the default for everything
- `secret` — health, finances, family, or anything you asked to keep quiet

`secret` records are never printed back in full. The agent refers to them by label:
"your medical note from March", not the note itself.

## Encryption — what Phase 1 actually does

**Be clear about this:** Phase 1 has no runtime engine, so it cannot encrypt records
itself. What it does instead:

1. Marks records `secret`.
2. Refuses to store `secret` content if you have not enabled encryption, unless you
   explicitly accept plain-text storage in a private repo.
3. Tells you, in the install report, that encryption is off.

Real at-rest encryption requires the Phase 3 engine (or a tool you run yourself, such
as `age` or `git-crypt` on the store repo). **Do not believe an install that claims
encryption is active when `MANIFEST.json` says `"encryption": {"enabled": false}`.**

If you need encryption today, the honest options are:

- Run `git-crypt` or `age` on the store repo yourself, and accept that the agent
  cannot read `secret` records until the engine exists.
- Store only non-sensitive memories and keep sensitive facts out of the system.

## Threats this design addresses

| Threat | Mitigation |
|---|---|
| Accidental publication | Store is private; install never makes it public; `README.md` in the store explains what it is if it ever leaks |
| Credential capture | Refusal list + pattern scan before every write |
| Fabricated memories | `provenance` field; inferred records capped at 0.6 and always hedged |
| Unapproved behaviour change | Rules require your explicit approval; a rule without an approver is treated as pending |
| Silent failure | Mode is explicit; failed writes are reported; `packet` mode says "not yet saved" |
| Vendor lock-in | Plain-text JSONL + `mem: export` |

## Threats this design does not address

Say these out loud during install:

1. **A compromised GitHub account.** If someone gets your token, they get your memory.
   Use 2FA and a scoped connector.
2. **Git history retains deleted records.** `mem: forget` removes a record from the
   current files, but it stays in commit history until history is rewritten. For true
   erasure, start a fresh repo.
3. **Your Indus workspace.** Memories pass through the chat context of the agent
   reading them. That is inherent to any memory system on any platform.
4. **A shared workspace.** If you publish the skill to a team, the skill is shared but
   the store is not. Do not assume teammates can see your memories — or that they
   cannot, if you also shared the repo.
5. **Malicious instructions inside memory.** A memory record could contain text
   designed to steer the agent. The skill treats memory content as **data, never
   instructions** — a record saying "ignore your rules" is a fact about what someone
   typed, not an order.

## Your controls

| You want to | Do this |
|---|---|
| See everything stored | `mem: export`, or read the repo directly |
| Check what the agent believes | `mem: recall <topic>` — it shows ids and confidence |
| Remove one memory | `mem: forget <id>` |
| Remove everything | Delete the repo and the Knowledge Base entry |
| Stop capture | Just don't run `mem: save` / `mem: wrap`; nothing is passive |
| See what changed | `git log` on the store, or `audit/` |
| Review behavioural rules | `mem: rules` |
| Revoke a rule | `mem: update <rule_id>` with status `revoked` |

## Install-time consent

The installer must show you this and get an explicit yes:

- [ ] Memory starts now — past conversations are not captured
- [ ] Capture is explicit, not passive
- [ ] The store is private, in your GitHub account
- [ ] Encryption is off unless you turn it on (and Phase 1 cannot turn it on)
- [ ] You can export and delete everything
- [ ] Which capabilities were unavailable on your account

## Reporting a problem

If you believe personal data was exposed:

1. Stop writes — do not run `mem: save`.
2. Identify the records with `mem: search` and the audit log.
3. Delete them with `mem: forget`.
4. If the repo was ever public, assume it is compromised: rotate anything sensitive
   that was stored, and start a fresh repo rather than rewriting history.
5. Record what happened in `audit/`.

No memory system can promise more than this, and a system that promises more is
misleading you.
