"""Tests for shared_tools.utils.author_name parsing and matching."""

from shared_tools.utils.author_name import (
    MATCH_INITIAL,
    MATCH_NONE,
    authors_compatible,
    parse_author_list,
    parse_author_name,
)


def test_parse_all_five_forms():
    """D. / DH / D.H. / [Last, First] / First Last all yield Fischer + given tokens."""
    cases = [
        "D. Fischer",
        "DH Fischer",
        "D.H. Fischer",
        "[Fischer, David Hacket]",
        "David Hacket Fischer",
        "Fischer, David Hacket",
    ]
    for raw in cases:
        p = parse_author_name(raw)
        assert p.last_name == "Fischer", raw
        assert p.has_given, raw


def test_parse_initials_expand():
    p = parse_author_name("DH Fischer")
    assert p.given_tokens == (("d", True), ("h", True))
    assert p.given_name == "D. H."
    assert p.full_name == "D. H. Fischer"

    p2 = parse_author_name("D.H. Fischer")
    assert p2.given_tokens == (("d", True), ("h", True))


def test_parse_bracketed_last_first():
    p = parse_author_name("[Fischer, David Hacket]")
    assert p.last_name == "Fischer"
    assert p.given_tokens[0][0] == "david"
    assert p.full_name == "David Hacket Fischer"


def test_initials_match_full_name():
    cand = "David Hackett Fischer"
    for q in ("D. Fischer", "DH Fischer", "D.H. Fischer"):
        assert authors_compatible(q, cand) == MATCH_INITIAL


def test_typo_hacket_matches_hackett():
    # Hacket vs Hackett: prefix or fuzzy
    strength = authors_compatible("David Hacket Fischer", "David Hackett Fischer")
    assert strength != MATCH_NONE


def test_wrong_given_name_rejected():
    assert authors_compatible("D. Fischer", "Ronald Fischer") == MATCH_NONE
    assert authors_compatible("David Hackett Fischer", "Wladimir Fischer") == MATCH_NONE
    assert authors_compatible("David, In", "Robert J David") == MATCH_NONE
    assert authors_compatible("Fischer, Hackett", "Ronald Fischer") == MATCH_NONE


def test_parse_author_list_semicolon():
    names = parse_author_list("Fischer, David Hacket; Ronald Fischer")
    assert names == ["David Hacket Fischer", "Ronald Fischer"]


def test_parse_author_list_first_last_comma():
    names = parse_author_list("David Hackett Fischer, Ronald Fischer")
    assert names == ["David Hackett Fischer", "Ronald Fischer"]


def test_parse_author_list_last_first_pairs():
    names = parse_author_list("Smith, John, Doe, Jane")
    assert names == ["John Smith", "Jane Doe"]


def test_parse_author_list_bracket():
    assert parse_author_list("[Fischer, David Hacket]") == ["David Hacket Fischer"]
