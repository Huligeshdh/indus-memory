"""Extraction: turn a conversation into candidate memories.

This is deterministic pattern matching, not a language model. It looks for the
sentence shapes that carry durable information — preferences, decisions, corrections,
identity — and returns candidates with the verbatim quote attached.

Two honest limits, stated up front:

* It will miss paraphrases. "Short please" without any marker word is not extracted.
* It will sometimes over-extract. That is why every candidate is shown to the user
  before it is saved, and why ``Candidate.kind`` distinguishes records from rule
  proposals.

An optional LLM extractor can be plugged in later behind :class:`Extractor`; nothing
here pretends to be one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Sequence, Tuple

from . import languages
from .records import MemoryRecord, RuleProposal, Source, utcnow

# --------------------------------------------------------------------------- types


@dataclass
class Turn:
    """One utterance in a conversation."""

    speaker: str          # "user" or "assistant"
    text: str
    at: Optional[str] = None   # ISO-8601 UTC; defaults to now
    ref: Optional[int] = None  # index within the conversation


@dataclass
class Candidate:
    """A proposed memory, not yet saved."""

    kind: str                  # "record" or "proposal"
    content: str
    quote: str
    category: str = "personal"
    scope: str = "global"
    normalized_key: str = ""
    provenance: str = "stated"
    confidence: float = 0.7
    sensitivity: str = "private"
    language: str = "en"
    tags: List[str] = field(default_factory=list)
    reason: str = ""           # which pattern fired, for transparency

    def to_record(self, conversation_id: str = "", captured_at: Optional[str] = None) -> MemoryRecord:
        """Convert to a saveable record. Does not write it."""
        record = MemoryRecord(
            content=self.content,
            category=self.category,
            scope=self.scope,
            normalized_key=self.normalized_key,
            source=Source(
                conversation_id=conversation_id,
                channel="chat",
                captured_at=captured_at or utcnow(),
                quote=self.quote,
            ),
            confidence=self.confidence,
            provenance=self.provenance,
            sensitivity=self.sensitivity,
            language=self.language,
            tags=list(self.tags),
        )
        record.ensure_hash()
        return record

    def to_proposal(self) -> RuleProposal:
        """Convert to a *pending* rule proposal. Never active without approval."""
        return RuleProposal(
            trigger=self.reason or "when a similar task comes up",
            mistake="",
            correct_behaviour=to_behaviour(self.content),
            scope=self.scope,
            evidence_quote=self.quote,
            confidence=self.confidence,
        )


# ------------------------------------------------------------------------ patterns

#: (name, regex, category, kind, base confidence)
#: Order matters: the first match wins for a given sentence.
_PATTERNS: List[Tuple[str, "re.Pattern[str]", str, str, float]] = [
    # Corrections come first: they must become proposals, not records.
    ("correction", re.compile(
        r"\b(don'?t|do not|never do|stop (?:doing|that|it)|i said|that'?s wrong|"
        r"not what i asked|you changed|you edited|mat karo|aisa mat|galat)\b",
        re.I), "rule", "proposal", 0.85),
    ("preference", re.compile(
        r"\b(i (?:prefer|always|never|like|want|hate)|always use|never use|"
        r"from now on|mujhe .{0,30}chahiye|hamesha)\b",
        re.I), "personal", "record", 0.75),
    ("decision", re.compile(
        r"\b(we (?:chose|decided|settled on|went with|agreed)|let'?s go with|"
        r"going with|we'?ll use|final(?:ised|ized)|instead of|humne .{0,20}(?:chuna|liya))\b",
        re.I), "decision", "record", 0.8),
    ("identity", re.compile(
        r"\b(i'?m a|i am a|my name is|i work as|i live in|i'?m based in|"
        r"main .{0,20}(?:hu|hoon))\b",
        re.I), "personal", "record", 0.8),
    ("project_fact", re.compile(
        r"\b(the (?:stack|repo|api|service|pipeline) (?:uses|is|runs)|"
        r"we use|our stack|built with|migrat(?:ed|ing) to)\b",
        re.I), "project", "record", 0.65),
]

#: Words that make a memory sensitive by default (invariant I7's gentler cousin).
_SENSITIVE_HINTS = re.compile(
    r"\b(medical|hospital|diagnosis|therapy|medication|salary|bank|loan|"
    r"aadhaar|pan card|passport|divorce|pregnan\w*|depress\w*|anxiety)\b",
    re.I,
)

#: Topic inference — maps a keyword in the sentence to a stable topic segment.
_TOPIC_MAP: List[Tuple[str, str]] = [
    ("typescript", "language"), ("javascript", "language"), ("python", "language"),
    ("language", "language"), ("hindi", "language"), ("tamil", "language"),
    ("postgres", "database"), ("sqlite", "database"), ("mysql", "database"),
    ("database", "database"), ("redis", "database"),
    ("jwt", "auth"), ("oauth", "auth"), ("login", "auth"), ("auth", "auth"),
    ("deploy", "deployment"), ("docker", "deployment"), ("kubernetes", "deployment"),
    ("verbos", "communication"), ("concise", "communication"),
    ("short", "communication"), ("detail", "communication"),
    ("preamble", "communication"), ("tone", "communication"),
    ("test", "testing"), ("coverage", "testing"),
    ("file", "file-handling"), ("edit", "file-handling"), ("modify", "file-handling"),
]

_STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "of", "at", "by", "for", "with",
    "about", "into", "to", "from", "in", "on", "is", "are", "was", "were", "be",
    "i", "me", "my", "we", "our", "you", "your", "it", "its", "this", "that",
    "do", "does", "did", "not", "no", "so", "then", "than", "there", "just",
    "please", "want", "like", "always", "never", "prefer", "use", "using",
}

_NEGATION_LEAD = re.compile(
    r"^(?:please\s+)?(don'?t|do not|never|stop|avoid|mat)\s+", re.I
)

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?\u0964])\s+")
_WORD = re.compile(r"[A-Za-z0-9\u0900-\u0DFF\u0600-\u06FF]+")


# ------------------------------------------------------------------------ helpers


def split_sentences(text: str) -> List[str]:
    """Split on sentence punctuation, keeping the punctuation."""
    parts = [p.strip() for p in _SENTENCE_SPLIT.split(text or "") if p.strip()]
    return parts


def _slug(text: str, limit: int = 40) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (cleaned[:limit].strip("-")) or "note"


def significant_words(text: str, limit: int = 3) -> List[str]:
    """Content words, in order, for building a normalised key."""
    words = [w.lower() for w in _WORD.findall(text)]
    kept = [w for w in words if w not in _STOPWORDS and len(w) > 2]
    return kept[:limit]


def infer_topic(text: str) -> str:
    """Map a sentence to a stable topic segment such as ``database``.

    Matching is anchored at a word boundary. A plain substring test made short
    needles match inside longer words — "ci" matched "concise", which filed a
    verbosity preference under deployment.
    """
    lowered = text.lower()
    for needle, topic in _TOPIC_MAP:
        if re.search(rf"\b{re.escape(needle)}", lowered):
            return topic
    return "general"


def _trim(sentence: str, limit: int = 300) -> str:
    sentence = re.sub(r"\s+", " ", sentence).strip()
    if len(sentence) <= limit:
        return sentence
    return sentence[: limit - 1].rstrip() + "\u2026"


def to_behaviour(sentence: str) -> str:
    """Turn a correction into an imperative behaviour statement.

    Minimal rewriting on purpose: the user's own words are the contract, and a
    paraphrase is a chance to change what they asked for.
    """
    text = re.sub(r"\s+", " ", sentence.strip()).rstrip(" .!?")
    text = re.sub(r"^(?:and|but|so|also)\s+", "", text, flags=re.I)
    if not text:
        return text

    match = _NEGATION_LEAD.match(text)
    if match:
        lead = match.group(1).lower()
        rest = text[match.end():]
        if rest:
            rest = rest[0].lower() + rest[1:]
        if lead == "stop":
            return f"Stop {rest}"
        return f"Do not {rest}"
    return text[0].upper() + text[1:]


def _clean_content(sentence: str) -> str:
    """Turn a raw sentence into a standalone statement."""
    text = re.sub(r"\s+", " ", sentence).strip()
    text = re.sub(r"^(and|but|so|also|then)\s+", "", text, flags=re.I)
    text = text.rstrip(" .!?\u0964")
    if not text:
        return ""
    return text[0].upper() + text[1:]


# ----------------------------------------------------------------------- extractor


class Extractor:
    """Rule-based candidate extraction from a conversation."""

    def __init__(self, default_scope: str = "global", project: Optional[str] = None):
        self.default_scope = (
            f"project:{project}" if project else default_scope
        )

    def extract(self, turns: Sequence[Turn], min_confidence: float = 0.0) -> List[Candidate]:
        """Return candidates found in user turns, in order, de-duplicated."""
        candidates: List[Candidate] = []
        seen: set = set()

        for turn in turns:
            if turn.speaker.lower() not in {"user", "human"}:
                continue
            for sentence in split_sentences(turn.text):
                candidate = self._classify(sentence)
                if candidate is None:
                    continue
                if candidate.confidence < min_confidence:
                    continue
                fingerprint = (candidate.normalized_key, candidate.content.lower())
                if fingerprint in seen:
                    continue
                seen.add(fingerprint)
                candidates.append(candidate)
        return candidates

    # -- internals -------------------------------------------------------

    def _classify(self, sentence: str) -> Optional[Candidate]:
        for name, pattern, category, kind, confidence in _PATTERNS:
            if not pattern.search(sentence):
                continue

            content = _clean_content(sentence)
            if len(content) < 12:
                return None

            # A personal fact is about the person, not the project they happen to be
            # discussing, so it is always global. Only project and decision records
            # inherit the active project scope.
            if category == "personal":
                scope = "global"
            else:
                scope = self.default_scope

            if category == "project" and scope == "global":
                category = "personal"   # no project context: treat as background

            topic = infer_topic(sentence)
            words = significant_words(content) or ["note"]
            key = f"{scope}:{topic}:{_slug('-'.join(words))}"

            sensitivity = "secret" if _SENSITIVE_HINTS.search(sentence) else "private"

            return Candidate(
                kind=kind,
                content=_trim(content),
                quote=sentence.strip(),
                category=category,
                scope=scope,
                normalized_key=key,
                confidence=confidence,
                sensitivity=sensitivity,
                language=languages.detect(sentence),
                tags=[topic],
                reason=_trigger_phrase(sentence, name),
            )
        return None


def _trigger_phrase(sentence: str, pattern_name: str) -> str:
    """A short human-readable description of when the rule applies."""
    if pattern_name == "correction":
        lowered = sentence.lower()
        if "diagnos" in lowered or "investigat" in lowered:
            return "when the user asks for a diagnostic-only investigation"
        if "file" in lowered:
            return "when the user asks about files"
        return "when a similar correction comes up"
    return pattern_name


def extract_from_text(
    text: str,
    speaker: str = "user",
    project: Optional[str] = None,
    at: Optional[str] = None,
) -> List[Candidate]:
    """Convenience wrapper for a single block of text."""
    return Extractor(project=project).extract([Turn(speaker=speaker, text=text, at=at)])


def parse_transcript(raw: str) -> List[Turn]:
    """Parse ``speaker: text`` lines into turns.

    Accepts ``user: ...``, ``assistant: ...``, ``human: ...`` and ``ai: ...``.
    Lines without a recognised prefix continue the previous turn, so multi-line
    messages survive intact.
    """
    turns: List[Turn] = []
    pattern = re.compile(r"^\s*(user|human|assistant|ai|system)\s*:\s*(.*)$", re.I)
    for line in raw.splitlines():
        match = pattern.match(line)
        if match:
            speaker = match.group(1).lower()
            speaker = "user" if speaker in {"user", "human"} else "assistant"
            turns.append(Turn(speaker=speaker, text=match.group(2).strip(), ref=len(turns)))
        elif turns and line.strip():
            turns[-1].text += "\n" + line.strip()
    return turns
