import re

# Custom vocabulary: terms Whisper tends to mishear (brands, acronyms...).
# Stored in config as [{"term": "Adyen", "aliases": ["ADN", "adienne"]}].
# Terms are fed to Whisper as hotwords; aliases are replaced by their term in
# the transcript, before any post-processing.

_SEPARATORS = re.compile(r"[\s-]+")


def from_text(text):
    """Parse the settings editor's text, one `Terme = alias1, alias2` per line."""
    entries = []
    for line in text.splitlines():
        term, _, aliases = line.partition("=")
        term = term.strip()
        if not term:
            continue
        entries.append({
            "term": term,
            "aliases": [a.strip() for a in aliases.split(",") if a.strip()],
        })
    return entries


def to_text(entries):
    """Inverse of `from_text`, for displaying the vocabulary in the editor."""
    lines = []
    for entry in entries or []:
        term = entry.get("term", "").strip()
        if not term:
            continue
        aliases = [a.strip() for a in entry.get("aliases") or [] if a.strip()]
        lines.append(f"{term} = {', '.join(aliases)}" if aliases else term)
    return "\n".join(lines)


def hotwords(entries):
    """Space-separated terms to bias Whisper's decoding, or None."""
    terms = [e.get("term", "").strip() for e in entries or []]
    return " ".join(t for t in terms if t) or None


def _normalize(alias):
    return _SEPARATORS.sub(" ", alias.strip().lower())


def apply_aliases(text, entries):
    """Replace every alias (whole words, case-insensitive) by its term.

    Spaces and hyphens inside an alias are interchangeable, so "a dienne"
    also matches "a-dienne".
    """
    mapping = {}
    for entry in entries or []:
        term = entry.get("term", "").strip()
        for alias in entry.get("aliases") or []:
            key = _normalize(alias)
            if term and key:
                mapping.setdefault(key, term)
    if not text or not mapping:
        return text

    # Longest aliases first so a multi-word alias wins over a shorter one.
    alternatives = [
        r"[\s-]+".join(re.escape(part) for part in key.split(" "))
        for key in sorted(mapping, key=len, reverse=True)
    ]
    pattern = re.compile(
        r"(?<!\w)(?:" + "|".join(alternatives) + r")(?!\w)", re.IGNORECASE
    )
    return pattern.sub(lambda m: mapping[_normalize(m.group(0))], text)
