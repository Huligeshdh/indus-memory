# Example 2 — Project continuity

Shows a project resumed three weeks later from its recorded state, including a
decision whose rejected alternative matters.

---

### Session A — 12 Nov

**User**
> We're building a payments service. Python, FastAPI. Start the project memory.

**Indus**
> Project created: `payments-service`.
>
> ```
> projects/payments-service/project.json
> memories/project/payments-service.jsonl  (empty)
> ```
>
> I'll keep architecture, decisions and open issues here. Say `mem: wrap` at the end
> of a working session and I'll update it.

**User**
> We need idempotency on the charge endpoint. Should I use Redis or just a Postgres table?

**Indus**
> A Postgres table is the better default here: your charge volume is low, you already
> run Postgres, and a unique constraint gives you idempotency atomically without a
> second system to keep available. Redis is worth it when you need sub-millisecond
> dedupe at high volume, or a short TTL window.
>
> Concretely: `idempotency_keys(key text primary key, response jsonb, created_at timestamptz)`,
> insert-and-conflict on the key, return the stored response on conflict.

**User**
> Postgres it is. Let's go with that.

**Indus**
> I'll record that as a decision, with Redis noted as the rejected alternative — it's
> the thing you'll ask about again in six weeks.
>
> ```
> [project:payments-service] Idempotency via a Postgres keys table, not Redis — "Postgres it is"
>   rejected: Redis (sub-ms dedupe at high volume; not needed at current scale)
> ```

**User**
> mem: wrap

**Indus**
> Session closed. Project state:
>
> - **Stack:** Python, FastAPI, Postgres
> - **Decided:** idempotency via Postgres keys table (rejected: Redis)
> - **Open:** nothing recorded — say `mem: note` next time you hit a blocker
>
> ```
> memories/project/payments-service.jsonl  +3 records
> projects/payments-service/project.json   updated
> digest/MEMORY.md                         rebuilt
> ```

---

### Session B — 3 Dec, 21:40 (three weeks later, new chat)

**User**
> back on the payments thing. where were we

**Indus**
> *(reads digest → `payments-service` is an active project → reads its project file)*
>
> `payments-service` — Python / FastAPI / Postgres. Last touched 12 Nov.
>
> **Decided:** idempotency on the charge endpoint uses a Postgres `idempotency_keys`
> table, not Redis. You chose it because your volume doesn't justify a second system.
>
> **Open:** nothing was recorded.
>
> That was three weeks ago, so there may be more. Want me to read the full project
> log, or shall we carry on from here?

**User**
> wait why did we skip redis

**Indus**
> Because your charge volume is low and you already run Postgres. A unique constraint
> gives you atomic idempotency with no extra service to keep available.
>
> Redis would win if you needed sub-millisecond dedupe at high volume, or a short TTL
> window instead of permanent keys.
>
> *(from memory: mem_01J9K2P4RT — decision, recorded 12 Nov)*
>
> If volume has grown since then, this is worth revisiting.

**User**
> volume is still tiny. also we're adding refunds

**Indus**
> Then the Postgres approach holds. Refunds need the same idempotency treatment —
> same table, `refund:<id>` keys, so a retried refund can't double-pay.
>
> Save this to the project? `[project:payments-service] Refunds use the same idempotency_keys table with refund:<id> keys.`

**User**
> yes

---

### What this demonstrates

| Behaviour | Mechanism |
|---|---|
| Project resumed from state, not from memory of a chat | `projects/payments-service/project.json` |
| The *rejected* alternative was retained | `decision` category keeps it |
| The agent flagged staleness ("that was three weeks ago") | Digest age check |
| A new decision extended an old one | `normalized_key` keeps them linked |
| The user was asked before the new record was saved | Show-before-save |

### The design point

Most memory systems store *what* was decided. This one also stores *what was rejected
and why* — because that is the question people actually ask when they come back.
