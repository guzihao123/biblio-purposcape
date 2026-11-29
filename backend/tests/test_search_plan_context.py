import json
from types import SimpleNamespace

from app.orchestration import Orchestrator


def test_writing_search_overview_uses_actual_search_plan(tmp_path):
    plan = {
        "selected_terms": ["traffic accident severity"],
        "anchor_queries": ["road crash injury"],
        "expanded_queries": ["crash injury severity"],
        "sources": ["openalex", "arxiv"],
        "degraded_sources": [],
        "from_year": 2021,
    }
    task_dir = tmp_path / "t"
    task_dir.mkdir()
    (task_dir / "search_plan.json").write_text(json.dumps(plan), encoding="utf-8")
    task = SimpleNamespace(id="t")
    answers = {
        "direction": {"direction": "道路交通事故"},
        "terms": {"terms": ["traffic accident severity"]},
        "years": {"choice": "B", "from_year": 2021},
        "mode": {"mode": "D"},
    }

    orchestrator = Orchestrator.__new__(Orchestrator)
    orchestrator.artifact_root = tmp_path
    writing = orchestrator._writing_task(task, answers, "D", [], {}, task_id="t")

    assert writing.search_overview["databases"] == ["openalex", "arxiv"]
    assert writing.search_overview["queries"] == [
        "traffic accident severity",
        "road crash injury",
        "crash injury severity",
    ]