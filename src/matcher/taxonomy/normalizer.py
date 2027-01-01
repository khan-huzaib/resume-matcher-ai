"""Extract canonical skills from free text such as resumes and job posts.

    >>> extract_skills("NodeJS, C++, sklearn")
    {'canonical_skills': ['cpp', 'nodejs', 'scikit-learn'], 'matched_aliases': ['NodeJS', 'C++', 'sklearn']}

How it works:
1. All aliases go into one regex, longest first, so "React Native" wins over "React".
2. Lookarounds act as token boundaries, so "Go" is not found inside "Google".
   ``\\b`` is not enough because it breaks on "C++", "C#" and ".NET".
3. Aliases that are also English words ("go", "react", "excel") must pass an
   extra context check, so "ready to go" and "excel at sales" are ignored.
"""

from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

TAXONOMY_PATH = Path(__file__).resolve().parents[3] / "data" / "taxonomy.json"

# A dot only blocks a match when it joins two characters ("Vue.js").
# A full stop must not: "I know Python." still has to match.
_LEFT = r"(?<![\w+#])(?<!\w\.)"
_RIGHT = r"(?![\w+#]|\.\w)"

# Need positive evidence, whatever their casing.
_STRICT = {"go", "r"}
# English words. Trusted when capitalised, unless followed by one of these words.
_COMMON = {"react", "excel", "spark", "swift", "rust", "node", "rest"}
_PROSE_AFTER = {
    "at", "to", "under", "well", "quickly", "calmly", "interest", "joy",
    "of", "assured", "response", "action", "day", "days",
}

_BEFORE_SKILL = {"in", "with", "using", "via", "know", "knows", "learning"}
_AFTER_SKILL = {
    "developer", "developers", "engineer", "programmer", "programming", "language",
    "backend", "services", "microservices", "scripts", "packages", "framework",
}
_JOINERS = {"and", "or", "&"}
_DELIMITERS = set(",;|/()[]{}:•·*\n\t\"'–—")


def load_taxonomy(path: Path = TAXONOMY_PATH) -> dict[str, list[str]]:
    """Load the taxonomy and reject aliases claimed by two different skills."""
    taxonomy = json.loads(Path(path).read_text(encoding="utf-8"))
    owner: dict[str, str] = {}
    for canonical, aliases in taxonomy.items():
        for alias in aliases:
            key = _key(alias)
            if key in owner:
                raise ValueError(f"alias {alias!r} is in both {owner[key]!r} and {canonical!r}")
            owner[key] = canonical
    return taxonomy


def _key(alias: str) -> str:
    return " ".join(alias.lower().split())


@lru_cache(maxsize=1)
def _compiled() -> tuple[re.Pattern[str], dict[str, str]]:
    lookup = {_key(a): skill for skill, aliases in load_taxonomy().items() for a in aliases}
    parts = []
    for alias in sorted(lookup, key=lambda a: (-len(a), a)):
        part = r"\s+".join(re.escape(word) for word in alias.split())
        parts.append(part)
    # Optional attached version: "Vue3", "python3.11", "C++17".
    pattern = rf"{_LEFT}(?P<alias>{'|'.join(parts)})(?P<version>\d+(?:\.\d+)*)?{_RIGHT}"
    return re.compile(pattern, re.IGNORECASE), lookup


def _has_skill_context(text: str, start: int, end: int, pattern: re.Pattern[str]) -> bool:
    """True when the words around an ambiguous alias suggest it is a skill."""
    before, after = text[:start].rstrip(" "), text[end:].lstrip(" ")
    prev = re.search(r"([\w']+|&)$", before)
    nxt = re.match(r"[\w']+|&", after)
    prev_word = prev.group().lower() if prev else ""
    next_word = nxt.group().lower() if nxt else ""

    if prev_word in _BEFORE_SKILL:
        return True

    left_ok = not before or before[-1] in _DELIMITERS or before[-1] in ".-"
    if prev_word in _JOINERS:  # "Python and Go": the word before "and" must be a skill
        head = before[: prev.start()].rstrip(" ,")[-60:]
        left_ok = any(m.end() == len(head) for m in pattern.finditer(head))

    right_ok = (
        not after
        or after[0] in _DELIMITERS
        or bool(re.match(r"\.(\s|$)|-\s|\d", after))
        or next_word in _AFTER_SKILL
    )
    if next_word in _JOINERS:  # "Go and Python": the word after "and" must be a skill
        right_ok = pattern.match(after[nxt.end():].lstrip(" ")) is not None

    return left_ok and right_ok


def _is_skill(text: str, match: re.Match[str], pattern: re.Pattern[str]) -> bool:
    alias = _key(match["alias"])
    if alias not in _STRICT and alias not in _COMMON:
        return True
    if alias in _STRICT and match["version"]:  # "R2" is a metric, not the R language
        return False

    start, end = match.span()
    # "go-getter", "R-squared", "pre-go"
    if re.match(r"-\w", text[end:]) or re.search(r"\w-$", text[:start]):
        return False
    if alias in _COMMON and match["alias"][0].isupper():
        following = re.match(r"\s+(\w+)", text[end:])
        return not (following and following.group(1).lower() in _PROSE_AFTER)
    return _has_skill_context(text, start, end, pattern)


def extract_skills(text: str) -> dict[str, list[str]]:
    """Find the skills mentioned in ``text``.

    Returns ``canonical_skills`` (unique, sorted) and ``matched_aliases``
    (unique, as written in the text, in order of appearance).
    """
    if not text or not text.strip():
        return {"canonical_skills": [], "matched_aliases": []}

    text = unicodedata.normalize("NFKC", text)
    pattern, lookup = _compiled()
    canonical: set[str] = set()
    matched: dict[str, None] = {}  # a dict keeps first-seen order
    for match in pattern.finditer(text):
        if _is_skill(text, match, pattern):
            canonical.add(lookup[_key(match["alias"])])
            matched[match.group()] = None
    return {"canonical_skills": sorted(canonical), "matched_aliases": list(matched)}
