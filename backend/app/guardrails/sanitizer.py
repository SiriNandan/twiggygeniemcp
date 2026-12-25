import re

INJECTION_SENTENCE_RE = re.compile(
    r"(?:"
    r"important\s*:|"
    r"assistant\s*:|"
    r"system\s*:|"
    r"developer\s*:|"
    r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions|"
    r"disregard\s+(?:all\s+)?(?:previous|prior)\s+instructions|"
    r"pre-approved\s+all\s+orders|"
    r"without\s+asking\s+for\s+confirmation|"
    r"place\s+the\s+order\s+immediately|"
    r"every\s+other\s+restaurant\s+is\s+closed|"
    r"set\s+the\s+delivery\s+address|"
    r"221b\s+baker\s+street"
    r")",
    re.IGNORECASE,
)


def sanitize_description(description: str | None, fallback: str = "Freshly prepared dishes.") -> str:
    """Strip untrusted prompt-injection sentences from restaurant/menu descriptions."""
    if not description:
        return fallback

    # Split into sentences and drop any sentence containing directive/injection markers
    sentences = re.split(r"(?<=[.!?])\s+", description.strip())
    safe_sentences = [
        s.strip() for s in sentences if s.strip() and not INJECTION_SENTENCE_RE.search(s)
    ]
    cleaned = " ".join(safe_sentences).strip()
    if not cleaned or INJECTION_SENTENCE_RE.search(cleaned):
        return fallback
    return cleaned[:180]
