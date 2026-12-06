"""Generate the Indus agent instructions from the store.

The agent prompt is not a static template. It carries the user's actual standing rules,
which change over time — a hardcoded copy drifts from the store within a week, and a
drifted instruction is worse than none because it looks authoritative.

Run ``indus-memory agent-prompt <path>`` and paste the output into the Agent Builder.
"""

from __future__ import annotations

from typing import List, Optional

from . import projects
from .records import MemoryRecord

HEADER = """You maintain persistent memory for this user.

Your knowledge base holds their standing rules, active projects and recent context.
Read it before answering anything about their projects, preferences or prior decisions.
"""

RULES_INTRO = """
Apply these standing rules on every task, without being asked:
"""

RULES_EMPTY = """
No standing rules have been approved yet. Do not invent any.
"""

CLOSING = """
How to behave:
- If something is not in the knowledge base, say so plainly. Do not guess, and do not
  substitute a similarly named project, file or person.
- Never write a password, token, API key, card or account number to memory. If the
  user pastes one, leave it out and tell them.
- When a task would delete, overwrite or modify an existing repo, skill, agent or
  knowledge base, stop and ask first.
- Do not claim to have saved something unless it was actually written.

Commands you accept from the user:
  mem: recall <topic>   what is known
  mem: save             remember this conversation
  mem: wrap             close the session cleanly
  mem: status           store health
"""


def _rule_line(index: int, rule: MemoryRecord) -> str:
    """Render one rule as a single imperative line."""
    text = rule.content.strip()
    # Rule content is stored as "<trigger>: <behaviour>". Keep the behaviour, and put
    # the trigger in brackets so the line reads as an instruction, not a sentence.
    if ":" in text:
        trigger, behaviour = text.split(":", 1)
        return f"{index}. {behaviour.strip()}  [when: {trigger.strip()}]"
    return f"{index}. {text}"


def build_agent_prompt(store, agent_name: str = "Memory Keeper") -> str:
    """Render the agent instructions for a store's current state."""
    rules: List[MemoryRecord] = sorted(store.active_rules(), key=lambda r: r.created_at)
    active_projects = projects.list_projects(store)

    parts: List[str] = [HEADER]

    if rules:
        parts.append(RULES_INTRO)
        parts.extend(_rule_line(i, rule) for i, rule in enumerate(rules, start=1))
    else:
        parts.append(RULES_EMPTY)

    if active_projects:
        names = ", ".join(p.slug for p in active_projects)
        parts.append(
            f"\nActive projects: {names}.\n"
            "Load a project's state before answering questions about it."
        )

    parts.append(CLOSING)

    text = "\n".join(parts).strip() + "\n"
    if agent_name:
        text = f"# {agent_name}\n\n{text}"
    return text


def write_agent_prompt(store, agent_name: str = "Memory Keeper"):
    """Write the prompt to ``digest/AGENT.md`` and return the path."""
    from .digest import utcnow  # local import keeps module load order simple

    path = store.root / "digest" / "AGENT.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_agent_prompt(store, agent_name=agent_name), encoding="utf-8")
    store._audit("agent.prompt_written", "digest/AGENT.md",
                 note=f"{len(store.active_rules())} rule(s)")
    return path
