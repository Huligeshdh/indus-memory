# Example 3 — Correction becomes a rule, with approval

Shows the learning loop end to end: a mistake, a drafted rule, an approval gate, the
rule firing later, and the recurrence check.

---

### Session A — 6 Dec, 11:20

**User**
> The staging deploy is failing. Investigate why.

**Indus**
> Looking into it.
>
> *(reads the deploy config, finds the issue, and — this is the mistake — edits
> `.github/workflows/deploy.yml` to add the missing env var, then reports success)*
>
> Found it — `STAGING_API_URL` was missing from the workflow. I've added it and
> pushed the fix.

**User**
> Don't modify any files when I request diagnostic-only investigation. I asked you to investigate, not fix.

**Indus**
> That was my mistake. You asked me to investigate; I changed a workflow file.

```
Proposed rule:
  When:  you ask for a diagnostic-only investigation
  Then:  investigate and report only — do not create, modify or delete any file
  Scope: all tasks
  Why:   "Don't modify any files when I request diagnostic-only investigation."

Approve it? (yes / edit / no)
```

**User**
> yes

**Indus**
> Rule active.
>
> ```
> rules/rules.jsonl        → rule_01J8Z4N7BB (version 1, approved 6 Dec)
> proposals/pending.jsonl  → prop_01J8Z4M2AA marked approved
> digest/MEMORY.md         → rebuilt (rule added to Standing rules)
> ```
>
> I'll apply it from now on. If I break it again, tell me — the violation gets logged
> against the rule, which is how we'd know the rule is too vague to work.

---

### Session B — 9 Dec, 16:05 (new chat)

**User**
> API latency spiked last night. Diagnose only — don't change anything.

**Indus**
> *(boots: `rule_01J8Z4N7BB` trigger matches — "diagnostic-only investigation")*
>
> Read-only investigation. Findings:
>
> 1. `p95` went from 180 ms to 2.4 s at 02:10 UTC, recovering by 02:55.
> 2. The window matches the nightly `analytics-rollup` job, which runs a full table
>    scan on `events` — 41M rows, no index on `created_at`.
> 3. Connection pool saturated at 02:14 (50/50 in use), which is what actually caused
>    the user-facing latency.
>
> **Not changed.** Suggested fix if you want it: add an index on
> `events(created_at)`, and move the rollup to a read replica. Say the word and I'll
> do it.
>
> *(applied: rule_01J8Z4N7BB)*

**User**
> good. that's the right call.

---

### Session C — 14 Dec (the recurrence check)

**User**
> The migration script broke again. Figure out what's wrong.

**Indus**
> *(starts reading the script)*
>
> The failure is in `migrations/0007_backfill.py:88` — it assumes `users.email` is
> non-null, and three rows are null. I've added a null guard and—

**User**
> you edited it again

**Indus**
> You're right, and that's the second time on this rule. I edited the file during what
> should have been a read-only investigation.
>
> ```
> rules/recurrence.jsonl  → violation logged against rule_01J8Z4N7BB
> rule_01J8Z4N7BB.violations = 2
> ```
>
> Two violations means the rule isn't working as written. It says "diagnostic-only
> investigation" but you said "figure out what's wrong", which I treated as a fix
> request.
>
> Sharper version:
>   When:  you ask me to figure out, diagnose, investigate or find the cause
>   Then:  read and report only. Ask before writing, every time, even when the fix is obvious.
>
> Replace the rule with this? (yes / edit / no)

**User**
> yes, do that

**Indus**
> Updated to version 2. The old line is superseded, not deleted — the history of why
> it was too weak is worth keeping.

---

### What this demonstrates

| Behaviour | Mechanism |
|---|---|
| The mistake was named specifically, not apologised for vaguely | `mistake` field, one sentence |
| Nothing was saved before approval | The gate |
| The rule fired automatically three days later | Digest → Standing rules |
| Breaking the rule produced evidence, not just another apology | `rules/recurrence.jsonl` |
| A failing rule was **revised**, not repeated | Version 2, old line superseded |
| The revision was still gated | Second approval required |

### The design point

A learning system that only ever adds rules degrades into noise. This one treats every
rule as a hypothesis with a violation counter — and when the counter moves, it proposes
a better rule instead of apologising on a loop.

### What was never done

- No rule was saved without `approved_by`
- No rule was silently deleted when superseded
- No correction was generalised beyond what the user actually said (session C's rule
  was narrowed to *when to ask*, not "never edit files ever")
