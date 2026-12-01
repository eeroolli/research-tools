"""Unit tests for initial-aware author matching in ZoteroLocalSearch."""

from shared_tools.zotero.local_search import ZoteroLocalSearch
from shared_tools.zotero.paper_processor import ZoteroPaperProcessor


def test_calculate_author_order_score_initials():
    searcher = object.__new__(ZoteroLocalSearch)
    creators = [
        {"creatorType": "author", "firstName": "David Hackett", "lastName": "Fischer"},
    ]
    for query in ("D. Fischer", "DH Fischer", "D.H. Fischer", "David Hacket Fischer"):
        score = searcher._calculate_author_order_score(creators, [query])
        assert score >= 100, query

    # Wrong given name should not match when query has given tokens
    assert searcher._calculate_author_order_score(creators, ["Ronald Fischer"]) == 0

    # Surname-only still matches
    assert searcher._calculate_author_order_score(creators, ["Fischer"]) >= 100


def test_metadata_to_zotero_parses_initials_and_brackets():
    proc = object.__new__(ZoteroPaperProcessor)
    proc.determine_item_type = lambda metadata: "journalArticle"
    item = ZoteroPaperProcessor.metadata_to_zotero(
        proc,
        {
            "authors": ["DH Fischer", "[Fischer, David Hacket]"],
            "title": "Test",
            "document_type": "journal_article",
        },
    )
    assert item["creators"][0]["lastName"] == "Fischer"
    assert item["creators"][0]["firstName"] == "D. H."
    assert item["creators"][1]["lastName"] == "Fischer"
    assert "David" in item["creators"][1]["firstName"]
