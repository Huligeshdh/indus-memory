# Install prompt — copy this into Indus

Copy everything in the box below and paste it into Indus (Cowork → Chat, or a new
Agent). Replace the two placeholders first.

```
Install Indus Memory from this repository:
https://github.com/<YOUR-USERNAME>/indus-memory

Store repo to create: <YOUR-USERNAME>/indus-memory-store  (private)

Follow INSTALL.md in that repository exactly, in order. Rules for this install:

1. Run the capability preflight in step 2 BEFORE changing anything, and show me
   the result table. Do not skip a row and do not mark anything as working that
   you have not actually tested in this session.
2. Do not delete, overwrite or modify any existing repo, skill, agent or knowledge
   base. Create new ones only. If a name is taken, ask me for a new one.
3. Do not ask me for passwords, API keys or tokens at any point.
4. After each step, tell me in one line what you did and whether it worked.
5. At the end, run the persistence self-test in step 8 and report the result
   honestly. If it fails, say which layer failed and what the fallback is.
   Do not report success unless the test actually returned the nonce.
6. If a capability is unavailable, follow the fallback in docs/CAPABILITY-FALLBACKS.md
   and tell me which mode I am in (write / packet / local).
7. When you are done, print the four lines I need: install mode, trigger phrase,
   store repo URL, and what is unsupported on my account.
```

## Before you paste

1. **Fork or push this repo to your own GitHub account**, and put your username in
   the URL above. Indus needs to read it; a private repo is fine if the GitHub
   connector can see it.
2. **Authorise the GitHub connector** in Indus: Connectors → GitHub → OAuth.
   Grant access to the repos above. Read is required; write is what enables
   `write` mode.
3. **Know what you are approving.** The installer will:
   - read files from this repo
   - create one new **private** repo for your memory store
   - create one **Skill** in your workspace
   - create or update one **Knowledge Base** entry
   - write a probe record and read it back

   It will not touch anything else.

## If you would rather not use the agent-driven install

Use the manual path in `INSTALL.md` → *Path B*. It needs no connector write access:
you download the skill bundle, upload it in the Skills UI, and paste the digest
into a Knowledge Base yourself.

## After install — the three commands you actually need

```
mem: save       → remember what we just discussed
mem: recall X   → what do you know about X
mem: wrap       → end the session cleanly
```

Plus `mem: status` to check the install is still healthy.
