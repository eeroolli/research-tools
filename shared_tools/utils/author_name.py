#!/usr/bin/env python3
"""
Parse and compare bibliographic author names.

Accepts common forms:
  D. Fischer | DH Fischer | D.H. Fischer | [Fischer, David Hacket] | David Hacket Fischer

No external dependencies — BibTeX-style Last/First splitting plus initial-aware
given-name compatibility (same idea as nameparser + whoswho).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from shared_tools.utils.author_name_splitter import NAME_PARTICLES, as_name_str

# Generational / ordinal suffixes (case-insensitive, optional trailing period).
_SUFFIXES = frozenset({
    "jr", "jr.", "sr", "sr.",
    "ii", "iii", "iv", "v",
    "2nd", "3rd", "4th",
})

# Match strength labels returned by given_names_compatible.
MATCH_EXACT = "exact"
MATCH_INITIAL = "initial"
MATCH_PREFIX = "prefix"
MATCH_FUZZY = "fuzzy"
MATCH_NONE = "none"

# (token_lower, is_initial)
GivenToken = Tuple[str, bool]


@dataclass(frozen=True)
class ParsedAuthor:
    """Structured author name after parsing."""

    raw: str
    last_name: str
    given_name: str  # display form, e.g. "D. H." or "David Hacket"
    given_tokens: Tuple[GivenToken, ...]
    suffix: str = ""

    @property
    def full_name(self) -> str:
        """First Middle Last (or Last only)."""
        parts = []
        if self.given_name:
            parts.append(self.given_name)
        if self.last_name:
            parts.append(self.last_name)
        if self.suffix:
            parts.append(self.suffix)
        return " ".join(parts) if parts else self.raw

    @property
    def last_first(self) -> str:
        """Last, First Middle."""
        if not self.last_name:
            return self.raw
        if self.given_name:
            base = f"{self.last_name}, {self.given_name}"
        else:
            base = self.last_name
        if self.suffix:
            return f"{base} {self.suffix}"
        return base

    @property
    def has_given(self) -> bool:
        return bool(self.given_tokens)


def _strip_brackets(s: str) -> str:
    """Remove one pair of outer square brackets if present."""
    s = s.strip()
    if len(s) >= 2 and s[0] == "[" and s[-1] == "]":
        return s[1:-1].strip()
    return s


def _expand_given_token(token: str) -> List[GivenToken]:
    """
    Expand one given-name token into (token_lower, is_initial) pairs.

    Handles: D. | D | DH | D.H. | D.H | David
    """
    t = token.strip()
    if not t:
        return []

    # Compact uppercase initials: DH, DHF (2–4 letters, no lowercase)
    bare = t.replace(".", "")
    if 2 <= len(bare) <= 4 and bare.isalpha() and bare.isupper():
        return [(ch.lower(), True) for ch in bare]

    # Dotted multi-initials glued: D.H. or D.H
    if "." in t:
        parts = [p for p in t.split(".") if p.strip()]
        if parts and all(len(p) == 1 and p.isalpha() for p in parts):
            return [(p.lower(), True) for p in parts]
        # Mixed: keep as single token (rare)
        cleaned = t.rstrip(".").strip()
        if len(cleaned) == 1 and cleaned.isalpha():
            return [(cleaned.lower(), True)]
        return [(cleaned.casefold(), False)] if cleaned else []

    # Single letter = initial
    if len(t) == 1 and t.isalpha():
        return [(t.lower(), True)]

    return [(t.casefold(), False)]


def _format_given_display(tokens: Sequence[GivenToken]) -> str:
    """Build display given name from tokens (initials get periods)."""
    parts = []
    for tok, is_init in tokens:
        if is_init:
            parts.append(f"{tok.upper()}.")
        else:
            # Preserve approximate title case from lowercased token
            parts.append(tok[:1].upper() + tok[1:] if tok else tok)
    return " ".join(parts)


def _split_suffix(tokens: List[str]) -> Tuple[List[str], str]:
    """Peel a trailing generational suffix if present."""
    if not tokens:
        return tokens, ""
    last = tokens[-1].rstrip(",").strip()
    if last.casefold().rstrip(".") in {s.rstrip(".") for s in _SUFFIXES} or last.casefold() in _SUFFIXES:
        return tokens[:-1], last
    return tokens, ""


def _particle_surname_start(tokens: Sequence[str]) -> int:
    """
    Index where the surname starts in First...Last token list.

    Prefers particle-led surnames (van der Waals); else last token.
    """
    n = len(tokens)
    if n < 2:
        return 0
    # Find leftmost particle that leaves ≥1 given token and ≥1 surname token after
    for i in range(1, n):
        bare = tokens[i].casefold().rstrip(".")
        if bare in NAME_PARTICLES:
            rest = tokens[i:]
            if len(rest) >= 2:
                return i
    return n - 1


def parse_author_name(raw: str) -> ParsedAuthor:
    """
    Parse a single author string into last_name / given_name / tokens.

    Accepts Last, First; First Last; initials; optional [brackets].
    """
    original = as_name_str(raw)
    s = _strip_brackets(original)
    if not s:
        return ParsedAuthor(raw=original, last_name="", given_name="", given_tokens=())

    # Last, First [Middle] [Suffix]
    if "," in s:
        left, right = s.split(",", 1)
        last_name = left.strip()
        right_tokens = [t for t in right.replace(",", " ").split() if t]
        right_tokens, suffix = _split_suffix(right_tokens)
        given_tokens: List[GivenToken] = []
        for tok in right_tokens:
            given_tokens.extend(_expand_given_token(tok))
        given_name = _format_given_display(given_tokens)
        return ParsedAuthor(
            raw=original,
            last_name=last_name,
            given_name=given_name,
            given_tokens=tuple(given_tokens),
            suffix=suffix,
        )

    tokens = [t for t in s.split() if t]
    tokens, suffix = _split_suffix(tokens)
    if not tokens:
        return ParsedAuthor(raw=original, last_name="", given_name="", given_tokens=(), suffix=suffix)
    if len(tokens) == 1:
        return ParsedAuthor(
            raw=original,
            last_name=tokens[0],
            given_name="",
            given_tokens=(),
            suffix=suffix,
        )

    start = _particle_surname_start(tokens)
    given_raw = tokens[:start]
    last_tokens = tokens[start:]
    last_name = " ".join(last_tokens)
    given_tokens = []
    for tok in given_raw:
        given_tokens.extend(_expand_given_token(tok))
    given_name = _format_given_display(given_tokens)
    return ParsedAuthor(
        raw=original,
        last_name=last_name,
        given_name=given_name,
        given_tokens=tuple(given_tokens),
        suffix=suffix,
    )


def _looks_like_last_first_pair(segment: str) -> bool:
    """True if segment looks like 'Last, First...' (one person).

    Left side must be a short surname (1–2 tokens). Rejects
    ``First Middle Last, Other Person`` which is a two-author list.
    """
    if "," not in segment:
        return False
    left, right = segment.split(",", 1)
    left, right = left.strip(), right.strip()
    if not left or not right:
        return False
    left_tokens = left.split()
    # Surname side: typically one token, or particle + name (van Gogh)
    if len(left_tokens) > 2:
        return False
    if len(left_tokens) == 2 and left_tokens[0].casefold().rstrip(".") not in NAME_PARTICLES:
        return False
    return True


def parse_author_list(raw: str) -> List[str]:
    """
    Split a multi-author user string into display name strings.

    Prefers ``;`` and `` and `` as separators. Bracketed ``[Last, First]``
    entries stay as one author. A lone ``Last, First`` is one author, not two.
    """
    s = as_name_str(raw)
    if not s:
        return []

    # Extract bracketed authors first, replace with placeholders
    brackets: List[str] = []

    def _save_bracket(m: re.Match) -> str:
        brackets.append(m.group(0))
        return f"\x00B{len(brackets) - 1}\x00"

    s = re.sub(r"\[[^\]]+\]", _save_bracket, s)

    # Split on ; or " and " (case-insensitive)
    if ";" in s or re.search(r"\band\b", s, flags=re.IGNORECASE):
        parts = re.split(r"\s*;\s*|\s+and\s+", s, flags=re.IGNORECASE)
    elif "," in s:
        # Restore brackets for inspection of whole string
        restored = s
        for i, b in enumerate(brackets):
            restored = restored.replace(f"\x00B{i}\x00", b)
        # Single Last, First (or Last, First Middle) → one author
        if _looks_like_last_first_pair(restored) and restored.count(",") == 1:
            parts = [restored]
            brackets = []  # already restored
            s = restored
        else:
            # Heuristic: pairs of "Last, First" separated by commas
            # "Smith, John, Doe, Jane" → two authors
            # vs "David Hackett Fischer, Ronald Fischer" → First Last list
            tokens_by_comma = [p.strip() for p in s.split(",") if p.strip()]
            if len(tokens_by_comma) >= 2 and len(tokens_by_comma) % 2 == 0:
                pair_ok = True
                for i in range(0, len(tokens_by_comma), 2):
                    last_c = tokens_by_comma[i]
                    first_c = tokens_by_comma[i + 1]
                    # Surname side should be short (typically 1 token, maybe particle+name)
                    if len(last_c.split()) > 2:
                        pair_ok = False
                        break
                    # Given side should not itself look like "First Last" full name
                    # when the "surname" side also has 2+ tokens (ambiguous)
                    if not first_c:
                        pair_ok = False
                        break
                    # If both sides look like multi-token full names, prefer First Last list
                    if len(last_c.split()) >= 2 and len(first_c.split()) >= 2:
                        pair_ok = False
                        break
                if pair_ok and all(len(tokens_by_comma[i].split()) <= 2 for i in range(0, len(tokens_by_comma), 2)):
                    parts = [
                        f"{tokens_by_comma[i]}, {tokens_by_comma[i + 1]}"
                        for i in range(0, len(tokens_by_comma), 2)
                    ]
                else:
                    parts = tokens_by_comma
            else:
                parts = tokens_by_comma
    else:
        parts = [s]

    result: List[str] = []
    for part in parts:
        p = part.strip()
        if not p:
            continue
        # Restore bracket placeholders
        for i, b in enumerate(brackets):
            p = p.replace(f"\x00B{i}\x00", b)
        p = _strip_brackets(p)
        if p:
            # Normalize via parse so display is consistent
            parsed = parse_author_name(p)
            if parsed.has_given:
                result.append(parsed.full_name)
            elif parsed.last_name:
                result.append(parsed.last_name)
            else:
                result.append(p)
    return result


def _edit_distance(s1: str, s2: str) -> int:
    """Levenshtein distance."""
    if len(s1) < len(s2):
        return _edit_distance(s2, s1)
    if not s2:
        return len(s1)
    prev = list(range(len(s2) + 1))
    for i, c1 in enumerate(s1):
        curr = [i + 1]
        for j, c2 in enumerate(s2):
            curr.append(min(
                prev[j + 1] + 1,
                curr[j] + 1,
                prev[j] + (c1 != c2),
            ))
        prev = curr
    return prev[-1]


def _token_compatible(q: GivenToken, c: GivenToken) -> str:
    """Compare one query given-token to one candidate given-token."""
    qt, q_init = q
    ct, c_init = c
    if not qt or not ct:
        return MATCH_NONE
    if qt == ct:
        return MATCH_EXACT
    # Initial vs full or initial vs initial
    if q_init and c_init:
        return MATCH_INITIAL if qt[0] == ct[0] else MATCH_NONE
    if q_init:
        return MATCH_INITIAL if ct.startswith(qt[0]) else MATCH_NONE
    if c_init:
        return MATCH_INITIAL if qt.startswith(ct[0]) else MATCH_NONE
    # Prefix (shared stem)
    if qt.startswith(ct) or ct.startswith(qt):
        shorter = min(len(qt), len(ct))
        if shorter >= 3:
            return MATCH_PREFIX
    # Fuzzy typo on longer names
    if len(qt) >= 5 and len(ct) >= 5 and _edit_distance(qt, ct) <= 1:
        return MATCH_FUZZY
    return MATCH_NONE


def given_names_compatible(
    query: ParsedAuthor,
    candidate: ParsedAuthor,
) -> str:
    """
    Compare given names for bibliographic identity.

    Returns best match label among exact/initial/prefix/fuzzy, or ``none``.
    Surname-only query (no given tokens) is treated as compatible (``exact``)
    so callers can still use last-name-only search; pass has_given checks
    separately when filtering is required.
    """
    if not query.given_tokens:
        return MATCH_EXACT  # surname-only: do not constrain given names
    if not candidate.given_tokens:
        # Query has given names, candidate is surname-only — weak accept
        return MATCH_PREFIX

    # Align tokens left-to-right for min length; extra tokens on either side OK
    n = min(len(query.given_tokens), len(candidate.given_tokens))
    strengths = []
    for i in range(n):
        strength = _token_compatible(query.given_tokens[i], candidate.given_tokens[i])
        if strength == MATCH_NONE:
            return MATCH_NONE
        strengths.append(strength)

    # Prefer strongest label in order: exact > initial > prefix > fuzzy
    order = [MATCH_EXACT, MATCH_INITIAL, MATCH_PREFIX, MATCH_FUZZY]
    # Return the *weakest* link among matched tokens (conservative)
    for label in reversed(order):
        if label in strengths and all(
            order.index(s) <= order.index(label) or s == label
            for s in strengths
            # Actually: weakest = max index among strengths
        ):
            pass
    weakest = strengths[0]
    for s in strengths[1:]:
        if order.index(s) > order.index(weakest):
            weakest = s
    return weakest


def surnames_match(a: ParsedAuthor, b: ParsedAuthor) -> bool:
    """Case-insensitive surname equality (particles included as stored)."""
    return bool(a.last_name) and a.last_name.casefold() == b.last_name.casefold()


def authors_compatible(query_raw: str, candidate_raw: str) -> str:
    """Parse both strings and return given_names_compatible if surnames match."""
    q = parse_author_name(query_raw)
    c = parse_author_name(candidate_raw)
    if not surnames_match(q, c):
        return MATCH_NONE
    return given_names_compatible(q, c)
