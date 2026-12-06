"""Language detection for memory records.

Indus users mix English, Indian languages and romanised Hinglish in a single
sentence. Storing a memory in the language it was spoken in preserves nuance that
translation loses, and lexical retrieval works better on the original words.

Detection is a script heuristic, not a language model. It is deliberately simple and
honest about it: it identifies the script and a few romanised markers, nothing more.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

#: Unicode block ranges mapped to a Sarvam/BCP-47 language code.
_SCRIPT_RANGES: List[Tuple[int, int, str]] = [
    (0x0900, 0x097F, "hi"),   # Devanagari — Hindi, Marathi, Nepali
    (0x0980, 0x09FF, "bn"),   # Bengali / Assamese
    (0x0A00, 0x0A7F, "pa"),   # Gurmukhi
    (0x0A80, 0x0AFF, "gu"),   # Gujarati
    (0x0B00, 0x0B7F, "or"),   # Odia
    (0x0B80, 0x0BFF, "ta"),   # Tamil
    (0x0C00, 0x0C7F, "te"),   # Telugu
    (0x0C80, 0x0CFF, "kn"),   # Kannada
    (0x0D00, 0x0D7F, "ml"),   # Malayalam
    (0x0600, 0x06FF, "ur"),   # Arabic script — Urdu
]

#: Romanised Hindi/Urdu function words. Presence of two or more suggests Hinglish.
_HINGLISH_MARKERS = {
    "hai", "hain", "nahi", "nahin", "karo", "karna", "kar", "kijiye", "chahiye",
    "mujhe", "mera", "meri", "hum", "aap", "tum", "tha", "thi", "mat",
    "bhi", "aur", "lekin", "phir", "abhi", "kal", "aaj", "accha", "theek",
    "bhai", "yaar", "kya", "kaise", "kyun", "kitna", "bahut", "thoda", "jaldi",
}

#: Language codes whose script is Indic — used to decide if translation is relevant.
INDIC_LANGUAGES = {
    "hi", "bn", "pa", "gu", "or", "ta", "te", "kn", "ml", "ur",
    "mr", "as", "ne", "sa", "kok", "ks", "sd", "mai", "doi", "mni", "brx", "sat",
}


def script_of(char: str) -> str:
    """Return a language code for a single character, or ``"latin"``/``"other"``."""
    code = ord(char)
    for start, end, lang in _SCRIPT_RANGES:
        if start <= code <= end:
            return lang
    if ("a" <= char.lower() <= "z"):
        return "latin"
    return "other"


def detect(text: str) -> str:
    """Best-effort language code for a piece of text.

    Returns a language code such as ``"hi"``, ``"ta"``, ``"en"`` or ``"hinglish"``.
    Defaults to ``"en"`` when there is no positive evidence for anything else.
    """
    if not text or not text.strip():
        return "en"

    counts: Dict[str, int] = {}
    letters = 0
    for char in text:
        script = script_of(char)
        if script == "other":
            continue
        letters += 1
        if script != "latin":
            counts[script] = counts.get(script, 0) + 1

    if counts and letters:
        dominant, hits = max(counts.items(), key=lambda kv: kv[1])
        # One stray glyph (a name, a quote) should not relabel the whole record.
        if hits / letters >= 0.20:
            return dominant

    words = {w.strip(".,!?;:'\"()").lower() for w in text.split()}
    if len(words & _HINGLISH_MARKERS) >= 2:
        return "hinglish"

    return "en"


def is_indic(code: str) -> bool:
    """True when the code names an Indian language (including romanised Hinglish)."""
    return code in INDIC_LANGUAGES or code == "hinglish"


def describe(code: str) -> str:
    """Human-readable label, for CLI output."""
    labels = {
        "en": "English",
        "hinglish": "Hinglish (romanised)",
        "hi": "Hindi", "bn": "Bengali", "pa": "Punjabi", "gu": "Gujarati",
        "or": "Odia", "ta": "Tamil", "te": "Telugu", "kn": "Kannada",
        "ml": "Malayalam", "ur": "Urdu",
    }
    return labels.get(code, code)
