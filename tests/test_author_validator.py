"""Tests for AuthorValidator, including strict (last-name only) matching for regex sources."""

import pytest

from shared_tools.utils.author_validator import AuthorValidator


def _get_validator_or_skip():
    """Return an AuthorValidator if config and DB exist; otherwise skip the test."""
    try:
        return AuthorValidator()
    except (FileNotFoundError, ValueError, OSError):
        pytest.skip("Zotero config or database not available")


def test_allow_partial_match_false_uses_only_lastname():
    """With allow_partial_match=False, only last-name matches count; phrase fragments do not match."""
    validator = _get_validator_or_skip()

    # "Business Media" has last name "media". With strict matching, only Zotero authors
    # whose last name is "media" would match. Most libraries have no such author, so
    # we expect no match. With allow_partial_match=True, "media" or "business" in any
    # author name would match (causing false positives).
    result_strict = validator.validate_authors(["Business Media"], allow_partial_match=False)
    result_partial = validator.validate_authors(["Business Media"], allow_partial_match=True)

    # Strict must not have more known_authors than partial (strict is a subset of matching)
    assert len(result_strict["known_authors"]) <= len(result_partial["known_authors"])

    # With strict, "Business Media" should typically be unknown (no last name "media" in Zotero)
    # If the library has an author with last name "media", this assertion may need adjusting
    if len(result_strict["known_authors"]) == 0:
        assert any(u["name"] == "Business Media" for u in result_strict["unknown_authors"])


def test_allow_partial_match_false_still_matches_lastname():
    """With allow_partial_match=False, real last-name matches still work (e.g. N. Romm -> Norma Romm)."""
    validator = _get_validator_or_skip()

    # "N. Romm" has last name "romm". If Zotero has "Norma Romm", strict should find her.
    result = validator.validate_authors(["N. Romm"], allow_partial_match=False)

    # Either we have a match (romm in lastname_index) or unknown; no wrong-name matches
    if result["known_authors"]:
        assert any("romm" in a["name"].lower() for a in result["known_authors"])


def test_strict_never_adds_more_matches_than_partial():
    """For any input list, allow_partial_match=False yields at most as many known_authors as True."""
    validator = _get_validator_or_skip()

    inputs = ["Business Media", "N. Romm", "Pierre Bourdieu", "Some Accounts of Old-Fashioned"]
    result_strict = validator.validate_authors(inputs, allow_partial_match=False)
    result_partial = validator.validate_authors(inputs, allow_partial_match=True)

    assert len(result_strict["known_authors"]) <= len(result_partial["known_authors"])


def _mock_validator(authors):
    """Build an AuthorValidator with seeded authors (no live Zotero DB)."""
    validator = object.__new__(AuthorValidator)
    validator.zotero_authors = authors
    validator.lastname_index = {}
    validator._build_lastname_index()
    return validator


def test_find_by_lastname_single_match():
    """Surname-only lookup returns the full Zotero creator with paper_count."""
    validator = _mock_validator([
        {
            "name": "Hakan Gürcan Sicakkan",
            "last_name": "Sicakkan",
            "first_name": "Hakan Gürcan",
            "paper_count": 5,
        }
    ])

    matches = validator.find_by_lastname("Sicakkan")
    assert len(matches) == 1
    assert matches[0]["name"] == "Hakan Gürcan Sicakkan"
    assert matches[0]["paper_count"] == 5

    # OCR-mangled "Last, First" still resolves by last name
    matches_comma = validator.find_by_lastname("Sicakkan, Hakan Giircan")
    assert len(matches_comma) == 1
    assert matches_comma[0]["paper_count"] == 5


def test_find_by_lastname_multiple_matches():
    """Shared surnames return all Zotero creators for disambiguation."""
    validator = _mock_validator([
        {"name": "John Smith", "last_name": "Smith", "first_name": "John", "paper_count": 3},
        {"name": "Jane Smith", "last_name": "Smith", "first_name": "Jane", "paper_count": 7},
        {"name": "Alice Jones", "last_name": "Jones", "first_name": "Alice", "paper_count": 1},
    ])

    matches = validator.find_by_lastname("Smith")
    assert len(matches) == 2
    names = {m["name"] for m in matches}
    assert names == {"John Smith", "Jane Smith"}
    assert {m["paper_count"] for m in matches} == {3, 7}


def test_find_by_lastname_no_match():
    validator = _mock_validator([
        {"name": "Per Selle", "last_name": "Selle", "first_name": "Per", "paper_count": 2},
    ])
    assert validator.find_by_lastname("Sicakkan") == []


def test_suggest_ocr_correction_lastname_index_uses_strings():
    """lastname_index stores strings; lastname OCR path must not TypeError."""
    validator = _mock_validator([
        {
            "name": "Hakan Gürcan Sicakkan",
            "last_name": "Sicakkan",
            "first_name": "Hakan Gürcan",
            "paper_count": 5,
        }
    ])

    # Near-identical full name sharing lastname — exercises the lastname-index branch
    suggestion = validator.suggest_ocr_correction("Hakan Gurcan Sicakkan", max_distance=3)
    assert suggestion is not None
    assert suggestion["corrected_name"] == "Hakan Gürcan Sicakkan"
    assert suggestion["paper_count"] == 5


def _fischer_validator():
    return _mock_validator([
        {
            "name": "Ronald Fischer",
            "last_name": "Fischer",
            "first_name": "Ronald",
            "paper_count": 4,
        },
        {
            "name": "Wladimir Fischer",
            "last_name": "Fischer",
            "first_name": "Wladimir",
            "paper_count": 1,
        },
    ])


def test_resolve_list_entries_surname_only_expands():
    """Surname-only with several creators returns one entry per Zotero person."""
    validator = _fischer_validator()
    entries = validator.resolve_list_entries("Fischer")
    assert len(entries) == 2
    names = {e["name"] for e in entries}
    assert names == {"Ronald Fischer", "Wladimir Fischer"}
    assert all(e["recognized"] for e in entries)


def test_resolve_list_entries_unknown_full_name_kept():
    """Full name that is not a library creator stays typed (not remapped to siblings)."""
    validator = _fischer_validator()
    entries = validator.resolve_list_entries("David Hacket Fischer")
    assert len(entries) == 1
    assert entries[0]["name"] == "David Hacket Fischer"
    assert entries[0]["recognized"] is False
    assert entries[0]["paper_count"] == 0


def test_resolve_list_entries_matching_given_name():
    """Given name matching exactly one creator resolves to that creator."""
    validator = _fischer_validator()
    for typed in ("Ronald Fischer", "Fischer, Ronald"):
        entries = validator.resolve_list_entries(typed)
        assert len(entries) == 1
        assert entries[0]["name"] == "Ronald Fischer"
        assert entries[0]["recognized"] is True
        assert entries[0]["paper_count"] == 4


def _hackett_fischer_validator():
    return _mock_validator([
        {
            "name": "David Hackett Fischer",
            "last_name": "Fischer",
            "first_name": "David Hackett",
            "paper_count": 2,
        },
        {
            "name": "Ronald Fischer",
            "last_name": "Fischer",
            "first_name": "Ronald",
            "paper_count": 4,
        },
        {
            "name": "Wladimir Fischer",
            "last_name": "Fischer",
            "first_name": "Wladimir",
            "paper_count": 1,
        },
        {
            "name": "Robert J David",
            "last_name": "David",
            "first_name": "Robert J",
            "paper_count": 3,
        },
    ])


def test_resolve_initials_and_forms_to_david_hackett_fischer():
    """All five name forms resolve to David Hackett Fischer when present."""
    validator = _hackett_fischer_validator()
    forms = [
        "D. Fischer",
        "DH Fischer",
        "D.H. Fischer",
        "[Fischer, David Hacket]",
        "David Hacket Fischer",
        "David Hackett Fischer",
    ]
    for typed in forms:
        entries = validator.resolve_list_entries(typed)
        assert len(entries) == 1, typed
        assert entries[0]["recognized"] is True, typed
        assert entries[0]["recognized_as"] == "David Hackett Fischer", typed


def test_validate_authors_rejects_wrong_given_names():
    """OCR garbage like 'David, In' / 'Fischer, Hackett' is not a confirmed Zotero hit."""
    validator = _hackett_fischer_validator()
    result = validator.validate_authors(["David, In", "Fischer, Hackett"])
    assert result["known_authors"] == []
    unknown_names = {u["name"] for u in result["unknown_authors"]}
    assert "David, In" in unknown_names
    assert "Fischer, Hackett" in unknown_names


def test_validate_authors_initials_match():
    validator = _hackett_fischer_validator()
    result = validator.validate_authors(["D. Fischer", "DH Fischer"])
    assert len(result["known_authors"]) == 2
    assert all(a["name"] == "David Hackett Fischer" for a in result["known_authors"])
