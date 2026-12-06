"""Learning: turn a user correction into a rule proposal, and gate the approval.

The gate is the whole point. Every function here that could activate a rule takes an
explicit ``confirmed`` argument, so no caller can promote a proposal by accident.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .extract import _trigger_phrase, to_behaviour
from .records import MemoryRecord, RuleProposal, utcnow


class ApprovalRequired(Exception):
    """Raised when a rule would be activated without explicit confirmation."""


#: Phrases that signal the user is correcting behaviour rather than changing content.
CORRECTION_MARKERS = [
    r"\bdon'?t\b", r"\bdo not\b", r"\bnever do\b", r"\bstop (?:doing|that|it)\b",
    r"\bi said\b", r"\bthat'?s wrong\b", r"\bnot what i asked\b", r"\byou changed\b",
    r"\byou edited\b", r"\bagain\b", r"\bmat karo\b", r"\baisa mat\b", r"\bgalat\b",
]

_CORRECTION_RE = re.compile("|".join(CORRECTION_MARKERS), re.I)

#: A correction that names a task type produces a narrower, better rule.
_TASK_HINTS = [
    ("diagnos", "when the user asks for a diagnostic-only investigation"),
    ("investigat", "when the user asks for a diagnostic-only investigation"),
    ("review", "when the user asks for a code review"),
    ("migrat", "when the user asks for a migration"),
    ("report", "when the user asks for a report"),
    ("deploy", "when the user asks about deployment"),
    ("test", "when the user asks about tests"),
]



@dataclass
class CorrectionSignal:
    """Evidence that the user corrected the assistant."""

    quote: str
    matched: str
    confidence: float
    task_hint: Optional[str] = None


def detect_correction(text: str) -> Optional[CorrectionSignal]:
    """Return a signal if the text looks like a behavioural correction.

    Deliberately conservative: a bare "no" is not enough, because "no, use the other
    file" is a content change, not a rule. The marker must be a negation applied to
    the assistant's behaviour.
    """
    if not text or not text.strip():
        return None

    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
        match = _CORRECTION_RE.search(sentence)
        if not match:
            continue
        lowered = sentence.lower()
        # "again" alone is ambiguous unless paired with a behaviour word.
        if match.group(0).lower() == "again" and not any(
            word in lowered for word in ("you", "file", "edit", "modif", "chang", "same")
        ):
            continue
        task_hint = None
        for needle, hint in _TASK_HINTS:
            if needle in lowered:
                task_hint = hint
                break
        return CorrectionSignal(
            quote=sentence.strip(),
            matched=match.group(0),
            confidence=0.85 if task_hint else 0.7,
            task_hint=task_hint,
        )
    return None




def draft_proposal(
    text: str,
    scope: str = "global",
    conversation_id: str = "",
) -> Optional[RuleProposal]:
    """Draft a *pending* proposal from a correction. Never activates anything."""
    signal = detect_correction(text)
    if signal is None:
        return None

    behaviour = to_behaviour(signal.quote)
    if len(behaviour) < 8:
        return None

    trigger = signal.task_hint or _trigger_phrase(signal.quote, "correction")

    proposal = RuleProposal(
        trigger=trigger,
        mistake="",
        correct_behaviour=behaviour,
        scope=scope,
        evidence_quote=signal.quote,
        confidence=signal.confidence,
    )
    proposal.validate()
    return proposal


#: A rule should read as an instruction. These openings mark the user's own words as
#: already imperative, so the quote is better than a third-person summary of it.
_IMPERATIVE_START = re.compile(
    r"^(do|don'?t|never|always|stop|avoid|create|use|keep|run|ask|modify|delete|"
    r"overwrite|only|prefer|cite|lead|check|verify|read|write)\b",
    re.I,
)


def _rule_text(record, override: Optional[str] = None) -> str:
    """Choose the most instructive phrasing available for a rule."""
    if override:
        return override.strip().rstrip(" .")

    quote = (record.source.quote or "").strip()
    if quote and _IMPERATIVE_START.match(quote):
        text = quote.rstrip(" .")
        return text[0].upper() + text[1:]

    return record.content.strip().rstrip(" .")


def promote_record(
    store,
    record_id: str,
    trigger: Optional[str] = None,
    scope: Optional[str] = None,
    behaviour: Optional[str] = None,
) -> RuleProposal:
    """Turn an existing memory that describes *behaviour* into a rule proposal.

    Used for memories saved as ordinary personal facts that are really instructions —
    "never ask for passwords", "create new only". They bypassed the approval gate by
    being classified as facts, so this puts them back through it.

    The original record stays active until the proposal is approved. Rejecting the
    proposal leaves the memory exactly as it was.
    """
    record = store.get(record_id)

    if trigger:
        resolved_trigger = trigger
    elif record.scope == "global":
        resolved_trigger = "on every task"
    else:
        resolved_trigger = f"when working on {record.scope.split(':', 1)[-1]}"

    proposal = RuleProposal(
        trigger=resolved_trigger,
        mistake="",
        correct_behaviour=_rule_text(record, behaviour),
        scope=scope or record.scope,
        evidence_quote=record.source.quote or record.content,
        confidence=min(float(record.confidence), 1.0),
        source_record_id=record.id,
    )
    proposal.validate()
    return store.add_proposal(proposal)


def review(store) -> List[Dict[str, object]]:
    """Pending proposals with a human-readable summary of each."""
    out: List[Dict[str, object]] = []
    for proposal in store.pending_proposals():
        out.append({
            "id": proposal.id,
            "when": proposal.trigger,
            "then": proposal.correct_behaviour,
            "scope": proposal.scope,
            "evidence": proposal.evidence_quote,
            "confidence": proposal.confidence,
        })
    return out


def apply_approved(
    store,
    proposal_id: str,
    confirmed: bool,
    approved_by: str = "user",
    note: str = "",
) -> MemoryRecord:
    """Activate an approved proposal.

    ``confirmed`` must be literally ``True``. This is the code-level form of the
    approval gate: there is no path from "the user seemed happy" to an active rule.
    """
    if confirmed is not True:
        raise ApprovalRequired(
            "a rule can only be activated with explicit user confirmation "
            "(pass confirmed=True after the user has agreed)"
        )
    result = store.decide_proposal(proposal_id, "approve", note=note, approved_by=approved_by)
    return store.get(result["rule_id"])


def reject(store, proposal_id: str, reason: str = "", approved_by: str = "user") -> None:
    store.decide_proposal(proposal_id, "reject", note=reason, approved_by=approved_by)


def recurrence_summary(store) -> List[Dict[str, object]]:
    """Violation counts per active rule — the evidence that learning worked."""
    rows: List[Dict[str, object]] = []
    for rule in store.active_rules():
        violations = [
            entry for entry in _read_recurrence(store)
            if entry.get("rule_id") == rule.id
        ]
        rows.append({
            "rule_id": rule.id,
            "rule": rule.content,
            "violations": len(violations),
            "last_violation_at": violations[-1]["detected_at"] if violations else None,
        })
    rows.sort(key=lambda row: (-int(row["violations"]), str(row["rule_id"])))
    return rows


def _read_recurrence(store) -> List[Dict[str, object]]:
    import json
    path = store.root / "rules" / "recurrence.jsonl"
    if not path.exists():
        return []
    entries = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return entries


def rules_that_need_revision(store, threshold: int = 2) -> List[Dict[str, object]]:
    """Rules broken often enough that the rule itself is probably wrong."""
    return [row for row in recurrence_summary(store) if int(row["violations"]) >= threshold]
