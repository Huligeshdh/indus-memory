# Retrieval and context assembly

Retrieval has one job: put the **right few** memories in front of the model. Not all
of them. A store that is recalled badly is worse than no store, because it burns
context and buries the one fact that mattered.

## Phase 1 note — what is enforced by code and what is not

In the agent there is no runtime engine, so ranking is applied by the model following
this procedure, not by a function. It is deterministic *in intent*, not *in
execution*.

The same rubric is implemented in code (`indus_memory/query.py`) and benchmarked
(`python -m indus_memory.benchmark`, recall@5 = 1.000 over 36 records). Where the two
disagree, the code is right — but you cannot call it from a chat, so follow this
procedure literally rather than improvising.

## Step 1 — Narrow before scoring

Never rank the whole store. Filter first:

1. **Scope filter.** If a project is active, take `project:<slug>` records plus
   `global` ones. Drop other projects unless the query names them.
2. **Validity filter.** Drop `superseded`, `expired`, and `pending_supersession`.
   Keep them only for `mem: search`.
3. **Category prefilter.** "How do I like my answers?" → `personal` + `rule`.
   "Where were we on the API?" → `project` + `decision` + `episodic`.
4. **Time window.** For "last time" / "recently", keep the last 30 days; widen only
   if that returns nothing.

If the filters return nothing, say so. Do not widen silently until something
appears — that is how irrelevant memories get asserted as facts.

## Step 2 — Score

Score each surviving candidate 0–1 on five factors:

| Factor | Weight | How to judge |
|---|---|---|
| **Scope match** | 0.30 | exact project match = 1.0, global = 0.6, other project = 0.1 |
| **Lexical overlap** | 0.30 | share of the query's distinctive words present in `content`/`tags`/`normalized_key`. Ignore stopwords. |
| **Recency** | 0.15 | <7d = 1.0, <30d = 0.8, <90d = 0.6, <1y = 0.4, older = 0.2 |
| **Importance** | 0.15 | `rule`/`decision` = 1.0, `project`/`personal` = 0.8, `episodic` = 0.5 |
| **Provenance** | 0.10 | `stated` = 1.0, `confirmed` = 0.7, `inferred` = 0.3 |

`score = Σ(weight × factor)`

Ties break by `last_seen_at`, newest first.

**Recency beats relevance for preferences.** If the user said "always use TypeScript"
in January and "actually, plain JavaScript here" last week, the newer one wins even
if the older record has a better lexical match. A preference has one current value.

## Step 3 — Assemble

Budget: **≤ 1,200 tokens** of memory per turn.

1. Take the top record. If score < 0.35, stop — nothing is relevant enough.
2. Add next-best while under budget, but at most **8 records**.
3. If two records share a `normalized_key` and disagree, include only the active one
   and add one line noting a change: *"(changed since <date>: was X)"*.
4. Order: rules first, then the active project's state, then the rest by score.

Format for internal use — do not print this block to the user:

```
[mem_01J8…|stated|0.9] Prefers TypeScript over JavaScript.
[mem_01J9…|stated|0.8] billing-api: auth uses JWT, refresh tokens in httpOnly cookies.
[mem_01JA…|inferred|0.4] May prefer weekly over daily reports (unconfirmed).
```

The tags in brackets are what stop a low-confidence inference from being delivered
with the same certainty as a direct quote.

## Step 4 — Render

| Provenance | Render as |
|---|---|
| `stated` | Plain fact: "You use JWT for auth in billing-api." |
| `confirmed` | Plain fact, no hedge needed |
| `inferred` | Hedged, every time: "You may have mentioned that you prefer weekly reports — is that right?" |

Cite ids when the answer leans on memory: *(from memory: mem_01J8, mem_01J9)*.
Two or three ids, not eight.

**Never** quote a `sensitivity: secret` record's content. Refer to it:
"your medical note from March" — not the note itself.

## Step 5 — Handle the miss

An empty result is a valid answer and must be delivered as one:

> "I don't have anything on that — it isn't in the store."

Then offer: `mem: note <what you want remembered>` to fix it for next time.

Do **not**: guess, reconstruct from general knowledge and present it as memory, or
say "I think we discussed this" when the store says otherwise.

## Worked ranking example

Query: *"What did we decide about the database for billing-api?"*
Active scope: `project:billing-api`.

| Record | Scope | Lexical | Recency | Importance | Provenance | Score |
|---|---|---|---|---|---|---|
| `decision`: "Chose Postgres over SQLite for concurrency" | 1.0 | 1.0 | 0.8 | 1.0 | 1.0 | **0.97** |
| `project`: "billing-api uses an ORM layer" | 1.0 | 0.4 | 0.8 | 0.8 | 1.0 | **0.77** |
| `episodic`: "Discussed DB options on 2 Dec" | 1.0 | 0.7 | 1.0 | 0.5 | 1.0 | **0.86** |
| `personal`: "Prefers Postgres generally" | 0.6 | 0.6 | 0.6 | 0.8 | 1.0 | **0.63** |
| `decision` from another project | 0.1 | 0.5 | 0.8 | 1.0 | 1.0 | **0.57** |

Take the top three. The fourth is background, the fifth is noise.

## Anti-patterns

| Anti-pattern | Why it is wrong |
|---|---|
| Dumping the whole `personal.jsonl` | Burns context, buries the answer |
| Asserting an `inferred` record as fact | The single worst failure mode |
| Using a superseded record | The user corrected it; respect the correction |
| Retrieving across all projects | Cross-contamination: billing decisions leak into auth answers |
| Answering "I recall…" with no store hit | Fabrication with extra confidence |
| Showing the scoring table to the user | They want the answer, not the machinery |
