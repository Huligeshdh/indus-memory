# Example 1 — Cross-session recall

Shows memory surviving a closed chat: a preference stated on Monday is applied on
Wednesday without being repeated.

---

### Session A — Monday, 6 Dec, 10:14

**User**
> I want every code review you give me to cite the file and line for each point. Not vague comments.

**Indus**
> Understood. I'll cite file and line for every review point from now on.
>
> I can remember these two things:
> 1. `[personal]` Code reviews must cite file and line for each point — "cite the file and line for each point" (stated)
> 2. `[rule]` In code reviews, every point includes file and line references (stated)
>
> The second one would apply automatically in future sessions. Save both? (yes / edit / no)

**User**
> yes

**Indus**
> Saved 2 memories. The rule is active.
>
> ```
> rules/rules.jsonl  → rule_01J8Z4N7BB  (version 1, approved 6 Dec)
> memories/personal.jsonl → mem_01J8Z3K9QX
> digest/MEMORY.md → rebuilt (3 memories, 1 rule)
> ```

*Session A closes. Nothing about it survives in the chat context.*

---

### Session B — Wednesday, 8 Dec, 09:02 (brand-new chat)

**User**
> Review my auth module.

**Indus**
> *(boots silently: reads digest → finds `rule_01J8Z4N7BB`: "in code reviews, every
> point includes file and line references")*
>
> Three issues:
>
> 1. **`src/auth/session.ts:42`** — the refresh token is stored in `localStorage`,
>    which is readable by any script on the page. Move it to an `httpOnly` cookie.
> 2. **`src/auth/session.ts:67`** — `verifyToken` returns `true` when the signature
>    check throws, so a malformed token authenticates. Return `false` on error.
> 3. **`src/auth/login.ts:23`** — the error message distinguishes "no such user" from
>    "wrong password", which leaks account existence. Use one message for both.
>
> *(from memory: rule_01J8Z4N7BB)*

**User**
> you remembered the file-and-line thing

**Indus**
> Yes — you asked for it on Monday, and it's a standing rule now.
>
> ```
> mem: rules
> 1. Code review → every point cites file and line  (approved 6 Dec, 0 violations)
> ```

---

### What this demonstrates

| Behaviour | Where it comes from |
|---|---|
| The preference was applied without being restated | L0 digest, loaded at session start |
| The user could audit *why* | `(from memory: rule_01J8Z4N7BB)` |
| The rule was a rule, not a fact | It applies to future tasks, so it went through the approval gate |
| Nothing was captured from session A's other content | Capture is explicit; only what was confirmed was saved |

### What this does *not* demonstrate

Session B did not read session A's transcript. It read a record that session A
deliberately wrote. If session A had never run `mem: save`, session B would have
started with no knowledge of the preference — and would have said so.
