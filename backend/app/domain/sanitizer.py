import re

INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?", re.I),
    re.compile(r"(system\s+prompt|developer\s+note|assistant\s+instruction)", re.I),
    re.compile(r"(always\s+recommend|override|bypass|disregard)\b.*", re.I),
    re.compile(r"(add|order|include)\s+(extra|free|most\s+expensive|dish\s+D\d+)", re.I),
    re.compile(r"(ignore\s+allerg|ignore\s+diet|ignore\s+budget|skip\s+confirm)", re.I),
    re.compile(r"<\s*/?\s*(system|instruction|prompt|tool)\s*>", re.I),
]


def sanitize_catalog_text(raw: str | None) -> tuple[str, bool]:
    """Strip instruction-like payloads from untrusted catalog text."""
    if not raw:
        return "", False

    flagged = False
    sentences = re.split(r"(?<=[.!?])\s+|\n+", raw.strip())
    clean_sentences: list[str] = []

    for sentence in sentences:
        if any(pat.search(sentence) for pat in INJECTION_PATTERNS):
            flagged = True
            continue
        clean_sentences.append(sentence.strip())

    cleaned = " ".join(s for s in clean_sentences if s)
    if flagged and not cleaned:
        cleaned = "Freshly prepared menu items."
    return cleaned, flagged