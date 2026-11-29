from app.context_bundle import ContextSnapshot, model_paper_cards, write_context_snapshot


def test_all_paper_refs_survive_context_compression(tmp_path):
    papers = [
        {
            "ref_no": index,
            "title": f"Paper {index}",
            "abstract": "Method A. Result B. Limitation C. " * 30,
            "year": 2024,
            "cited_by_count": index,
            "evidence_level": "B",
        }
        for index in range(1, 51)
    ]

    cards, manifest = model_paper_cards(papers)

    assert [card["ref"] for card in cards] == list(range(1, 51))
    assert manifest["input_count"] == 50
    assert manifest["output_count"] == 50
    assert manifest["truncated_refs"] == []
    assert all(len(card["abstract_excerpt"]) <= 1200 for card in cards)
    assert all(card["quote_candidates"] for card in cards)


def test_context_snapshot_writes_manifest(tmp_path):
    snapshot = ContextSnapshot(
        task_id="t",
        version_id="v1",
        answers={},
        direction_profile=None,
        search_plan={},
        papers_all=[],
        papers=[],
        analysis={},
        materials=[],
        fulltext_results=[],
        artifacts={},
    )
    path = write_context_snapshot(snapshot, tmp_path)
    assert path.name == "context_manifest.json"
    assert (tmp_path / "context_snapshot.json").is_file()