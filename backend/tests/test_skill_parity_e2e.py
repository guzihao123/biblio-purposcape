import pytest

from app.context_bundle import model_paper_cards
from app.search import SearchDirectionMismatch, merge_records


def test_d_off_topic_pool_is_rejected_before_writing():
    papers = [
        {
            "title": "Food toxicology risk assessment",
            "abstract": "Food toxicology risk assessment study.",
            "doi": "10.1/food",
            "year": 2024,
            "type": "article",
        },
        {
            "title": "Bee colony collapse risk",
            "abstract": "Bee colony collapse risk study.",
            "doi": "10.1/bee",
            "year": 2024,
            "type": "article",
        },
    ]

    with pytest.raises(SearchDirectionMismatch):
        merge_records(
            papers,
            limit=50,
            terms=["risk"],
            anchor_terms=["traffic", "crash"],
            require_anchor=True,
        )


def test_context_manifest_keeps_all_fifty_refs():
    papers = [
        {"ref_no": index, "title": f"Paper {index}", "abstract": "Evidence sentence. " * 20}
        for index in range(1, 51)
    ]

    cards, manifest = model_paper_cards(papers)

    assert len(cards) == 50
    assert manifest["output_count"] == 50
    assert manifest["truncated_refs"] == []