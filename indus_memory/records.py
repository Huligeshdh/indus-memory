"""Memory records: schema, validation, identifiers, secret scanning.

Every record must survive this module's ``validate()`` before it is written. The
validation is deliberately strict: a store that accepts sloppy records becomes
untrustworthy within a week.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

SCHEMA_VERSION = 1

CATEGORIES = {"personal", "episodic", "project", "decision", "rule"}
PROVENANCES = {"stated", "confirmed", "inferred"}
SENSITIVITIES = {"public", "private", "secret"}
VALIDITY_STATUSES = {"active", "superseded", "expired", "pending_supersession"}

#: An inferred record may never claim more confidence than this. Invariant I2.
INFERRED_CONFIDENCE_CAP = 0.6

#: Hard limit on ``content``. The soft target is 300 characters (see docs).
MAX_CONTENT = 1000

_KEY_RE = re.compile(
    r"^(global|project:[a-z0-9][a-z0-9-]*):[a-z0-9][a-z0-9-]*:[a-z0-9][a-z0-9-]*$"
)
_SCOPE_RE = re.compile(r"^project:[a-z0-9][a-z0-9-]*$")
# The prefix is a type tag; the body is opaque. Underscores are allowed in the
# body because agents reasonably generate ids like mem_probe_906a29a6.
_ID_RE = re.compile(r"^[a-z]+_[A-Za-z0-9][A-Za-z0-9_]{5,40}$")
_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z?$")


class ValidationError(ValueError):
    """A record or field failed validation. The message names the field."""


# --------------------------------------------------------------------------- time


def utcnow() -> str:
    """Current UTC time as an ISO-8601 string with a ``Z`` suffix."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _is_timestamp(value: Any) -> bool:
    if not isinstance(value, str) or not _TS_RE.match(value):
        return False
    try:
        datetime.strptime(value.replace("Z", ""), "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        try:
            datetime.strptime(value.replace("Z", "")[:19], "%Y-%m-%dT%H:%M:%S")
        except ValueError:
            return False
    return True


# ------------------------------------------------------------------------- hashing


def compute_hash(normalized_key: str, content: str) -> str:
    """Stable content hash used for dedupe (invariant I1's companion)."""
    payload = f"{normalized_key}\x00{content}".encode("utf-8")
    return "sha256:" + hashlib.sha256(payload).hexdigest()


def new_id(prefix: str) -> str:
    """Generate an identifier such as ``mem_9F3A1C7B2D``."""
    if not re.match(r"^[a-z]+$", prefix):
        raise ValidationError(f"id prefix must be lowercase letters, got {prefix!r}")
    return f"{prefix}_{secrets.token_hex(5).upper()}"


# ---------------------------------------------------------------- secret scanning

#: Patterns that block a write. Deliberately narrow: a false positive costs the user
#: one clarification, a false negative leaks a credential into a git repo forever.
_SECRET_PATTERNS = [
    ("openai_key", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}")),
    ("github_token", re.compile(r"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("aws_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("bearer_header", re.compile(r"\bBearer\s+[A-Za-z0-9._-]{16,}")),
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("password_assign", re.compile(r"(?i)\b(password|passwd|pwd)\s*[:=]\s*\S{4,}")),
    ("api_key_assign", re.compile(r"(?i)\b(api[_-]?key|secret[_-]?key|access[_-]?token)\s*[:=]\s*\S{8,}")),
    ("card_number", re.compile(r"\b(?:\d[ -]?){13,19}\b")),
    ("aadhaar_like", re.compile(r"\b[2-9]\d{3}\s?\d{4}\s?\d{4}\b")),
    ("pan_like", re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")),
    # Mixed-case + digits + long: catches raw high-entropy strings. Lowercase-only
    # hex (git SHAs, our own hashes) is intentionally not matched.
    ("high_entropy", re.compile(r"\b(?=[A-Za-z0-9_\-]*[a-z])(?=[A-Za-z0-9_\-]*[A-Z])"
                                r"(?=[A-Za-z0-9_\-]*[0-9])[A-Za-z0-9_\-]{32,}\b")),
]


def scan_secrets(text: str) -> List[str]:
    """Return the names of any credential-like patterns found in ``text``.

    An empty list means clean. Callers must not write a record when this is non-empty
    without an explicit user decision.
    """
    if not text:
        return []
    hits = []
    for name, pattern in _SECRET_PATTERNS:
        if pattern.search(text):
            hits.append(name)
    return hits


def redact(text: str) -> str:
    """Replace credential-like substrings with a marker. Used for safe display."""
    out = text
    for _name, pattern in _SECRET_PATTERNS:
        out = pattern.sub("[redacted]", out)
    return out


# ------------------------------------------------------------------- sub-structures


@dataclass
class Source:
    """Where a memory came from. ``quote`` is mandatory — invariant I1."""

    conversation_id: str = ""
    message_refs: List[int] = field(default_factory=list)
    channel: str = "chat"
    captured_at: str = field(default_factory=utcnow)
    quote: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "conversation_id": self.conversation_id,
            "message_refs": list(self.message_refs),
            "channel": self.channel,
            "captured_at": self.captured_at,
            "quote": self.quote,
        }

    @classmethod
    def from_dict(cls, d: Optional[Dict[str, Any]]) -> "Source":
        d = d or {}
        return cls(
            conversation_id=d.get("conversation_id", ""),
            message_refs=list(d.get("message_refs") or []),
            channel=d.get("channel", "chat"),
            captured_at=d.get("captured_at") or utcnow(),
            quote=d.get("quote", ""),
        )


@dataclass
class Validity:
    """The validity window. Contradiction is supersession, not overwrite (I3)."""

    status: str = "active"
    valid_from: str = field(default_factory=utcnow)
    valid_until: Optional[str] = None
    superseded_by: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "valid_from": self.valid_from,
            "valid_until": self.valid_until,
            "superseded_by": self.superseded_by,
        }

    @classmethod
    def from_dict(cls, d: Optional[Dict[str, Any]]) -> "Validity":
        d = d or {}
        return cls(
            status=d.get("status", "active"),
            valid_from=d.get("valid_from") or utcnow(),
            valid_until=d.get("valid_until"),
            superseded_by=d.get("superseded_by"),
        )


@dataclass
class Approval:
    """Approval state. A rule without an approver is not active (I6)."""

    required: bool = False
    proposal_id: Optional[str] = None
    approved_by: Optional[str] = None
    approved_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "required": self.required,
            "proposal_id": self.proposal_id,
            "approved_by": self.approved_by,
            "approved_at": self.approved_at,
        }

    @classmethod
    def from_dict(cls, d: Optional[Dict[str, Any]]) -> "Approval":
        d = d or {}
        return cls(
            required=bool(d.get("required", False)),
            proposal_id=d.get("proposal_id"),
            approved_by=d.get("approved_by"),
            approved_at=d.get("approved_at"),
        )


# ------------------------------------------------------------------ memory record


@dataclass
class MemoryRecord:
    """One memory. Serialises to a single JSONL line."""

    content: str
    category: str = "episodic"
    scope: str = "global"
    normalized_key: str = ""
    id: str = field(default_factory=lambda: new_id("mem"))
    schema_version: int = SCHEMA_VERSION

    source: Source = field(default_factory=Source)
    created_at: str = field(default_factory=utcnow)
    updated_at: str = field(default_factory=utcnow)
    last_accessed_at: Optional[str] = None
    last_seen_at: Optional[str] = None
    access_count: int = 0
    mention_count: int = 1

    confidence: float = 0.9
    provenance: str = "stated"

    validity: Validity = field(default_factory=Validity)
    sensitivity: str = "private"
    language: str = "en"
    tags: List[str] = field(default_factory=list)
    hash: str = ""
    approval: Approval = field(default_factory=Approval)

    # -- derived ---------------------------------------------------------

    def ensure_hash(self) -> str:
        """(Re)compute the content hash. Safe to call repeatedly."""
        self.hash = compute_hash(self.normalized_key, self.content)
        return self.hash

    @property
    def is_active(self) -> bool:
        return self.validity.status == "active"

    @property
    def topic(self) -> str:
        """Middle segment of the normalised key, e.g. ``communication``."""
        parts = self.normalized_key.split(":")
        return parts[-2] if len(parts) >= 3 else ""

    # -- validation ------------------------------------------------------

    def validate(self) -> None:
        """Raise :class:`ValidationError` on the first problem found."""
        if not isinstance(self.content, str) or not self.content.strip():
            raise ValidationError("content is required")
        if len(self.content) > MAX_CONTENT:
            raise ValidationError(
                f"content exceeds {MAX_CONTENT} characters ({len(self.content)})"
            )
        if self.category not in CATEGORIES:
            raise ValidationError(f"category must be one of {sorted(CATEGORIES)}")
        if self.provenance not in PROVENANCES:
            raise ValidationError(f"provenance must be one of {sorted(PROVENANCES)}")
        if self.sensitivity not in SENSITIVITIES:
            raise ValidationError(f"sensitivity must be one of {sorted(SENSITIVITIES)}")
        if self.validity.status not in VALIDITY_STATUSES:
            raise ValidationError(
                f"validity.status must be one of {sorted(VALIDITY_STATUSES)}"
            )

        if not self.normalized_key:
            raise ValidationError("normalized_key is required")
        if not (self.scope == "global" or _SCOPE_RE.match(self.scope)):
            raise ValidationError(
                "scope must be 'global' or 'project:<slug>', got "
                f"{self.scope!r}. The category (personal/episodic/project) is not a scope."
            )

        if not _KEY_RE.match(self.normalized_key):
            raise ValidationError(
                "normalized_key must look like 'global:topic:aspect' or "
                f"'project:<slug>:topic:aspect', got {self.normalized_key!r}"
            )
        if not _ID_RE.match(self.id):
            raise ValidationError(f"malformed id {self.id!r}")

        # I1 — no memory without a source.
        if not (self.source and self.source.quote and self.source.quote.strip()):
            raise ValidationError(
                "source.quote is required — a memory without a verbatim quote is a guess"
            )
        if not _is_timestamp(self.source.captured_at):
            raise ValidationError("source.captured_at must be an ISO-8601 UTC timestamp")

        # I2 — inferred is capped and must stay inferred.
        if not isinstance(self.confidence, (int, float)) or not 0.0 <= float(
            self.confidence
        ) <= 1.0:
            raise ValidationError("confidence must be between 0.0 and 1.0")
        if self.provenance == "inferred" and float(self.confidence) > INFERRED_CONFIDENCE_CAP:
            raise ValidationError(
                f"inferred records are capped at confidence {INFERRED_CONFIDENCE_CAP}; "
                f"got {self.confidence}. Confirm it with the user or lower the value."
            )

        # I3 — a superseded record must say what replaced it.
        if self.validity.status == "superseded" and not self.validity.superseded_by:
            raise ValidationError("superseded records require validity.superseded_by")

        # I6 — a rule may not be active without an approver.
        if self.category == "rule" and self.validity.status == "active":
            if not (self.approval and self.approval.approved_by):
                raise ValidationError(
                    "a rule cannot be active without approval.approved_by — "
                    "route it through a proposal first"
                )

        for name, value in (("created_at", self.created_at), ("updated_at", self.updated_at)):
            if not _is_timestamp(value):
                raise ValidationError(f"{name} must be an ISO-8601 UTC timestamp")

        # Credentials never enter the store.
        hits = scan_secrets(self.content)
        if hits:
            raise ValidationError(
                "content looks like it contains a credential "
                f"({', '.join(hits)}); store a reference instead"
            )

        if not self.hash:
            self.ensure_hash()

    # -- serialisation ---------------------------------------------------

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "schema_version": self.schema_version,
            "category": self.category,
            "scope": self.scope,
            "content": self.content,
            "normalized_key": self.normalized_key,
            "source": self.source.to_dict(),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_accessed_at": self.last_accessed_at,
            "last_seen_at": self.last_seen_at,
            "access_count": self.access_count,
            "mention_count": self.mention_count,
            "confidence": self.confidence,
            "provenance": self.provenance,
            "validity": self.validity.to_dict(),
            "sensitivity": self.sensitivity,
            "language": self.language,
            "tags": list(self.tags),
            "hash": self.hash,
            "approval": self.approval.to_dict(),
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "MemoryRecord":
        return cls(
            content=d.get("content", ""),
            category=d.get("category", "episodic"),
            scope=d.get("scope", "global"),
            normalized_key=d.get("normalized_key", ""),
            id=d.get("id") or new_id("mem"),
            schema_version=int(d.get("schema_version", SCHEMA_VERSION)),
            source=Source.from_dict(d.get("source")),
            created_at=d.get("created_at") or utcnow(),
            updated_at=d.get("updated_at") or d.get("created_at") or utcnow(),
            last_accessed_at=d.get("last_accessed_at"),
            last_seen_at=d.get("last_seen_at"),
            access_count=int(d.get("access_count", 0)),
            mention_count=int(d.get("mention_count", 1)),
            confidence=float(d.get("confidence", 0.9)),
            provenance=d.get("provenance", "stated"),
            validity=Validity.from_dict(d.get("validity")),
            sensitivity=d.get("sensitivity", "private"),
            language=d.get("language", "en"),
            tags=list(d.get("tags") or []),
            hash=d.get("hash", ""),
            approval=Approval.from_dict(d.get("approval")),
        )


# ------------------------------------------------------------------ rule proposal


@dataclass
class RuleProposal:
    """A behavioural rule awaiting approval. Never applied until approved."""

    trigger: str
    mistake: str
    correct_behaviour: str
    scope: str = "global"
    evidence_quote: str = ""
    confidence: float = 0.8
    status: str = "pending"
    id: str = field(default_factory=lambda: new_id("prop"))
    schema_version: int = SCHEMA_VERSION
    created_at: str = field(default_factory=utcnow)
    decided_at: Optional[str] = None
    decided_by: Optional[str] = None
    decision_note: Optional[str] = None
    resulting_rule_id: Optional[str] = None
    source_record_id: Optional[str] = None

    def validate(self) -> None:
        if not self.trigger.strip():
            raise ValidationError("trigger is required")
        if not self.correct_behaviour.strip():
            raise ValidationError("correct_behaviour is required")
        if self.status not in {"pending", "approved", "rejected", "edited"}:
            raise ValidationError(f"unknown proposal status {self.status!r}")
        if not 0.0 <= float(self.confidence) <= 1.0:
            raise ValidationError("confidence must be between 0.0 and 1.0")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "schema_version": self.schema_version,
            "status": self.status,
            "trigger": self.trigger,
            "mistake": self.mistake,
            "correct_behaviour": self.correct_behaviour,
            "scope": self.scope,
            "evidence": {
                "quote": self.evidence_quote,
                "captured_at": self.created_at,
            },
            "confidence": self.confidence,
            "created_at": self.created_at,
            "decided_at": self.decided_at,
            "decided_by": self.decided_by,
            "decision_note": self.decision_note,
            "resulting_rule_id": self.resulting_rule_id,
            "source_record_id": self.source_record_id,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "RuleProposal":
        evidence = d.get("evidence") or {}
        return cls(
            trigger=d.get("trigger", ""),
            mistake=d.get("mistake", ""),
            correct_behaviour=d.get("correct_behaviour", ""),
            scope=d.get("scope", "global"),
            evidence_quote=evidence.get("quote", ""),
            confidence=float(d.get("confidence", 0.8)),
            status=d.get("status", "pending"),
            id=d.get("id") or new_id("prop"),
            schema_version=int(d.get("schema_version", SCHEMA_VERSION)),
            created_at=d.get("created_at") or utcnow(),
            decided_at=d.get("decided_at"),
            decided_by=d.get("decided_by"),
            decision_note=d.get("decision_note"),
            resulting_rule_id=d.get("resulting_rule_id"),
            source_record_id=d.get("source_record_id"),
        )

    def to_rule(self, approved_by: str = "user") -> MemoryRecord:
        """Convert an approved proposal into an active rule record."""
        if self.status != "approved":
            raise ValidationError(
                "only an approved proposal can become a rule; current status is "
                f"{self.status!r}"
            )
        record = MemoryRecord(
            content=f"{self.trigger.capitalize()}: {self.correct_behaviour}",
            category="rule",
            scope=self.scope,
            normalized_key=f"{self.scope}:rule:{_slug(self.trigger)[:40]}",
            source=Source(
                conversation_id="",
                channel="proposal",
                captured_at=self.created_at,
                quote=self.evidence_quote or self.trigger,
            ),
            confidence=min(float(self.confidence), 1.0),
            provenance="stated",
            sensitivity="private",
            tags=["rule"],
            approval=Approval(
                required=True,
                proposal_id=self.id,
                approved_by=approved_by,
                approved_at=utcnow(),
            ),
        )
        record.ensure_hash()
        return record


def _slug(text: str) -> str:
    """Lowercase, hyphenated, ASCII-safe fragment for use in a normalised key."""
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return cleaned or "rule"
